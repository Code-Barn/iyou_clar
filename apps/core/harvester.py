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


def search_itunes_artist(query: str) -> dict:
    """Searches iTunes Search API for an artist and expands links via Odesli."""
    result: dict = {"name": "", "links": []}
    if not query or not query.strip():
        return result
    clean_query = re.sub(r"https?://\S+", "", query).strip()
    if not clean_query:
        return result

    try:
        url = (
            f"https://itunes.apple.com/search?term="
            f"{urllib.parse.quote(clean_query, safe='')}&entity=musicArtist&limit=2"
        )
        _, body, _ = safe_fetch_url(url, timeout=TIMEOUT_SECONDS)
        data = json.loads(body)
        results = data.get("results", [])
        if not results:
            return result

        top = results[0]
        result["name"] = top.get("artistName", "")
        artist_link = top.get("artistLinkUrl")
        if artist_link:
            result["links"].append(artist_link)
            odesli_urls = resolve_odesli_links(artist_link)
            result["links"].extend(odesli_urls)
    except Exception as exc:
        logger.debug("iTunes search skipped for '%s': %s", query, exc)

    return result


def search_wikidata_official_links(query: str) -> dict:
    """Queries Wikidata wbgetentities API by English Wikipedia title for official claims."""
    result: dict = {"name": "", "bio": "", "links": []}
    if not query or not query.strip():
        return result
    clean_query = re.sub(r"https?://\S+", "", query).strip()
    if not clean_query:
        return result

    try:
        wiki_title = clean_query.strip()
        url = (
            f"https://www.wikidata.org/w/api.php?action=wbgetentities"
            f"&sites=enwiki&titles={urllib.parse.quote(wiki_title, safe='')}"
            f"&props=claims|descriptions|labels&languages=en&format=json"
        )
        _, body, _ = safe_fetch_url(url, timeout=TIMEOUT_SECONDS)
        data = json.loads(body)
        entities = data.get("entities", {})
        if not entities or "-1" in entities:
            return result

        entity = next(iter(entities.values()))
        labels = entity.get("labels", {}).get("en", {})
        if labels and labels.get("value"):
            result["name"] = labels["value"]

        descriptions = entity.get("descriptions", {}).get("en", {})
        if descriptions and descriptions.get("value"):
            result["bio"] = descriptions["value"]

        claims = entity.get("claims", {})

        def extract_claim_values(prop_id: str) -> list[str]:
            vals = []
            for stmt in claims.get(prop_id, []):
                mainsnak = stmt.get("mainsnak", {})
                dv = mainsnak.get("datavalue", {})
                v = dv.get("value")
                if isinstance(v, str) and v.strip():
                    vals.append(v.strip())
            return vals

        # P856: Official website
        for u in extract_claim_values("P856"):
            if u.startswith(("http://", "https://")):
                result["links"].append(u)

        # P2397: YouTube channel ID
        for ch in extract_claim_values("P2397"):
            result["links"].append(f"https://www.youtube.com/channel/{ch}")

        # P1902: Spotify artist ID
        for sp in extract_claim_values("P1902"):
            result["links"].append(f"https://open.spotify.com/artist/{sp}")

        # P3040: SoundCloud ID
        for sc in extract_claim_values("P3040"):
            result["links"].append(f"https://soundcloud.com/{sc}")

        # P3283: Bandcamp artist ID
        for bc in extract_claim_values("P3283"):
            if "bandcamp.com" in bc:
                result["links"].append(bc)
            else:
                result["links"].append(f"https://{bc}.bandcamp.com")

        # P2002: X / Twitter handle
        for tw in extract_claim_values("P2002"):
            clean_tw = tw.lstrip("@")
            result["links"].append(f"https://x.com/{clean_tw}")

        # P2003: Instagram handle
        for ig in extract_claim_values("P2003"):
            clean_ig = ig.lstrip("@")
            result["links"].append(f"https://www.instagram.com/{clean_ig}")

        # Reference: English Wikipedia article
        safe_title = wiki_title.replace(" ", "_")
        result["links"].append(f"https://en.wikipedia.org/wiki/{safe_title}")

    except Exception as exc:
        logger.debug("Wikidata lookup skipped for '%s': %s", query, exc)

    return result


