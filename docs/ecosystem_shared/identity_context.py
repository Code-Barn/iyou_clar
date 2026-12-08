"""
identity_context.py — Canonical RFC-007 Django Identity Context Processor.

Drop-in context processor for all iyou_ satellite applications:
    TEMPLATES[0]["OPTIONS"]["context_processors"] += [
        "apps.core.identity_context.omni_identity_context",
    ]

Provides canonical session-backed identity variables for ``_persona_enclave.html``
and ``_standard_header.html`` with zero extra pip dependencies (includes a
pure-Python NIP-19 Bech32 ``hex_to_npub()`` encoder).

Strict RFC-007 invariants:
  - ``nostr_pubkey_hex`` MUST be a 64-char lowercase Secp256k1 x-only hex key
    from OIDC claims, iyou_link hydration, or the enclave bridge.
  - NEVER derives Nostr keys or ``npub1...`` from Ed25519 ``did:key:z6Mk...``
    multicodec bytes.
  - Fail-open lazy TTL refresh (default 300s) against ``iyou_link`` ``by-did``
    never blocks or crashes offline/test environments.
"""

from __future__ import annotations

import logging
import os
import re
import time
from typing import Any
from urllib.parse import quote

try:
    from django.conf import settings
except ImportError:  # pragma: no cover - allows standalone import in hub tests
    class _FallbackSettings:
        pass

    settings = _FallbackSettings()  # type: ignore[assignment]

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_BECH32_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
_BECH32_GENERATORS = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)

DEFAULT_HYDRATION_TTL_SECONDS = 300


# ---------------------------------------------------------------------------
# Pure-Python NIP-19 Bech32 Encoder (zero external dependencies)
# ---------------------------------------------------------------------------

def _bech32_polymod(values: list[int]) -> int:
    chk = 1
    for value in values:
        top = chk >> 25
        chk = ((chk & 0x1FFFFFF) << 5) ^ value
        for i in range(5):
            if (top >> i) & 1:
                chk ^= _BECH32_GENERATORS[i]
    return chk


def _bech32_hrp_expand(hrp: str) -> list[int]:
    return [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]


def _bech32_create_checksum(hrp: str, data: list[int]) -> list[int]:
    values = _bech32_hrp_expand(hrp) + data
    polymod = _bech32_polymod(values + [0, 0, 0, 0, 0, 0]) ^ 1
    return [(polymod >> 5 * (5 - i)) & 31 for i in range(6)]


def _convert_bits(data: bytes, frombits: int, tobits: int, pad: bool = True) -> list[int]:
    acc = 0
    bits = 0
    ret: list[int] = []
    maxv = (1 << tobits) - 1
    max_acc = (1 << (frombits + tobits - 1)) - 1
    for value in data:
        acc = ((acc << frombits) | value) & max_acc
        bits += frombits
        while bits >= tobits:
            bits -= tobits
            ret.append((acc >> bits) & maxv)
    if pad and bits:
        ret.append((acc << (tobits - bits)) & maxv)
    return ret


def hex_to_npub(hex_str: str) -> str:
    """Encode a 64-char Secp256k1 x-only hex pubkey into NIP-19 ``npub1...``.

    Returns ``""`` if ``hex_str`` is not a valid 64-char hex string. Never
    accepts ``did:key:z6Mk...`` Ed25519 strings.
    """
    if not isinstance(hex_str, str):
        return ""
    candidate = hex_str.strip().lower()
    if not _HEX64_RE.match(candidate):
        return ""
    raw = bytes.fromhex(candidate)
    if len(raw) != 32:
        return ""
    data5 = _convert_bits(raw, 8, 5, pad=True)
    checksum = _bech32_create_checksum("npub", data5)
    return "npub1" + "".join(_BECH32_CHARSET[d] for d in (data5 + checksum))


# ---------------------------------------------------------------------------
# Fail-Open Lazy Session Hydration Helper
# ---------------------------------------------------------------------------

def _hydrate_session_profile_from_link(request: Any, user_did: str) -> bool:
    """Fail-open HTTP hydration against ``iyou_link`` ``/api/deck/by-did/``.

    Delegates to sibling ``auth_pkce._hydrate_session_profile_from_link`` when
    importable, otherwise executes the identical 1.5s fail-open request inline
    so ``identity_context.py`` remains a zero-coupling drop-in module.
    """
    if not user_did or not isinstance(user_did, str):
        return False
    clean_did = user_did.strip()
    if not clean_did or request is None or not hasattr(request, "session"):
        return False
    if not getattr(settings, "IYOU_LINK_BY_DID_ENABLED", True):
        return False

    try:
        from .auth_pkce import _hydrate_session_profile_from_link as _auth_hydrate

        return _auth_hydrate(request, clean_did)
    except Exception:
        pass

    if requests is None:
        return False

    base_url = getattr(
        settings,
        "IYOU_LINK_BASE_URL",
        os.getenv("IYOU_LINK_BASE_URL", "https://link.iyou.me"),
    )
    if not base_url:
        return False
    url = f"{str(base_url).rstrip('/')}/api/deck/by-did/{quote(clean_did, safe=':')}/"

    try:
        response = requests.get(
            url,
            headers={"Accept": "application/json"},
            timeout=1.5,
        )
        if getattr(response, "status_code", None) != 200:
            return False
        data = response.json()
        if not isinstance(data, dict):
            return False
    except Exception as exc:
        logger.debug("Lazy iyou_link hydration skipped for %s: %s", clean_did, exc)
        return False

    session = request.session
    raw_handle = data.get("handle")
    if isinstance(raw_handle, str) and raw_handle.strip():
        session["user_handle"] = raw_handle.strip().lstrip("@").lower()
    raw_nip05 = data.get("nip05")
    if isinstance(raw_nip05, str) and raw_nip05.strip():
        session["user_nip05"] = raw_nip05.strip()
    raw_display_name = data.get("display_name")
    if isinstance(raw_display_name, str) and raw_display_name.strip():
        session["user_display_name"] = raw_display_name.strip()
    raw_avatar_url = data.get("avatar_url")
    if isinstance(raw_avatar_url, str) and raw_avatar_url.strip():
        session["user_avatar_url"] = raw_avatar_url.strip()

    if not session.get("active_persona_level"):
        raw_level = data.get("persona_level")
        if raw_level is not None and not isinstance(raw_level, bool):
            try:
                parsed = int(raw_level)
                if parsed >= 1:
                    session["active_persona_level"] = parsed
            except (ValueError, TypeError):
                pass

    if not session.get("nostr_pubkey_hex"):
        raw_pk = data.get("nostr_pubkey_hex")
        if isinstance(raw_pk, str):
            pk = raw_pk.strip().lower()
            if _HEX64_RE.match(pk):
                session["nostr_pubkey_hex"] = pk

    session["identity_hydrated_at"] = int(time.time())
    session.modified = True
    return True


