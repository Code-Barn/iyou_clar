# Security Hardening Roadmap

**Source:** Derived from `docs/strategy/SWOT.md` third-party audit & `iyou_idp` pre-beta hardening (`3fa9fc7`, `94829ca`, `265c19d`)
**Last updated:** 2026-12-13
**Status:** Active — Release 1.0 IdP security gates complete; enclave & fleet rollout items tracked across satellite TODOs

---

## Priority 1 — Critical

| ID | Item | Target Repo | Status | SWOT Ref |
|:---|:---|:---|:---|:---|
| SEC-001 | **Tier 3 Emergency Bypass lockdown** — Locked down in `iyou_idp` (`3fa9fc7`, `213d6a7`): requires both `DEBUG=True` and explicit `IDP_ALLOW_EMERGENCY_BYPASS=True` (default `False`), removed unbound raw-challenge/hash fallback, and added Django deploy check `auth_bridge.E001`. | iyou_idp | **Resolved** (`3fa9fc7`) | Weakness #1 |
| SEC-002 | **Remove bundled Let's Encrypt private key** — `production.key` embedded via `env!()` in `iyou_home` binary. Replace with ephemeral, locally-generated self-signed certs trusted via local CA authority. | iyou_home | Open | Weakness #2 |

## Priority 2 — High

| ID | Item | Target Repo | Status | SWOT Ref |
|:---|:---|:---|:---|:---|
| SEC-003 | **did_rust submodule pinning & RFC 8785 JCS parity** — Resolved in `iyou_idp` (`3fa9fc7`, `18391c2`): `scripts/check_did_rust_pin.py` enforces gitlink commit-hash parity in CI and `auth_bridge/jcs.py` provides 1:1 RFC 8785 JCS canonicalization parity with `crates/did_rust/src/canonical.rs`. *(Enclave-side CI parity tracking remains open across `iyou_home`/`iyou_mobile`.)* | iyou_idp *(Resolved)*, iyou_home, did_rust, iyou_mobile | **Resolved in `iyou_idp`** (`3fa9fc7`) | Weakness #3 |
| SEC-004 | **Central SPOF mitigation (Offline Enclave Fallback)** — `OFFLINE_CHALLENGE_VERIFY` / `OFFLINE_CHALLENGE_RESPONSE` contract (`<= 300s` TTL, direct `0xed01` Ed25519 verification, single-use nonce cache, strict fail-closed on `dep.*` dependent-session claims) codified in `AUTH_FLOW_SPECIFICATION.md` §18 and implemented in canonical `auth_pkce.py` (`PKCEOIDCOfflineFallbackView` + `OfflineSessionExpiryMiddleware`). Pending satellite URL/middleware ingestion across the fleet and a rehearsed IdP-outage drill. | iyou_idp *(Spec Complete)*, iyou_home, fleet satellites | In Progress (Spec & SSOT Complete; Fleet Ingestion Open) | Threat #3 |

## Priority 3 — Medium

| ID | Item | Target Repo | Status | SWOT Ref |
|:---|:---|:---|:---|:---|
| SEC-005 | **Polling → Push migration** — Replace 1-second HTTP polling in `iyou_home` and mobile verification loops (`check_challenge_status`) with WebSocket or SSE push model. Polling remains a transitional fallback until push parity is proven per client. | iyou_home, iyou_idp | Open | Opportunity #2 |
| SEC-006 | **DNS hijacking mitigation** — Evaluate certificate pinning or mTLS for `wss://home.iyou.me:9001` to prevent loopback traffic interception by malicious local processes. | iyou_home | Open | Threat #1 |

## Priority 4 — Low / Future