LINK_IN_BIO_DOMAINS = (
    "linktr.ee",
    "beacons.ai",
    "carrd.co",
    "bio.link",
    "lnk.to",
    "komi.io",
    "hoo.be",
    "linkin.bio",
    "direct.me",
    "bento.me",
    "withkoji.com",
)

REFERENCE_DOMAINS = (
    "wikipedia.org",
    "wikidata.org",
    "musicbrainz.org",
    "discogs.com",
    "allmusic.com",
    "genius.com",
    "viaf.org",
    "rateyourmusic.com",
    "imdb.com",
    "last.fm",
    "songkick.com",
    "setlist.fm",
)


def is_link_in_bio(url: str) -> bool:
    """Returns True if the URL points to a known link-in-bio aggregator service."""
    try:
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        return any(
            hostname == d or hostname.endswith(f".{d}") for d in LINK_IN_BIO_DOMAINS
        )
    except Exception:
        return False


def is_official_or_link_in_bio(url: str) -> bool:
    """Returns True if the URL is an official personal/band website or link-in-bio page."""
    if not url or not url.startswith(("http://", "https://")):
        return False
    if is_noise_url(url):
        return False
    if is_link_in_bio(url):
        return True
    try:
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        if any(d in hostname for d in REFERENCE_DOMAINS):
            return False
        major_platforms = (
            "youtube.com",
            "youtu.be",
            "spotify.com",
            "apple.com",
            "soundcloud.com",
            "bandcamp.com",
            "x.com",
            "twitter.com",
            "instagram.com",
            "tiktok.com",
            "facebook.com",
            "threads.net",
            "threads.com",
            "tidal.com",
            "deezer.com",
            "qobuz.com",
            "amazon.com",
            "audiomack.com",
            "github.com",
            "t.me",
        )
        if any(hostname == p or hostname.endswith(f".{p}") for p in major_platforms):
            return False
        return True
    except Exception:
        return False


