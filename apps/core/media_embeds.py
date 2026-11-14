import re
import urllib.parse

# Regex patterns for ID extraction
YOUTUBE_WATCH_REGEX = re.compile(r"^[a-zA-Z0-9_-]{11}$")
SPOTIFY_TYPE_REGEX = re.compile(r"^(track|album|artist|playlist)$")
SPOTIFY_ID_REGEX = re.compile(r"^[a-zA-Z0-9]{15,30}$")


def get_embed_url(platform_slug: str, url: str) -> str | None:
    """Derives a safe, embeddable preview URL from a platform URL without network calls.

    Returns None if the platform is not embeddable or the URL is invalid/malformed.
    """
    if not url or not isinstance(url, str):
        return None

    try:
        parsed = urllib.parse.urlparse(url.strip())
    except Exception:
        return None

    if not parsed.netloc:
        return None

    domain = parsed.netloc.lower()
    path = parsed.path.strip("/")

    # YouTube: youtube.com, m.youtube.com, youtu.be, youtube-nocookie.com
    if platform_slug in ("youtube", "video", "web") or any(
        d in domain for d in ("youtube.com", "youtu.be", "youtube-nocookie.com")
    ):
        video_id = None
        if "youtu.be" in domain:
            parts = path.split("/")
            if parts and parts[0]:
                video_id = parts[0]
        elif "youtube.com" in domain or "youtube-nocookie.com" in domain:
            if path.startswith("watch"):
                qs = urllib.parse.parse_qs(parsed.query)
                v_list = qs.get("v")
                if v_list and v_list[0]:
                    video_id = v_list[0]
            elif path.startswith("shorts/"):
                parts = path.split("/")
                if len(parts) >= 2 and parts[1]:
                    video_id = parts[1]
            elif path.startswith("embed/"):
                parts = path.split("/")
                if len(parts) >= 2 and parts[1]:
                    video_id = parts[1]

        if video_id and YOUTUBE_WATCH_REGEX.match(video_id):
            return f"https://www.youtube-nocookie.com/embed/{video_id}"

    # Spotify: open.spotify.com
    if platform_slug in ("spotify", "music", "audio") or "spotify.com" in domain:
        if "open.spotify.com" in domain:
            parts = path.split("/")
            # e.g., /artist/4Z8W4fKeB5YxbusRsdQVPb or /track/123 or /intl-de/track/123
            if len(parts) >= 2:
                media_type = parts[0]
                media_id = parts[1]
                if parts[0].startswith("intl-") and len(parts) >= 3:
                    media_type = parts[1]
                    media_id = parts[2]

                if SPOTIFY_TYPE_REGEX.match(media_type) and SPOTIFY_ID_REGEX.match(media_id):
                    return f"https://open.spotify.com/embed/{media_type}/{media_id}"

    # SoundCloud: soundcloud.com
    if platform_slug in ("soundcloud", "audio", "music") or "soundcloud.com" in domain:
        if (
            "soundcloud.com" in domain
            and not domain.startswith("api.")
            and not domain.startswith("w.")
        ):
            parts = [p for p in path.split("/") if p]
            # Valid track/set usually has artist + track, e.g. /artist-name/track-name
            if len(parts) >= 2:
                target_url = f"https://soundcloud.com/{parts[0]}/{parts[1]}"
                encoded_url = urllib.parse.quote(target_url, safe="")
                return f"https://w.soundcloud.com/player/?url={encoded_url}&visual=false"

    return None


def get_creator_preview(social_links) -> dict | None:
    """Finds the first embeddable preview from a collection of social link dicts or objects."""
    if not social_links:
        return None

    for link in social_links:
        if isinstance(link, dict):
            url = link.get("url")
            platform_slug = (
                link.get("platform__slug")
                or link.get("platform_slug")
                or link.get("platform")
                or ""
            )
            label = (
                link.get("platform__label")
                or link.get("platform_label")
                or platform_slug.title()
            )
        else:
            url = getattr(link, "url", "")
            platform = getattr(link, "platform", None)
            platform_slug = getattr(platform, "slug", "") if platform else ""
            label = (
                getattr(platform, "label", platform_slug.title())
                if platform
                else platform_slug.title()
            )

        embed_url = get_embed_url(platform_slug, url)
        if embed_url:
            return {
                "platform": platform_slug,
                "label": label,
                "embed_url": embed_url,
                "source_url": url,
            }

    return None


def get_embed_preview(url: str) -> str | None:
    """Derives an instant embed URL (YouTube, Spotify, SoundCloud) without network calls.

    Returns None if the URL cannot be directly embedded.
    """
    if not url or not isinstance(url, str):
        return None
    return get_embed_url("", url)