| ID | Item | Target Repo | Status | SWOT Ref |
|:---|:---|:---|:---|:---|
| SEC-007 | **Broaden DID ledger** — Activate `did:web` and `did:ethr` validation in `did_rust` for enterprise interop (with Rust conformance vectors prior to opt-in IdP ingress). | iyou_idp, iyou_home, did_rust | Future | Opportunity #3 |
| SEC-008 | **Rogue extension & token/authorize leakage defense** — Resolved in `iyou_idp` (`3fa9fc7`): enforced `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `frame-ancestors 'none'`, and `Cache-Control: no-store` on `/`, `/openid/authorize/`, `/openid/authorize`, and `/auth/login/`; intercepted both `/openid/token/` and `/openid/token` to mandate PKCE `S256` without downgrade and enforce `SovereignAuthorizeView.post()` gate parity. | iyou_idp | **Resolved** (`3fa9fc7`) | Threat #2 |

---

## Pre-Beta Access Controls & Abuse Throttling (`iyou_idp` `94829ca`)

To support controlled public opening without exposing consumer email quotas or unauthenticated auth endpoints to abuse, `iyou_idp` (`94829ca`) ships:

- **Per-Tier Hybrid Airlock (`AirlockSettings`, migration `0017_airlocksettings`):** Singleton Django Admin model (`/admin/auth_bridge/airlocksettings/`, cached in Redis with 30s TTL) under the global `SYSTEM_GATE_ENABLED` ceiling, exposing independent live booleans:
  - `sovereign_gate_enabled` (default `True`) — gates Sovereign (`did:key`) authentication behind invite/allowlist.
  - `managed_gate_enabled` (default `True`) — gates Managed (`did:web`) authentication behind invite/allowlist.
- **Pre-Beta Rate Limiting (`auth_bridge/throttles.py`):** Atomic Redis-backed rate limiting via `ResilientCache.claim_unit()` (`throttle_exceeded`, `rate_limited_response` returning HTTP `429` with `Retry-After`) across public auth and email-OTP endpoints (per-address 3/300s & 10/day; per-IP 20/hour), plus `record_otp_failure()` invalidating active OTPs after 5 failed attempts.

---

## Two-Stage Beta Rollout & SWOT Roadsigns

Mapped from the pre-release SWOT and `iyou_idp/docs/OPERATOR_GUIDE.md` §5 (`265c19d`). Treat these as binding operational gates before each rollout transition.

### Two-Stage Beta Rollout Sequence

1. **Stage 1 — Open Sovereign (`did:key`), Keep Managed (`did:web`) Gated:**
   - Set `AirlockSettings.sovereign_gate_enabled = False` while keeping `AirlockSettings.managed_gate_enabled = True` (under `SYSTEM_GATE_ENABLED = True`).
   - Sovereign sign-up incurs **zero SMTP cost** (cryptographic verification occurs directly against `iyou_home` / `iyou_mobile` enclaves), allowing immediate public onboarding of sovereign users without exposing the Tier 1 email-OTP quota.
2. **Stage 2 — Open Managed (`did:web`) Only After Transactional SMTP Cutover:**
   - Keep `managed_gate_enabled = True` until consumer iCloud SMTP (`smtp.mail.me.com`) is replaced with a dedicated transactional SMTP relay featuring SPF/DKIM/DMARC alignment, bounce/complaint webhooks, and production daily sending quotas.
   - `auth_bridge/throttles.py` limits abuse volume, but throttling is mitigation, not capacity.

### Standing Roadsigns for Operator & Satellite Teams

1. **Reverse Proxy Client IP Trust (`IDP_TRUST_X_FORWARDED_FOR=true`):**
   - Behind Traefik/Nginx/WireGuard reverse proxies, operators **must** set `IDP_TRUST_X_FORWARDED_FOR=true` AND configure the ingress to overwrite/strip untrusted client `X-Forwarded-For` headers.
   - Without it, `_client_ip()` in `auth_bridge/throttles.py` reads `REMOTE_ADDR` (the proxy IP), causing all users to collide on a single per-IP throttle bucket.
2. **Redis AOF Persistence (`appendonly yes`) Is Load-Bearing:**
   - All multi-worker pods must share **one** Redis primary configured with AOF persistence (`appendonly yes`) and a non-evicting policy for auth state.
   - If Redis is unavailable or ephemeral per-pod, `ResilientCache.claim_unit()` falls back to process-local memory — silently splitting RFC-002 invite use-budgets and throttle counters across workers. Operators must alert on `Primary cache unavailable for atomic op` log lines and AOF rewrite failures.
3. **Zero-Custody Backup Responsibility for Sovereign Keys:**
   - Sovereign (`did:key`) private keys exist solely inside `iyou_home` and `iyou_mobile` enclaves. Neither `iyou_idp` nor support staff can recover, reset, or rotate them; losing both the device and the encrypted `.iyoubackup` / paper seed phrase causes permanent loss of the sovereign identity.
   - `iyou_idp` (`265c19d`) displays a permanent `#sovereign-backup-roadsign` reminder on the authenticated dashboard for sovereign users. Satellite UI copy and operator support scripts must preserve this boundary verbatim — Managed (`did:web`) accounts are the recoverable tier by design.
4. **Edge HA & Post-1.0 Operational Drills:**
   - Adopt deSEC DNSSEC + dual blind-TCP WireGuard edge bridges (forwarding TCP without terminating TLS or holding app keys) before marketing apex HA, rehearsing bridge failover with `IDP_TRUST_X_FORWARDED_FOR`.
   - Rehearse SEC-004 `OFFLINE_CHALLENGE_VERIFY` enclave fallback during scheduled IdP-outage drills once satellites wire `/oidc/offline-verify/` and `OfflineSessionExpiryMiddleware`.

---

## Completed

| ID | Item | Completed | Notes |
|:---|:---|:---|:---|
| SEC-PKCE | **PKCE secretless ingress** — Core satellites verified. Eliminates plaintext client secret storage. | 2026-07-13 | See `docs/audits/2026_PKCE_IMPLEMENTATION_MATRIX.md` |
| SEC-001 | **Tier 3 Emergency Bypass lockdown** — Requires `DEBUG=True` + explicit `IDP_ALLOW_EMERGENCY_BYPASS=True` (default `False`) + deploy check `auth_bridge.E001`. | 2026-12-06 | Resolved in `iyou_idp` (`213d6a7`, `3fa9fc7`) |
| SEC-003 (IdP) | **`did_rust` submodule pinning & RFC 8785 JCS parity** — `scripts/check_did_rust_pin.py` CI gate + `auth_bridge/jcs.py` 1:1 parity with `did_rust`. | 2026-12-06 | Resolved in `iyou_idp` (`18391c2`, `3fa9fc7`); enclave CI parity tracked separately |
| SEC-008 | **Authorize/token anti-leakage & mandatory PKCE `S256`** — Strict anti-framing/no-referrer/no-store headers + no PKCE downgrade on `/openid/token[/]`. | 2026-12-06 | Resolved in `iyou_idp` (`3fa9fc7`) |
| AIRLOCK-BETA | **Per-tier `AirlockSettings` & `auth_bridge/throttles.py`** — Live Admin toggles (`sovereign_gate_enabled`, `managed_gate_enabled`) + atomic Redis 429 throttles & 5-failure OTP lockout. | 2026-12-13 | Shipped in `iyou_idp` (`94829ca`, roadsigns in `265c19d`) |