def _truncate_did(did: str) -> str:
    if not did:
        return ""
    if len(did) <= 20:
        return did
    return f"{did[:16]}..."


# ---------------------------------------------------------------------------
# Canonical Context Processor
# ---------------------------------------------------------------------------

def omni_identity_context(request: Any) -> dict[str, Any]:
    """Return canonical RFC-007 identity template context for any satellite."""
    empty: dict[str, Any] = {
        "user_did": "",
        "current_session_did": "",
        "account_tier": "",
        "is_custodial": True,
        "active_persona_level": 1,
        "user_handle": "",
        "user_nip05": "",
        "user_display_name": "",
        "user_avatar_url": "",
        "nostr_pubkey_hex": "",
        "user_npub": "",
        "user_display_label": "",
        "enclave_profile_slug": "",
        "enclave_protocol_identifiers": [],
    }

    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return empty

    session = getattr(request, "session", {}) or {}
    username = str(getattr(user, "username", "") or "").strip()

    user_did = str(
        session.get("user_did")
        or session.get("custodial_did")
        or (username if username.startswith("did:") else "")
    ).strip()

    account_tier = str(session.get("account_tier") or "").strip()
    if not account_tier:
        if user_did.startswith("did:key:"):
            account_tier = "sovereign"
        elif user_did.startswith("did:web:"):
            account_tier = "managed_free"
        else:
            account_tier = "managed_free"

    is_custodial = account_tier != "sovereign"

    # Optional lazy TTL refresh (default 300s) — fail-open and bounded
    if user_did and getattr(settings, "IYOU_LINK_BY_DID_ENABLED", True):
        ttl = getattr(settings, "IYOU_LINK_HYDRATION_TTL_SECONDS", DEFAULT_HYDRATION_TTL_SECONDS)
        try:
            ttl_sec = max(0, int(ttl))
        except (ValueError, TypeError):
            ttl_sec = DEFAULT_HYDRATION_TTL_SECONDS

        last_hydrated = session.get("identity_hydrated_at")
        now = int(time.time())
        needs_refresh = True
        if last_hydrated is not None and not isinstance(last_hydrated, bool):
            try:
                needs_refresh = (now - int(last_hydrated)) >= ttl_sec
            except (ValueError, TypeError):
                needs_refresh = True

        if needs_refresh:
            try:
                _hydrate_session_profile_from_link(request, user_did)
            except Exception:
                pass
            if hasattr(session, "__setitem__") and not session.get("identity_hydrated_at"):
                session["identity_hydrated_at"] = now

    raw_level = session.get("active_persona_level") or session.get("derivation_level") or 1
    try:
        active_persona_level = int(raw_level) if not isinstance(raw_level, bool) else 1
        if active_persona_level < 1:
            active_persona_level = 1
    except (ValueError, TypeError):
        active_persona_level = 1

    user_handle = str(session.get("user_handle") or "").strip().lstrip("@").lower()
    user_nip05 = str(session.get("user_nip05") or "").strip()
    user_display_name = str(session.get("user_display_name") or "").strip()
    user_avatar_url = str(session.get("user_avatar_url") or "").strip()

    # Strict RFC-007 §2.2: NEVER derive Nostr pubkey from Ed25519 did:key:z6Mk...
    raw_nostr = str(session.get("nostr_pubkey_hex") or "").strip().lower()
    nostr_pubkey_hex = raw_nostr if _HEX64_RE.match(raw_nostr) else ""
    user_npub = hex_to_npub(nostr_pubkey_hex) if nostr_pubkey_hex else ""

    # Strict display priority: @handle > local persona name > truncated Root DID
    if user_handle:
        user_display_label = f"@{user_handle}"
    elif user_display_name:
        user_display_label = user_display_name
    elif user_did:
        user_display_label = _truncate_did(user_did)
    else:
        user_display_label = ""

    # URL-safe slug: handle or Root DID only (never raw JID or spaced display name)
    enclave_profile_slug = user_handle or user_did

    return {
        "user_did": user_did,
        "current_session_did": user_did,
        "account_tier": account_tier,
        "is_custodial": is_custodial,
        "active_persona_level": active_persona_level,
        "user_handle": user_handle,
        "user_nip05": user_nip05,
        "user_display_name": user_display_name,
        "user_avatar_url": user_avatar_url,
        "nostr_pubkey_hex": nostr_pubkey_hex,
        "user_npub": user_npub,
        "user_display_label": user_display_label,
        "enclave_profile_slug": enclave_profile_slug,
        "enclave_protocol_identifiers": [],
    }
