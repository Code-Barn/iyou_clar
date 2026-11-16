import hashlib
import json
import os
import time

from .crypto import (
    SECP256K1_GX,
    SECP256K1_GY,
    SECP256K1_N,
    SECP256K1_P,
    _lift_x,
    _point_add,
    _point_mul,
)


def decode_npub(npub_str: str) -> str:
    """Decodes a Nostr npub1 bech32 string to 32-byte hex, or returns input if hex."""
    if not npub_str:
        return ""
    npub_str = npub_str.strip()
    if len(npub_str) == 64 and all(c in "0123456789abcdefABCDEF" for c in npub_str):
        return npub_str.lower()
    if npub_str.startswith("npub1"):
        CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
        data_part = npub_str[5:]
        values = []
        for ch in data_part:
            idx = CHARSET.find(ch)
            if idx == -1:
                raise ValueError("Invalid bech32 character in npub")
            values.append(idx)
        data_5bit = values[:-6]
        acc = 0
        bits = 0
        out = []
        for v in data_5bit:
            acc = (acc << 5) | v
            bits += 5
            while bits >= 8:
                bits -= 8
                out.append((acc >> bits) & 0xFF)
        return bytes(out).hex()
    return npub_str


def encode_npub(pubkey_hex: str) -> str:
    """Encodes a 32-byte hex pubkey to a Nostr npub1 bech32 string."""
    if not pubkey_hex:
        return ""
    pubkey_hex = pubkey_hex.strip()
    if pubkey_hex.startswith("npub1"):
        return pubkey_hex
    clean_hex = pubkey_hex.removeprefix("nostr:").removeprefix("did:key:")
    if len(clean_hex) != 64:
        return pubkey_hex
    try:
        raw_bytes = bytes.fromhex(clean_hex)
    except ValueError:
        return pubkey_hex

    CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
    acc = 0
    bits = 0
    data_5bit = []
    for b in raw_bytes:
        acc = (acc << 8) | b
        bits += 8
        while bits >= 5:
            bits -= 5
            data_5bit.append((acc >> bits) & 0x1F)
    if bits > 0:
        data_5bit.append((acc << (5 - bits)) & 0x1F)

    def bech32_polymod(values):
        GEN = [0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3]
        chk = 1
        for v in values:
            b = chk >> 25
            chk = ((chk & 0x1FFFFFF) << 5) ^ v
            for i in range(5):
                chk ^= GEN[i] if ((b >> i) & 1) else 0
        return chk

    def bech32_hrp_expand(hrp):
        return [ord(x) >> 5 for x in hrp] + [0] + [ord(x) & 31 for x in hrp]

    hrp_exp = bech32_hrp_expand("npub")
    polymod = bech32_polymod(hrp_exp + data_5bit + [0, 0, 0, 0, 0, 0]) ^ 1
    checksum = [(polymod >> (5 * (5 - i))) & 31 for i in range(6)]
    return "npub1" + "".join(CHARSET[v] for v in data_5bit + checksum)


def verify_schnorr(pubkey_hex: str, sig_hex: str, msg_bytes: bytes) -> bool:
    try:
        pubkey_bytes = bytes.fromhex(pubkey_hex)
        sig_bytes = bytes.fromhex(sig_hex)
    except (ValueError, AttributeError):
        return False

    if len(pubkey_bytes) != 32 or len(sig_bytes) != 64:
        return False

    r_bytes = sig_bytes[:32]
    s_bytes = sig_bytes[32:]

    r = int.from_bytes(r_bytes, "big")
    s = int.from_bytes(s_bytes, "big")

    if r >= SECP256K1_P or s >= SECP256K1_N:
        return False

    P = _lift_x(int.from_bytes(pubkey_bytes, "big"))
    R = _lift_x(r)

    if P is None or R is None:
        return False

    challenge_data = r_bytes + pubkey_bytes + msg_bytes
    e = int.from_bytes(hashlib.sha256(challenge_data).digest(), "big") % SECP256K1_N

    sG = _point_mul(s, (SECP256K1_GX, SECP256K1_GY))
    eP = _point_mul(e, P)
    Re = _point_add(R, eP)

    return sG == Re


