# RFC-006 — Universal Profile Metadata & Cross-Satellite Sync

**RFC ID:** `RFC-006`
**Title:** Universal Profile Metadata for the Omni-Social Federation
**Author:** iyou_home engineering (fed. protocol: `omni_social`)
**Target Release:** `v0.2.13+`
**Status:** Implemented (`iyou_home v0.2.13`) — Living Specification (Reconciled v1.4.0)
**License Header:** GPL-3.0-or-later — Copyright (C) 2026 David Byers dba Byers Brands

---

## 1. Problem Statement & Architectural Split

Every satellite in the Omni-Social federation (`iyou_wun`, `iyou_poly`,
`iyou_talk`, `iyou_play`, `iyou_link`, …) is a separate web-origin application.
Historically, when a user claimed `@dcbyers13` inside `iyou_wun`, that handle
was persisted only in a satellite-local database table (`UserLinkDeck`) owned
by the `iyou_wun` origin. None of the sibling satellites could see it: browsers
enforce same-origin isolation, so `iyou_poly`, `iyou_talk`, and `iyou_play` run
in processes that cannot read `iyou_wun`'s rows.

The practical fallout of satellite-local identity state:

1. **Handle re-entry & collisions.** The user had to re-claim their handle on
   every satellite they visited with no global collision resolution across
   identities claiming the same base handle.
2. **Fallback degradation.** Satellites that cannot resolve a handle fall back
   to raw 64-char hex strings or truncated `did:key` strings, which are opaque
   and hostile to humans.
3. **Drift.** A handle updated in one origin silently went stale across
   `iyou_wun`, `iyou_poly`, and `iyou_talk` until manually re-entered.
4. **No persona cohesion.** Display name, avatar, banner, bio, and NIP-05
   identifier drifted per satellite, so the same person rendered differently
   across the federation.

This RFC codifies a clean three-way separation of responsibilities across the
federation:

1. **Global Handle Registrar — `iyou_link` (`https://link.iyou.me`):** Owns
   global handle uniqueness, deterministic `[N]` collision allocation
   (`alice` → `alice[1]`), the public sovereign link deck, and the public
   DID-to-handle lookup endpoint (`GET /api/deck/by-did/<did>/`).
2. **Local Sovereign Identity Custodian & Broadcaster — `iyou_home` (`vault.json`):**
   Acts as the user's local sovereign custodian for persona-scoped profile
   metadata (`handle`, `display_name`, `avatar_url`, `banner_url`, `bio`,
   `nip05`) and the Port `9001` (`wss://home.iyou.me:9001`) signature-bridge
   broadcaster that propagates metadata to **every connected satellite** while
   strictly enforcing the Level 0 Air-Gap Invariant.
3. **Consumer Satellites — `iyou_wun` & Siblings:** `iyou_wun` (and all sibling
   satellites) consumes `@handle` and profile metadata via `profile_sync` /
   `get_profile`, caches a local rendering projection, and **delegates handle
   claiming to `iyou_link`** (`https://link.iyou.me`) rather than minting
   satellite-local handles.

---

## 2. Goals / Non-Goals

### 2.1 Goals

- **One handle, everywhere.** A handle claimed or updated in `iyou_link` is
  synchronized to `iyou_home` (`vault.json`) and broadcast to every connected
  satellite in near real time without page reloads, with asynchronous pull
  reconciliation whenever `iyou_home` was offline at claim time.
- **Clear Registrar vs. Custodian boundary.** `iyou_link` resolves global
  handle uniqueness and `[N]` collisions (`alice` → `alice[1]`); `iyou_home`
  (`vault.json`) is the user's local sovereign custodian and Port `9001`
  broadcaster; satellites (`iyou_wun`, `iyou_poly`, `iyou_talk`, …) hold
  rendering caches only.
- **Deterministic DNS-safe NIP-05 derivation.** Both bare handles (`dcbyers13`)
  and collision-suffixed handles (`dcbyers13[1]`) derive canonical, DNS-safe
  `@iyou.me` NIP-05 identifiers (`dcbyers13@iyou.me`, `dcbyers13_1@iyou.me`).
- **Air-gap preservation.** Derivation Index 0 (Anchor, `level == 0`,
  `is_system_reserved == true`) can never receive public handles, avatars, or
  NIP-05 identifiers, can never be queried against `iyou_link`, and is strictly
  excluded from mobile pairing metadata; any attempt fails closed.
- **Persona partitioning & mobile parity.** Metadata is scoped to derivation
  indices — the L1 Public Persona holds public credentials, while L2+ burner
  personas hold fully isolated handles and display names — and synchronizes
  cleanly across `iyou_home`, `iyou_mobile_swift`, and `iyou_mobile_kotlin`.
- **Backward-compatible vault.** Existing `vault.json` files load cleanly;
  profiles without the new fields deserialize as `None`.

### 2.2 Non-Goals

- **`iyou_home` is not the global handle registrar.** Global uniqueness
  enforcement and `[N]` collision allocation (`alice` → `alice[1]`) live
  exclusively in `iyou_link` (`https://link.iyou.me`). `iyou_home` validates
  canonical handle syntax, enforces the Level 0 air-gap, derives DNS-safe
  `nip05`, persists to `vault.json`, and broadcasts over Port `9001`.
- Not a new social graph store; contact data stays in `contacts.json`
  (RFC-002/003 machinery unchanged).
- Not a DNS zone server; the canonical NIP-05 address under `@iyou.me` is
  derived deterministically by `iyou_home` and mobile enclaves from the
  normalized handle.
- Not a media pipeline; avatars/banners reference content-addressed Blossom
  URLs or plain HTTPS, the enclave does not host them.
- Not a moderation surface; bans and pruning remain RFC-003.

---

## 3. Terminology

