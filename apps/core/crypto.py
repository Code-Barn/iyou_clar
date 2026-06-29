import hashlib
import os

SECP256K1_P = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
SECP256K1_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
SECP256K1_GX = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
SECP256K1_GY = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8


def _point_add(P, Q):
    if P is None:
        return Q
    if Q is None:
        return P
    (x1, y1), (x2, y2) = P, Q
    if x1 == x2 and (y1 + y2) % SECP256K1_P == 0:
        return None
    if P == Q:
        lam = (3 * x1 * x1 % SECP256K1_P) * pow(2 * y1, SECP256K1_P - 2, SECP256K1_P) % SECP256K1_P
    else:
        lam = (y2 - y1) * pow(x2 - x1, SECP256K1_P - 2, SECP256K1_P) % SECP256K1_P
    x3 = (lam * lam - x1 - x2) % SECP256K1_P
    y3 = (lam * (x1 - x3) - y1) % SECP256K1_P
    return (x3, y3)


def _point_mul(k, P):
    result = None
    addend = P
    while k:
        if k & 1:
            result = _point_add(result, addend)
        addend = _point_add(addend, addend)
        k >>= 1
    return result


def _lift_x(x):
    y_sq = (pow(x, 3, SECP256K1_P) + 7) % SECP256K1_P
    y = pow(y_sq, (SECP256K1_P + 1) // 4, SECP256K1_P)
    if pow(y, 2, SECP256K1_P) != y_sq:
        return None
    if y % 2 != 0:
        y = SECP256K1_P - y
    return (x, y)


def canonicalize(payload_dict):
    parts = []
    for key in sorted(payload_dict.keys()):
        val = str(payload_dict[key]).strip()
        parts.append(f"{key}:{val}")
    return "".join(parts)


def verify_attestation_signature(pubkey_hex, signature_hex, payload_dict):
    try:
        pubkey_bytes = bytes.fromhex(pubkey_hex)
        signature_bytes = bytes.fromhex(signature_hex)
    except (ValueError, AttributeError):
        return False

    if len(pubkey_bytes) != 32 or len(signature_bytes) != 64:
        return False

    r_bytes = signature_bytes[:32]
    s_bytes = signature_bytes[32:]

    r = int.from_bytes(r_bytes, "big")
    s = int.from_bytes(s_bytes, "big")

    if r >= SECP256K1_P or s >= SECP256K1_N:
        return False

    P = _lift_x(int.from_bytes(pubkey_bytes, "big"))
    R = _lift_x(r)

    if P is None or R is None:
        return False

    canonical = canonicalize(payload_dict)
    message = hashlib.sha256(canonical.encode()).digest()

    challenge_data = r_bytes + pubkey_bytes + message
    e = int.from_bytes(hashlib.sha256(challenge_data).digest(), "big") % SECP256K1_N

    sG = _point_mul(s, (SECP256K1_GX, SECP256K1_GY))
    eP = _point_mul(e, P)
    Re = _point_add(R, eP)

    return sG == Re


def sign_attestation_payload(private_key_hex, payload_dict):
    d_bytes = bytes.fromhex(private_key_hex)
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

    canonical = canonicalize(payload_dict)
    message = hashlib.sha256(canonical.encode()).digest()

    challenge_data = r_bytes + pubkey_bytes + message
    e = int.from_bytes(hashlib.sha256(challenge_data).digest(), "big") % SECP256K1_N

    s = (k + e * d) % SECP256K1_N
    s_bytes = s.to_bytes(32, "big")

    return pubkey_bytes.hex(), (r_bytes + s_bytes).hex()
