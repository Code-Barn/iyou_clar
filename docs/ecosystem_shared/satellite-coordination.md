# Satellite Coordination Index

**Hub:** `omni_social`
**Last synced:** 2026-12-13

Each satellite repo has a `TODO.md` in its root, orchestrated from this central hub.
Edit tasks here first, then propagate to the satellite repos via their agents.

---

## TODO Registry

### Ecosystem Satellites & Enclaves (29-Satellite + 2-Enclave Roster)

| App | Repo | TODO.md | Auth Status | Key Items |
|:---|:---|:---|:---|:---|
| iyou_idp | `~/CODE_BASE/iyou_idp/` | [TODO.md](../../../iyou_idp/TODO.md) | ✅ Hardened / Operational | System root. Public client config, secret removal. Post-auth `/?map=open` landing redirect. |
| iyou_wun | `~/CODE_BASE/iyou_wun/` | [TODO.md](../../../iyou_wun/TODO.md) | ✅ Hardened / Operational | **Golden baseline.** Social Hub. Post-auth `/?map=open` landing redirect. |
| iyou_poly | `~/CODE_BASE/iyou_poly/` | [TODO.md](../../../iyou_poly/TODO.md) | ✅ Hardened / Operational | PKCE configuration confirmed, backend resolution verified over ModelBackend. |
| iyou_name | `~/CODE_BASE/iyou_name/` | [TODO.md](../../../iyou_name/TODO.md) | ✅ Hardened / Operational | Import error resolved by transitioning class hierarchy to canonical ModelBackend foundations. |
| iyou_hive | `~/CODE_BASE/iyou_hive/` | [TODO.md](../../../iyou_hive/TODO.md) | 🟢 Hardened Greenfield (Phase 7 Complete) | React 19 + Vite SPA (Omni-Canvas), Django 5.2 Headless DRF API. Color: orange (#F97316 / #F59E0B amber accents). Domain: https://hive.iyou.me. Flagship React SPA reference implementation with generated ecosystem registry and deep-linking map drawer. |
| iyou_ride | `~/CODE_BASE/iyou_ride/` | [TODO.md](../../../iyou_ride/TODO.md) | ✅ Hardened / Operational | SessionMiddleware at index 2. 4-rule alignment complete. |
| dc_tech_website | `~/CODE_BASE/dc_tech_website/` | [TODO.md](../../../dc_tech_website/TODO.md) | ✅ Hardened / Operational | Proxy header, public client, state relay — all verified. |
| iyou_safe | `~/CODE_BASE/iyou_safe/` | [TODO.md](../../../iyou_safe/TODO.md) | ✅ Hardened / Operational | Exception guard, proxy header, public client, state relay — all verified. |
| iyou_talk | `~/CODE_BASE/iyou_talk/` | [TODO.md](../../../iyou_talk/TODO.md) | ✅ Hardened / Operational | 4-rule alignment complete. |
| iyou_clar | `~/CODE_BASE/iyou_clar/` | [TODO.md](../../../iyou_clar/TODO.md) | ✅ Hardened / Operational | Zero-secret backend, proxy header, state relay, dual-theme Capricorn crest logos codified. |
| iyou_play | `~/CODE_BASE/iyou_play/` | [TODO.md](../../../iyou_play/TODO.md) | ✅ Hardened / Operational | Reference implementation. Standard mozilla_django_oidc defaults. |
| iyou_blog | `~/CODE_BASE/iyou_blog/` | [TODO.md](../../../iyou_blog/TODO.md) | 🟡 Onboarding | Deep Django layout. CDN tailwind (Rule 7), secret present (Rule 2), generic OIDC backend (needs PKCE). |
| iyou_help | `~/CODE_BASE/iyou_help/` | [TODO.md](../../../iyou_help/TODO.md) | ✅ Operational | Help & Support. Color: `red`. |
| iyou_draw | `~/CODE_BASE/iyou_draw/` | [TODO.md](../../../iyou_draw/TODO.md) | 🟡 Onboarding (target: PKCE Secretless) | Visual Creation Studio. Color: `fuchsia`. Client ID: `iyou-draw-satellite-client`. Dev port: 8011. |
| iyou_life | `~/CODE_BASE/iyou_life/` | [TODO.md](../../../iyou_life/TODO.md) | 🟢 Operational (PKCE Secretless) | Life Stories & Legacy. Color: `sky`. Client ID: `iyou-life-satellite-client`. Dev port: 8013. Cookie namespaces: `life_sessionid`, `life_csrftoken`. |
| iyou_walk | `~/CODE_BASE/iyou_walk/` | [TODO.md](../../../iyou_walk/TODO.md) | 🟡 Onboarding | Pedestrian Mesh & Dog Walking Coordination. Color: `green`. Dev port: 8015. Domain: `walk.iyou.me`. |
| iyou_stay | `~/CODE_BASE/iyou_stay/` | [TODO.md](../../../iyou_stay/TODO.md) | 🟡 Onboarding | Hospitality & Accommodation. Color: `yellow`. |
| iyou_dev | `~/CODE_BASE/iyou_dev/` | [TODO.md](../../../iyou_dev/TODO.md) | 🟡 Onboarding | Developer Portal & API Docs. Color: `zinc`. |
| iyou_spot | `~/CODE_BASE/iyou_spot/` | [TODO.md](../../../iyou_spot/TODO.md) | 🟡 Onboarding | Local Discovery & Recommendations. Color: `pink`. |
| iyou_baba | `~/CODE_BASE/iyou_baba/` | [TODO.md](../../../iyou_baba/TODO.md) | 🟢 Operational (PKCE Secretless) | Sovereign Sticker Vault, Discovery Index & Curation Foundry. Color: `blue`. Domain: `baba.iyou.me`. Dev port: 8016. Cookie namespaces: `baba_sessionid`, `baba_csrftoken`. |
| iyou_chat | `~/CODE_BASE/iyou_chat/` | [TODO.md](../../../iyou_chat/TODO.md) | ✅ Hardened / Operational | Authoritative Sovereign Messenger Hub (RFC 7395 XMPP, XEP-0077, XEP-0280 Carbons, XEP-0313 MAM, XEP-0045 MUC, OMEMO E2EE, standalone PWA, `/dock/` iframe, and responsive right-edge `dock_embed.js`). Color: `blue` (`#3B82F6`). Dev port: `8017`. Domain: `chat.iyou.me`. Client ID: `iyou-chat-satellite-client`. |
| iyou_dine | `~/CODE_BASE/iyou_dine/` | [TODO.md](../../../iyou_dine/TODO.md) | 🟢 Operational (PKCE Secretless) | Sovereign Restaurant Operating System, 0% Take-Rate Settlement, Line-to-Floor Telemetry. Color: `amber` (`#F59E0B`). Port: `8028`. Path: `~/CODE_BASE/iyou_dine`. Domain: `dine.iyou.me`. Client ID: `iyou-dine-satellite-client`. Cookie namespaces: `dine_sessionid`, `dine_csrftoken`, `dine_theme`. Badge: `RESTAURANT OS`. |
| iyou_show | `~/CODE_BASE/iyou_show/` | [TODO.md](../../../iyou_show/TODO.md) | 🟡 Incubating (target: PKCE Secretless) | Zero-Custody Video Channel Indexer & Multi-Source Player (`Plyr.js`). Color: `rose` (`#F43F5E`). Port: `8029`. Domain: `show.iyou.me`. Client ID: `iyou-show-satellite-client`. Cookie namespaces: `show_sessionid`, `show_csrftoken`. Badge: `VIDEO INDEX`. |
| iyou_muse | `~/CODE_BASE/iyou_muse/` | [TODO.md](../../../iyou_muse/TODO.md) | 🟡 Incubating (target: PKCE Secretless) | Attribution-First Public Exhibition Gallery (Blossom `BUD-01` + Kind `1063`). Color: `indigo` (`#6366F1`). Port: `8030`. Domain: `muse.iyou.me`. Client ID: `iyou-muse-satellite-client`. Cookie namespaces: `muse_sessionid`, `muse_csrftoken`. Badge: `EXHIBITION`. |
| iyou_hear | `~/CODE_BASE/iyou_hear/` | [TODO.md](../../../iyou_hear/TODO.md) | 🟡 Incubating (target: PKCE Secretless) | Sovereign Audio, Podcast & Value-for-Value Stream Router (`Howler.js` + WebLN). Color: `amber` (`#F59E0B`). Port: `8031`. Domain: `hear.iyou.me`. Client ID: `iyou-hear-satellite-client`. Cookie namespaces: `hear_sessionid`, `hear_csrftoken`. Badge: `AUDIO & V4V`. |
| iyou_meet | `~/CODE_BASE/iyou_meet/` | [TODO.md](../../../iyou_meet/TODO.md) | 🟡 Incubating (target: PKCE Secretless) | Sovereign Video Conferencing & Physical Meetup Orchestration (WebRTC Jitsi + Geohash). Color: `emerald` (`#10B981`). Port: `8018`. Domain: `meet.iyou.me`. Client ID: `iyou-meet-satellite-client`. Cookie namespaces: `meet_sessionid`, `meet_csrftoken`. Badge: `VIDEO & RENDEZVOUS`. |
| iyou_link | `~/CODE_BASE/iyou_link/` | [TODO.md](../../../iyou_link/TODO.md) | 🟡 Onboarding (target: PKCE Secretless) | **Global Handle Registrar & Sovereign Link Deck** — global `@handle` uniqueness & `[N]` collision registrar (`alice` → `alice[1]`), public `GET /api/deck/by-did/<did>/` resolver, and sovereign redirect gateway (`iyou-link-satellite-client`, port `8032`, badge `SHORT URL & ROUTING`). |
| iyou_peer | `~/CODE_BASE/iyou_peer/` | [TODO.md](../../../iyou_peer/TODO.md) | 🟡 Incubating | Peer Advisory (1-on-1 practitioner mentorship, diagnostic audits & blueprint reviews). |
| iyou_noti | `~/CODE_BASE/iyou_noti/` | [TODO.md](../../../iyou_noti/TODO.md) | ✅ Hardened / Operational | **Cross-Ecosystem Notification Orchestrator & Focus Engine** (Stage 1 prerequisite per `OMNI-MOBILE-STRATEGY-V1`). Color: `blue` (`#3B82F6` / `blue-500`). Domain: `noti.iyou.me`. Dev port: `8032`. Client ID: `iyou-noti-satellite-client`. Cookie namespaces: `noti_sessionid`, `noti_csrftoken`. Badge: `NOTIFICATIONS`. |

### Sovereign Hardware Enclaves & Native Bridges (Outside / Top of Map)

| Repo | Stack | TODO.md | Key Items |
|:---|:---|:---|:---|
| iyou_home | Tauri/TypeScript/Rust | [TODO.md](../../../iyou_home/TODO.md) | Local desktop enclave — live `127.0.0.1:9001` bridge status & DID orchestrator. Tier B Workstation Node. Canonical specs: `SOVEREIGN_ENCLAVE_CORE_SPEC.md`, `ENCLAVE_VISUAL_LANGUAGE_SPEC.md`. |
| iyou_mobile_swift | Swift 6 / SwiftUI | [TODO.md](../../../iyou_mobile_swift/TODO.md) | iOS Pocket Enclave — Keychain biometric keyrings, anti-coercion gates, selective disclosure, QR/relay pairing. Canonical specs: `SOVEREIGN_ENCLAVE_CORE_SPEC.md`, `ENCLAVE_VISUAL_LANGUAGE_SPEC.md`, `MOBILE_STRATEGY_AND_EXPANSIVE_ROADMAP.md`. |
| iyou_mobile_kotlin | Kotlin 2.1 / Jetpack Compose | [TODO.md](../../../iyou_mobile_kotlin/TODO.md) | Android Pocket Enclave — Android Keystore/BiometricPrompt keyrings, anti-coercion gates, selective disclosure, QR/relay pairing. Canonical specs: `SOVEREIGN_ENCLAVE_CORE_SPEC.md`, `ENCLAVE_VISUAL_LANGUAGE_SPEC.md`, `MOBILE_STRATEGY_AND_EXPANSIVE_ROADMAP.md`. |
| did_rust | Rust crate | [TODO.md](../../../did_rust/TODO.md) | Core DID library. SEC-003 alignment enforcement. Shared by idp + home + mobile enclaves. |

---

## Active Coordinations

### PKCE Alignment Rollout (Ecosystem-Wide)

| Ticket | Target Repo | Status | Notes |
|:---|:---|:---|:---|
| Rule 1 — Proxy Header | poly, name, hive, ride, dctech, safe, talk, clar, blog, draw | Open | Add `SECURE_PROXY_SSL_HEADER` to settings.py |
| Rule 2 — Public Client | poly, name, hive, ride, dctech, safe, talk, clar, blog, draw | Open | Backend must inherit `auth.Backend`. Strip `OIDC_RP_CLIENT_SECRET`. |
| Rule 3 — State Relay | poly, name, hive, ride, dctech, safe, talk, clar, blog, draw | Open | Callback must override `get_backend_kwargs()`, not `get()` |
| Rule 4 — Profile Anchoring | poly, hive, ride, safe, talk, clar, blog, draw | Open | `get_username()` pinned to `sub` claim. No email fallback. |
| Scope Alignment | poly, name, hive, ride, dctech, safe, talk, clar, blog, draw | Open | `OIDC_RP_SCOPES = "openid profile email"` — matches IDP default. Not `"openid"` alone. |
| Privilege Evaluation | poly, name, hive, ride, safe, talk, clar, blog, draw | Open | `settings.ADMIN_DID` (not `os.environ.get`). Uses `save(update_fields=[...])`. |
| Dirty-FFlag Pattern | poly, name, hive, ride, dctech, safe, talk, clar, blog, draw | Open | `user.save()` only when state changes |
| Exception Guard | poly, name, hive, ride, dctech, talk, clar, blog, draw | Open | `try/except requests.RequestException` on HTTP calls |
| Secret Stripping | poly, name, hive, ride, dctech, safe, talk, clar, blog, draw | Open | Remove `OIDC_RP_CLIENT_SECRET` from container manifests |
| Rule 5 — Logout View | poly, name, hive, ride, dctech, safe, talk, clar, blog, draw | Open | Add `path("oidc/logout/", OIDCLogoutView.as_view(), name="oidc_logout")` to config/urls.py |
| Rule 6 — No Loopbacks | all satellites | Open | No `ws://127.0.0.1:9001` or `http://127.0.0.1` in templates. Use `wss://home.iyou.me:9001`. |
| Rule 7 — No Runtime CSS Compilers | all satellites | Open | Remove `cdn.tailwindcss.com` scripts. Use pre-compiled static CSS. |
| Rule 8 — Local Asset Vendoring | all satellites | Open | Vendor converse.js, bootstrap, icon fonts locally. No hotlinked CDNs (unpkg, cdnjs). |

### Layout / UI

| Ticket | Target Repo | Status | Notes |
|:---|:---|:---|:---|
| Ecosystem bar gap drift | iyou_name | Resolved | Scoped reset applied 2026-07-14 |
| Bootstrap→Tailwind eval | iyou_name | Potential | Not committed — pending decision |

### Unified Messaging & Mobile Right-Edge Auxiliary Drawer

Canonical spec: `docs/specs/STANDARD_UI_SPECIFICATION.md` §10.3 & §11 (`Cross-Satellite Messaging & Mobile Right-Edge Auxiliary Drawer Standard`). All user-facing messaging is consolidated in `iyou_chat`; mobile satellites share the right viewport edge as a mutually exclusive slot for Notifications and Chat (`z-index: 9995` panel / `9994` backdrop scrim, coordinated via `iyou:chat:state` and `iyou:chat:unread_update`).

| Ticket | Target Repo | Status | Notes |
|:---|:---|:---|:---|
| MSG-001 — Authoritative Messaging Engine & Responsive Right-Edge `dock_embed.js` | iyou_chat | ✅ Complete | Consolidated standalone PWA (`https://chat.iyou.me`), `/dock/` iframe, and `dock_embed.js` (desktop `bottom: 0; right: 5rem`, `360px × 520px`; mobile `< 768px` right-edge slide-out drawer with `data-mobile-bottom-offset`); `#iyou-map-launcher` suppressed on `chat` so bottom-left composer controls (`📎` / `🌟`) remain clear. |
| MSG-002 — Mobile Bottom Nav CHAT Drawer & Mutual Exclusion | iyou_wun | ✅ Complete | Mobile bottom nav **CHAT** wired to `window.IyouChatDock.toggle()` (preserving `Cmd/Ctrl+Click`, middle-click, and `↗` popout to `https://chat.iyou.me`) with mutually exclusive right-edge Notifications coordination via `iyou:chat:state` and `iyou:chat:unread_update`. |
| MSG-003 — Enclave Consolidation (Shelve Primary Chat Tab) | iyou_home | ✅ Complete | Primary chat tab shelved into Developer Tools (`Local XMPP Loopback Harness (:5222)`), keeping the desktop enclave focused on Identity Security, Contact Vault (`contacts.json`), and Blossom storage while preserving `:5222` / `:9001` / `:9002` daemons. |
| MSG-004 — Layer 0 Mobile Dock CSS & Fleet Regeneration | omni_social (fleet) | ✅ Complete | Updated `ECOSYSTEM_BAR_TEMPLATE` to suppress only `#iyou-chat-dock-bar` (and `#iyou-map-launcher` where configured / unconditionally on `chat`) on `< 768px`, preserving mounted `#iyou-chat-dock` / `#iyou-chat-dock-panel`; regenerated templates and synced shared specs across fleet. |

### Geographic Locality Subdomains & TLS

- **Authoritative DNS Wildcard Resolution:** 1984.is authoritative DNS already wildcard-resolves `*.iyou.me` at any depth to `89.127.234.121` under RFC 1034 / RFC 4592. No per-locality DNS records are required.
- **Let's Encrypt & RFC 6125 Constraints:** Let's Encrypt HTTP-01 challenges do not issue wildcard certificates (`*.app.iyou.me`), causing wildcard ACME orders to stall indefinitely. Furthermore, RFC 6125 restricts x509 wildcard certificates to a single label depth (`*.app.iyou.me` matches only `us.<app>.iyou.me`, not multi-tier scopes like `dkc.il.us.<app>.iyou.me`).
- **Production Standard (Multi-SAN HTTP-01):** The working production standard is explicit Multi-SAN HTTP-01 certificates (established by `iyou_clar`, now standardizing across `poly` and `wun`). Helm chart values must define explicit hierarchy SANs (`<app>.iyou.me`, `us.<app>.iyou.me`, `il.us.<app>.iyou.me`, `dkc.il.us.<app>.iyou.me`) under both `ingress.hosts` and `ingress.tls.hosts`, paired with a Traefik `IngressRoute` matching `HostRegexp('{subdomain:[a-z0-9.-]+}.<app>.iyou.me')`.

| Ticket | Target Repo | Status | Notes |
|:---|:---|:---|:---|
| Multi-SAN HTTP-01 Ingress & RTL Routing | iyou_clar | ✅ Production Reference | Operational reference in `k3s_vm/apps/iyou-clar/values.yaml`: explicit SANs for `clar`, `us.clar`, `il.us.clar`, `dkc.il.us.clar`. |
| Multi-SAN HTTP-01 Ingress & RTL Routing | iyou_poly | In Progress | Standardize Multi-SAN HTTP-01 in Helm values, replacing stalling `*.poly.iyou.me` wildcard HTTP-01 entry; retain `apps.core.middleware.GeographicRoutingMiddleware`. |
| Multi-SAN HTTP-01 Ingress & RTL Routing | iyou_wun | In Progress | Standardize Multi-SAN HTTP-01 in Helm values and onboard canonical `GeographicRoutingMiddleware` with `geo_data.py`. |
| Multi-SAN HTTP-01 Ingress & RTL Routing | all geo satellites | Backlog | Apply Multi-SAN HTTP-01 hierarchy to `play`, `talk`, `life`, `safe`, `stay`, `walk`, `help`. |

### Security (see `docs/strategy/SECURITY_HARDENING.md`)

| Ticket | Target Repo | Status | Notes |
|:---|:---|:---|:---|
| SEC-001 | iyou_idp | ✅ Resolved (`3fa9fc7`) | Tier 3 emergency bypass locked down behind `DEBUG=True` + `IDP_ALLOW_EMERGENCY_BYPASS=True` (default `False`) + deploy check `auth_bridge.E001` (`213d6a7`, `3fa9fc7`). |
| SEC-002 | iyou_home | Open | Remove bundled Let's Encrypt private key. Replace with ephemeral self-signed certs. |
| SEC-003 | iyou_idp *(Resolved)*, iyou_home, did_rust, iyou_mobile | ✅ Resolved in `iyou_idp` (`3fa9fc7`) | `scripts/check_did_rust_pin.py` CI gitlink gate + RFC 8785 JCS parity (`auth_bridge/jcs.py`) shipped in `iyou_idp` (`18391c2`, `3fa9fc7`). Enclave-side CI pinning remains open for `iyou_home`/`iyou_mobile`. |
| SEC-004 | iyou_idp *(Spec Complete)*, iyou_home, fleet satellites | 🟡 In Progress | `OFFLINE_CHALLENGE_VERIFY` (`<= 300s` TTL, Ed25519 verify, fail-closed on `dep.*` claims) codified in `AUTH_FLOW_SPECIFICATION.md` §18 & `docs/ecosystem_shared/auth_pkce.py`. Pending fleet satellite wiring (`/oidc/offline-verify/`, `OfflineSessionExpiryMiddleware`) and IdP-outage drill. |
| SEC-005 | iyou_home, iyou_idp | Open | Polling → Push migration (WebSocket/SSE); polling remains transitional fallback until client parity. |
| SEC-006 | iyou_home | Open | DNS hijack mitigation — cert pinning for `wss://home.iyou.me:9001`. |
| SEC-007 | iyou_idp, iyou_home, did_rust | Future | Broaden DID ledger (`did:web` / `did:ethr` validation in `did_rust` with conformance vectors). |
| SEC-008 | iyou_idp | ✅ Resolved (`3fa9fc7`) | Enforced `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `Cache-Control: no-store` on authorize/login + mandatory PKCE `S256` (no downgrade) on `/openid/token[/]` (`3fa9fc7`). |
| AIRLOCK-BETA | iyou_idp | ✅ Complete (`94829ca`) | Per-tier `AirlockSettings` (`sovereign_gate_enabled`, `managed_gate_enabled`; migration `0017_airlocksettings`) + `auth_bridge/throttles.py` atomic Redis 429 rate limits & 5-failure OTP lockout. |

#### Two-Stage Beta Rollout & Operator/Satellite Roadsigns (`iyou_idp` `94829ca`, `265c19d`)

- **Stage 1 (Sovereign Open / Managed Gated):** Open Sovereign (`did:key`) sign-up via `AirlockSettings.sovereign_gate_enabled = False` (zero SMTP cost) while holding Managed (`did:web`) gated (`managed_gate_enabled = True`) until a dedicated transactional SMTP relay (SPF/DKIM/DMARC + webhooks + production quota) replaces consumer iCloud SMTP (`smtp.mail.me.com`).
- **Stage 2 (Managed Public Opening):** Flip `managed_gate_enabled = False` only after the transactional SMTP relay cutover checklist (`iyou_idp/docs/OPERATOR_GUIDE.md` §5.1) is green.
- **Reverse Proxy IP Trust (`IDP_TRUST_X_FORWARDED_FOR=true`):** Required behind reverse proxies/ingress (with ingress overwriting client-supplied `X-Forwarded-For`) so `auth_bridge/throttles.py` (`_client_ip()`) throttles real client IPs instead of collapsing traffic onto the proxy address.
- **Redis AOF Persistence (`appendonly yes`):** All multi-worker pods must share a single Redis primary with `appendonly yes` and non-evicting auth-state policy; falling back to per-process LocMem splits RFC-002 invite budgets and rate-limit counters across workers.
- **Zero-Custody Backup Responsibility (Sovereign Keys):** Sovereign (`did:key`) private keys exist solely inside `iyou_home` / `iyou_mobile` enclaves. Neither `iyou_idp` nor support can recover them — loss of device + encrypted `.iyoubackup` / paper seed phrase is permanent (`#sovereign-backup-roadsign`, `265c19d`). Managed (`did:web`) accounts are the recoverable path by design.

### Fleet Silent SSO, Federated Logout & SEC-004 Parity Audit (2026-12-13)

Canonical reference: `templates/core/auth_pkce.py` → synced to `docs/ecosystem_shared/auth_pkce.py` (loop-safe `prompt=none` `SilentSSOMiddleware`, chained `PKCEOIDCLogoutView` → `{IDP_BASE_PUBLIC_URL}/auth/logout/?next={IDP_LOGOUT_RETURN_URL}`, and `SEC-004` `PKCEOIDCOfflineFallbackView` + `OfflineSessionExpiryMiddleware`).

| Tier / Group | Target Satellites | Silent SSO + Fed Logout | SEC-004 Offline Fallback | Action Needed |
|:---|:---|:---|:---|:---|
| **P0 — Operational / Active Missing Silent SSO & Federated Logout** | `iyou_hive`, `iyou_baba`, `iyou_life`, `iyou_help` | ❌ Missing | ❌ Missing | Ingest canonical `docs/ecosystem_shared/auth_pkce.py` (or SPA equivalent for `iyou_hive`), wire `SilentSSOMiddleware`, `PKCEOIDCLogoutView`, `IDP_LOGOUT_RETURN_URL`, `SSO_SILENT_ENABLED`, and SEC-004 `/oidc/offline-verify/` + `OfflineSessionExpiryMiddleware`. |
| **P1 — Core & Active Satellites Needing SEC-004 Wiring** | `iyou_wun` (`7126262`), `iyou_poly`, `iyou_chat`, `iyou_link`, `iyou_name`, `iyou_safe`, `iyou_clar`, `iyou_dine`, `iyou_talk`, `iyou_play`, `dc_tech_website`, `iyou_ride` *(also delete/consolidate stale `apps/core/auth_pkce.py` vs `views_oidc.py`)* | ✅ Wired | ❌ Missing | Sync `PKCEOIDCOfflineFallbackView` + `OfflineSessionExpiryMiddleware` from `docs/ecosystem_shared/auth_pkce.py`, wire `path("oidc/offline-verify/", ...)` in `urls.py` and `OfflineSessionExpiryMiddleware` in `settings.py`. |
| **P2 — Incubating / Creator Satellites Needing SEC-004 Wiring** | `iyou_meet` *(classes present in `auth_pkce.py`, URL & middleware unwired)*, `iyou_show`, `iyou_muse`, `iyou_hear`, `iyou_draw`, `iyou_blog` | ✅ Wired | 🟡 `iyou_meet` unwired; ❌ others missing | Wire `/oidc/offline-verify/` + `OfflineSessionExpiryMiddleware` (`iyou_meet` only needs URL + settings wiring; others also need class ingestion). |
| **P3 — Early Onboarding / Incubating Satellites (Full PKCE + SSO + SEC-004)** | `iyou_walk`, `iyou_stay`, `iyou_dev`, `iyou_spot`, `iyou_peer` | ❌ Missing | ❌ Missing | Onboard canonical `docs/ecosystem_shared/auth_pkce.py` when bringing auth online (register `iyou_peer` in `sync_ecosystem_specs.py` once `docs/` layout exists). |

### DYNAMIC-L2-VOTING — Dynamic Ephemeral L2 Burners (Coercion-Resistant Governance)

Canonical spec: `PROJECT_ZERO_SPEC.md` §3.4 (+ §6 ballot signing, Appendix A frame). Enclave bridge derives a single-use burner on demand; double-vote prevention is carried exclusively by `nullifier = SHA-256(holder_did || challenge)`, keeping the ledger vote unlinkable from any persistent L2 social profile.

| Ticket | Target Repo | Status | Notes |
|---|---|---|---|
| DLV-101 — `max + 1` burner allocator | iyou_home | Open | `derivation_index = max(live indices) + 1` under single writer lock; monotonic, never reuses a retired index, skips reserved `0`/`1`. |
| DLV-102 — `DERIVE_EPHEMERAL_BURNER` frame | iyou_home | Open | User-gated only — MUST NOT be exposed on the headless `OMNI_SIGN_REQUEST` path. Fail-closed on vault load, `PopupGuard`-serialized, single-use per `challenge`. |
| DLV-103 — Non-persistence guarantee | iyou_home | Open | Burner↔ballot association MUST NOT land in `vault.json`, `contacts.json`, or any audit log. Keypair discarded, not archived, at challenge close. |
| DLV-104 — Nullifier computation | iyou_home, iyou_poly | Open | `SHA-256(holder_did \|\| challenge)` → 64 lowercase hex; independent of `derivation_index`/`profile_id`. Engine counts distinct nullifiers per challenge; duplicates refused without mutating the tally entry. |
| DLV-105 — Sensitive-ballot salt rule | iyou_poly | Open | Per-contest random salt withheld until the tally is sealed (or commit-reveal). `challenge` MUST NOT be published pre-close for votes flagged sensitive. |
| DLV-106 — Ephemeral selection UX | iyou_wun | Open | Sensitivity flag → ephemeral ballot persona; zero pre-tagged "voting persona" picker entry anywhere in the profile manager. |
| DLV-107 — Ledger linkability audit | iyou_poly | Open | Assert ledger stores no burner-DID↔nullifier index, resolves no burner DID toward the holder, and rejects any `alsoKnownAs`/controller binding on an ephemeral burner DID document. |
| DLV-108 — Conformant test vectors | iyou_home, iyou_poly | Open | Implement `PROJECT_ZERO_SPEC.md` §8 items 7–10 (allocator determinism under concurrency, single-use refusal, nullifier determinism, no reserved voting-persona field). |

### NAME-KINSHIP-GATE — Lineage & Kinship Attestation Gating (`iyou_name`)

Canonical spec: `PROJECT_ZERO_SPEC.md` §4.4. `KinshipAttestation` VCs (`parent_did`, `root_ancestor_id`, `branch_id`, `generation_depth`) gate access to a living tree branch over the Port 9001 bridge — proof of kinship without a single byte of centralized PII.

| Ticket | Target Repo | Status | Notes |
|---|---|---|---|
| NKG-101 — `KinshipAttestation` issuance | iyou_home | Open | Signed by the `branch_id` Branch Anchor (or an already-attested holder under the same `root_ancestor_id`). Enclave MUST NOT mint on a satellite's behalf. |
| NKG-102 — Bounded chain verification | iyou_home | Open | Resolve issuer → `root_ancestor_id` with `MAX_CHAIN_DEPTH = 4`; over-depth chains rejected, not truncated. Every hop independently signature-checkable so anchors verify offline. |
| NKG-103 — Zero-PII gate predicate | iyou_name | Open | `generation_depth <= 2` ∧ matching `branch_id` ∧ valid/unexpired/unrevoked proof. Integer comparison, never heuristic. Fail closed on absent, malformed, expired, revoked, or over-depth presentations. |
| NKG-104 — Port 9001 challenge wiring | iyou_name | Open | Challenge for the VP via `POLY_CREDENTIAL_REQUEST` / `sign_credential`; evaluate locally, never proxy to a third party. |
| NKG-105 — Decision-only persistence | iyou_name | Open | Store `{branch_id, decision, evaluated_at, policy}` only. No `holder_did`, `parent_did`, `root_ancestor_id`, VC bytes, or signature persisted or forwarded to logs/analytics. |
| NKG-106 — Branch/anchor management surface | iyou_name | Open | Anchor appointment, branch slug stability, and `kind:9112` revocation notice handling for living-branch scopes. |
| NKG-107 — PII-request prohibition sweep | iyou_name | Open | No legal name, date/place of birth, government ID, address, or phone may be requested by the gate — audit the branch-access flow end to end. |
| NKG-108 — Conformant test vectors | iyou_home, iyou_name | Open | Implement `PROJECT_ZERO_SPEC.md` §8 items 11–12 (deny-default matrix, zero-PII claim surface). |

### BRAND-ASSETS — Multi-Logo & Theme-Switching Standardization

Canonical spec: `docs/specs/BRAND_ASSET_STANDARDIZATION_SPEC.md`. Filename-grammar declaration (`logo_square{,_light,_dark}.png`, `mascot_{light,dark}.png`, glyph/monogram terminal fallback) activates single-logo, dual-theme, or glyph modes with zero generator edits and zero JavaScript.

| Ticket | Target Repo | Status | Notes |
|---|---|---|---|
| BRAND-001 — `.dark` bootstrap prerequisite (G-1) | iyou_idp, iyou_ride, dc_tech_website, iyou_safe, iyou_talk, iyou_blog, iyou_help, iyou_walk, iyou_dev, iyou_spot | Open | **Blocking.** These 10 never apply `.dark` to `<html>`, so their entire `dark:` variant surface is inert and dual-theme logos cannot function. Inline `<head>` script + `darkMode: 'class'`. |
| BRAND-002 — `detect_brand_mode()` + `LOGO_MODE` enum | omni_social | Open | New `resolve_static_root()`, `_find_asset()`, `detect_brand_mode()`; `LOGO_MODE_{SINGLE,DUAL,MASCOT,GLYPH_ONLY}`. Replaces hardcoded `logo_square_sm.png` and `{slug}_mascot_*` interpolation. |
| BRAND-003 — Pure-CSS dual-theme markup | omni_social | Open | `generate_standard_header()` (L1052–1082) and `generate_footer()` (L1085–1132) emit `block dark:hidden` + `hidden dark:block` pairs. Remove both inline `onerror` handlers (CSP-hostile, flashes broken alt text). |
| BRAND-004 — `repo_dir` threading | omni_social | Open | `generate()` gains `repo_dir`/`logo_mode` params + git-root inference; `--repo-dir`/`--logo-mode` CLI flags; update `regenerate_all.py` and `ecosystem_integration.py` call sites. |
| BRAND-005 — Asset migration to canonical grammar | iyou_poly, iyou_hive, iyou_name, iyou_wun, iyou_spot, iyou_draw | Open | `poly_mascot_*`→`mascot_*`; `hiver_mascot_*`→`mascot_*`; `tinynamelogo*_DM`→`logo_wide{,_dark}`; `M_LOGO.png`→`logo_square.png`; delete wun's 1×1 `logo.png` stub; move repo-root masters into `brand/`. |
| BRAND-006 — No-broken-image guarantee | 11 asset-less satellites | Open | `idp`, `ride`, `dctech`, `safe`, `talk`, `play`, `blog`, `help`, `life`, `walk`, `stay`, `dev` currently render a broken `<img alt="talk">` in both Layer 1 and Layer 3 (`clar` resolved with dual light/dark assets). Terminal `GLYPH_ONLY` monogram fallback retires this fleet-wide. |
| BRAND-007 — React SPA parity | iyou_hive | Open | `StandardHeader.tsx` + `MascotFooter.tsx` use JS `onError` handlers and `.jpg` mascots. Port to `mascot_*.png` + CSS visibility classes; dedupe the triplicated `img/` trees. |
| BRAND-008 — Fleet regeneration | all 20 apps | Open | After BRAND-002…007: `regenerate_all.py` across the roster. Verify byte-identical second run (idempotence) and zero missing-asset paths. |

### Protocol Integrity & Governance Specifications

| Specification / Plan | Path | Status | Core Focus |
|:---|:---|:---|:---|
| **Canonical Ecosystem Roster (SSOT)** | [`ECOSYSTEM_CANONICAL_ROSTER.md`](ECOSYSTEM_CANONICAL_ROSTER.md) | Canonical Living Roster (SSOT) | Auto-generated from `ECOSYSTEM_CATALOG` / `ENCLAVE_CATALOG`: authoritative names, URLs, accent colors, ring positions, statuses, uppercase `descriptor` taglines and `mission` subtitles for all 28 satellites plus gatehouse/enclaves. |
| **Canonical Geographic Routing Spec** | [`specs/CANONICAL_GEOGRAPHIC_ROUTING_SPEC.md`](specs/CANONICAL_GEOGRAPHIC_ROUTING_SPEC.md) | Canonical Living Spec (SPEC-008) | Multi-tier geographic subdomain routing (`dkc.il.us.<app>.iyou.me`), RTL token evaluation against ISO-3166-1 / US postal codes, leading-dot `ALLOWED_HOSTS`, Traefik `HostRegexp` IngressRoute, and Multi-SAN HTTP-01 TLS standard. |
| **Project Zero Specification** | [`PROJECT_ZERO_SPEC.md`](PROJECT_ZERO_SPEC.md) | Canonical Living Spec | Tiered derivation (anchor / public persona / burners), Trust Lens selective disclosure cards, and the two coercion-resistance extensions: §3.4 Dynamic Ephemeral L2 Burners (`DYNAMIC-L2-VOTING`) and §4.4 `KinshipAttestation` lineage gating (`NAME-KINSHIP-GATE`). Port 9001 wire contract. |
| **Brand Asset Standardization Spec** | [`specs/BRAND_ASSET_STANDARDIZATION_SPEC.md`](specs/BRAND_ASSET_STANDARDIZATION_SPEC.md) | Canonical Living Spec | Filename-grammar declaration for brand assets (`logo_square{,_light,_dark}.png`, `mascot_{light,dark}.png`, glyph fallback); `LOGO_MODE` capability enum with filesystem auto-detection; pure-CSS zero-flash `dark:hidden`/`hidden dark:block` theme logo swapping for Layer 1 and Layer 3; gradient blueprint for `generate_templates.py`. |
| **Omni-Social Peer Federation Spec** | [`OMNI_SOCIAL_PEER_FEDERATION_SPEC.md`](OMNI_SOCIAL_PEER_FEDERATION_SPEC.md) | Canonical Living Spec | Open federation standard: DID key derivation, secretless PKCE, Nostr wire registry (kinds 0, 1, 1063, 1111, 1112, 30023, 10002), Blossom BUD-01 3-tier storage failover, and autonomous peer hub deployment (`hub.community.org`). |
| **Developer Translation Manual** | [`DEVELOPER_TRANSLATION_MANUAL.md`](DEVELOPER_TRANSLATION_MANUAL.md) | Canonical Living Manual | Comprehensive developer guide: UI layout hierarchy (Layer 0, Layer 1, Layer 2), Local Signature Bridge wire contract (port 9001: `OMNI_SIGN_REQUEST`, `RESOLVE_PEER_ALIASES`, `SYNC_TO_HOME_REQUEST`), XMPP JID sanitization rules (`{nostr_pubkey_hex}@{domain}`), and 8-step satellite onboarding. |
| **Protocol Integrity & Post-Mortem Governance** | [`PROTOCOL_INTEGRITY_AND_POST_MORTEM_GOVERNANCE.md`](strategy/PROTOCOL_INTEGRITY_AND_POST_MORTEM_GOVERNANCE.md) | Canonical Living Spec | Long-term North Star for existential risk mitigation, Perpetual Purpose Trust legal shielding, client-side invariant verification engine, Merkle vote root domain separation, temporal drift guards ($\pm 900\text{s}$), dead-man key decay, and hydra relay federation. |
| **Immediate Integrity Execution Plan** | [`IMMEDIATE_INTEGRITY_EXECUTION_PLAN.md`](strategy/IMMEDIATE_INTEGRITY_EXECUTION_PLAN.md) | Active Execution Blueprint | Tactical sprint rollout: Phase 1 near-term zero-cost engineering (Invariant Alert hook specs `INVARIANT_ALERT_PUSH`, read-only database guards, fail-closed bridge checks), Phase 2 entity ring-fencing & Purpose Trust charter drafting, Phase 3 automated key decay & community witnesses. |
| **Dependent Identity & Graduation Spec** | [`DEPENDENT_IDENTITY_AND_GRADUATION_SPEC.md`](specs/DEPENDENT_IDENTITY_AND_GRADUATION_SPEC.md) | Canonical Living Spec | Parent-stewarded minors: client-side Web-of-Trust graph distance replaces intrusive cloud age verification; `iyou_home` enclave child subkey derivation (`m/iyou/dependent/<index>`); zero-PII `DependentTokenSlot` age-bracket VCs signed by parent DID; 5-year Trust Ladder (Stages 1–3); Sovereign Graduation zero-loss key export; automated restorative intervention (`iyou_safe` → `iyou_talk` COGS/POGS routing). |
| **Universal Profile Metadata & Cross-Satellite Sync (RFC-006)** | [`specs/RFC-006-universal-profile-metadata.md`](specs/RFC-006-universal-profile-metadata.md) | Canonical Living Spec (`iyou_home v0.2.13` Complete — Reconciled v1.2.0) | Reconciled registrar/custodian split (`iyou_link` global `@handle` & `[N]` collision registrar; `iyou_home` `vault.json` local custodian & `:9001` broadcaster; `iyou_wun` consumer/delegator); `^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$` grammar & DNS-safe NIP-05 (`dcbyers13[1]` → `dcbyers13_1@iyou.me`); two-way `SET_PROFILE_METADATA` push + non-blocking `by-did` pull (L0 excluded); `PairingManifestV2` / `import_mobile_delta` parity. |
| **Canonical Creator Ecosystem Spec** | [`specs/CREATOR_ECOSYSTEM_SPEC.md`](specs/CREATOR_ECOSYSTEM_SPEC.md) | Canonical Living Spec (`OMNI-CREATOR-SPEC-V1`) | Strict separation of concerns (Creator vs. Artifact vs. Stream): `iyou_clar` identity & multi-platform link registry (`CreatorPlatformLink`), `iyou_muse` attribution-first exhibition gallery (Blossom `BUD-01` + Nostr Kind `1063`), `iyou_show` zero-custody Plyr.js multi-source player, and `iyou_hear` sovereign V4V audio router; inherited `dep.bracket` youth ring-fencing and zero-custody storage invariants. |
| **Ecosystem Vision & Dual-Entity Charter** | [`strategy/ECOSYSTEM_VISION_AND_DUAL_ENTITY_CHARTER.md`](strategy/ECOSYSTEM_VISION_AND_DUAL_ENTITY_CHARTER.md) | Canonical Living Charter | Defines Perpetual Purpose Trust vs. Byers Brands LLC separation, OMNI mythos, moderation posture, and launch perimeter roadmap. |
| **Mission-Aligned Monetization & Pre-PPT Charter** | [`strategy/MISSION_MONETIZATION_AND_PPT_BRIDGE.md`](strategy/MISSION_MONETIZATION_AND_PPT_BRIDGE.md) | Canonical Operating Charter (`OMNI-STRAT-MONETIZATION-V1`) | Codified operating charter: The 4 Immutable Mission Invariants (0% protocol take-rate, $0 forever single-operator baseline, zero-surveillance ads, copyleft poison pill), 6 Approved Commercial Engines (Multi-Unit Pro, Municipal Appliances, Infrastructure Leases, Managed Custodial, Physical Hardware, Contextual Sponsorships), and 3-Phase Pre-PPT Bootstrap Bridge. |
| **Communication Escalation Spec** | [`specs/COMMUNICATION_ESCALATION_SPEC.md`](specs/COMMUNICATION_ESCALATION_SPEC.md) | Canonical Living Spec (`OMNI-COMM-ESCALATION-V1`) | Progressive Consensual Presence & 3-Tier Escalation Ladder: Tier 3 (Text/Async `wun`/`chat`), Tier 2 (Live WebRTC Video `meet`), Tier 1 (In-Person Rendezvous `meet`); Sanctuary Exception safeguarding `iyou_talk` exclusively for mental health / peer therapy. |
| **Mobile & PWA Ecosystem Strategy & Expansive Roadmap** | [`specs/MOBILE_STRATEGY_AND_EXPANSIVE_ROADMAP.md`](specs/MOBILE_STRATEGY_AND_EXPANSIVE_ROADMAP.md) | Active Strategy / Future Roadmap (`OMNI-MOBILE-STRATEGY-V1`, Deferred Implementation) | Two-tier mobile strategy (Tier 1 Pocket Enclave + Modular PWA default with permanent non-deprecation & external ecosystem portability), deferred collapsible tabbed Sovereign Browser (`window.__IYOU_NATIVE_BRIDGE__`, Layer 0/Map), unified Layer 1 notification radar, always-on `iyou_chat` / `iyou_meet` comms, and Stages 0–3 roadmap. |

### Canonical Copy & Template SSOT Invariant

1. **Sole source of truth:** `omni_social/scripts/generate_templates.py` (`ECOSYSTEM_CATALOG` and `ENCLAVE_CATALOG`) is the only authoritative source for every app name, URL, accent color, ring position, lifecycle status, `descriptor` tagline, and `mission` description. The generated `docs/ECOSYSTEM_CANONICAL_ROSTER.md` (mirrored into every repo's `docs/ecosystem_shared/`) is the canonical copy agents must read.
2. **Canonical copy is immutable to agents:** Never alter, reword, shorten, or "improve" any `descriptor` or `mission` string without an explicit word-for-word user instruction. These are user-owned canonical strings.
3. **No satellite template hand-edits:** Satellite agents must never hand-edit `_ecosystem_bar.html`, `_standard_header.html`, `_footer.html`, `_persona_enclave.html`, or `_tailwind_safe_init.html`. Read `docs/ecosystem_shared/ECOSYSTEM_CANONICAL_ROSTER.md` for canonical metadata instead.

**Central update workflow (approved changes only):**
```bash
cd ~/CODE_BASE/omni_social
# 1. Edit ECOSYSTEM_CATALOG in scripts/generate_templates.py (sole source of truth).
.venv/bin/python scripts/regenerate_all.py
.venv/bin/python scripts/sync_ecosystem_specs.py
```

---

### RFC-006 Universal Handle Registrar, Two-Way Sync & Reactive Header Rollout

| Ticket | Target Repo | Status | Notes |
|:---|:---|:---|:---|
| RFC-006 — Core Enclave Vault & `:9001` Broadcast (`v0.2.13`) | iyou_home | ✅ Complete (`v0.2.13`) | Core `vault.json` profile metadata schema, `SET_PROFILE_METADATA` ingress, `get_profile` / `profile_sync` Port `9001` broadcast, and Level 0 air-gap enforcement shipped in `iyou_home v0.2.13`. |
| RFC-006 — Global `[N]` Registrar, `by-did` API & `:9001` Push | iyou_link | ✅ Complete (`3d41771`) | Enforce canonical `^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$` grammar (`alice` → `alice[1]`, max 48 chars), expose `GET /api/deck/by-did/<did>/`, and push `SET_PROFILE_METADATA` via `bridge_client.js` to `wss://home.iyou.me:9001` (failing silently when offline). |
| RFC-006 — `[N]` Handles, `by-did` Pull & Mobile Delta Parity | iyou_home | ✅ Complete (`11ed261` / `v0.2.14`) | Adopt `[N]` collision handle grammar + DNS-safe NIP-05 (`dcbyers13[1]` → `dcbyers13_1@iyou.me`); spawn non-blocking `GET https://link.iyou.me/api/deck/by-did/<did>/` pull on `enclave_unlock` / unlocked startup (strictly skipping Level 0), emit `profile://changed` & broadcast `profile_sync`; wire `PairingManifestV2` / `import_mobile_delta` handle+NIP-05 validation & rebroadcast. |
| RFC-006 — Consume `profile_sync` & Delegate Claiming | iyou_wun | ✅ Complete (`cf7c57e`) | Wire bridge client to emit `window.dispatchEvent(new CustomEvent("meshProfileSync", { detail: profile }))` on `profile_sync` / `get_profile` and delegate handle claiming UI to `iyou_link` (`https://link.iyou.me`). |
| RFC-006 — Bridge Client Event Dispatch & Reactive Header | iyou_chat | ✅ Complete (`2fb4e5c`) | Wire bridge client to emit `window.dispatchEvent(new CustomEvent("meshProfileSync", { detail: profile }))` upon receiving `profile_sync` / `get_profile` with reactive header handle/avatar updates. |
| RFC-006 — Bridge Client Event Dispatch & Reactive Header | iyou_meet | ✅ Complete (`60a0191`) | Wire bridge client to emit `window.dispatchEvent(new CustomEvent("meshProfileSync", { detail: profile }))` upon receiving `profile_sync` / `get_profile` with reactive header handle/avatar updates. |
| RFC-006 — Bridge Client Event Dispatch | iyou_poly | Open | Wire bridge client to emit `window.dispatchEvent(new CustomEvent("meshProfileSync", { detail: profile }))` upon receiving `profile_sync` / `get_profile`. |
| RFC-006 — Bridge Client Event Dispatch | iyou_talk | Open | Wire bridge client to emit `window.dispatchEvent(new CustomEvent("meshProfileSync", { detail: profile }))` upon receiving `profile_sync` / `get_profile`. |

---

### Universal Geographic Subdomain Navigation System Rollout

| Milestone / Ticket | Target Repo | Status | Notes |
|:---|:---|:---|:---|
| GEO-001 — L0 Scope Preservation | All 20 apps | Complete | Client-side geographic scope preserver (`initEcosystemScopePreservation` + `data-app-slug`) automatically rewrites cross-app anchors while preserving non-scoped roots (`idp`, `dev`). |
| GEO-002 — L1 Auth-Gated Brand Lockup | All 20 apps | Complete | Anonymous users see static monospace badge; authenticated users receive interactive scope capsule (`#geo-scope-trigger-btn`). |
| GEO-003 — Hierarchical Popover Ladder Modal | All 20 apps | Complete | Embedded `#geo-scope-modal` with right-to-left tier rendering, quick scope search, switch actions, and localStorage history. |
| GEO-004 — Fleet Template Regeneration | 18 Satellites | Complete | Fleet-wide templates regenerated via `scripts/regenerate_all.py` without Layer 2 drift. Verified with reference satellites `iyou_play` and `iyou_wun`. |

---

### Canonical Creator Ecosystem Architecture Rollout (OMNI-CREATOR-SPEC-V1)

Canonical spec: `docs/specs/CREATOR_ECOSYSTEM_SPEC.md`. Strict 4-tier separation of concerns across `iyou_clar` (Identity & Link Registry), `iyou_muse` (Visual Exhibition Gallery), `iyou_show` (Zero-Custody Video Player), and `iyou_hear` (Sovereign Audio & V4V).

| Ticket | Target Repo | Status | Notes |
|:---|:---|:---|:---|
| CES-101 — Smart Creator Scout | iyou_clar | Open | Automated link crawler & metadata scraper for multi-platform presence discovery. |
| CES-102 — Priority Sequencer | iyou_clar | Open | Locality-weighted curator ranking engine (`[vote_country, vote_state, vote_locality]`) with Schnorr BIP-340 verification. |
| CES-103 — Public Curator Permalinks | iyou_clar | Open | Human-readable `/@handle` and `/@handle/manifest.json` permalinks exporting canonical `CreatorPlatformLink` schemas. |
| CES-201 — Video Satellite Chassis | iyou_show | Open | Django 6.1 lightweight satellite scaffolding, Secretless PKCE OIDC (`auth_pkce.py`), port 8029, domain `show.iyou.me`. |
| CES-202 — Plyr.js Multi-Source Engine | iyou_show | Open | Unified player unifying Blossom BUD-01 MP4/WebM mirrors with YouTube/Odysee/Rumble external embeds and client-side failover. |
| CES-203 — Discovery Ring-Fencing | iyou_show | Open | Enforce `dep.bracket` youth guards on video discovery feeds and interstitial warnings on external links. |
| CES-301 — Exhibition Gallery Canvas | iyou_muse | Open | Attribution-first museum-grade exhibition gallery, zoomable high-res canvas, dark/light studio themes. |
| CES-302 — BUD-01 & Kind 1063 Ingestion | iyou_muse | Open | Ingest visual artifacts from `iyou_draw` and Nostr relays; verify SHA-256 hashes against Blossom nodes. |
| CES-303 — Zero-Algorithm Invariant | iyou_muse | Open | Verify zero recommendation feeds, zero comment forms, and pure chronological/curator gallery ordering. |
| CES-401 — Sovereign Audio Aggregator | iyou_hear | Backlog | Ingest music, podcasts, stems, and Podcasting 2.0 RSS / Nostr Kind 1063 audio feeds. |
| CES-402 — Value-for-Value Stream Router | iyou_hear | Backlog | Dynamic Lightning (LUD-06/16) and Cashu ecash split stream router. |

---

## Dependent Identity & Graduation — Phase Milestones (Satellite Backlogs)

Roadmap for `OMNI-DEP-GRAD-SPEC-V1` (`docs/specs/DEPENDENT_IDENTITY_AND_GRADUATION_SPEC.md`). Each satellite implements its slice of the dependent identity / sovereign graduation lifecycle. Full checklist in `OMNI_SOCIAL_DEVELOPER_GUIDE.md` §7a.

### Phase A — Enclave Key Derivation & Zero-PII Attestation (foundation)

| Ticket | Target Repo | Status | Notes |
|:---|:---|:---|:---|
| DEP-101 — Child subkey derivation | iyou_home | Open | Deterministic path `m/iyou/dependent/<index>` (Ed25519, LE32 index). Leaf-keypair-only isolation. |
| DEP-102 — Parent revocation & delegation | iyou_home | Open | `kind:9112` RevocationTicket + NIP-26 DelegationToken management in the parent vault. |
| DEP-103 — Dependent OIDC client registration | iyou_idp | Open | Register child DID as dependent OIDC client; expose `dep.*` claims. |
| DEP-104 — `dep.*` claim namespace issuance | iyou_idp | Open | `DependentTokenSlot`: `bracket`, `wot_distance`, `parent_did`, `attestation_vc`, `issued_at`, `expires_at`, `revoked`. Reject expired/revoked. |
| DEP-105 — Age-bracket VC issuance | iyou_idp | Open | W3C VC signed by parent DID (no cleartext DoB). Validate parent signature during token exchange. |

### Phase B — Trust Ladder Stages 1–2 (guided → autonomous)

| Ticket | Target Repo | Status | Notes |
|:---|:---|:---|:---|
| DEP-201 — Stage 1 U14 safe-relay | iyou_safe | Open | Route outbound dependent messages through `iyou_safe` content screening (restorative, not punitive). |
| DEP-202 — Inbound DM WoT filter | iyou_wun | Open | WoT distance ≤ 1 (U14) / ≤ 2 (U14-U18). Block 3rd-degree and beyond by default. |
| DEP-203 — Circle feed defaults | iyou_wun | Open | Restrict feed to approved contacts for younger brackets. Enable Stage 2 peer-circle formation at U14-U18. |
| DEP-204 — L2 burner persona derivation | iyou_home | Open | Allow dependent to derive L2 burners under `m/iyou/dependent/<index>/l2/<context_id>`; parent revocation per-burner. |
| DEP-205 — Parent-visible connection audit log | iyou_wun | Open | Encrypted audit of new peer connections (DID + timestamp only, never content) delivered to parent. |

### Phase C — Sovereign Graduation & Restorative Intervention

| Ticket | Target Repo | Status | Notes |
|:---|:---|:---|:---|
| DEP-301 — Friction flag taxonomy | iyou_safe | Open | `FRIC-001` → `FRIC-005` surfaced as `kind:9112` events. No silent algorithmic shadowbanning. |
| DEP-302 — COGS/POGS restorative routing | iyou_talk | Open | Map `iyou_safe` friction flags to COGS (licensed) / POGS (peer) support. Age-appropriate routing: U14 → COGS only. |
| DEP-303 — Parent transparency tiers | iyou_safe | Open | Full friction reports for U14; severity-weighted summaries for U14-U18. |
| DEP-304 — Graduation key export ceremony | iyou_home | Open | Zero-loss export of L1 primary + L2 burners to standalone child `iyou_home`. New root seed, non-derived. |
| DEP-305 — DID republish + controller flip | iyou_home | Open | Publish updated DID doc: `controller` parent → self, `alsoKnownAs` cleared. Emit immutable graduation audit record. |
| DEP-306 — Age-gated competition categories | iyou_play | Open | Read `dep.bracket` to assign age-appropriate team formation and competition brackets. |

---

## Protocol

1. **Edit tasks here first** in this index.
2. **Propagate** to the satellite's `TODO.md` by editing the file directly.
3. **Agents** in each repo pick up tasks from their local `TODO.md`.
4. **Status updates** flow back: agent marks `[x]` in local TODO, hub syncs this index.

## Sync Status

- **Shared spec propagation** (`scripts/sync_ecosystem_specs.py`): Fully synchronized across 33 ecosystem repositories and enclaves carrying identical canonical copies of `AUTH_FLOW_SPECIFICATION.md`, `OMNI_SOCIAL_AUTH_STANDARDIZATION.md`, `PROJECT_ZERO_SPEC.md`, `OMNI_SOCIAL_PEER_FEDERATION_SPEC.md`, `DEPENDENT_IDENTITY_AND_GRADUATION_SPEC.md`, `RFC-006-universal-profile-metadata.md`, `SOVEREIGN_ENCLAVE_CORE_SPEC.md` (`OMNI-ENCLAVE-SPEC-V1`), `ENCLAVE_VISUAL_LANGUAGE_SPEC.md` (`OMNI-ENCLAVE-UI-V1`), `DEVELOPER_TRANSLATION_MANUAL.md`, `satellite-coordination.md`, `SECURITY_HARDENING.md`, `LONG_TERM_AUTH_TOPOLOGY.md`, `MULTI_TIER_IDENTITY_LIFECYCLE.md`, `STANDARD_UI_SPECIFICATION.md`, `PROTOCOL_INTEGRITY_AND_POST_MORTEM_GOVERNANCE.md`, `IMMEDIATE_INTEGRITY_EXECUTION_PLAN.md`, `_persona_enclave.html`, and `auth_pkce.py` under `docs/ecosystem_shared/`.
- **Last sync:** 2026-12-13