| Term | Meaning |
|---|---|
| **`iyou_link` (Global Handle Registrar)** | The canonical global handle uniqueness and `[N]` collision registrar (`https://link.iyou.me`, e.g., `alice` → `alice[1]`), sovereign link deck, and public `GET /api/deck/by-did/<did>/` resolver. |
| **Enclave (`iyou_home`)** | The local `iyou_home` Tauri + Rust process; sole holder of the root seed, user's local sovereign identity custodian (`vault.json`), and Port `9001` broadcaster for persona-scoped profile metadata. |
| **Signature Bridge** | The TLS WebSocket daemon bound to `127.0.0.1:9001` (`wss://home.iyou.me:9001`, AGENT.md §2) that terminates all satellite↔enclave frames. |
| **Satellite (`iyou_wun`, …)** | A federated `omni_social` web application (`iyou_wun`, `iyou_poly`, `iyou_talk`, `iyou_play`, …) running in a distinct web origin. Consumes `@handle` via `profile_sync` over `wss://home.iyou.me:9001` and delegates handle claiming to `iyou_link`. |
| **UserLinkDeck** | A satellite-local Postgres table used by `iyou_wun` and siblings purely as a rendering cache keyed by `did` — never handle ownership or global registration authority. |
| **Profile metadata** | The user-facing identity fields: `handle`, `display_name`, `avatar_url`, `banner_url`, `bio`, `nip05`. |
| **Canonical Handle** | Trimmed, `@`-stripped, lowercase ASCII string matching `^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$` (max 48 chars stored), supporting `[N]` collision suffixes assigned by `iyou_link`. |
| **Canonical NIP-05** | The DNS-safe identifier derived from a canonical handle by replacing bracket runs `[\[\]]+` with `_`, trimming trailing `_`, and appending `@iyou.me` (e.g., `dcbyers13` → `dcbyers13@iyou.me`; `dcbyers13[1]` → `dcbyers13_1@iyou.me`). |
| **L0 / L1 / L2+** | Level 0 Anchor (`derivation_index == 0`, `is_system_reserved == true`, air-gapped), Level 1 Public Persona (`derivation_index == 1`, default signer), Level 2+ contextual burner personas. |

---

## 4. Core Principles & Strict Invariants

### 4.1 "Postgres is for Indexing, Not Ownership"

Global handle uniqueness is adjudicated by `iyou_link` (`https://link.iyou.me`),
while the user's **local sovereign identity state** is custodied by `iyou_home`
in `vault.json` and broadcast over Port `9001`. Consumer satellites (`iyou_wun`,
`iyou_poly`, `iyou_talk`, …) keep their Postgres tables (including
`UserLinkDeck`) purely to index and serve cached profile views for fast HTML
rendering:

- Satellites treat incoming `profile_sync` frames as authoritative deltas and
  upsert their cache rows accordingly.
- A consumer satellite may never *invent* handles or bypass `iyou_link`; handle
  claiming UIs delegate to `iyou_link` (`https://link.iyou.me`).
- If `iyou_home` is unreachable, satellites render from cache and mark the view
  "stale" rather than self-asserting a new identity; claims made in `iyou_link`
  while `iyou_home` is offline reconcile automatically on the next enclave
  unlock (§6.5).

### 4.2 Air-Gap Invariant (Level 0 Isolation)

Derivation Index 0 (`level == 0`, `derivation_index == 0`,
`is_system_reserved == true`) is the air-gapped Anchor and **MUST NEVER**
receive public handles, avatars, or NIP-05 identifiers, **MUST NEVER** be
queried against `https://link.iyou.me/api/deck/by-did/<did>/`, and **MUST NEVER**
carry `handle` or `nip05` in `PairingManifestV2` or `import_mobile_delta`. The
guard mirrors the existing bridge access evaluation (`bridge.rs`: anchor
profiles are never exposed to external frames — they `is_anchor()` or
`is_system_reserved`).

Any bridge frame attempting to write metadata to a Level 0 profile MUST fail
closed with:

```json
{
  "type": "error",
  "code": "ERR_AIR_GAP_VIOLATION",
  "message": "Level 0 identity is air-gapped from public profile metadata"
}
```

The same guard applies to outbound reads and background reconciliation:
`get_profile`, `profile_sync`, and the `iyou_link` pull reconciler MUST only
ever operate on non-L0 personas
(`level >= 1 && derivation_index >= 1 && !is_system_reserved`), never the
Anchor.

### 4.3 Persona Partitioning

Profile metadata is strictly scoped to derivation indices:

| Persona | Index | Metadata Rule |
|---|---|---|
| Anchor (L0) | `0` | No public metadata. Any write → `ERR_AIR_GAP_VIOLATION`. Strictly excluded from `by-did` pull queries, `PairingManifestV2`, and `import_mobile_delta`. |
| Primary / Public Persona (L1) | `1` (default `"primary"`) | Holds public credentials: handle, display name, avatar, banner, bio, `nip05`. Default target of `SET_PROFILE_METADATA`. |
| Burners (L2+) | `2+` | Fully isolated handles (including `[N]` suffixed handles if claimed on `iyou_link`) and display names; no cross-contamination with L1. |

**Active persona switching:** when the user switches the active persona inside
`iyou_home`, the enclave rebroadcasts an updated `profile_sync` across Port
`9001` (see §6.3, §9.1) so open satellite sessions dynamically re-anchor to the
newly active persona without a reload.

---

## 5. Vault Schema Evolution (`vault.rs`)

The canonical `Profile` struct carries six serde-defaulted optional RFC-006
fields so existing vaults deserialize untouched. The extension retains the
existing imported-key leaves (`imported_seed_b58`, `imported_nostr_sk_hex`):

```rust
pub struct Profile {
    pub profile_id: String,
    pub profile_name: String,
    pub derivation_index: u32,
    pub did: String,
    pub credentials: Vec<VaultCredential>,
    pub nostr_pubkey_hex: String,
    pub level: u8,
    pub is_system_reserved: bool,
    pub active: bool,
    // (existing) imported_seed_b58: Option<String>,
    // (existing) imported_nostr_sk_hex: Option<String>,

    // RFC-006 Universal Identity Metadata
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub handle: Option<String>,        // e.g. "dcbyers13" or "dcbyers13[1]" (lowercase ASCII, no leading @, max 48 chars)
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub display_name: Option<String>,  // e.g. "Dan Byers"
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub avatar_url: Option<String>,    // Content-addressed Blossom URL or HTTPS
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub banner_url: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub bio: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub nip05: Option<String>,         // DNS-safe derived NIP-05, e.g. "dcbyers13@iyou.me" or "dcbyers13_1@iyou.me"
}
```

Schema invariants:

- **Serde defaults everywhere.** Every RFC-006 field uses
  `#[serde(default, skip_serializing_if = "Option::is_none")]`; absent keys
  deserialize to `None` and vanish from the serialized file when unset.
- **Canonical handle & NIP-05 invariants.** Any persisted `handle` MUST be
  normalized lowercase ASCII with no leading `@`, length `<= 48` characters,
  matching `^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$`. Whenever `handle` is set,
  `nip05` is derived deterministically by replacing bracket runs `[\[\]]+`
  with `_`, trimming any trailing `_`, and appending `@iyou.me` (e.g.,
  `dcbyers13` → `dcbyers13@iyou.me`; `dcbyers13[1]` → `dcbyers13_1@iyou.me`).
- **No re-derivation.** Metadata never participates in key derivation; DIDs,
  pubkeys, and derivation indices are unchanged by metadata writes.
- **Atomic persistence.** Writes to `vault.json` follow the AGENT.md §5
  fail-closed contract: staging file + `sync_all()` + atomic rename.

---

## 6. Port 9001 Bridge Protocol & Wire Contracts

