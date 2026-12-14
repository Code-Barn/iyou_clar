# RFC-007 — Unified Identity, Extensible Persona Enclave, Bridge & Trust Lens

**RFC ID:** `RFC-007`  
**Identifier:** `OMNI-IDENTITY-ENCLAVE-V1`  
**Hub:** `omni_social`  
**Status:** Living Canonical Standard  
**Published:** 2026-12-06  
**Companion Specs:** `PROJECT_ZERO_SPEC.md`, `RFC-006-universal-profile-metadata.md`, `STANDARD_UI_SPECIFICATION.md`, `SOVEREIGN_ENCLAVE_CORE_SPEC.md`, `MULTI_TIER_IDENTITY_LIFECYCLE.md`  
**License Header:** GPL-3.0-or-later — Copyright (C) 2026 David Byers dba Byers Brands

---

## 1. Purpose & Architectural Scope

As the `iyou_` federation scaled past 28 satellites, three cross-cutting identity defects accumulated:

1. **Terminology drift:** Specs, session keys, and UI copy conflated cryptographic derivation depth (`Level 0/1/2+`), key custody tiers (`Tier 1/2/3`), contact trust rings (`0 / 0.5 / 1`), invite standing roles, and UI template layers (`Layer 0/1/2`).
2. **Fragmented header & session hydration:** `auth_pkce.py` persisted `custodial_did` (even for sovereign `did:key:` users) without writing `user_did`, `derivation_level`, `nostr_pubkey_hex`, or `@handle` metadata; satellites rolled incompatible local context processors; `_persona_enclave.html` lacked extensible protocol rows (XMPP JID, Nostr `npub`) and a reactive `#persona-public-profile-link` ID; and `bridge_client.js` carried `wun_`-specific storage keys and never dispatched `meshProfileSync`.
3. **Siloed Trust Lens unmasking:** Contact unmasking over `:9001` (`RESOLVE_PEER_ALIASES`) lived in per-app scripts with inconsistent DOM attributes, badge labels, and cache policies.

`RFC-007` establishes the single canonical standard inside `omni_social` covering:
- The **Canonical Federation Lexicon** (§2)
- The **Single-Owner Boundary Matrix** (§3)
- **Session Hydration & Context Processor Contracts** (`auth_pkce.py`, `identity_context.py`) (§4)
- **Extensible Persona Enclave Partial & Reactive Sync** (`_persona_enclave.html`) (§5)
- **App-Agnostic Enclave Bridge Client** (`bridge_client.js`) (§6)
- **Unified In-Memory Trust Lens** (`trust_lens.js`) (§7)

---

## 2. Canonical Lexicon (Eliminating Terminology Drift)

All specifications, APIs, session keys, UI labels, and satellite codebases **MUST** strictly separate these six domains:

| Axis | Canonical Values | Meaning & Strict Rules |
|:---|:---|:---|
| **Persona Level** | `L0`, `L1`, `L2`, `L3`, `L4` | Cryptographic derivation depth from the root seed: `L0 Anchor` (air-gapped root, `derivation_index == 0`), `L1 Primary` (`index == 1`), `L2 Alias` (contextual burners, `index >= 2`), `L3 Accredited Role`, `L4 Commerce`. **`L0` MUST NEVER appear in web persona pickers or bridge signing pickers.** |
| **Trust Circle** | `0`, `0.5`, `1` | Concentric peer trust rings from Project Zero (`contacts.json`): **`Inner Circle · 0`** (L0-signed trust root), **`Trusted Alliance · 0.5`** (L1-signed selective L2 alias unmasking), **`Peer · 1`** (everyday social contact). |
| **Custody Tier** | `T1`, `T2`, `T3` | Key custody architecture: **`T1 Managed`** (`did:web`, IdP-custodied), **`T2 Mobile Sovereign`** (`did:key`, Pocket Enclave), **`T3 Desktop Sovereign`** (`did:key`, `iyou_home` Workstation Enclave). **NEVER refer to Custody Tier as "Level".** |
| **Standing Role** | `New Peer`, `Contributor`, `Steward`, `Genesis` | Community invite / airlock progression standing. **NEVER refer to Standing Role as "Level".** |
| **UI Layer** | `Layer 0`, `Layer 1`, `Layer 2` | Internal template stack only (Ecosystem Bar, Standard Header, App Ribbon). **NEVER expose UI Layer names in user-facing copy.** |
| **Canonical Nostr Key** | `nostr_pubkey_hex` | Strictly a **64-character lowercase Secp256k1 x-only hex string** (`^[0-9a-f]{64}$`) across all OIDC claims, Django sessions, REST APIs, and Port `9001` bridge payloads. |

