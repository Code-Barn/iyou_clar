"""Canonical Nostr Curation Set Builder & Relay Client for iyou_clar.

Implements NIP-33 / Kind 30024 Parameterized Replaceable Events.
"""

import base64
import json
import logging
import os
import socket
import ssl
import struct
import time
import urllib.parse
import uuid

from django.conf import settings
from django.db.models import Q
from django.utils.text import slugify

from .models import Creator, SocialLink
from .nostr import decode_npub

logger = logging.getLogger(__name__)

DEFAULT_NOSTR_RELAYS = ["wss://relay.iyou.me", "ws://127.0.0.1:9003"]


def build_unsigned_curation_event(user, votes_queryset) -> dict:
    """Builds a Nostr kind: 30024 parameterized replaceable event payload.

    Tags format:
      ["d", "iyou-clar-registry"]
      ["title", f"CLAR Curated Registry — {user.username}"]
      ["client", "iyou_clar"]
      ["creator", str(creator.id), creator.slug_or_handle, creator.canonical_name, str(index)]
      ["t", tag_slug]
    Content format:
      JSON string of creator roster entries:
      [
        {
          "id": "<uuid>",
          "handle": "<slug_or_handle>",
          "canonical_name": "<name>",
          "pillar": "<PILLAR_NAME>",
          "lifecycle_status": "ACTIVE",
          "manifest_url": "https://clar.iyou.me/api/v1/creators/by-handle/@<handle>/manifest.json",
          "links": [...]
        },
        ...
      ]
    """
    votes = list(
        votes_queryset.select_related("creator").prefetch_related(
            "creator__tags",
            "creator__categories",
            "creator__social_links__platform",
        )
    )
    votes.sort(
        key=lambda v: (
            v.priority is None or v.priority <= 0,
            v.priority or 999999,
            getattr(v, "created_at", 0),
        )
    )

    username = getattr(user, "username", "anonymous")
    tags = [
        ["d", "iyou-clar-registry"],
        ["title", f"CLAR Curated Registry — {username}"],
        ["client", "iyou_clar"],
    ]

    seen_t_slugs = set()
    roster_entries = []

    for index, vote in enumerate(votes, start=1):
        creator = vote.creator
        c_id = str(creator.id)
        slug_handle = creator.slug_or_handle
        c_name = getattr(creator, "canonical_name", creator.name)

        tags.append(["creator", c_id, slug_handle, c_name, str(index)])

        for t in creator.tags.all():
            if t.slug and t.slug not in seen_t_slugs:
                seen_t_slugs.add(t.slug)
                tags.append(["t", t.slug])

        clean_handle = slug_handle.lstrip("@").strip().lower()

        # Pillar derivation
        pillar_name = None
        pillar_tag = next((t for t in creator.tags.all() if t.tier == "PILLAR"), None)
        if pillar_tag:
            pillar_name = (pillar_tag.label or pillar_tag.slug).upper()
        elif creator.categories.exists():
            cat = creator.categories.first()
            pillar_name = (cat.label or cat.slug).upper()
        elif creator.tags.exists():
            first_t = creator.tags.first()
            pillar_name = (first_t.label or first_t.slug).upper()

        manifest_url = (
            f"https://clar.iyou.me/api/v1/creators/by-handle/@{clean_handle}/manifest.json"
        )

        links = [
            {
                "platform": link.platform.slug if link.platform else "",
                "url": link.url,
                "handle": link.handle_display or "",
                "is_primary": bool(link.is_primary),
                "is_verified": bool(link.is_verified),
            }
            for link in creator.social_links.all()
        ]

        roster_entries.append({
            "id": c_id,
            "handle": clean_handle,
            "canonical_name": c_name,
            "pillar": pillar_name,
            "lifecycle_status": creator.lifecycle_status,
            "manifest_url": manifest_url,
            "links": links,
        })

    pubkey = username.replace("did:key:", "").replace("nostr:", "") if username else ""

    return {
        "kind": 30024,
        "pubkey": pubkey,
        "created_at": int(time.time()),
        "tags": tags,
        "content": json.dumps(roster_entries, indent=2),
    }


def _send_ws_frame(sock, text: str):
    data = text.encode("utf-8")
    length = len(data)
    mask = os.urandom(4)
    if length < 126:
        header = struct.pack("!BB", 0x81, 0x80 | length)
    elif length <= 65535:
        header = struct.pack("!BBH", 0x81, 0x80 | 126, length)
    else:
        header = struct.pack("!BBQ", 0x81, 0x80 | 127, length)
    masked_data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
    sock.sendall(header + mask + masked_data)