Frames are JSON text messages over the Signature Bridge
(`wss://home.iyou.me:9001`, bound locally to `127.0.0.1:9001` with TLS
termination and PNA pre-flights per AGENT.md §5). Every frame carrying a
payload is validated before any state mutation; on validation or policy failure
the bridge replies with an `error` frame (see §6.4) and makes no change.

### 6.1 `SET_PROFILE_METADATA` (Ingress from `iyou_link` / satellite)

**Purpose:** persist a claimed handle (including `[N]` collision suffixes
allocated by `iyou_link`) or update profile metadata for a non-L0 persona in
the local `iyou_home` enclave.

**Request:**

```json
{
  "type": "SET_PROFILE_METADATA",
  "profile_id": "",
  "handle": "@dcbyers13[1]",
  "display_name": "Dan Byers",
  "avatar_url": "http://127.0.0.1:9002/<sha256hex>",
  "banner_url": "https://cdn.iyou.me/banners/b.png",
  "bio": "Independent systems researcher."
}
```

**Resolution order:**

1. **Resolution.** `profile_id` is optional. Empty string defaults to the
   active Level 1 Public Persona (mirrors `get_profile_keypair(vault, "")`
   defaulting to `DEFAULT_PERSONA_PROFILE_ID`). A non-empty `profile_id` must
   resolve via `vault.get_profile_by_id(...)`; otherwise
   `ERR_PROFILE_NOT_FOUND`.
2. **Air-gap guard.** If the resolved persona `is_anchor() ||
   is_system_reserved || level == 0 || derivation_index == 0` →
   `ERR_AIR_GAP_VIOLATION` (fail closed, no write).
3. **Normalization & NIP-05 derivation.** Trim ASCII whitespace on all string
   fields; strip a leading `@` from `handle`; lowercase ASCII; enforce max 48
   chars and validate against `^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$`. Derive
   DNS-safe `nip05` by replacing bracket runs `[\[\]]+` with `_`, trimming
   trailing `_`, and appending `@iyou.me`.
4. **Atomicity.** Persist to `vault.json` via temporary file + `sync_all()` +
   atomic rename, and emit `profile://changed` to the local `iyou_home` UI.
5. **Broadcast.** Emit `profile_sync` to every active Port `9001` client (see
   §6.3), then reply to the requester with the same `profile_sync` envelope
   (echo/ack).

**Normalization & NIP-05 derivation rules (normative):**

- Trim leading and trailing ASCII whitespace on all string fields.
- Strip a single leading `@` from `handle` before case-folding and validation.
- Lowercase ASCII (`to_ascii_lowercase()`).
- Reject handles exceeding **48 characters** stored length or failing the
  canonical handle regex:
  ```text
  ^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$
  ```
  Violation → `ERR_INVALID_HANDLE` (`400` semantics). Note that `[0]` and
  leading zeros such as `[01]` are invalid; collision indices start at `[1]`.
- `nip05` is **always derived**, never client-supplied:
  1. Replace every contiguous bracket run `[\[\]]+` in the normalized handle
     with a single underscore `_`.
  2. Trim any trailing `_`.
  3. Append `@iyou.me`.
  - Examples:
    - `dcbyers13` → `dcbyers13@iyou.me`
    - `dcbyers13[1]` → `dcbyers13_1@iyou.me`
    - `alice[42]` → `alice_42@iyou.me`
- Unsupplied fields are left untouched (partial update semantics — see
  acceptance criterion AC-3).

**Example response (echo):**

```json
{
  "type": "profile_sync",
  "profile": {
    "did": "did:key:z6Mk…primary",
    "nostr_pubkey_hex": "02…",
    "handle": "dcbyers13[1]",
    "display_name": "Dan Byers",
    "avatar_url": "http://127.0.0.1:9002/<sha256hex>",
    "banner_url": "https://cdn.iyou.me/banners/b.png",
    "bio": "Independent systems researcher.",
    "nip05": "dcbyers13_1@iyou.me"
  }
}
```

### 6.2 `get_profile` (Pre-gate Query Update)

`get_profile` resolves to the active public persona (Level 1 or active non-L0
persona) — the Level 0 Anchor is never returned over the bridge. RFC-006
**extends** the existing response payload with the metadata fields alongside
`did` and `nostr_pubkey_hex`, while keeping the existing envelope shape:

```json
{
  "type": "get_profile"
}
```

responds:

```json
{
  "type": "profile_sync",
  "profile": {
    "profile_id": "primary",
    "profile_name": "Primary",
    "derivation_index": 1,
    "did": "did:key:z6Mk…",
    "nostr_pubkey_hex": "02…",
    "handle": "dcbyers13",
    "display_name": "Dan Byers",
    "avatar_url": null,
    "banner_url": null,
    "bio": null,
    "nip05": "dcbyers13@iyou.me"
  }
}
```

Fields the user has not yet set serialize as `null` (or are omitted per
`skip_serializing_if`); satellites MUST treat `null`/absent as "unset" and
render fallbacks rather than erroring.

### 6.3 `profile_sync` (Outbound Broadcast)

`profile_sync` is the canonical propagation envelope. The bridge dispatches it
to **all** active Port `9001` WebSocket clients (every open satellite tab) when:

- `SET_PROFILE_METADATA` completes (per §6.1, including pushes from
  `iyou_link`),
- the `iyou_home` pull reconciler hydrates a claimed handle from
  `GET https://link.iyou.me/api/deck/by-did/<did>/` (per §6.5 / §7.2),
- `import_mobile_delta` commits a validated L1/L2+ handle or metadata update
  from a paired mobile enclave (per §9.2), or
- the user switches the active persona inside `iyou_home` (re-anchoring open
  satellite sessions to the newly active persona, per §9.1).

```json
{
  "type": "profile_sync",
  "profile": {
    "profile_id": "primary",
    "derivation_index": 1,
    "did": "did:key:z6Mk…",
    "nostr_pubkey_hex": "02…",
    "handle": "dcbyers13",
    "display_name": "Dan Byers",
    "avatar_url": "http://127.0.0.1:9002/<sha256hex>",
    "banner_url": null,
    "bio": "Independent systems researcher.",
    "nip05": "dcbyers13@iyou.me"
  }
}
```

Satellites receiving `profile_sync` MUST upsert their cache projection
(`UserLinkDeck` row keyed by `did`) and re-render affected header badges
(`.mesh-user-handle`, `.mesh-user-avatar`), roster labels, and profile cards
**without reloading the page**. Delivery is best-effort broadcast to
currently-connected tabs; a satellite that was closed at broadcast time
re-hydrates from `get_profile` on its next connect.

### 6.4 Error Contract

All failures reply with a typed error frame; no state is mutated:

```json
{
  "type": "error",
  "code": "ERR_AIR_GAP_VIOLATION",
  "message": "Level 0 identity is air-gapped from public profile metadata"
}
```

| Code | Condition |
|---|---|
| `ERR_AIR_GAP_VIOLATION` | Target persona is Level 0 (`anchor` / `level == 0` / `derivation_index == 0` / `is_system_reserved`). |
| `ERR_PROFILE_NOT_FOUND` | Non-empty `profile_id` does not resolve in the vault. |
| `ERR_INVALID_HANDLE` | Normalized handle exceeds 48 characters or fails `^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$`. |
| `ERR_ENCLAVE_LOCKED` | Enclave app-lock is engaged; signing/scoped ops fail closed (existing contract). |
| `ERR_INVALID_FRAME` | Malformed JSON or missing required `type` field. |

### 6.5 Two-Way Reconciliation Wire Contracts (`iyou_link` ↔ `iyou_home`)

Because `iyou_link` (`https://link.iyou.me`) is the global handle registrar and
`iyou_home` (`vault.json`) is the user's local sovereign custodian, handle
claims and profile updates stay consistent across online and offline desktop
sessions via two complementary reconciliation paths:

#### 6.5.1 Push Path (`iyou_link` → `iyou_home` `:9001`)

- **Trigger:** Whenever a user claims a handle (including an auto-disambiguated
  `[N]` handle such as `alice[1]`) or updates profile metadata in `iyou_link`.
- **Wire Action:** After `iyou_link` commits the claim, `bridge_client.js`
  dispatches a `SET_PROFILE_METADATA` frame (§6.1) to `wss://home.iyou.me:9001`
  with the newly claimed `handle` and updated profile fields.
- **Silent Offline Degradation:** If `iyou_home` is offline, unreachable,
  locked (`ERR_ENCLAVE_LOCKED`), or times out on connect, `bridge_client.js`
  **MUST fail silently** without surfacing a fatal error or rolling back the
  `iyou_link` registration. The desktop enclave reconciles the handle on its
  next unlock via the Pull Path (§6.5.2).

#### 6.5.2 Pull Path (`iyou_home` → `iyou_link`)

- **Trigger:** On `enclave_unlock` or unlocked startup in `iyou_home`.
- **Non-Blocking Execution:** `iyou_home` spawns an asynchronous, non-blocking
  background HTTP task so unlock latency and offline operation are never
  blocked by network I/O.
- **Strict Non-L0 Eligibility Predicate:** `iyou_home` iterates over personas in
  `vault.json` and **ONLY** queries personas satisfying:
  ```rust
  profile.level >= 1 && profile.derivation_index >= 1 && !profile.is_system_reserved
  ```
  `iyou_home` **MUST STRICTLY NEVER** query `Level 0` Anchor DIDs
  (`level == 0`, `derivation_index == 0`, or `is_system_reserved == true`)
  against `iyou_link` or any remote service.
- **Endpoint Contract:**
  ```http
  GET https://link.iyou.me/api/deck/by-did/<did>/
  Accept: application/json
  ```
  - `200 OK` example response:
    ```json
    {
      "did": "did:key:z6Mk…primary",
      "handle": "dcbyers13[1]",
      "nip05": "dcbyers13_1@iyou.me",
      "claim_signature": "a4f9...128_lowercase_hex_chars...",
      "display_name": "Dan Byers",
      "avatar_url": "https://cdn.iyou.me/avatars/a.png",
      "banner_url": null,
      "bio": "Independent systems researcher."
    }
    ```
    (`claim_signature` is a nullable 128-char lowercase hex Ed25519 signature; see §6.6.1.)
  - `404 Not Found` (unclaimed DID), non-2xx status, invalid handle payload, invalid `claim_signature`, or
    network/TLS timeout: fail closed, log at debug/warn level, and skip without mutating
    `vault.json`.
- **Verification, Overwrite Guard, Local Commit & Propagation:** When `200 OK` returns a valid claimed
  `handle`:
  1. Normalize `handle` (trim, strip leading `@`, lowercase ASCII, validate
     `^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$` and length `<= 48`) and derive
     DNS-safe `nip05` (`[\[\]]+` → `_`, trim trailing `_`, append `@iyou.me`).
  2. Enforce **fail-closed `claim_signature` verification and local overwrite
     protection** (§6.6.2): verify non-null `claim_signature` against
     `profile.did` (`did:key:z6Mk...`), and never allow an unsigned row
     (`claim_signature == null`) to overwrite an existing differing
     `profile.handle` in `vault.json`.
  3. If the persona's stored metadata changed and passed verification/overwrite
     guards, atomically write `vault.json` (staging file + `sync_all()` +
     rename).
  4. Emit the local Tauri event `profile://changed` so the `iyou_home` UI
     refreshes immediately.
  5. Broadcast `profile_sync` over Port `9001` (`wss://home.iyou.me:9001`) to
     all connected satellite tabs.

### 6.6 Self-Verifying Handle Claims (`claim_signature`), Overwrite Protection & DB Hardening (v1.3.0)

To ensure that a compromised registrar database or rogue admin cannot silently
hijack or reassign a user's sovereign `@handle` inside `iyou_home`, v1.3.0
introduces cryptographic self-verifying handle claim proofs, fail-closed
overwrite guards, and strict Postgres/admin hardening.

#### 6.6.1 Canonical Claim Payload & Ed25519 Proof (`claim_signature`)

- **Canonical UTF-8 Signing Payload:** When claiming or updating `@handle` on
  `iyou_link` (or signing a handle claim inside `iyou_home`), the user's
  enclave signs the exact canonical UTF-8 byte sequence:
  ```text
  iyou-handle-claim/v1:<did>:<normalized_handle>:<nip05>
  ```
  Example:
  ```text
  iyou-handle-claim/v1:did:key:z6Mk…primary:dcbyers13[1]:dcbyers13_1@iyou.me
  ```
- **Cryptographic Algorithm & Encoding:**
  - Keypair: the target non-L0 persona's Ed25519 key (`did:key:z6Mk...`,
    `level >= 1 && derivation_index >= 1 && !is_system_reserved`). Level 0
    Anchor keys **MUST NEVER** sign handle claim payloads.
  - Encoding: raw 64-byte Ed25519 signature encoded as **lowercase hexadecimal**
    (exact length **128 characters**, matching `^[0-9a-f]{128}$`).
- **Registrar Persistence & API Exposure (`iyou_link`):**
  - `iyou_link` persists `claim_signature` (nullable text/varchar(128)) on
    `UserLinkDeck`.
  - `iyou_link` returns `claim_signature` (`string | null`) in **both**:
    1. `GET https://link.iyou.me/api/deck/by-did/<did>/`
    2. `GET https://link.iyou.me/@<handle>` (when requested with
       `Accept: application/json`)