### 2.1 User-Facing Trust Rule (Normative)
> **"Level 0 is a Trust Root; Level 1 is the Communications Channel."**

The Level 0 Anchor exists exclusively to anchor root-of-trust ceremonies (`Inner Circle · 0` attestations, vault backup/restore, companion pairing) and never emits everyday public posts, handles, or chat messages. All routine communications occur on `L1 Primary` or scoped `L2+` personas.

### 2.2 Prohibition on Ed25519 → Nostr Key Derivation (Normative)
Satellites, IdPs, context processors, and frontend helpers **MUST NEVER** derive `nostr_pubkey_hex` or `npub1...` from Ed25519 `did:key:z6Mk...` multicodec bytes (`0xed01`). Ed25519 keys (Curve25519 / Edwards25519) are cryptographically incompatible with BIP-340 Secp256k1 Nostr keys. A valid `nostr_pubkey_hex` MUST originate strictly from `did_rust` Secp256k1 derivation (`iyou_home` / `iyou_mobile`), a verified OIDC `nostr_pubkey_hex` claim (`iyou_idp`), or a verified `iyou_link` directory record (`GET /api/deck/by-did/<did>/`). When absent, `nostr_pubkey_hex` and `user_npub` MUST remain empty (`""`).

### 2.3 L1/L2 Public Indistinguishability Invariant (Normative)
- **`L1 Primary` and `L2 Alias` personas MUST be publicly indistinguishable** to external browsers, Nostr relays, public directories (`GET /api/deck/by-did/<did>/`), Nostr Kind `30078` snapshots, and unauthenticated peers. Public directory endpoints and published profile records MUST NOT expose `derivation_index`, leak whether a DID is `L1` vs. `L2`, or attach public "primary" / "burner" / "alias" badges.
- **Equal first-class standing:** Both `L1` and `L2` DIDs carry equal first-class standing to authenticate independently via OIDC/PKCE, claim bare `@handles` on `iyou_link`, and publish full profiles and Link Decks. Users achieve native compartmentalization across contexts without running separate client instances or working around artificial platform limits.
- **Explicit public role markers for `L3`/`L4` only:** Only `L3 Accredited Role` and `L4 Commerce` personas carry public role markers (`public_role: "accredited_role" | "commerce"`), because they represent explicit institutional or commercial scopes with bounded permissions and accountability expectations.
- **Strict containment of `L1` vs. `L2` distinction:** The distinction between `L1 Primary` and `L2 Alias` exists strictly in two private scopes:
  1. **Self-view (private enclave & authenticated session UI):** Visible only to the holder inside `iyou_home`, `iyou_mobile`, and the holder's own authenticated session chrome (e.g., `#active-persona-level` badge) to prevent accidental cross-posting across contexts.
  2. **Pairwise Selective Disclosure / Trust Lens:** Revealed solely through signed pairwise **Selective Disclosure Cards** resolved via **Trust Lens** (`Inner Circle · 0` and `Trusted Alliance · 0.5`) when explicitly granted by the holder to trusted peers.

---

## 3. Single-Owner Boundary Matrix

| Repository / Component | Sole Authoritative Ownership | Explicit Non-Responsibilities |
|:---|:---|:---|
| **`iyou_home` / `iyou_mobile`** | Root seed custody, deterministic Ed25519 + Secp256k1 derivation (`did_rust`), local `contacts.json` Trust Circles (`0` / `0.5` / `1`), local `vault.json` persona metadata, and Port `9001` (`wss://home.iyou.me:9001`) signature bridge. | Not the global `@handle` uniqueness registrar; never pushes `L0` DIDs to remote directories. |
| **`iyou_idp`** | OIDC authorization & PKCE token issuance, Custody Tier (`account_tier`, `did_method`), verified emails (`LinkedEmail` / `EmailOwnershipCredential`), and optional `nostr_pubkey_hex` & `derivation_level` claim pass-through. | Never stores `T2`/`T3` private keys; never mutates `contacts.json` Trust Circles. |
| **`iyou_link`** | Sole global `@handle` uniqueness & `[N]` collision registrar (`^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$`, max 48 chars), DNS-safe NIP-05 derivation (`<base>_<N>@iyou.me`), `GET /api/deck/by-did/<did>/` directory (including `nostr_pubkey_hex` and `claim_signature`), and `/.well-known/nostr.json`. | Never holds private keys; never exposes `L0` Anchors. |
| **`omni_social`** | Canonical SSOT templates and shared identity libraries: `_persona_enclave.html` (via `scripts/generate_templates.py`), `templates/core/auth_pkce.py`, `templates/core/identity_context.py`, `templates/utils/bridge_client.js`, and `templates/utils/trust_lens.js`. | Satellites consume generated/synced artifacts and **MUST NEVER** hand-edit synced partials. |