def sign_schnorr(privkey_hex: str, msg_bytes: bytes):
    d_bytes = bytes.fromhex(privkey_hex)
    d = int.from_bytes(d_bytes, "big")
    P = _point_mul(d, (SECP256K1_GX, SECP256K1_GY))
    if P[1] % 2 != 0:
        P = (P[0], SECP256K1_P - P[1])
    pubkey_bytes = P[0].to_bytes(32, "big")

    k_bytes = os.urandom(32)
    k = int.from_bytes(k_bytes, "big")
    R = _point_mul(k, (SECP256K1_GX, SECP256K1_GY))
    if R[1] % 2 != 0:
        k = SECP256K1_N - k
        R = _point_mul(k, (SECP256K1_GX, SECP256K1_GY))
    r_bytes = R[0].to_bytes(32, "big")

    challenge_data = r_bytes + pubkey_bytes + msg_bytes
    e = int.from_bytes(hashlib.sha256(challenge_data).digest(), "big") % SECP256K1_N
    s = (k + e * d) % SECP256K1_N
    s_bytes = s.to_bytes(32, "big")
    return pubkey_bytes.hex(), (r_bytes + s_bytes).hex()


def verify_nostr_claim_signature(
    npub_or_hex: str, challenge_token: str, signature_hex: str
) -> bool:
    try:
        pubkey_hex = decode_npub(npub_or_hex)
        msg_bytes = hashlib.sha256(str(challenge_token).encode("utf-8")).digest()
        return verify_schnorr(pubkey_hex, signature_hex, msg_bytes)
    except Exception:
        return False


def sign_nostr_claim(privkey_hex: str, challenge_token: str):
    msg_bytes = hashlib.sha256(str(challenge_token).encode("utf-8")).digest()
    return sign_schnorr(privkey_hex, msg_bytes)



def serialize_curator_registry_event(user, votes_queryset) -> dict:
    """Compiles a NIP-33 / Kind 30024 parameterized replaceable event dictionary

    representing the curator's sovereign creator index.
    """
    votes = list(
        votes_queryset.select_related("creator").prefetch_related(
            "creator__tags", "creator__social_links__platform"
        )
    )
    votes.sort(
        key=lambda v: (
            v.priority is None or v.priority <= 0,
            v.priority or 999999,
            getattr(v, "created_at", 0),
        )
    )

    tags = [
        ["d", "iyou_clar_registry"],
        ["title", f"CLAR Curated Registry - {getattr(user, 'username', 'anonymous')}"],
    ]

    seen_tag_slugs = set()
    for vote in votes:
        creator = vote.creator
        priority_val = str(vote.priority) if vote.priority is not None else "0"
        tags.append(["creator", str(creator.pk), creator.name, priority_val])

        for link in creator.social_links.all():
            tags.append(["link", str(creator.pk), link.url, link.platform.slug])

        for t in creator.tags.all():
            if t.slug not in seen_tag_slugs:
                seen_tag_slugs.add(t.slug)
                tags.append(["t", t.slug])

    content_data = [
        {
            "creator_id": str(vote.creator.pk),
            "name": vote.creator.name,
            "bio": vote.creator.bio,
            "avatar_url": vote.creator.avatar_url,
            "avatar_blossom_hash": vote.creator.avatar_blossom_hash,
            "is_verified": vote.creator.is_verified,
            "claimed_by_did": vote.creator.claimed_by_did,
            "priority": vote.priority,
            "social_links": [
                {
                    "platform": link.platform.slug,
                    "url": link.url,
                    "handle": link.handle_display,
                    "is_primary": link.is_primary,
                    "is_verified": link.is_verified,
                }
                for link in vote.creator.social_links.all()
            ],
            "tags": [
                {"slug": tag.slug, "label": tag.label, "tier": tag.tier}
                for tag in vote.creator.tags.all()
            ],
        }
        for vote in votes
    ]

    # Pubkey identifier for event
    username = getattr(user, "username", "")
    pubkey = username.replace("did:key:", "").replace("nostr:", "") if username else ""

    return {
        "kind": 30024,
        "pubkey": pubkey,
        "created_at": int(time.time()),
        "tags": tags,
        "content": json.dumps(content_data, indent=2),
    }