#### 6.6.2 Fail-Closed Verification & Local Overwrite Guard (`iyou_home`)

During `reconcile_handles_with_registrar` (`GET /api/deck/by-did/<did>/`),
`iyou_home` enforces two strict security invariants before mutating
`vault.json`:

1. **Fail-Closed Ed25519 Verification:** Whenever the registrar response
   includes a non-null `claim_signature`, `iyou_home` **MUST** decode the
   Ed25519 public key from `profile.did` (`did:key:z6Mk...`), reconstruct
   `iyou-handle-claim/v1:<profile.did>:<normalized_handle>:<derived_nip05>`,
   and verify the 64-byte signature via `did_rust`.
   - If the hex encoding is malformed, wrong length, or signature verification
     fails, `iyou_home` **MUST fail closed**: reject the registrar record, make
     zero mutations to `vault.json`, emit no `profile_sync`, and record a
     security warning.
2. **Local Overwrite Guard:** If `profile.handle` is already populated in local
   `vault.json` with a **different** value than the registrar's returned
   `handle`, `reconcile_handles_with_registrar` **MUST NOT** silently overwrite
   it with an unsigned registrar row (`claim_signature == null`).
   - Only a **cryptographically valid `claim_signature`** verified against
     `profile.did` — or an explicit user-initiated sync/edit inside
     `iyou_home` — may replace an existing local `profile.handle`.
   - An unsigned registrar row (`claim_signature == null`) may hydrate a
     previously unset local handle (`profile.handle == None`) for backward
     compatibility, but can never clobber an already-populated local handle.

#### 6.6.3 Database & Admin Hardening (`SovereignModelAdmin` & Least-Privilege Roles)

To harden `iyou_link` and satellite `UserLinkDeck` caches against credential
abuse, accidental admin edits, and destructive SQL execution (see
`docs/strategy/IMMEDIATE_INTEGRITY_EXECUTION_PLAN.md` §2.2):

1. **Read-Only Django Admin (`SovereignModelAdmin`):** `UserLinkDeck` in
   `iyou_link` (and satellite caches) **MUST** inherit from
   `SovereignModelAdmin`, enforcing:
   - `readonly_fields` protecting `user_sub`, `handle`, `nip05`,
     `claim_signature`, and `created_at`.
   - `actions = None` (disabling bulk admin actions that could bypass
     `save_model()` immutability enforcement).
2. **Least-Privilege Runtime Postgres Role:** Runtime application database
   credentials for `iyou_link` and satellites **MUST** be restricted strictly
   to DML privileges (`SELECT`, `INSERT`, `UPDATE`, `DELETE`) on application
   tables — with **no** `DROP`, `TRUNCATE`, `ALTER`, table ownership, or
   superuser privileges (`NOSUPERUSER NOCREATEDB NOCREATEROLE`). Schema
   migrations execute out-of-band under a separate migration role.

---

## 7. Cross-Satellite Synchronization Flow

### 7.1 Push Flow (`iyou_link` → `iyou_home` `:9001` → Satellites)

```mermaid
sequenceDiagram
    participant W as iyou_wun tab (delegates claim)
    participant L as iyou_link (bridge_client.js)
    participant H as iyou_home :9001 bridge
    participant V as vault.json (enclave)
    participant P as iyou_poly tab
    participant T as iyou_talk tab

    W->>L: Delegate handle claim to https://link.iyou.me
    L->>L: Enforce global uniqueness & [N] collision (e.g. dcbyers13[1])
    L->>H: SET_PROFILE_METADATA {handle:"@dcbyers13[1]", display_name, avatar_url}
    Note over L,H: Fails silently in bridge_client.js if iyou_home is offline
    H->>H: resolve profile_id (empty → active L1)
    H->>H: air-gap guard — Level 0 target? fail closed ERR_AIR_GAP_VIOLATION
    H->>H: normalize (trim, strip @, lowercase, regex ≤48) → nip05 = dcbyers13_1@iyou.me
    H->>V: atomic write (tmp file + sync_all + rename) + emit profile://changed
    H-->>L: {"type":"profile_sync","profile":{...}} (echo / ack)
    H-->>W: profile_sync → update .mesh-user-handle & cache (no reload)
    H-->>P: profile_sync → update header badge (no reload)
    H-->>T: profile_sync → update roster label (no reload)
```

### 7.2 Pull Reconciliation Flow (`iyou_home` → `iyou_link`)

```mermaid
sequenceDiagram
    participant U as iyou_home UI (Tauri)
    participant H as iyou_home Core (enclave_unlock)
    participant L as iyou_link (/api/deck/by-did/<did>/)
    participant V as vault.json (enclave)
    participant S as Connected Satellites (:9001)

    U->>H: enclave_unlock / unlocked startup
    H->>H: filter personas: level >= 1 && derivation_index >= 1 && !is_system_reserved
    Note over H: Level 0 Anchor DID is NEVER queried
    H->>L: Non-blocking GET https://link.iyou.me/api/deck/by-did/<did>/
    L-->>H: 200 OK {did, handle: "dcbyers13[1]", nip05, claim_signature}
    H->>H: normalize handle (regex ≤48) → derive nip05 = dcbyers13_1@iyou.me
    H->>H: verify Ed25519 claim_signature vs profile.did (fail closed on bad sig)
    H->>H: overwrite guard — reject unsigned row if local handle already differs
    H->>V: atomic write to vault.json (if changed & verified)
    H-->>U: emit Tauri event profile://changed
    H-->>S: broadcast profile_sync over wss://home.iyou.me:9001
```

---

## 8. Satellite Storage Semantics (`UserLinkDeck` Migration & Registrar Delegation)

Post-RFC-006, responsibilities across the federation are strictly partitioned:

- **`iyou_link` (`https://link.iyou.me`)** is the **Global Handle Registrar**:
  it owns global handle uniqueness, `[N]` collision allocation
  (`alice` → `alice[1]`), and the public `GET /api/deck/by-did/<did>/`
  resolution API.
- **`iyou_home` (`vault.json`)** is the user's **local sovereign custodian**
  and Port `9001` broadcaster.
- **`iyou_wun` and sibling satellites** act purely as **consumers and
  rendering caches**:

1. **Delegate claiming to `iyou_link`.** Handle claim and edit CTAs in
   `iyou_wun` and sibling satellites route the user to `iyou_link`
   (`https://link.iyou.me`) rather than minting satellite-local handles.
2. **Seed from the enclave.** On satellite boot, each satellite issues
   `get_profile` over `wss://home.iyou.me:9001` and upserts its local
   `UserLinkDeck` cache row keyed by the returned `did`.