def normalize_apple_music_url(url: str) -> str:
    """Normalizes regional Apple Music URLs (e.g. /gb/, /de/) to https://music.apple.com/us/artist/<slug>/<id>."""
    try:
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        if "music.apple.com" not in hostname and "itunes.apple.com" not in hostname:
            return url

        path = parsed.path.strip("/")
        segments = [s for s in path.split("/") if s]

        if "artist" in segments:
            idx = segments.index("artist")
            rest = segments[idx + 1 :]
            if len(rest) >= 2:
                slug = rest[0]
                raw_id = re.sub(r"^id", "", rest[1])
                return f"https://music.apple.com/us/artist/{slug}/{raw_id}"
            elif len(rest) == 1:
                raw_id = re.sub(r"^id", "", rest[0])
                return f"https://music.apple.com/us/artist/artist/{raw_id}"
    except Exception:
        pass
    return url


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

    # 3. Spotify: open.spotify.com/artist/<id>
    elif "spotify.com" in netloc:
        if "artist" in segments:
            handle_display = "Spotify Artist"
            domain_display = "open.spotify.com/artist/..."
        else:
            handle_display = "Spotify"
        tier = "primary"
        platform_slug = "spotify"

    # 4. Tidal: tidal.com/artist/<id>
    elif "tidal.com" in netloc:
        handle_display = "Tidal · Artist" if "artist" in segments else "Tidal"
        tier = "primary"
        platform_slug = "custom_web"

    # 5. Deezer: deezer.com/artist/<id>
    elif "deezer.com" in netloc:
        handle_display = "Deezer · Artist" if "artist" in segments else "Deezer"
        tier = "primary"
        platform_slug = "custom_web"

    # 6. Qobuz: open.qobuz.com/artist/<id>
    elif "qobuz.com" in netloc:
        handle_display = "Qobuz · Artist" if "artist" in segments else "Qobuz"
        tier = "primary"
        platform_slug = "custom_web"

    # 7. Amazon Music: music.amazon.com/artists/<id>
    elif "music.amazon." in netloc or (
        "amazon." in netloc and ("artists" in segments or "music" in segments)
    ):
        handle_display = "Amazon Music"
        tier = "primary"
        platform_slug = "custom_web"

    # 8. Audiomack: audiomack.com/<slug>
    elif "audiomack.com" in netloc:
        slug = segments[-1] if segments else "Artist"
        handle_display = f"Audiomack · {slug}"
        tier = "primary"
        platform_slug = "custom_web"

    # 9. Threads: threads.net/@<handle> / threads.com/@<handle>
    elif "threads.net" in netloc or "threads.com" in netloc:
        handle = segments[0].removeprefix("@") if segments else "User"
        handle_display = f"Threads · @{handle}"
        tier = "primary"
        platform_slug = "custom_web"

    # 10. Facebook: facebook.com/<slug>
    elif "facebook.com" in netloc:
        slug = segments[0] if segments else "Page"
        handle_display = f"Facebook · {slug}"
        tier = "primary"
        platform_slug = "custom_web"

    # 11. RateYourMusic: rateyourmusic.com/artist/<slug>
    elif "rateyourmusic.com" in netloc:
        slug = "Artist"
        if "artist" in segments:
            idx = segments.index("artist")
            if idx + 1 < len(segments):
                slug = segments[idx + 1]
        elif segments:
            slug = segments[-1]
        handle_display = f"RateYourMusic · {slug}"
        tier = "reference"
        platform_slug = "custom_web"

    # 12. Apple Music: music.apple.com/.../<name>/<id> -> "Apple Music · <name>"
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

    # 13. Discogs: discogs.com/artist/<id>-<slug> -> "Discogs · <slug or id>"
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

    # 14. AllMusic: allmusic.com/artist/<slug>-mn... -> "AllMusic · <slug>"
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

    # 15. Wikidata: wikidata.org/wiki/<qid> -> "Wikidata · <qid>"
    elif "wikidata.org" in netloc:
        qid = segments[-1] if segments else "Entity"
        handle_display = f"Wikidata · {qid}"
        tier = "reference"
        platform_slug = "custom_web"

    # 16. VIAF Authority: viaf.org/viaf/<id> -> "VIAF Authority · <id>"
    elif "viaf.org" in netloc:
        viaf_id = segments[-1] if segments else "ID"
        handle_display = f"VIAF Authority · {viaf_id}"
        tier = "reference"
        platform_slug = "custom_web"

    # 17. Genius: genius.com/artists/<slug> -> "Genius · <slug>"
    elif "genius.com" in netloc:
        slug = segments[-1] if segments else "Artist"
        handle_display = f"Genius · {slug}"
        tier = "reference"
        platform_slug = "custom_web"

    # 18. MusicBrainz
    elif "musicbrainz.org" in netloc:
        mbid = segments[-1] if segments else "Artist"
        handle_display = f"MusicBrainz · {mbid[:8]}"
        tier = "reference"
        platform_slug = "custom_web"

    # 19. Wikipedia
    elif "wikipedia.org" in netloc:
        title = segments[-1].replace("_", " ") if segments else "Article"
        handle_display = f"Wikipedia · {title}"
        tier = "reference"
        platform_slug = "custom_web"

    # 20. Standard platforms with SocialPlatform lookup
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
            custom_map = {
                "tidal.com": ("Tidal", "mus"),
                "deezer.com": ("Deezer", "mus"),
                "qobuz.com": ("Qobuz", "mus"),
                "music.amazon": ("Amazon Music", "mus"),
                "audiomack.com": ("Audiomack", "mus"),
                "threads.net": ("Threads", "soc"),
                "threads.com": ("Threads", "soc"),
                "facebook.com": ("Facebook", "fb"),
                "rateyourmusic.com": ("RateYourMusic", "rym"),
                "instagram.com": ("Instagram", "ig"),
                "tiktok.com": ("TikTok", "tt"),
                "discogs.com": ("Discogs", "dsc"),
                "allmusic.com": ("AllMusic", "am"),
                "wikidata.org": ("Wikidata", "wkd"),
                "viaf.org": ("VIAF", "viaf"),
                "genius.com": ("Genius", "gen"),
                "wikipedia.org": ("Wikipedia", "wiki"),
            }
            platform_label = "Web"
            platform_icon = "web"
            for k, (lbl, ico) in custom_map.items():
                if k in netloc:
                    platform_label = lbl
                    platform_icon = ico
                    break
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
        cleaned = normalize_apple_music_url(cleaned)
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

        # Apple Music collapsing & regional normalization
        elif hostname in ("music.apple.com", "itunes.apple.com"):
            canonical_url = normalize_apple_music_url(u)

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
            discovered_urls.extend(mb_data.get("links", []))
            if mb_data.get("bio") and not description:
                description = mb_data["bio"]

        # Second-hop spidering for is_url: if page links to a link-in-bio
        spidered = {normalize_url(raw_query)}
        bio_candidates = [
            u for u in discovered_urls
            if is_link_in_bio(u) and normalize_url(u) not in spidered
        ]
        for bio_u in bio_candidates[:2]:
            spidered.add(normalize_url(bio_u))
            try:
                bio_data = extract_links_from_webpage(bio_u)
                discovered_urls.extend(bio_data.get("links", []))
                discovered_urls.extend(bio_data.get("rel_me_links", []))
                discovered_urls.extend(bio_data.get("same_as_links", []))
            except Exception:
                pass
    else:
        # Text query (e.g. "Dev Lemons" or "Dizzee Rascal")
        mb_data = search_musicbrainz_artist(raw_query)
        title = mb_data.get("name") or raw_query
        description = mb_data.get("bio", "")
        discovered_urls.extend(mb_data.get("links", []))

        # Fallback to iTunes & Wikidata if MusicBrainz returned zero URLs
        if not discovered_urls:
            itunes_data = search_itunes_artist(raw_query)
            if itunes_data.get("name") and title == raw_query:
                title = itunes_data["name"]
            discovered_urls.extend(itunes_data.get("links", []))

            wikidata_data = search_wikidata_official_links(raw_query)
            if wikidata_data.get("name") and title == raw_query:
                title = wikidata_data["name"]
            if wikidata_data.get("bio") and not description:
                description = wikidata_data["bio"]
            discovered_urls.extend(wikidata_data.get("links", []))

        # Second-hop spidering of discovered official personal websites & link-in-bio URLs:
        spidered = set()
        candidates = [u for u in discovered_urls if is_official_or_link_in_bio(u)]
        if not candidates and discovered_urls:
            candidates = [discovered_urls[0]]

        for target in candidates[:3]:
            norm_t = normalize_url(target)
            if norm_t in spidered:
                continue
            spidered.add(norm_t)
            try:
                sub_web = extract_links_from_webpage(target)
                if sub_web.get("avatar_url") and not avatar_url:
                    avatar_url = sub_web["avatar_url"]
                if sub_web.get("description") and not description:
                    description = sub_web["description"]
                discovered_urls.extend(sub_web.get("links", []))
                discovered_urls.extend(sub_web.get("rel_me_links", []))
                discovered_urls.extend(sub_web.get("same_as_links", []))

                # If this site linked to a link-in-bio URL that hasn't been spidered, check it too
                for next_u in sub_web.get("links", []):
                    if is_link_in_bio(next_u) and normalize_url(next_u) not in spidered:
                        spidered.add(normalize_url(next_u))
                        bio_web = extract_links_from_webpage(next_u)
                        discovered_urls.extend(bio_web.get("links", []))
                        discovered_urls.extend(bio_web.get("rel_me_links", []))
                        discovered_urls.extend(bio_web.get("same_as_links", []))
                        break
            except Exception as exc:
                logger.debug("Second-hop spidering failed for %s: %s", target, exc)

        # Check for streaming links to expand via Odesli if not already done
        if not any("odesli.co" in u or "song.link" in u for u in discovered_urls):
            music_candidates = [
                u for u in discovered_urls
                if any(d in u for d in ("spotify.com", "soundcloud.com", "music.apple.com"))
            ]
            if music_candidates:
                odesli_results = resolve_odesli_links(music_candidates[0])
                discovered_urls.extend(odesli_results)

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
