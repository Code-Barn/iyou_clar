import html.parser
import json
import logging
from urllib.parse import urlparse

from django.conf import settings
from django.utils.text import slugify

from .harvester import UnsafeTargetError, safe_fetch_url, validate_public_url
from .nostr import decode_npub

logger = logging.getLogger(__name__)


class _RelMeLinkExtractor(html.parser.HTMLParser):
    """Extracts href attributes from <link> and <a> tags that declare rel="me"."""

    def __init__(self):
        super().__init__()
        self.rel_me_hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag in ("link", "a"):
            attrs_dict = dict(attrs)
            rel = attrs_dict.get("rel", "")
            if rel:
                rel_tokens = {r.strip().lower() for r in rel.split()}
                if "me" in rel_tokens:
                    href = attrs_dict.get("href")
                    if href:
                        self.rel_me_hrefs.append(href.strip())


def normalize_profile_url(url: str) -> str:
    """Normalizes a profile URL for canonical comparison."""
    try:
        parsed = urlparse(url)
        netloc = (parsed.hostname or parsed.netloc or "").lower()
        path = parsed.path.rstrip("/")
        return f"{netloc}{path}"
    except Exception:
        return url.strip().rstrip("/").lower()


def get_creator_nostr_pubkey(creator) -> str | None:
    """Extracts a valid 64-char hex pubkey from creator's claimed_by_did or verified Nostr links."""
    did = (creator.claimed_by_did or "").strip()
    pubkey = None

    if did.startswith("nostr:"):
        candidate = did.removeprefix("nostr:").strip().lower()
        if len(candidate) == 64 and all(c in "0123456789abcdef" for c in candidate):
            pubkey = candidate
        elif candidate.startswith("npub1"):
            try:
                pubkey = decode_npub(candidate)
            except Exception:
                pubkey = None
    elif did.startswith("npub1"):
        try:
            pubkey = decode_npub(did)
        except Exception:
            pubkey = None
    elif len(did) == 64 and all(c in "0123456789abcdefABCDEF" for c in did):
        pubkey = did.lower()

    if not pubkey or did.startswith("did:key:"):
        for sl in creator.social_links.filter(is_verified=True):
            raw = sl.url.strip()
            if raw.startswith("nostr:"):
                raw = raw.removeprefix("nostr:")
            if raw.startswith("npub1"):
                try:
                    pk = decode_npub(raw.split("/")[0])
                    if pk and len(pk) == 64:
                        return pk.lower()
                except Exception:
                    pass
            elif len(raw) == 64 and all(c in "0123456789abcdefABCDEF" for c in raw):
                return raw.lower()

            h = sl.handle_display.strip().lstrip("@")
            if h.startswith("npub1"):
                try:
                    pk = decode_npub(h)
                    if pk and len(pk) == 64:
                        return pk.lower()
                except Exception:
                    pass
            elif len(h) == 64 and all(c in "0123456789abcdefABCDEF" for c in h):
                return h.lower()

    if did.startswith("did:key:") and not pubkey:
        return None

    return pubkey


def verify_creator_website_backlink(creator, social_link) -> dict:
    """Verifies that a creator's website links back to their clar.iyou.me profile.

    Supports:
    1. <link rel="me" href="..."> or <a rel="me" href="..."> exact backlink.
    2. Domain /.well-known/nostr.json pubkey match when creator has a verified Nostr key.

    Enforces strict SSRF protection against private/loopback CIDRs.
    """
    url = (social_link.url or "").strip()
    if not url:
        return {"valid": False, "verified": False, "error": "Social link URL is empty."}

    # 1. SSRF Guard
    try:
        validate_public_url(url)
    except UnsafeTargetError as exc:
        logger.warning("SSRF blocked website backlink verification for %s: %s", url, exc)
        return {
            "valid": False,
            "verified": False,
            "error": f"SSRF security guard blocked target: {exc}",
        }
    except Exception as exc:
        return {"valid": False, "verified": False, "error": f"URL validation failed: {exc}"}

    # 2. Compute canonical profile targets
    clar_base_domain = getattr(settings, "CLAR_BASE_DOMAIN", "clar.iyou.me").lower()
    domains_to_check = {clar_base_domain, "clar.iyou.me"}

    slug_handle = creator.slug_or_handle.lstrip("@").strip().lower()
    name_slug = slugify(creator.name).lower()
    creator_id_str = str(creator.id).lower()

    expected_normalized = set()
    for d in domains_to_check:
        if slug_handle:
            expected_normalized.add(f"{d}/@{slug_handle}")
        if name_slug:
            expected_normalized.add(f"{d}/@{name_slug}")
        expected_normalized.add(f"{d}/creator/{creator_id_str}")

    method = None

    # 3. Fetch webpage (256 KB cap, 3.0s timeout)
    try:
        _, html_body, _ = safe_fetch_url(url, max_bytes=256 * 1024, timeout=3.0)
        extractor = _RelMeLinkExtractor()
        extractor.feed(html_body)

        for href in extractor.rel_me_hrefs:
            norm_href = normalize_profile_url(href)
            if norm_href in expected_normalized:
                method = "rel_me"
                break
    except Exception as exc:
        logger.debug("Webpage fetch failed during rel='me' check for %s: %s", url, exc)

    # 4. Check domain /.well-known/nostr.json if rel='me' did not match
    if not method:
        nostr_hex = get_creator_nostr_pubkey(creator)
        if nostr_hex:
            try:
                parsed = urlparse(url)
                netloc = parsed.netloc
                if netloc:
                    well_known_url = f"https://{netloc}/.well-known/nostr.json"
                    validate_public_url(well_known_url)
                    _, body, _ = safe_fetch_url(well_known_url, max_bytes=256 * 1024, timeout=3.0)
                    data = json.loads(body)
                    names = data.get("names", {})
                    if any(str(val).lower().strip() == nostr_hex for val in names.values()):
                        method = "nip05_domain"
            except Exception as exc:
                logger.debug("Domain nostr.json check failed for %s: %s", url, exc)

    if method:
        social_link.is_verified = True
        social_link.is_primary = True
        social_link.save(update_fields=["is_verified", "is_primary"])
        return {
            "valid": True,
            "verified": True,
            "method": method,
            "url": social_link.url,
        }

    return {
        "valid": False,
        "verified": False,
        "error": "No matching rel='me' profile backlink or domain nostr.json proof found.",
    }