3. **Follow `profile_sync`.** Every broadcast upserts the cache (`handle`,
   `display_name`, `avatar_url`, `banner_url`, `bio`, `nip05`) and dispatches
   `meshProfileSync` to re-render `.mesh-user-handle`, `.mesh-user-avatar`,
   roster labels, and profile cards without reloading.
4. **Same-origin reads only.** Satellite UI components read from their local
   cache; cross-satellite consistency is guaranteed by `iyou_link` registration
   reconciled through `iyou_home`'s Port `9001` broadcasts, never by scraping
   another origin.
5. **Fallback chain.** Unset metadata renders the existing fallbacks (raw hex,
   truncated DID) until the enclave provides values; consumer satellites never
   invent handles.

---

## 9. Active Persona Switching & Mobile Enclave Parity

### 9.1 Active Persona Switching & Session Re-anchoring

Because profile metadata is partitioned per derivation index (§4.3), switching
the active persona changes *which* metadata is canonical for open satellite
sessions:

1. User switches persona in `iyou_home` (e.g. L1 Primary → L2 burner).
2. The enclave resolves the newly active persona's metadata (burner handle,
   isolated display name, derived `nip05`).
3. The bridge broadcasts `profile_sync` with the new profile to all Port `9001`
   clients.
4. Each open satellite re-anchors its session — header badge, roster label,
   and profile card refresh — with no reload and no cross-persona data
   leakage (the L2 handle never overwrites the L1 handle and vice versa).

Switching back to L1 re-broadcasts the L1 metadata identically. A persona with
no metadata set broadcasts its base profile (`did`, `nostr_pubkey_hex`) with
metadata fields `null`.

### 9.2 Mobile Pairing & Delta Sync Parity (`iyou_mobile_swift` & `iyou_mobile_kotlin`)

Mobile pocket enclaves (`iyou_mobile_swift` on iOS and `iyou_mobile_kotlin` on
Android) maintain full RFC-006 metadata parity with `iyou_home` without
relaxing the Level 0 air-gap invariant (see `SOVEREIGN_ENCLAVE_CORE_SPEC.md`
§5.3 and §5.4):

1. **`PairingManifestV2` Persona Metadata:**
   - Each non-L0 entry in `PairingManifestV2.personas[]` (`level >= 1 &&
     derivation_index >= 1 && !is_system_reserved`) carries optional `handle`
     and `nip05` string fields alongside `profile_id`, `name`, `level`,
     `derivation_index`, `is_dependent_leaf`, and `active`.
   - **`Level 0` Exclusion:** `Level 0` Anchor personas (`derivation_index == 0`)
     **MUST NEVER** serialize `handle` or `nip05` into `PairingManifestV2` and
     MUST strip/reject them if ever encountered during manifest ingestion.
   - Receiving mobile enclaves (`iyou_mobile_swift`, `iyou_mobile_kotlin`)
     persist `handle` and `nip05` on their local L1/L2+ persona records (and
     public cold-boot `persona_cache.json`) using the identical canonical
     grammar (`^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$`, max 48 chars) and
     DNS-safe NIP-05 derivation (`[\[\]]+` → `_`, trim trailing `_`,
     `+ @iyou.me`).
2. **`import_mobile_delta` Validation & Rebroadcast:**
   - When a paired mobile companion drains its offline outbox to `iyou_home`
     via `import_mobile_delta` with updated L1 or L2+ persona `handle` /
     `nip05` fields, `iyou_home` MUST:
     1. Enforce the Level 0 air-gap guard (rejecting or dropping any metadata
        mutation targeting `level == 0`, `derivation_index == 0`, or
        `is_system_reserved == true`).
     2. Normalize and validate `handle` against
        `^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$` (max 48 chars) and always
        re-derive canonical DNS-safe `nip05` locally rather than trusting
        unvalidated client-supplied `nip05`.
     3. Atomically merge validated changes into `vault.json` and emit
        `profile://changed`.
     4. Rebroadcast `profile_sync` over Port `9001` (`wss://home.iyou.me:9001`)
        whenever the active persona's metadata changed so every connected
        desktop satellite tab updates immediately.

---

## 10. Handle Verification, Anti-Squatting & Reclamation Policy (v1.4.0)

Because `iyou_link` serves as the federation's global `@handle` uniqueness and `[N]` collision registrar while identities remain anchored permanently to sovereign DIDs (`did:key:` / `did:web:`), handle governance follows three normative principles that preserve sovereignty, resist squatting, and uphold `RFC-007 §2.3` (L1/L2 public indistinguishability).

### 10.1 No Third-Party Corporate Handle Verification

- **Prohibition on third-party global verification:** The registrar (`iyou_link`) **MUST NOT** mint global "verified handle" status based solely on matching usernames on third-party corporate social networks (e.g., Pinterest, X, Reddit). Outsourcing handle authority to external platforms introduces corporate dependency, breaks under external API/policy changes, and creates cross-platform impersonation vectors when unrelated people share the same username across different networks.
- **Per-link Proof-of-Authority (POA) + Trust Lens:** Instead of global corporate verification badges, authenticity is established through two sovereign layers:
  1. **Per-link Proof-of-Authority (POA) on `iyou_link`:** Individual links and claims on a Link Deck are verified independently via verified OIDC email claims (`LinkedEmail` / `EmailOwnershipCredential`), personal domain `rel="me"` reciprocity, and per-account social bio challenge proofs.
  2. **Interpersonal certainty via Trust Lens (`RFC-007 §7`):** Human-chosen local petnames and signed pairwise Selective Disclosure Cards (`Inner Circle · 0` and `Trusted Alliance · 0.5`) give users cryptographic certainty about who they are interacting with—regardless of `@handle` collisions or external platforms.

### 10.2 Unlinkable Anti-Squatting Controls (Future / Post-Beta)

- **Never gate bare `@handles` to `L1` only:** Restricting bare `@handles` exclusively to `L1 Primary` personas is strictly prohibited. Doing so would violate `RFC-007 §2.3` (leaking `L1` vs. `L2` status publicly to every directory consumer) and fails to deter Sybil attacks because an adversary can generate unbounded fresh root seeds (each with its own `L1` key).
- **Staged claim-layer defenses preserving L1/L2 unlinkability:** Anti-squatting controls operate purely at the handle-claim layer without linking personas to a single root identity:
  1. **Beta:** Stateless Airlock gate controlling federation entry.
  2. **Public Launch:** Lightweight client-side Proof-of-Work (PoW) challenge per bare `@handle` claim to throttle automated bulk registration, paired with **90-day dormancy recycling**—completely empty, inactive bare `@handles` slide non-destructively to the next available `[N]` slot (e.g., `@handle` → `@handle[1]`) while preserving the holder's DID and deck.
  3. **Scale North Star:** Cryptographic **blind-signature claim tickets** issued by `iyou_idp`, enforcing a fixed per-human bare-handle claim budget while mathematically preventing `iyou_idp` and `iyou_link` from linking which human claimed which `@handle`.

