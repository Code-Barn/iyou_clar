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


DENIED_ASSET_EXTENSIONS = (
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".svg",
    ".webp",
    ".ico",
    ".css",
    ".js",
    ".pdf",
    ".xml",
    ".json",
)

DENIED_PATH_SEGMENTS = {
    "login",
    "logout",
    "signin",
    "signup",
    "register",
    "cart",
    "checkout",
    "settings",
    "account",
    "help",
    "support",
    "partner",
    "partners",
    "downloading",
    "privacy",
    "terms",
    "tos",
    "about",
    "contact",
    "search",
    "explore",
    "discover",
    "tag",
    "tags",
}

BARE_PLATFORM_HOSTS = {
    "bandcamp.com",
    "www.bandcamp.com",
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "soundcloud.com",
    "www.soundcloud.com",
    "spotify.com",
    "www.spotify.com",
    "open.spotify.com",
    "x.com",
    "www.x.com",
    "twitter.com",
    "www.twitter.com",
    "instagram.com",
    "www.instagram.com",
    "tiktok.com",
    "www.tiktok.com",
    "facebook.com",
    "www.facebook.com",
    "music.apple.com",
}

DENIED_SUBDOMAINS_PATTERNS = (
    "get.bandcamp.help",
    "daily.bandcamp.com",
)


def is_noise_url(url: str) -> bool:
    """Returns True if the URL is static asset noise, platform navigation/chrome, or bare root."""
    if not url or not isinstance(url, str):
        return True
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return True

    hostname = (parsed.hostname or "").lower()
    if not hostname:
        return True

    # 1. Utility subdomains
    if (
        hostname in DENIED_SUBDOMAINS_PATTERNS
        or hostname.endswith(".bandcamp.help")
        or hostname.endswith(".help")
    ):
        return True
    if hostname.startswith(("help.", "support.", "get.", "status.", "api.")):
        return True

    # 2. Static asset extensions
    path = parsed.path.lower()
    if any(path.endswith(ext) for ext in DENIED_ASSET_EXTENSIONS):
        return True

    # 3. Denied utility path segments
    segments = [p.lower() for p in parsed.path.strip("/").split("/") if p]
    if any(seg in DENIED_PATH_SEGMENTS for seg in segments):
        return True

    # 4. Bare platform homepages without artist path or artist subdomain
    if hostname in BARE_PLATFORM_HOSTS:
        if not segments:
            return True

    return False


def format_domain_display(url: str) -> str:
    """Returns clean netloc + path stripped of https://www."""
    try:
        parsed = urlparse(url)
        netloc = (parsed.hostname or parsed.netloc or "").lower()
        if netloc.startswith("www."):
            netloc = netloc[4:]
        path = parsed.path.rstrip("/")
        if path:
            return f"{netloc}{path}"
        return netloc
    except Exception:
        return url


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
    if "music.apple.com" in domain or "itunes.apple.com" in domain:
        return "apple_music"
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


def classify_link(
    url: str,
    platform_cache: dict | None = None,
    preview_url: str | None = None,
) -> dict:
    """Classifies a URL into a rich dict with tier, domain_display, and handle_display."""
    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()
    netloc = hostname
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parsed.path.strip("/")
    segments = [s for s in path.split("/") if s]

    domain_display = format_domain_display(url)
    tier = "primary"
    handle_display = ""
    platform_slug = detect_platform_slug(url)

    # 1. Instagram
    if "instagram.com" in netloc:
        handle = segments[0].removeprefix("@") if segments else ""
        handle_display = f"Instagram · @{handle}" if handle else "Instagram"
        tier = "primary"
        platform_slug = "custom_web"

    # 2. TikTok
    elif "tiktok.com" in netloc:
        handle = segments[0].removeprefix("@") if segments else ""
        handle_display = f"TikTok · @{handle}" if handle else "TikTok"
        tier = "primary"
        platform_slug = "custom_web"

    # 3. Apple Music: music.apple.com/.../<name>/<id> -> "Apple Music · <name>"
    elif "music.apple.com" in netloc or "itunes.apple.com" in netloc:
        name = "Artist"
        if "artist" in segments:
            idx = segments.index("artist")
            if idx + 1 < len(segments):
                name = segments[idx + 1]
        elif segments:
            name = segments[-1]
        handle_display = f"Apple Music · {name}"
        tier = "primary"
        platform_slug = "apple_music"

    # 4. Discogs: discogs.com/artist/<id>-<slug> -> "Discogs · <slug or id>"
    elif "discogs.com" in netloc:
        slug_or_id = "Artist"
        if "artist" in segments:
            idx = segments.index("artist")
            if idx + 1 < len(segments):
                raw_art = segments[idx + 1]
                if "-" in raw_art:
                    slug_or_id = raw_art.split("-", 1)[1]
                else:
                    slug_or_id = raw_art
        elif segments:
            slug_or_id = segments[-1]
        handle_display = f"Discogs · {slug_or_id}"
        tier = "reference"
        platform_slug = "custom_web"

    # 5. AllMusic: allmusic.com/artist/<slug>-mn... -> "AllMusic · <slug>"
    elif "allmusic.com" in netloc:
        slug = "Artist"
        if "artist" in segments:
            idx = segments.index("artist")
            if idx + 1 < len(segments):
                raw_art = segments[idx + 1]
                slug = re.sub(r"-mn\d+$", "", raw_art, flags=re.IGNORECASE)
        elif segments:
            slug = segments[-1]
        handle_display = f"AllMusic · {slug}"
        tier = "reference"
        platform_slug = "custom_web"

    # 6. Wikidata: wikidata.org/wiki/<qid> -> "Wikidata · <qid>"
    elif "wikidata.org" in netloc:
        qid = segments[-1] if segments else "Entity"
        handle_display = f"Wikidata · {qid}"
        tier = "reference"
        platform_slug = "custom_web"

    # 7. VIAF Authority: viaf.org/viaf/<id> -> "VIAF Authority · <id>"
    elif "viaf.org" in netloc:
        viaf_id = segments[-1] if segments else "ID"
        handle_display = f"VIAF Authority · {viaf_id}"
        tier = "reference"
        platform_slug = "custom_web"

    # 8. Genius: genius.com/artists/<slug> -> "Genius · <slug>"
    elif "genius.com" in netloc:
        slug = segments[-1] if segments else "Artist"
        handle_display = f"Genius · {slug}"
        tier = "reference"
        platform_slug = "custom_web"

    # 9. MusicBrainz
    elif "musicbrainz.org" in netloc:
        mbid = segments[-1] if segments else "Artist"
        handle_display = f"MusicBrainz · {mbid[:8]}"
        tier = "reference"
        platform_slug = "custom_web"

    # 10. Wikipedia
    elif "wikipedia.org" in netloc:
        title = segments[-1].replace("_", " ") if segments else "Article"
        handle_display = f"Wikipedia · {title}"
        tier = "reference"
        platform_slug = "custom_web"

    # 11. Standard platforms with SocialPlatform lookup
    else:
        platform_obj = platform_cache.get(platform_slug) if platform_cache else None
        if not platform_obj:
            platform_obj = SocialPlatform(
                label=platform_slug.replace("_", " ").title(),
                slug=platform_slug,
                icon_slug=platform_slug[:3],
            )
        handle_display = extract_handle_display(platform_obj, url)
        tier = "primary"

    # Derive platform label & icon
    platform_obj = platform_cache.get(platform_slug) if platform_cache else None
    if platform_obj:
        platform_label = platform_obj.label
        platform_icon = platform_obj.icon_slug
    else:
        if platform_slug == "custom_web":
            platform_label = "Web"
            platform_icon = "web"
        elif platform_slug == "apple_music":
            platform_label = "Apple Music"
            platform_icon = "app"
        else:
            platform_label = platform_slug.replace("_", " ").title()
            platform_icon = platform_slug[:3]

    from .media_embeds import get_embed_preview

    derived_preview = preview_url or get_embed_preview(url)

    return {
        "url": url,
        "domain_display": domain_display,
        "handle_display": handle_display,
        "platform_slug": platform_slug,
        "platform_label": platform_label,
        "platform_icon": platform_icon,
        "tier": tier,
        "preview_url": derived_preview,
        "is_primary": False,
    }