---

## 4. Session Hydration & Context Processor Contract

### 4.1 OIDC Callback & Session Keys (`templates/core/auth_pkce.py`)
At OIDC callback (`_sync_session_identity_meta()` in both `PKCEAuthenticationBackend` and the JID-anchored backend) and during SEC-004 offline fallback (`PKCEOIDCOfflineFallbackView`), `auth_pkce.py` writes the following canonical keys to `request.session`:

| Session Key | Type / Format | Source & Fallback |
|:---|:---|:---|
| `user_did` | `str` (`did:key:...` or `did:web:...`) | Always set to OIDC `sub` (or offline VP `holder`). |
| `custodial_did` | `str` | Backwards-compatible alias for `sub` (retained so existing satellites do not break). |
| `account_tier` | `"sovereign"` \| `"managed_free"` \| … | `claims.get("account_tier")`, falling back to `"managed_free"` for `did:web:` and `"sovereign"` for `did:key:`. |
| `did_method` | `"key"` \| `"web"` | `claims.get("did_method")`, falling back from `sub` prefix. |
| `derivation_level` | `int` \| `None` | Optional integer from OIDC `derivation_level` claim (default `1` for sovereign, `None` for managed). |
| `nostr_pubkey_hex` | `str` (`^[0-9a-f]{64}$`) | Optional OIDC `nostr_pubkey_hex` claim (validated lowercase 64-hex; ignored if malformed) or `iyou_link` hydration. |
| `user_handle` | `str` (no leading `@`) | Hydrated from `iyou_link` `by-did` lookup. |
| `user_nip05` | `str` | Hydrated from `iyou_link` `by-did` lookup. |
| `user_display_name` | `str` | Hydrated from `iyou_link` `by-did` lookup. |
| `user_avatar_url` | `str` | Hydrated from `iyou_link` `by-did` lookup. |
| `active_persona_level` | `int` | Sourced exclusively from the holder's private OIDC `derivation_level` claim (`iyou_idp`) or local Port `9001` `profile_sync` (`iyou_home`) (default `1`); public `iyou_link` records intentionally return `persona_level: null` for `L1`/`L2` decks (§2.3). |
| `identity_hydrated_at` | `int` (Unix epoch seconds) | Timestamp of last `iyou_link` hydration attempt. |

#### Fail-Open `iyou_link` Hydration Helper (`_hydrate_session_profile_from_link(request, user_did)`)
- **Configuration:**
  - Base URL: `getattr(settings, "IYOU_LINK_BASE_URL", os.getenv("IYOU_LINK_BASE_URL", "https://link.iyou.me"))`
  - Kill switch: `getattr(settings, "IYOU_LINK_BY_DID_ENABLED", True)` (skipped immediately when `False` or `user_did` is empty).
- **Wire Request:** `GET {base}/api/deck/by-did/{urllib.parse.quote(user_did, safe=':')}/` with strict **`1.5s`** timeout (`Accept: application/json`).
- **L1/L2 Privacy Boundary (§2.3):** `GET /api/deck/by-did/<did>/` intentionally returns `persona_level: null` for `L1` and `L2` Link Decks so external callers cannot distinguish a user's primary persona from an alias. Accordingly, `_hydrate_session_profile_from_link` hydrates only public profile metadata (`user_handle`, `user_nip05`, `user_display_name`, `user_avatar_url`, `nostr_pubkey_hex`, and optional `public_role` for `L3`/`L4`); the holder's own `L1` vs. `L2` badge (`active_persona_level`) is sourced exclusively from their private OIDC `derivation_level` claim (`iyou_idp`) or local Port `9001` `profile_sync` (`iyou_home`).
- **Fail-Open Invariant:** Any `404`, non-200 status, malformed JSON, connection error, or timeout **MUST** be caught and ignored cleanly so login and page rendering never block or fail.