### 10.3 Non-Destructive `[N]` Slot-Swap Reclamation (Steward / `iyou_poly` Governance)

- **Atomic slot-swap resolution (`@handle` ↔ `@handle[1]`):** Because identities are anchored permanently to DIDs and handles natively support `[N]` collision discriminators (`§6.1`), legitimate handle disputes (e.g., long-standing personal handles, impersonation of public figures, or bad-faith squatting) resolve via a **non-destructive atomic slot swap** (e.g., reassigning the squatted bare `@handle` to `@handle[1]` and granting `@handle` to the prevailing claimant). The prior claimant's DID, posts, cryptographic signatures, and social graph remain intact without account deletion or censorship.
- **Governance arbitration path:** Reclamation arbitration transitions progressively from **Genesis Steward** adjudication during early beta to delegated **Steward Web of Trust** quorum review and formal **`iyou_poly`** governance dockets. Handle reclamation **MUST NEVER** be routed through `iyou_safe`, which remains strictly scoped to public safety and distress beacons.

---

## 11. Acceptance Criteria & Test Matrix

### 11.1 Acceptance Criteria

- **AC-1 (Air-gap rejection):** `SET_PROFILE_METADATA` targeting
  `profile_id = "anchor"` (or any `level == 0` / `derivation_index == 0` /
  `is_system_reserved` profile) returns `ERR_AIR_GAP_VIOLATION` and writes
  nothing to `vault.json`.
- **AC-2 (Default routing):** an empty `profile_id` routes to the active
  Level 1 Public Persona and persists the metadata there.
- **AC-3 (Partial-update preservation):** submitting only `display_name`
  leaves `handle`, `avatar_url`, `banner_url`, `bio`, and existing `nip05`
  untouched.
- **AC-4 (Backward compatibility):** a pre-RFC-006 `vault.json` (profiles
  without the new keys) loads cleanly — no deserialization error, no field
  loss — and reserializes byte-identically.
- **AC-5 (Canonical handle normalization & `[N]` collision grammar):**
  `"@DCByers13"` and `"  dcbyers13  "` normalize to `"dcbyers13"`;
  `"@DCByers13[1]"` and `"  alice[42] "` normalize to `"dcbyers13[1]"` and
  `"alice[42]"`; invalid patterns (`"a"`, `"has space"`, `"alice[0]"`,
  `"alice[01]"`, `"a".repeat(33)`, or any handle exceeding 48 chars) are
  rejected with `ERR_INVALID_HANDLE`.
- **AC-6 (DNS-safe canonical NIP-05 derivation):** after any successful
  metadata update with a valid handle, `nip05` is derived by replacing bracket
  runs `[\[\]]+` with `_`, trimming trailing `_`, and appending `@iyou.me`:
  `dcbyers13` → `dcbyers13@iyou.me`; `dcbyers13[1]` → `dcbyers13_1@iyou.me`.
- **AC-7 (Atomic persistence):** a simulated crash mid-write leaves the
  previous `vault.json` intact (staging file + `sync_all()` + rename contract).
- **AC-8 (Broadcast):** a successful `SET_PROFILE_METADATA`, pull
  reconciliation update, active-persona switch, or active-persona
  `import_mobile_delta` emits `profile_sync` to every connected Port `9001`
  client.
- **AC-9 (Satellite cache semantics & claim delegation):** `iyou_wun` and
  sibling satellites upsert their `UserLinkDeck` cache row from
  `get_profile`/`profile_sync`, re-render without reload, and delegate handle
  claiming to `iyou_link`.
- **AC-10 (Persona isolation):** writing metadata to a Level 2+ burner never
  mutates Level 1 fields and vice versa.
- **AC-11 (`iyou_link` silent push failure):** when `iyou_home` `:9001` is
  offline or locked during a handle claim in `iyou_link`, `bridge_client.js`
  fails silently without aborting the claim.
- **AC-12 (Non-blocking `by-did` pull & L0 exclusion):** on `enclave_unlock` or
  unlocked startup, `iyou_home` queries
  `GET https://link.iyou.me/api/deck/by-did/<did>/` asynchronously ONLY for
  `level >= 1 && derivation_index >= 1 && !is_system_reserved` (never L0),
  updates `vault.json`, emits `profile://changed`, and broadcasts
  `profile_sync`.
- **AC-13 (Mobile pairing & delta sync parity):** `PairingManifestV2` carries
  optional `personas[].handle` and `personas[].nip05` strictly for non-L0
  personas; `import_mobile_delta` validates L1/L2+ handles, re-derives
  DNS-safe `nip05`, enforces the L0 air-gap, and rebroadcasts `profile_sync`.
- **AC-14 (Self-verifying `claim_signature` proof):** `iyou_link` persists
  128-char lowercase hex Ed25519 `claim_signature` over
  `iyou-handle-claim/v1:<did>:<normalized_handle>:<nip05>` on `UserLinkDeck`
  and exposes `claim_signature` (nullable) on both `GET /api/deck/by-did/<did>/`
  and `GET /@<handle>` (`Accept: application/json`).
- **AC-15 (Fail-closed verification & overwrite guard):** When
  `reconcile_handles_with_registrar` receives a non-null `claim_signature`, an
  invalid Ed25519 signature against `profile.did` fails closed with zero vault
  mutation. When local `profile.handle` is already set to a different value,
  an unsigned row (`claim_signature == null`) MUST NOT overwrite it; only a
  valid `claim_signature` or explicit user-initiated edit inside `iyou_home`
  may replace it.
- **AC-16 (DB & admin hardening):** `UserLinkDeck` inherits
  `SovereignModelAdmin` (`readonly_fields` on `user_sub`, `handle`, `nip05`,
  `claim_signature`, `created_at`; `actions = None`), and runtime Postgres
  roles hold only `SELECT, INSERT, UPDATE, DELETE` (no `DROP`, `TRUNCATE`,
  `ALTER`, or superuser privileges).
- **AC-17 (Sovereign handle governance & L1/L2 parity):** `iyou_link` never
  mints global verified-handle status from third-party corporate usernames
  (relying on per-link POA + Trust Lens), permits both `L1` and `L2` DIDs to
  claim bare `@handles` without leaking `L1`/`L2` status (`RFC-007 §2.3`), and
  executes any governed handle reclamation non-destructively via atomic `[N]`
  slot swap (`@handle` ↔ `@handle[1]`) under Steward / `iyou_poly` governance
  (never `iyou_safe`).

### 11.2 Test Matrix

