"""
iyou_notify.py — Shared Zero-Dependency Satellite Notification Client & Bell Token Minter.

Canonical hub source: ``omni_social/docs/ecosystem_shared/iyou_notify.py``
Distributed via ``scripts/sync_ecosystem_specs.py`` into every satellite's
``docs/ecosystem_shared/iyou_notify.py``.

Provides:
1. ``mint_noti_bell_token()`` — HMAC-SHA256 Bell Bearer token minter matching
   ``iyou_noti/apps/core/bell_auth.py::verify_bell_token()`` byte-for-byte.
2. ``noti_header_context()`` — Drop-in Django context processor populating
   ``noti_base_url``, ``noti_bell_token``, ``noti_active_did``, and ``noti_enabled``
   for Layer 1 ``_standard_header.html``.
3. ``iyou_notify()`` — Non-blocking (or synchronous) satellite notification
   emitter targeting ``POST <NOTI_INTERNAL_URL>/api/v1/ingest/``.
4. ``sync_noti_identity()`` — Persona DID <-> explicit 64-char hex Nostr pubkey
   sync helper targeting ``POST <NOTI_INTERNAL_URL>/api/v1/identity/sync/``.

Strict invariants:
- Zero third-party dependencies (Python standard library only).
- Level 0 fail-closed: refuses to mint tokens, emit notifications, or sync
  identities whenever ``derivation_level <= 0`` or ``is_root_anchor=True``.
- RFC-007 key discipline: never derives ``nostr_pubkey_hex`` from Ed25519
  ``did:key:z6Mk...`` bytes; only forwards validated 64-char lowercase hex keys.

License: GPL-3.0-or-later — Copyright (C) 2026 David Byers dba Byers Brands
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request
from typing import Any

try:
    from django.conf import settings as _django_settings
except ImportError:  # pragma: no cover - allows standalone use outside Django
    _django_settings = None

logger = logging.getLogger(__name__)

DEFAULT_NOTI_PUBLIC_URL = "https://noti.iyou.me"
DEFAULT_BELL_TOKEN_TTL_SECONDS = 900

_ALLOWED_DID_PREFIXES = ("did:key:", "did:web:")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_WHITESPACE_RE = re.compile(r"\s")
_SOURCE_APP_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
_VALID_PRIORITIES = frozenset({"urgent", "standard", "quiet"})


def _get_setting(name: str, default: str = "") -> str:
    """Resolve configuration from Django settings first, then environment variables."""
    if _django_settings is not None:
        try:
            if getattr(_django_settings, "configured", True):
                val = getattr(_django_settings, name, None)
                if val is not None and str(val).strip() != "":
                    return str(val).strip()
        except Exception:
            pass
    env_val = os.environ.get(name, "")
    if env_val and env_val.strip():
        return env_val.strip()
    return default


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _normalize_valid_did(did: Any) -> str | None:
    if not isinstance(did, str):
        return None
    cleaned = did.strip()
    if not cleaned or len(cleaned) > 128 or _WHITESPACE_RE.search(cleaned):
        return None
    for prefix in _ALLOWED_DID_PREFIXES:
        if cleaned.startswith(prefix):
            if len(cleaned) > len(prefix):
                return cleaned
            return None
    return None


def _normalize_allowed_level(
    derivation_level: Any,
    *,
    is_root_anchor: bool = False,
) -> int | None:
    """Return validated persona derivation level >= 1, or None (fail-closed) for L0/invalid."""
    if is_root_anchor:
        return None
    if isinstance(derivation_level, bool):
        return None
    try:
        level_int = int(derivation_level)
    except (TypeError, ValueError):
        return None
    if level_int <= 0:
        return None
    return level_int


def _normalize_hex64(pubkey_hex: Any) -> str | None:
    if not isinstance(pubkey_hex, str):
        return None
    cleaned = pubkey_hex.strip().lower()
    if not _HEX64_RE.match(cleaned):
        return None
    return cleaned


def _resolve_bell_secret(secret: str | None = None) -> str:
    if secret is not None:
        return str(secret).strip()
    resolved = _get_setting("NOTI_BELL_TOKEN_SECRET", "")
    if not resolved:
        resolved = _get_setting("NOTI_SERVICE_TOKEN", "")
    return resolved


def _resolve_noti_internal_url() -> str:
    url = (
        _get_setting("NOTI_INTERNAL_URL", "")
        or _get_setting("NOTI_PUBLIC_URL", "")
        or DEFAULT_NOTI_PUBLIC_URL
    )
    return url.rstrip("/")


def _resolve_noti_public_url() -> str:
    url = _get_setting("NOTI_PUBLIC_URL", "") or DEFAULT_NOTI_PUBLIC_URL
    return url.rstrip("/")


def _post_json(
    url: str,
    payload: dict[str, Any],
    *,
    service_token: str,
    timeout: float = 2.0,
) -> bool:
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Iyou-Service-Token": service_token,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=float(timeout)) as resp:
            status = getattr(resp, "status", 200)
            return 200 <= int(status) < 300
    except urllib.error.HTTPError as exc:
        logger.warning(
            "iyou_noti POST %s failed with HTTP %s: %s",
            url,
            exc.code,
            exc.reason,
        )
        return False
    except Exception:
        logger.exception("iyou_noti POST %s failed unexpectedly", url)
        return False


def mint_noti_bell_token(
    did: str,
    derivation_level: int = 1,
    secret: str | None = None,
    ttl_seconds: int = DEFAULT_BELL_TOKEN_TTL_SECONDS,
    *,
    is_root_anchor: bool = False,
    exp: int | None = None,
) -> str | None:
    """
    Mint an HMAC-SHA256 signed Bell Bearer token matching ``iyou_noti/apps/core/bell_auth.py``.

    Returns ``None`` (fail-closed) if:
    - ``derivation_level <= 0`` or ``is_root_anchor`` is True (Level 0 forbidden)
    - ``did`` does not start with ``did:key:`` or ``did:web:`` (or contains whitespace)
    - signing secret is missing
    - ``ttl_seconds <= 0`` (when explicit ``exp`` is not given)
    """
    normalized_did = _normalize_valid_did(did)
    if normalized_did is None:
        return None

    level_int = _normalize_allowed_level(derivation_level, is_root_anchor=is_root_anchor)
    if level_int is None:
        return None

    signing_secret = _resolve_bell_secret(secret)
    if not signing_secret:
        return None

    if exp is None:
        if isinstance(ttl_seconds, bool) or int(ttl_seconds) <= 0:
            return None
        exp_ts = int(time.time()) + int(ttl_seconds)
    else:
        exp_ts = int(exp)

    payload: dict[str, Any] = {
        "did": normalized_did,
        "level": level_int,
        "exp": exp_ts,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _b64url_encode(payload_bytes)
    sig = hmac.new(
        signing_secret.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    sig_b64 = _b64url_encode(sig)
    return f"{payload_b64}.{sig_b64}"


def noti_header_context(request: Any) -> dict[str, Any]:
    """
    Drop-in Django context processor injecting Layer 1 Notification Bell attributes.

    Returns safe empty defaults for anonymous, invalid-DID, unconfigured, or Level 0
    sessions so templates render cleanly without raising exceptions.
    """
    base_url = _resolve_noti_public_url()
    empty: dict[str, Any] = {
        "noti_base_url": base_url,
        "noti_bell_token": "",
        "noti_active_did": "",
        "noti_enabled": False,
    }

    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return empty

    session = getattr(request, "session", {}) or {}
    username = str(getattr(user, "username", "") or "").strip()
    raw_did = (
        session.get("user_did")
        or session.get("custodial_did")
        or username
    )
    normalized_did = _normalize_valid_did(raw_did)
    if normalized_did is None:
        return empty

    is_root_anchor = bool(session.get("is_root_anchor", False))
    if "derivation_level" in session and session.get("derivation_level") is not None:
        raw_level = session.get("derivation_level")
    elif "active_persona_level" in session and session.get("active_persona_level") is not None:
        raw_level = session.get("active_persona_level")
    else:
        raw_level = 1

    ttl_raw = _get_setting("NOTI_BELL_TOKEN_TTL_SECONDS", str(DEFAULT_BELL_TOKEN_TTL_SECONDS))
    try:
        ttl = int(ttl_raw)
    except ValueError:
        ttl = DEFAULT_BELL_TOKEN_TTL_SECONDS

    token = mint_noti_bell_token(
        normalized_did,
        derivation_level=raw_level,
        ttl_seconds=ttl,
        is_root_anchor=is_root_anchor,
    )
    if not token:
        return empty

    return {
        "noti_base_url": base_url,
        "noti_bell_token": token,
        "noti_active_did": normalized_did,
        "noti_enabled": True,
    }


def iyou_notify(
    *,
    event_id: str,
    source_app: str,
    recipient_did: str,
    category: str,
    title: str,
    body: str = "",
    priority: str = "standard",
    action_url: str = "",
    actor_did: str = "",
    actor_label: str = "",
    group_key: str = "",
    recipient_pubkey_hex: str = "",
    metadata: dict[str, Any] | None = None,
    derivation_level: int = 1,
    is_root_anchor: bool = False,
    async_send: bool = True,
    timeout: float = 2.0,
) -> bool:
    """
    Emit a canonical notification to ``iyou_noti`` (``POST /api/v1/ingest/``).

    Fails closed (returns ``False``) if ``derivation_level <= 0``, ``is_root_anchor``
    is True, ``recipient_did`` is invalid, required fields are missing, or
    ``NOTI_SERVICE_TOKEN`` is unset.
    """
    level_int = _normalize_allowed_level(derivation_level, is_root_anchor=is_root_anchor)
    if level_int is None:
        logger.warning("iyou_notify blocked: Level 0 or invalid derivation_level=%r", derivation_level)
        return False

    normalized_did = _normalize_valid_did(recipient_did)
    if normalized_did is None:
        logger.warning("iyou_notify blocked: invalid recipient_did")
        return False

    service_token = _get_setting("NOTI_SERVICE_TOKEN", "")
    if not service_token:
        logger.debug("iyou_notify skipped: NOTI_SERVICE_TOKEN is not configured")
        return False

    clean_event_id = str(event_id or "").strip()[:128]
    clean_source_app = str(source_app or "").strip().lower()
    clean_title = str(title or "").strip()[:200]
    clean_category = str(category or "system").strip().lower()
    clean_priority = str(priority or "standard").strip().lower()

    if not clean_event_id or not clean_title or not _SOURCE_APP_RE.match(clean_source_app):
        logger.warning("iyou_notify blocked: missing/invalid event_id, source_app, or title")
        return False
    if clean_priority not in _VALID_PRIORITIES:
        clean_priority = "standard"

    normalized_pubkey = ""
    if recipient_pubkey_hex and str(recipient_pubkey_hex).strip():
        normalized_pubkey = _normalize_hex64(recipient_pubkey_hex) or ""
        if not normalized_pubkey:
            logger.warning("iyou_notify blocked: invalid 64-char hex recipient_pubkey_hex")
            return False

    payload: dict[str, Any] = {
        "event_id": clean_event_id,
        "source_app": clean_source_app,
        "recipient_did": normalized_did,
        "recipient_pubkey_hex": normalized_pubkey,
        "category": clean_category,
        "raw_priority": clean_priority,
        "title": clean_title,
        "body": str(body or ""),
        "action_url": str(action_url or "").strip()[:500],
        "actor_did": str(actor_did or "").strip()[:128],
        "actor_label": str(actor_label or "").strip()[:120],
        "group_key": str(group_key or "").strip()[:160],
        "metadata": dict(metadata) if isinstance(metadata, dict) else {},
        "derivation_level": level_int,
    }

    url = f"{_resolve_noti_internal_url()}/api/v1/ingest/"

    if async_send:
        thread = threading.Thread(
            target=_post_json,
            args=(url, payload),
            kwargs={"service_token": service_token, "timeout": timeout},
            name="iyou-noti-emit",
            daemon=True,
        )
        thread.start()
        return True

    return _post_json(url, payload, service_token=service_token, timeout=timeout)


def sync_noti_identity(
    did: str,
    nostr_pubkey_hex: str,
    derivation_level: int = 1,
    *,
    is_root_anchor: bool = False,
    async_send: bool = True,
    timeout: float = 2.0,
) -> bool:
    """
    Sync an explicit persona DID <-> Secp256k1 Nostr pubkey mapping to
    ``POST <NOTI_INTERNAL_URL>/api/v1/identity/sync/``.

    Enforces Level 0 fail-closed guard and RFC-007 64-char lowercase hex validation.
    """
    level_int = _normalize_allowed_level(derivation_level, is_root_anchor=is_root_anchor)
    if level_int is None:
        logger.warning("sync_noti_identity blocked: Level 0 or invalid derivation_level=%r", derivation_level)
        return False

    normalized_did = _normalize_valid_did(did)
    if normalized_did is None:
        return False

    normalized_pubkey = _normalize_hex64(nostr_pubkey_hex)
    if normalized_pubkey is None:
        return False

    service_token = _get_setting("NOTI_SERVICE_TOKEN", "")
    if not service_token:
        logger.debug("sync_noti_identity skipped: NOTI_SERVICE_TOKEN is not configured")
        return False

    payload: dict[str, Any] = {
        "did": normalized_did,
        "nostr_pubkey_hex": normalized_pubkey,
        "derivation_level": level_int,
    }
    url = f"{_resolve_noti_internal_url()}/api/v1/identity/sync/"

    if async_send:
        thread = threading.Thread(
            target=_post_json,
            args=(url, payload),
            kwargs={"service_token": service_token, "timeout": timeout},
            name="iyou-noti-id-sync",
            daemon=True,
        )
        thread.start()
        return True

    return _post_json(url, payload, service_token=service_token, timeout=timeout)
