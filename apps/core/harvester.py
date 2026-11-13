import html.parser
import ipaddress
import json
import logging
import re
import socket
import urllib.parse
from urllib.parse import parse_qs, urlencode, urljoin, urlparse

import requests

from .forms import extract_handle_display, normalize_url
from .models import SocialPlatform

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 3.0
MAX_RESPONSE_BYTES = 512_000
MAX_REDIRECTS = 3
DEFAULT_USER_AGENT = "iyou_clar/1.0 (+https://clar.iyou.me)"

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "si",
    "feature",
    "igshid",
    "fbclid",
    "gclid",
    "ref",
    "ref_src",
}


class UnsafeTargetError(ValueError):
    """Raised when an outbound URL resolves to a private, loopback, or non-public address."""
    pass


def is_ip_private_or_reserved(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Returns True if the IP address is private, loopback, link-local, multicast, or reserved."""
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return True

    # Check for IPv4 mapped into IPv6 (e.g. ::ffff:127.0.0.1)
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped:
        return is_ip_private_or_reserved(ip_obj.ipv4_mapped)

    # Carrier-grade NAT (100.64.0.0/10)
    if isinstance(ip_obj, ipaddress.IPv4Address):
        cgnat_net = ipaddress.ip_network("100.64.0.0/10")
        if ip_obj in cgnat_net:
            return True

    return False


def validate_public_url(url: str) -> str:
    """Validates that a URL uses http/https and does NOT resolve to a private or loopback IP.

    Raises UnsafeTargetError if any resolved IP is non-public.
    """
    if not url or not isinstance(url, str):
        raise UnsafeTargetError("URL must be a non-empty string.")

    url = url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeTargetError(f"Unsupported scheme '{parsed.scheme}'. Only http/https allowed.")

    hostname = parsed.hostname
    if not hostname:
        raise UnsafeTargetError("URL missing valid hostname.")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    try:
        addr_info = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeTargetError(f"DNS resolution failed for '{hostname}': {exc}") from exc

    if not addr_info:
        raise UnsafeTargetError(f"No address returned for '{hostname}'.")

    for item in addr_info:
        sockaddr = item[4]
        raw_ip = sockaddr[0]
        try:
            ip_obj = ipaddress.ip_address(raw_ip)
        except ValueError as exc:
            raise UnsafeTargetError(f"Invalid IP address format: {raw_ip}") from exc

        if is_ip_private_or_reserved(ip_obj):
            raise UnsafeTargetError(
                f"Security check failed: host '{hostname}' resolves to restricted IP {raw_ip}."
            )

    return url


def clean_tracking_params(url: str) -> str:
    """Strips common tracking query parameters (utm_*, si, fbclid, etc.) from a URL."""
    try:
        parsed = urlparse(url)
        if not parsed.query:
            return url
        qs = parse_qs(parsed.query, keep_blank_values=True)
        filtered_qs = {k: v for k, v in qs.items() if k.lower() not in TRACKING_PARAMS}
        new_query = urlencode(filtered_qs, doseq=True)
        return urllib.parse.urlunparse(
            (parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_query, parsed.fragment)
        )
    except Exception:
        return url


def safe_fetch_url(
    url: str,
    max_bytes: int = MAX_RESPONSE_BYTES,
    timeout: float = TIMEOUT_SECONDS,
    max_redirects: int = MAX_REDIRECTS,
    user_agent: str = DEFAULT_USER_AGENT,
) -> tuple[str, str, dict]:
    """Fetches a URL safely enforcing SSRF checks, redirect hops validation, and byte limits.

    Returns (final_url, response_text, response_headers).
    """
    current_url = url
    session = requests.Session()
    headers = {"User-Agent": user_agent, "Accept": "text/html,application/json,*/*"}

    for _ in range(max_redirects + 1):
        validated_url = validate_public_url(current_url)
        resp = session.get(
            validated_url,
            headers=headers,
            timeout=timeout,
            stream=True,
            allow_redirects=False,
        )

        if resp.is_redirect or resp.status_code in (301, 302, 303, 307, 308):
            location = resp.headers.get("Location")
            if not location:
                break
            current_url = urljoin(current_url, location)
            resp.close()
            continue

        resp.raise_for_status()

        # Read capped content
        content_chunks = []
        bytes_read = 0
        for chunk in resp.iter_content(chunk_size=8192):
            content_chunks.append(chunk)
            bytes_read += len(chunk)
            if bytes_read >= max_bytes:
                break

        resp.close()
        raw_body = b"".join(content_chunks)[:max_bytes]
        text_body = raw_body.decode(resp.encoding or "utf-8", errors="replace")
        return current_url, text_body, dict(resp.headers)

    raise UnsafeTargetError(f"Exceeded maximum redirects ({max_redirects}) for URL: {url}")


class _MetaAndLinkExtractor(html.parser.HTMLParser):
    def __init__(self, base_url: str):
        super().__init__()
        self.base_url = base_url
        self.title: str = ""
        self.og_title: str = ""
        self.og_description: str = ""
        self.og_image: str = ""
        self.meta_description: str = ""
        self.links: list[str] = []
        self.rel_me_links: list[str] = []
        self.jsonld_scripts: list[str] = []

        self._in_title = False
        self._in_script_ldjson = False
        self._current_script = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        attr_dict = {k.lower(): (v or "") for k, v in attrs}
        tag_lower = tag.lower()

        if tag_lower == "title":
            self._in_title = True
        elif tag_lower == "script":
            if attr_dict.get("type", "").lower() == "application/ld+json":
                self._in_script_ldjson = True
                self._current_script = []
        elif tag_lower == "meta":
            prop = attr_dict.get("property", "").lower()
            name = attr_dict.get("name", "").lower()
            content = attr_dict.get("content", "").strip()

            if prop == "og:title":
                self.og_title = content
            elif prop == "og:description":
                self.og_description = content
            elif prop == "og:image":
                self.og_image = urljoin(self.base_url, content)
            elif name == "description" and not self.meta_description:
                self.meta_description = content

        elif tag_lower == "a":
            href = attr_dict.get("href", "").strip()
            rel = attr_dict.get("rel", "").lower()
            if href and not href.startswith(("javascript:", "mailto:", "tel:", "#")):
                full_url = urljoin(self.base_url, href)
                self.links.append(full_url)
                if "me" in rel.split():
                    self.rel_me_links.append(full_url)

        elif tag_lower == "link":
            href = attr_dict.get("href", "").strip()
            rel = attr_dict.get("rel", "").lower()
            if href and "me" in rel.split():
                full_url = urljoin(self.base_url, href)
                self.rel_me_links.append(full_url)

    def handle_endtag(self, tag: str):
        tag_lower = tag.lower()
        if tag_lower == "title":
            self._in_title = False
        elif tag_lower == "script" and self._in_script_ldjson:
            self._in_script_ldjson = False
            self.jsonld_scripts.append("".join(self._current_script))
            self._current_script = []

    def handle_data(self, data: str):
        if self._in_title:
            self.title += data
        elif self._in_script_ldjson:
            self._current_script.append(data)


def extract_links_from_webpage(url: str, html_text: str | None = None) -> dict:
    """Parses HTML to extract title, OpenGraph tags, outbound links, rel='me', and JSON-LD."""
    final_url = url
    if html_text is None:
        try:
            final_url, html_text, _ = safe_fetch_url(url)
        except Exception as exc:
            logger.warning("Failed to fetch webpage %s: %s", url, exc)
            return {
                "title": "",
                "description": "",
                "avatar_url": "",
                "links": [],
                "rel_me_links": [],
                "same_as_links": [],
            }

    parser = _MetaAndLinkExtractor(base_url=final_url)
    try:
        parser.feed(html_text)
    except Exception as exc:
        logger.warning("HTML parsing error on %s: %s", url, exc)

    same_as_links: list[str] = []
    for script_content in parser.jsonld_scripts:
        try:
            data = json.loads(script_content)
            items = data if isinstance(data, list) else [data]
            for item in items:
                if not isinstance(item, dict):
                    continue
                same_as = item.get("sameAs")
                if isinstance(same_as, list):
                    same_as_links.extend([str(u) for u in same_as if isinstance(u, str)])
                elif isinstance(same_as, str):
                    same_as_links.append(same_as)
                if "url" in item and isinstance(item["url"], str):
                    same_as_links.append(item["url"])
        except Exception:
            pass

    return {
        "title": (parser.og_title or parser.title or "").strip(),
        "description": (parser.og_description or parser.meta_description or "").strip(),
        "avatar_url": parser.og_image.strip(),
        "links": parser.links,
        "rel_me_links": parser.rel_me_links,
        "same_as_links": same_as_links,
    }


def resolve_odesli_links(music_url: str) -> list[str]:
    """Queries Odesli / Songlink API to resolve cross-platform streaming links for a release."""
    found_urls: list[str] = []
    try:
        encoded = urllib.parse.quote(music_url, safe="")
        api_url = f"https://api.song.link/v1-alpha.1/links?url={encoded}"
        _, body, _ = safe_fetch_url(api_url, timeout=TIMEOUT_SECONDS)
        data = json.loads(body)
        links_by_platform = data.get("linksByPlatform", {})
        for _, platform_info in links_by_platform.items():
            u = platform_info.get("url")
            if u and isinstance(u, str):
                found_urls.append(u)
    except Exception as exc:
        logger.debug("Odesli resolution skipped for %s: %s", music_url, exc)

    return found_urls


def search_musicbrainz_artist(query: str) -> dict:
    """Searches MusicBrainz for an artist by name/keyword and extracts relation URLs."""
    result: dict = {"name": "", "bio": "", "links": []}
    if not query or not query.strip():
        return result

    try:
        clean_query = re.sub(r"https?://\S+", "", query).strip()
        if not clean_query:
            return result

        search_url = (
            f"https://musicbrainz.org/ws/2/artist/?query="
            f"{urllib.parse.quote(clean_query, safe='')}&fmt=json&limit=3"
        )
        _, body, _ = safe_fetch_url(search_url, timeout=TIMEOUT_SECONDS)
        data = json.loads(body)
        artists = data.get("artists", [])
        if not artists:
            return result

        top_artist = artists[0]
        mbid = top_artist.get("id")
        result["name"] = top_artist.get("name", "")
        result["bio"] = top_artist.get("disambiguation", "")

        if mbid:
            lookup_url = f"https://musicbrainz.org/ws/2/artist/{mbid}?inc=url-rels&fmt=json"
            _, lookup_body, _ = safe_fetch_url(lookup_url, timeout=TIMEOUT_SECONDS)
            lookup_data = json.loads(lookup_body)
            for rel in lookup_data.get("relations", []):
                target = rel.get("url", {}).get("resource")
                if target:
                    result["links"].append(target)
    except Exception as exc:
        logger.debug("MusicBrainz lookup skipped for '%s': %s", query, exc)

    return result


def detect_platform_slug(url: str) -> str:
    """Maps a target URL to a canonical SocialPlatform slug."""
    try:
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        path = parsed.path.lower()
    except Exception:
        return "custom_web"

    if any(d in domain for d in ("youtube.com", "youtu.be", "youtube-nocookie.com")):
        return "youtube"
    if "spotify.com" in domain:
        return "spotify"
    if "bandcamp.com" in domain:
        return "bandcamp"
    if "soundcloud.com" in domain:
        return "soundcloud"
    if any(d in domain for d in ("twitter.com", "x.com")):
        return "x_twitter"
    if url.startswith("nostr:") or any(
        d in domain for d in ("primal.net", "snort.social", "iris.to", "coracle.social")
    ):
        return "nostr"
    if "rumble.com" in domain:
        return "rumble"
    if "odysee.com" in domain:
        return "odysee"
    if "substack.com" in domain:
        return "substack"
    if "github.com" in domain:
        return "github"
    if any(d in domain for d in ("t.me", "telegram.me")):
        return "telegram"
    if "blossom" in domain or path.endswith((".bud", ".blossom")):
        return "blossom_cdn"

    return "custom_web"


def normalize_harvested_links(raw_urls: list[str]) -> list[dict]:
    """Cleans tracking params, matches platforms, derives handles, and deduplicates URLs."""
    platform_cache = {p.slug: p for p in SocialPlatform.objects.all()}

    seen_normalized = set()
    results = []

    for raw in raw_urls:
        if not raw or not isinstance(raw, str):
            continue
        raw = raw.strip()
        if not raw.startswith(("http://", "https://", "nostr:")):
            continue

        cleaned = clean_tracking_params(raw)
        norm_key = normalize_url(cleaned)

        if norm_key in seen_normalized:
            continue
        seen_normalized.add(norm_key)

        slug = detect_platform_slug(cleaned)
        platform_obj = platform_cache.get(slug)

        if not platform_obj:
            # Fallback or create proxy object
            platform_obj = SocialPlatform(
                label=slug.replace("_", " ").title(),
                slug=slug,
                icon_slug=slug[:3],
            )

        handle = extract_handle_display(platform_obj, cleaned)

        results.append({
            "platform_slug": slug,
            "platform_label": platform_obj.label,
            "platform_icon": platform_obj.icon_slug,
            "url": cleaned,
            "handle_display": handle,
            "is_primary": False,
        })

    return results


def harvest(query_or_url: str) -> dict:
    """Full deterministic discovery pipeline.

    Gathers title, description, candidate avatar, and verified links without hallucination.
    """
    raw_query = query_or_url.strip()
    is_url = bool(re.match(r"^https?://[^\s/$.?#].[^\s]*$", raw_query, re.IGNORECASE))

    discovered_urls: list[str] = []
    title = ""
    description = ""
    avatar_url = ""
    snippets: list[str] = []

    if is_url:
        discovered_urls.append(raw_query)
        web_data = extract_links_from_webpage(raw_query)
        title = web_data["title"]
        description = web_data["description"]
        avatar_url = web_data["avatar_url"]
        discovered_urls.extend(web_data["links"])
        discovered_urls.extend(web_data["rel_me_links"])
        discovered_urls.extend(web_data["same_as_links"])
        if description:
            snippets.append(description)

        # Check if seed or discovered links contain music releases for Odesli
        music_candidates = [
            u for u in discovered_urls
            if any(d in u for d in ("spotify.com", "soundcloud.com", "music.apple.com"))
        ]
        if music_candidates:
            odesli_results = resolve_odesli_links(music_candidates[0])
            discovered_urls.extend(odesli_results)

        # Also search MusicBrainz if we have a title
        if title:
            mb_data = search_musicbrainz_artist(title)
            discovered_urls.extend(mb_data["links"])
            if mb_data["bio"] and not description:
                description = mb_data["bio"]
    else:
        # Text query (e.g. "oopsyseason uk")
        mb_data = search_musicbrainz_artist(raw_query)
        title = mb_data["name"] or raw_query
        description = mb_data["bio"]
        discovered_urls.extend(mb_data["links"])

        # If MusicBrainz provided links, spider the first candidate
        if discovered_urls:
            seed = discovered_urls[0]
            web_data = extract_links_from_webpage(seed)
            if not avatar_url:
                avatar_url = web_data["avatar_url"]
            if not description:
                description = web_data["description"]
            discovered_urls.extend(web_data["links"])
            discovered_urls.extend(web_data["same_as_links"])

    normalized_links = normalize_harvested_links(discovered_urls)

    return {
        "query": raw_query,
        "is_url": is_url,
        "title": title,
        "description": description,
        "avatar_url": avatar_url,
        "snippets": snippets,
        "links": normalized_links,
    }