| # | Test | Scenario | Expected Result | Gate |
|---|---|---|---|---|
| T-1 | L0 write rejection | `SET_PROFILE_METADATA, profile_id:"anchor"` | `ERR_AIR_GAP_VIOLATION`, no write, L0 vault bytes unchanged | AC-1 |
| T-2 | Default L1 routing | empty `profile_id`, valid handle | metadata persisted on active L1; `get_profile` returns it | AC-2 |
| T-3 | Partial update | only `display_name` submitted | other fields preserve prior values | AC-3 |
| T-4 | Legacy vault load | pre-RFC-006 `vault.json` fixture | deserializes cleanly; profiles' new fields `None` | AC-4 |
| T-5 | Handle normalization & `[N]` grammar | `"@DCByers13"`, `" dcbyers13[1] "`, `"alice[0]"`, 49-char handle | valid variants → `"dcbyers13"`, `"dcbyers13[1]"`; invalid → `ERR_INVALID_HANDLE` | AC-5 |
| T-6 | DNS-safe NIP-05 derivation | handles `dcbyers13` and `dcbyers13[1]` | `nip05 == "dcbyers13@iyou.me"` and `"dcbyers13_1@iyou.me"` | AC-6 |
| T-7 | Atomic write | crash injected at rename boundary | prior `vault.json` remains valid | AC-7 |
| T-8 | Broadcast fan-out | 2 satellite tabs connected | both tabs receive `profile_sync`; requester gets echo | AC-8 |
| T-9 | Cache upsert & delegation | satellite receives `profile_sync` | `UserLinkDeck` row keyed by `did` upserted; UI re-renders; claim routes to `iyou_link` | AC-9 |
| T-10 | Persona isolation | write L2 burner; read L1 | L1 metadata unchanged; both broadcast independently | AC-10 |
| T-11 | `iyou_link` offline push | claim handle in `iyou_link` with `:9001` down | claim succeeds in `iyou_link`; `bridge_client.js` fails silently | AC-11 |
| T-12 | `by-did` pull & L0 guard | `enclave_unlock` with L0, L1, L2 personas | HTTP `GET /api/deck/by-did/<did>/` issued only for L1/L2 (never L0); updates `vault.json`, emits `profile://changed`, broadcasts `profile_sync` | AC-12 |
| T-13 | Mobile pairing & delta sync | `PairingManifestV2` export + `import_mobile_delta` with L2 handle `dcbyers13[1]` | L0 omitted from manifest; L2 handle validated, `nip05 == "dcbyers13_1@iyou.me"`, `profile_sync` rebroadcast | AC-13 |
| T-14 | Signed handle claim proof | Ed25519 sign `iyou-handle-claim/v1:<did>:<handle>:<nip05>` | `iyou_link` persists 128-hex `claim_signature` and returns it on `/api/deck/by-did/<did>/` and `/@<handle>` JSON | AC-14 |
| T-15 | Fail-closed sig & overwrite guard | Tampered `claim_signature`; unsigned row vs existing local handle | Invalid sig rejected (no write); unsigned row does not clobber existing local handle; valid signed row replaces it | AC-15 |
| T-16 | Admin & DB privilege audit | Django admin edit attempt on `UserLinkDeck`; runtime DB `DROP`/`TRUNCATE`/`ALTER` test | Admin rejects mutation (`readonly_fields`, `actions = None`); Postgres denies DDL/superuser commands | AC-16 |

---

## 12. Open Questions

1. **Multi-device conflict.** Two devices mutate the same profile metadata in
   the same second; last-writer-wins is the default. Should the enclave emit an
   event-sourced revision per device (`device_id` from `pairing.json`) before
   shipping?
2. **NIP-05 `.well-known/nostr.json` serving.** Global handle uniqueness is now
   anchored in `iyou_link` (`https://link.iyou.me`) and DNS-safe NIP-05 strings
   (`dcbyers13@iyou.me`, `dcbyers13_1@iyou.me`) are derived locally. Confirm
   deployment rollout of the `https://iyou.me/.well-known/nostr.json` resolver
   backed by `iyou_link`'s registry table.
3. **Avatar upload UX.** The enclave references Blossom URLs but does not host
   avatar bytes. Should `SET_PROFILE_METADATA` accept raw blob bytes for a
   nested PUT to the local `:9002` store, or remain URL-only?
4. **Burner auto-handles.** Should L2+ burners auto-generate ephemeral handles
   (`quiet_otter_12`) at derivation time to avoid `null`-handle states in
   satellite rosters?

---

## 13. Document History

- **2026-09-18 (v1.0.0):** Initial RFC. Enclave-authority model for universal
  profile metadata (handle, display name, avatar, banner, bio, NIP-05);
  additive `Profile` schema evolution; `SET_PROFILE_METADATA` /
  `profile_sync` wire contracts; Level 0 air-gap enforcement; persona
  partitioning and active-persona re-anchoring; satellite `UserLinkDeck`
  cache migration; acceptance criteria and test matrix.
- **2026-09-19 (v1.1.0):** Promoted from Draft to **Implemented** (commit
  `b07f28b`) for release v0.2.2; status header updated.
- **2026-12-01 (v1.2.0):** Reconciled canonical architecture across the
  federation (`iyou_home v0.2.13+`): codified `iyou_link` as Global Handle
  Registrar (`alice` → `alice[1]`), `iyou_home` as local sovereign custodian
  and `:9001` broadcaster, and `iyou_wun` as consumer/delegator; standardized
  handle regex `^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$` (lowercase ASCII, max 48
  chars) and DNS-safe NIP-05 derivation (`dcbyers13[1]` → `dcbyers13_1@iyou.me`);
  added two-way push/pull reconciliation wire contracts (§6.5, §7.2) with strict
  Level 0 exclusion; added mobile `PairingManifestV2` & `import_mobile_delta`
  parity (§9.2).
- **2026-12-01 (v1.3.0):** Added self-verifying Ed25519 handle claim proofs
  (`claim_signature` over `iyou-handle-claim/v1:<did>:<normalized_handle>:<nip05>`,
  128-char lowercase hex, exposed on `/api/deck/by-did/<did>/` and `/@<handle>`
  JSON), fail-closed signature verification and local handle overwrite guard in
  `iyou_home`'s `reconcile_handles_with_registrar`, and `SovereignModelAdmin` /
  least-privilege DML-only Postgres role hardening (§6.6, AC-14–AC-16).
- **2026-12-07 (v1.4.0):** Codified **§10 Handle Verification, Anti-Squatting &
  Reclamation Policy** (no third-party corporate handle verification; per-link
  POA + Trust Lens; unlinkable staged anti-squatting preserving `RFC-007 §2.3`
  L1/L2 indistinguishability via Airlock → PoW + 90-day dormancy recycling →
  blind-signature `iyou_idp` claim tickets; non-destructive `[N]` atomic
  slot-swap reclamation under Steward / `iyou_poly` governance, never
  `iyou_safe`; AC-17).