def normalize_harvested_links(raw_urls: list[str]) -> list[dict]:
    """Cleans tracking params, prunes noise, collapses roots, and derives classifications."""
    try:
        platform_cache = {p.slug: p for p in SocialPlatform.objects.all()}
    except Exception:
        platform_cache = {}

    # 1. Prune noise URLs and clean tracking parameters
    valid_cleaned_urls: list[str] = []
    for raw in raw_urls:
        if not raw or not isinstance(raw, str):
            continue
        raw = raw.strip()
        if not raw.startswith(("http://", "https://", "nostr:")):
            continue
        if is_noise_url(raw):
            continue
        cleaned = clean_tracking_params(raw)
        valid_cleaned_urls.append(cleaned)

    # 2. Canonical artist root collapsing & preview discovery
    canonical_entries: dict[str, dict] = {}
    ordered_keys: list[str] = []

    for u in valid_cleaned_urls:
        if u.startswith("nostr:"):
            key = u
            if key not in canonical_entries:
                canonical_entries[key] = {"canonical_url": u, "preview_url": None}
                ordered_keys.append(key)
            continue

        parsed = urlparse(u)
        hostname = (parsed.hostname or "").lower()
        path = parsed.path.strip("/")
        segments = [s for s in path.split("/") if s]

        canonical_url = u
        preview_sample = None

        # Bandcamp collapsing: https://<artist>.bandcamp.com
        if hostname.endswith(".bandcamp.com") and hostname not in (
            "bandcamp.com",
            "www.bandcamp.com",
            "daily.bandcamp.com",
        ):
            subdomain = hostname.removesuffix(".bandcamp.com")
            if subdomain not in ("www", "daily", "get", "status", "api"):
                canonical_url = f"https://{hostname}"
                if any(p in segments for p in ("album", "track")):
                    preview_sample = u

        # YouTube collapsing: https://www.youtube.com/@handle
        elif hostname in ("youtube.com", "www.youtube.com", "m.youtube.com"):
            if segments and segments[0].startswith("@"):
                handle_seg = segments[0]
                canonical_url = f"https://www.youtube.com/{handle_seg}"
            elif len(segments) >= 2 and segments[0] in ("c", "channel", "user"):
                canonical_url = f"https://www.youtube.com/{segments[0]}/{segments[1]}"
            elif "watch" in segments or parsed.query:
                canonical_url = u
                preview_sample = u

        norm_key = normalize_url(canonical_url)
        if norm_key not in canonical_entries:
            canonical_entries[norm_key] = {
                "canonical_url": canonical_url,
                "preview_url": preview_sample,
            }
            ordered_keys.append(norm_key)
        else:
            if preview_sample and not canonical_entries[norm_key]["preview_url"]:
                canonical_entries[norm_key]["preview_url"] = preview_sample

    # 3. Classify and format each entry
    results = []
    for norm_key in ordered_keys:
        entry = canonical_entries[norm_key]
        c_url = entry["canonical_url"]
        p_url = entry["preview_url"]

        classified = classify_link(c_url, platform_cache=platform_cache, preview_url=p_url)
        results.append(classified)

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