def _recv_exact(sock, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionResetError("Socket closed prematurely")
        buf.extend(chunk)
    return bytes(buf)


def _recv_ws_frame(sock):
    header = _recv_exact(sock, 2)
    b0, b1 = header[0], header[1]
    opcode = b0 & 0x0F
    is_masked = bool(b1 & 0x80)
    payload_len = b1 & 0x7F
    if payload_len == 126:
        payload_len = struct.unpack("!H", _recv_exact(sock, 2))[0]
    elif payload_len == 127:
        payload_len = struct.unpack("!Q", _recv_exact(sock, 8))[0]
    mask = _recv_exact(sock, 4) if is_masked else None
    payload = _recv_exact(sock, payload_len)
    if mask:
        payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return opcode, payload


def _query_single_relay(relay_url: str, filters_list: list, timeout: float = 4.0) -> list:
    events = []
    sock = None
    try:
        parsed = urllib.parse.urlparse(relay_url)
        scheme = parsed.scheme.lower()
        if scheme not in ("ws", "wss"):
            return events
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or (443 if scheme == "wss" else 80)
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query

        raw_sock = socket.create_connection((host, port), timeout=timeout)
        if scheme == "wss":
            context = ssl.create_default_context()
            sock = context.wrap_socket(raw_sock, server_hostname=host)
        else:
            sock = raw_sock
        sock.settimeout(timeout)

        sec_key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {sec_key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        sock.sendall(req.encode("ascii"))

        res = bytearray()
        while b"\r\n\r\n" not in res:
            chunk = sock.recv(1024)
            if not chunk:
                break
            res.extend(chunk)

        status_line = res.split(b"\r\n")[0]
        if b"101" not in status_line:
            return events

        for req_filter in filters_list:
            sub_id = f"clar_{uuid.uuid4().hex[:8]}"
            req_msg = json.dumps(["REQ", sub_id, req_filter])
            _send_ws_frame(sock, req_msg)

            start_t = time.time()
            while time.time() - start_t < timeout:
                try:
                    opcode, payload = _recv_ws_frame(sock)
                except Exception:
                    break
                if opcode == 8:  # Close frame
                    break
                if opcode == 9:  # Ping -> Pong
                    pong_frame = bytearray([0x8A, 0x80]) + os.urandom(4)
                    sock.sendall(pong_frame)
                    continue
                if opcode == 1:  # Text
                    try:
                        msg = json.loads(payload.decode("utf-8", errors="replace"))
                        if isinstance(msg, list) and len(msg) >= 3:
                            if msg[0] == "EVENT" and msg[1] == sub_id:
                                events.append(msg[2])
                            elif msg[0] == "EOSE" and msg[1] == sub_id:
                                break
                    except Exception:
                        continue

            try:
                _send_ws_frame(sock, json.dumps(["CLOSE", sub_id]))
            except Exception:
                pass

    except Exception as exc:
        logger.debug("Failed querying relay %s: %s", relay_url, exc)
    finally:
        if sock:
            try:
                sock.close()
            except Exception:
                pass
    return events


def match_creator_record(entry: dict) -> Creator | None:
    """Matches a parsed roster entry against local Creator records.

    Priority:
      1. By UUID / id
      2. By slug_or_handle / handle
      3. By canonical_name / name
      4. By SocialLink.url
    """
    # 1. Match by id
    entry_id = entry.get("id") or entry.get("creator_id")
    if entry_id:
        try:
            val_uuid = uuid.UUID(str(entry_id))
            creator = Creator.objects.filter(id=val_uuid).first()
            if creator:
                return creator
        except (ValueError, AttributeError):
            pass

    # 2. Match by handle / slug_or_handle
    handle = entry.get("handle") or entry.get("slug_or_handle")
    if handle:
        clean_handle = str(handle).lstrip("@").strip().lower()
        if clean_handle:
            # Check social links
            link_match = SocialLink.objects.filter(
                Q(handle_display__iexact=clean_handle)
                | Q(handle_display__iexact=f"@{clean_handle}")
            ).select_related("creator").first()
            if link_match and link_match.creator:
                return link_match.creator

            # Check creator names / slugs
            for c in Creator.objects.all():
                if c.slug_or_handle.lower() == clean_handle or slugify(c.name) == clean_handle:
                    return c

    # 3. Match by canonical_name / name
    name = entry.get("canonical_name") or entry.get("name")
    if name and str(name).strip():
        name_clean = str(name).strip()
        creator = Creator.objects.filter(name__iexact=name_clean).first()
        if creator:
            return creator

    # 4. Match by SocialLink URLs
    urls = entry.get("urls") or []
    if isinstance(urls, str):
        urls = [urls]
    for raw_url in urls:
        if not raw_url or not isinstance(raw_url, str):
            continue
        clean_u = raw_url.strip().rstrip("/")
        link_match = SocialLink.objects.filter(
            Q(url__iexact=clean_u) | Q(url__iexact=clean_u + "/")
        ).select_related("creator").first()
        if link_match and link_match.creator:
            return link_match.creator

    return None


def fetch_curator_nostr_list(
    pubkey_hex: str, relay_urls: list | None = None, timeout: float = 4.0
) -> dict | None:
    """Queries configured Nostr relays for the curator's newest Kind 30024/30003

    event and parses its creator references, returning matched local Creators
    and unmatched external entries.
    """
    clean_pubkey = decode_npub(pubkey_hex).lower().strip()
    if not clean_pubkey or len(clean_pubkey) != 64:
        return None

    if relay_urls is None:
        relay_urls = getattr(settings, "NOSTR_RELAYS", DEFAULT_NOSTR_RELAYS)

    filters = [
        {
            "authors": [clean_pubkey],
            "kinds": [30024, 30003],
            "#d": ["iyou-clar-registry"],
            "limit": 5,
        },
        {"authors": [clean_pubkey], "kinds": [30024, 30003], "limit": 5},
    ]

    all_events = []
    for r_url in relay_urls:
        evts = _query_single_relay(r_url, filters, timeout=timeout)
        if evts:
            all_events.extend(evts)

    if not all_events:
        return None

    # Pick newest valid event
    selected_event = max(all_events, key=lambda e: e.get("created_at", 0))

    # Parse entries from tags and content
    raw_entries = []
    seen_entry_keys = set()

    # A. Parse from tags
    for tag in selected_event.get("tags", []):
        if not isinstance(tag, list) or not tag:
            continue
        tag_name = tag[0]
        if tag_name == "creator" and len(tag) >= 2:
            c_id = tag[1] if len(tag) > 1 else ""
            c_handle = tag[2] if len(tag) > 2 else ""
            c_name = tag[3] if len(tag) > 3 else ""
            entry = {"id": c_id, "handle": c_handle, "canonical_name": c_name, "urls": []}
            key = (c_id, c_handle.lower(), c_name.lower())
            if key not in seen_entry_keys:
                seen_entry_keys.add(key)
                raw_entries.append(entry)

    # B. Parse from content JSON
    content_raw = selected_event.get("content", "").strip()
    if content_raw:
        try:
            parsed_content = json.loads(content_raw)
            items = []
            if isinstance(parsed_content, list):
                items = parsed_content
            elif isinstance(parsed_content, dict):
                items = (
                    parsed_content.get("creators")
                    or parsed_content.get("roster")
                    or [parsed_content]
                )

            for it in items:
                if not isinstance(it, dict):
                    continue
                c_id = it.get("id") or it.get("creator_id") or ""
                c_handle = it.get("handle") or it.get("slug_or_handle") or ""
                c_name = it.get("canonical_name") or it.get("name") or ""
                urls = []
                for link in it.get("links") or it.get("social_links") or []:
                    if isinstance(link, dict) and link.get("url"):
                        urls.append(link["url"])
                    elif isinstance(link, str):
                        urls.append(link)
                if it.get("manifest_url"):
                    urls.append(it["manifest_url"])

                key = (str(c_id), str(c_handle).lower(), str(c_name).lower())
                if key not in seen_entry_keys:
                    seen_entry_keys.add(key)
                    raw_entries.append({
                        "id": c_id,
                        "handle": c_handle,
                        "canonical_name": c_name,
                        "urls": urls,
                        "pillar": it.get("pillar"),
                    })
        except Exception:
            logger.debug("Failed parsing event content JSON")

    # Match raw entries against local database
    matched_creators = []
    unmatched_entries = []
    seen_matched_ids = set()

    for entry in raw_entries:
        creator = match_creator_record(entry)
        if creator:
            if creator.id not in seen_matched_ids:
                seen_matched_ids.add(creator.id)
                # Derive pillar
                pillar_tag = next((t for t in creator.tags.all() if t.tier == "PILLAR"), None)
                pillar_name = (
                    (pillar_tag.label or pillar_tag.slug).upper()
                    if pillar_tag
                    else (entry.get("pillar") or "GENERAL")
                )
                matched_creators.append({
                    "id": str(creator.id),
                    "handle": creator.slug_or_handle,
                    "canonical_name": creator.canonical_name,
                    "avatar_url": creator.avatar_url or "",
                    "avatar_blossom_hash": creator.avatar_blossom_hash or "",
                    "pillar": pillar_name,
                    "lifecycle_status": creator.lifecycle_status,
                    "is_verified": creator.is_verified,
                    "creator": creator,
                })
        else:
            unmatched_entries.append({
                "handle": entry.get("handle") or "",
                "canonical_name": entry.get("canonical_name") or "",
                "urls": entry.get("urls") or [],
                "pillar": entry.get("pillar"),
            })

    return {
        "event_id": selected_event.get("id", ""),
        "curator_pubkey": selected_event.get("pubkey", clean_pubkey),
        "kind": selected_event.get("kind", 30024),
        "event_created_at": selected_event.get("created_at"),
        "matched_creators": matched_creators,
        "unmatched_entries": unmatched_entries,
    }