### 4.2 Canonical Context Processor (`templates/core/identity_context.py`)
Any Django satellite may register `omni_identity_context` in `TEMPLATES[0]["OPTIONS"]["context_processors"]`:

- **Anonymous users:** Returns safe empty defaults (`user_did=""`, `current_session_did=""`, `account_tier=""`, `is_custodial=True`, `active_persona_level=1`, `user_handle=""`, `user_nip05=""`, `user_display_name=""`, `user_avatar_url=""`, `nostr_pubkey_hex=""`, `user_npub=""`, `user_display_label=""`, `enclave_profile_slug=""`, `enclave_protocol_identifiers=[]`).
- **Authenticated users:**
  - Resolves `user_did` / `current_session_did` from `session["user_did"] or session["custodial_did"] or (user.username if user.username.startswith("did:") else "")`.
  - Infers `account_tier` (`"sovereign"` for `did:key:`, `"managed_free"` for `did:web:`) and `is_custodial = (account_tier != "sovereign")`.
  - Optionally triggers lazy fail-open TTL refresh (default `300s`, configurable via `IYOU_LINK_HYDRATION_TTL_SECONDS`) when `user_did` is non-empty and `identity_hydrated_at` is missing or stale.
  - Encodes `user_npub` from validated 64-hex `nostr_pubkey_hex` via pure-Python Bech32 (`hex_to_npub()` — zero external pip dependencies). **Never** derives `nostr_pubkey_hex` or `user_npub` from `did:key:z6Mk...`.
  - Computes `user_display_label` (`@<handle>` → `user_display_name` → truncated `user_did`) and URL-safe `enclave_profile_slug` (`user_handle or user_did`).
  - Defaults `enclave_protocol_identifiers` to `[]` so per-app context processors or views can append protocol rows cleanly.

---

## 5. Persona Enclave Display & Extensible Protocol Row Contract

### 5.1 Primary Label & Profile Link Priority
- **Header Pill (`#active-persona-display-name`, `.mesh-user-handle`):**
  1. `@{{ user_handle }}` (when `user_handle` is set)
  2. `{{ user_display_label|truncatechars:18 }}` (local persona name)
  3. `{{ user_did|truncatechars:18 }}` (truncated Root DID)
  4. `"Sovereign Key"` (never renders raw 64-hex JIDs in the pill when `user_did` is known)
- **Custody / Persona Badge (`#active-persona-level`):**
  - `T1` (amber, `title="Tier 1 Managed (did:web)"`) when `account_tier != "sovereign"` or `is_custodial`
  - `L{{ active_persona_level|default:1 }}` (violet for `L1`, amber for `L2+`, `title="Sovereign Persona"`) for sovereign sessions
- **Public Profile Link (`#persona-public-profile-link`):**
  - `href="https://{% if request.geographic_scope %}{{ request.geographic_scope }}.{% endif %}wun.iyou.me/{% if user_handle %}@{{ user_handle }}{% else %}profile/{% firstof user_did user.username %}/{% endif %}"`
  - Uses canonical `/@<handle>` when `user_handle` is present (preserving `[` `]` brackets on L2+ handles) and falls back to `/profile/<did>/` when handleless — never spaced labels (e.g. `"Primary Identity (L1)"`) or raw JIDs.
- **Link Deck Manager Action:** Compact secondary row `Manage @handle & Link Deck ↗` pointing to `https://link.iyou.me/manager` (`target="_blank" rel="noopener noreferrer"`).

### 5.2 Extensible Protocol Identifiers Schema (`enclave_protocol_identifiers`)
Satellites supply protocol-specific identifiers (XMPP JID, Nostr `npub`, Blossom server, etc.) via a data-driven list without ever forking `_persona_enclave.html`:

```python
enclave_protocol_identifiers = [
    {
        "id": "xmpp",                  # unique slug → id="persona-identity-xmpp", data-enclave-protocol="xmpp"
        "label": "XMPP Address",       # uppercase micro-label
        "value": "3bf0c6...@iyou.me",  # rendered value (empty if unlinked)
        "copyable": True,              # renders compact Copy button using copyPersonaField()
        "status": "synced",            # "synced" | "unlinked"
        "hint": "",                    # muted helper text when status == "unlinked"
    },
    {
        "id": "nostr",
        "label": "Nostr (npub)",
        "value": "npub1...",
        "copyable": True,
        "status": "synced",
        "hint": "Connect iyou_home to sync",
    },
]
```

**Backwards-Compatible Shorthand Fallback:** When `enclave_protocol_identifiers` is empty/unset:
- If `user_jid` is present, `_persona_enclave.html` renders the `XMPP Address` row (`#persona-identity-xmpp`, `data-enclave-protocol="xmpp"`).
- If `user_npub` is present, `_persona_enclave.html` renders the `Nostr (npub)` row (`#persona-identity-nostr`, `data-enclave-protocol="nostr"`).

### 5.3 Reactive `meshProfileSync` Hydration Contract
The canonical inline listener in `_persona_enclave.html` (guarded by `window.__meshProfileSyncBound`) reacts to `CustomEvent("meshProfileSync", { detail: profile })` by updating:
1. All `.mesh-user-handle` nodes (`"@" + handle`) and unhiding `#persona-identity-handle`.
2. `#persona-identity-nip05` (text + unhide) when `p.nip05` is present.
3. All `.mesh-user-avatar` nodes (`src = p.avatar_url` + unhide).
4. `#persona-identity-did` when `p.did` is present.
5. `#active-persona-level` (`L<n>` + violet/amber styling) for sovereign sessions when `p.level` or `p.persona_level` is present.
6. `#persona-public-profile-link` `href` using `p.handle || p.did` while preserving any active geographic subdomain prefix.
7. `[data-enclave-protocol="nostr"]` text (and unhiding its row) when `p.npub` is present.

---

## 6. App-Agnostic Enclave Bridge Client Contract (`bridge_client.js`)

`templates/utils/bridge_client.js` is the single canonical browser client for Port `9001` (`wss://home.iyou.me:9001` / `ws://127.0.0.1:9001`):

1. **App-Agnostic Storage:** Uses neutral key `omni_active_persona` (or in-memory state); **zero `wun_*` storage keys**. Contact aliases **MUST NEVER** be written to `localStorage` or `sessionStorage`.
2. **Single Dropdown Ownership:** `_persona_enclave.html` is the sole owner of `window.togglePersonaDropdown` and document click-outside dismissal; `bridge_client.js` MUST NOT redefine them.
3. **Dual Global Export:** Exposes both `window.bridgeClient` and `window.tauriBridge`.
4. **Profile Sync Fan-Out:** On `profile_sync`, `profile_activated`, `active_profile_changed`, and `SET_ACTIVE_PERSONA_RESPONSE`, `bridge_client.js` dispatches **both**:
   - `window.dispatchEvent(new CustomEvent("meshProfileSync", { detail: prof }))`
   - `window.dispatchEvent(new CustomEvent("persona:changed", { detail: prof }))`
   and refreshes Trust Lens (`window.trustLens.reset(); window.trustLens.scan();`) when present.
5. **Single-Flight Peer Alias Batching (`resolvePeerAliases(keys)`):**
   - Deduplicates and normalizes keys: 64-char hex lowercased; `did:` strings preserved case-sensitively.
   - Chunks wire requests to **`<= 256`** keys per `RESOLVE_PEER_ALIASES` frame (`MAX_RESOLVE_KEYS`).
   - Stores resolved entries exclusively in an in-memory `Map` (`this._aliasCache`), cleared via `clearAliasCache()` on persona switch or logout.

---

## 7. Unified Trust Lens Contract (`trust_lens.js`)

`templates/utils/trust_lens.js` implements selective peer unmasking across all satellites:

1. **Exports:** `window.trustLens` and `window.TrustLens` exposing `{ scan, scanDOM, reset, renderBadge, getTrustTier, BADGE_CONFIG }`.
2. **Zero Persistent Storage:** Strictly zero `localStorage` / `sessionStorage` usage. All reads come from `bridgeClient.resolvePeerAliases()` and `bridgeClient._aliasCache` (in-memory `Map` only), cleared on persona switch or logout.
3. **Minimal Privacy Projection:** Consumes `{ nickname, trust_level, badge, is_blocked }` returned by `RESOLVE_PEER_ALIASES`; unqueried contacts are never exposed to web origins.
4. **Universal + Legacy DOM Attributes:**
   - Universal attributes: `[data-trust-did]`, `[data-trust-pubkey]`, `.trust-lens-target`
   - Backwards-compatible WUN slots: `.author-badge-slot`, `[data-author-slot]`, resolving closest `[data-author-pubkey]` / `[data-pubkey]`
5. **Canonical Badge Visuals (`BADGE_CONFIG`):**
   - `Level0`: `🛡️ Inner Circle · 0: <nickname>` (violet/crimson sovereign accent)
   - `Level0_5`: `🛡️ Trusted Alliance · 0.5: <nickname>` (emerald accent)
   - `Level1`: `Peer · 1: <nickname>` (slate accent)
6. **Blocked Peer Handling:** When `is_blocked === true`, stamps `data-trust-blocked="1"` on the target/card element and dispatches `CustomEvent("trustLensBlocked", { detail: { key, element, alias } })` so host apps can fold or mute content.
7. **Reactive Observation:** Dispatches `CustomEvent("trustLensUpdated", { detail: { matches } })` after each resolved batch and attaches a debounced `MutationObserver` + `htmx:afterSwap` listener for dynamic feed, chat, and poll updates.

---

## 8. Acceptance Criteria

- **AC-1 (Lexicon Integrity):** Zero conflation of Persona Level (`L0`–`L4`), Trust Circle (`0` / `0.5` / `1`), Custody Tier (`T1`–`T3`), Standing Role, or UI Layer in canonical templates and specs.
- **AC-2 (Zero Ed25519→Nostr Mis-Derivation):** `identity_context.py` returns `nostr_pubkey_hex == ""` and `user_npub == ""` when only a `did:key:z6Mk...` is present and no Secp256k1 `nostr_pubkey_hex` was supplied.
- **AC-3 (Bech32 Parity):** `hex_to_npub()` encodes valid 64-hex Secp256k1 pubkeys into conformant NIP-19 `npub1...` strings with zero external dependencies.
- **AC-4 (Fail-Open Hydration):** `auth_pkce.py` persists `user_did` (plus `custodial_did` alias) and hydrates `@handle` / `nip05` / `nostr_pubkey_hex` from `GET /api/deck/by-did/<did>/` with `1.5s` timeout, failing open on `404` or network timeout.
- **AC-5 (Extensible Enclave Partial):** `PERSONA_ENCLAVE_PARTIAL` matches `templates/includes/_persona_enclave.html` byte-for-byte, supports `enclave_protocol_identifiers`, falls back to `user_jid` / `user_npub`, renders `#persona-public-profile-link`, and reactively updates all fields on `meshProfileSync`.
- **AC-6 (In-Memory Trust Lens):** `bridge_client.js` and `trust_lens.js` pass `node --check`, persist zero contact data to Web Storage, dispatch `meshProfileSync` + `persona:changed` + `trustLensUpdated`, and batch `RESOLVE_PEER_ALIASES` in chunks $\le 256$.
- **AC-7 (L1/L2 Public Indistinguishability):** `GET /api/deck/by-did/<did>/` returns `persona_level: null` for both `L1` and `L2` personas (emitting `public_role: "accredited_role" | "commerce"` only for `L3`/`L4`), both `L1` and `L2` DIDs can authenticate and claim bare `@handles` with equal standing, and a user's own `L1`/`L2` badge originates exclusively from private OIDC `derivation_level` or Port `9001` `profile_sync`.

---

## 9. Document History

- **2026-12-06 (v1.0.0):** Initial canonical specification (`OMNI-IDENTITY-ENCLAVE-V1`) codifying the unified lexicon, single-owner boundary matrix, `auth_pkce.py` `by-did` session hydration, `identity_context.py`, extensible `_persona_enclave.html`, app-agnostic `bridge_client.js`, and unified in-memory `trust_lens.js`.
- **2026-12-07 (v1.1.0):** Codified **§2.3 L1/L2 Public Indistinguishability Invariant** (equal standing for `L1`/`L2`, `public_role` restricted to `L3`/`L4`, `L1` vs. `L2` confined strictly to private self-view and pairwise Selective Disclosure / Trust Lens) and clarified §4.1 (`GET /api/deck/by-did/<did>/` returning `persona_level: null` for `L1`/`L2`).
