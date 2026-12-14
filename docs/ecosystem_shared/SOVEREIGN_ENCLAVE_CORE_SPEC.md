# Sovereign Enclave Contract Specification (`OMNI-ENCLAVE-SPEC-V1`)

**Specification Identifier:** `OMNI-ENCLAVE-SPEC-V1`  
**Hub:** `omni_social`  
**Status:** Living Canonical Standard  
**Published:** 2026-11-21  
**Target Implementers:** `iyou_home` (Workstation/Desktop Enclave), `iyou_mobile_swift` (iOS Pocket Enclave), `iyou_mobile_kotlin` (Android Pocket Enclave), `did_rust`, `iyou_idp`  

---

## Abstract

This specification codifies the universal architectural, cryptographic, anti-coercion, and user experience invariants shared across the three native sovereign enclave clients of the `iyou_` ecosystem: `iyou_home` (Tauri/Rust desktop), `iyou_mobile_swift` (Swift/SwiftUI iOS), and `iyou_mobile_kotlin` (Kotlin/Compose Android). 

The primary mission of a sovereign enclave is zero-custody hardware root seed protection, deterministic Project Zero persona derivation, out-of-band cryptographic challenge authorization, selective-disclosure peer contact management, and seamless companion device pairing. This standard establishes strict functional boundaries between universal pocket capabilities (Tier A) and workstation node extensions (Tier B), bans custom cryptographic implementations, enforces physical anti-coercion gates, and standardizes cross-device synchronization.

---

## 1. Enclave Role & Scope Boundary (Pocket Enclave vs. Workstation Enclave)

### 1.1 The Universal Sovereign Enclave Mission
Across all device categories—from high-performance desktop workstations to mobile pocket companions—every enclave client shares an immutable primary responsibility:
1. **Hardware-Backed Root Seed Custody:** Generate and hold a 32-byte cryptographically secure random root seed sealed within platform hardware keystores (Apple Secure Enclave / Keychain, Android Keystore / StrongBox, Windows Hello / DPAPI, macOS Keychain, Linux Secret Service).
2. **Deterministic Persona Derivation:** Derive hierarchical W3C DIDs (`did:key:z6Mk...`) and Nostr keypairs strictly from the root seed via canonical `did_rust` logic.
3. **Out-of-Band (OOB) Challenge Verification:** Provide a trusted system authorization UI for verifying and signing authentication challenges (`iyouauth://sign?challenge=...&origin=...`, `/auth/mobile-verify/`, and loopback `:9001` assertions) without exposing raw private keys to web applications or satellites.
4. **Selective-Disclosure Contact Management:** Maintain an encrypted local peer contact database (`contacts.json`) with graduated trust tiers (`Level0`, `Level0_5`, `Level1`) and cryptographic attestation cards.
5. **Device-to-Device Companion Pairing:** Enable secure, end-to-end encrypted transfer of the sovereign identity graph between desktop and mobile devices (`iyouhome://pair`).

### 1.2 Tier A (Universal Enclave Core) vs. Tier B (Workstation Node Extensions)
To prevent architectural bloat on resource-constrained mobile hardware while preserving full sovereign node capabilities on desktop workstations, enclave responsibilities are partitioned into two tiers:

```
┌────────────────────────────────────────────────────────────────────────┐
│              TIER A: UNIVERSAL ENCLAVE CORE (Mandatory)                │
│       [iyou_home (Desktop)  │  iyou_mobile_swift  │  iyou_mobile_kotlin]│
├────────────────────────────────────────────────────────────────────────┤
│ • Hardware Keystore & Secure Buffer Management                         │
│ • Deterministic did_rust Persona Derivation (Ed25519 & secp256k1)      │
│ • Project Zero Level 0 Anchor Air-Gap Enforcement                      │
│ • Dynamic Multi-L2 Contextual Burner Personas                          │
│ • Three-Mode Anti-Coercion Unlock Gates (Biometric / Passphrase / 2FA) │
│ • In-Memory Session Manager & Configurable Auto-Lock Grace Windows     │
│ • Out-of-Band Auth Verification (Deep Links & QR Handshakes)           │
│ • Graduated Contact Enclave (contacts.json, Levels 0/0.5/1, Kind 9113) │
│ • Dual-Mode Companion Pairing Client (Nostr Relay Kind 24133 + QR)    │
│ • Passphrase-Wrapped Vault Backup & Migration (.iyoubackup)            │
│ • Accessible "Simple Mode" Interface Toggle                            │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────┴────────────────────────────────────┐
│              TIER B: WORKSTATION NODE EXTENSIONS (Optional)            │
│                       [iyou_home Desktop Only]                         │
├────────────────────────────────────────────────────────────────────────┤
│ • Loopback Web Bridge (127.0.0.1:9001 RPC & SEC-004 Fallback Verifier) │
│ • Local Blossom Media Vault Server (127.0.0.1:9002 BUD-01 Blob Store)  │
│ • Local Embedded Nostr Relay Server (127.0.0.1:9003 Ephemeral Cache)   │
│ • Local XMPP Background Daemon (127.0.0.1:5222 MAM Message Hub)        │
│ • Dependent Identity Provisioning (m/iyou/dependent/<index> Parent Hub)│
└────────────────────────────────────────────────────────────────────────┘
```

#### Tier A Requirements (Universal)
All three enclaves (`iyou_home`, `iyou_mobile_swift`, `iyou_mobile_kotlin`) **MUST** implement the complete Tier A specification. No mobile client may omit contact management, unlock gates, selective disclosure, or pairing.

#### Tier B Requirements (Desktop-Exclusive)
Tier B services represent heavyweight background infrastructure suitable for desktop nodes with continuous power and wired/high-bandwidth network connectivity. Mobile enclaves **MUST NOT** run local Blossom, loopback HTTP/WebSocket, or Nostr relay servers.

1. **Read-Only Caches vs. Fail-Closed Private-Key Operations:** While `iyou_home` is locked (`enclave_locked = true`), Tier B read-only infrastructure endpoints (`:9002` local Blossom media cache, `:9003` local Nostr read cache, and pre-gate `ping` / `RESOLVE_PEER_ALIASES` lookups) may remain responsive so satellite web apps do not lose cached media thumbnails or avatar assets. Conversely, all private-key and high-stakes endpoints (`:9001` `OMNI_SIGN_REQUEST`, `POLY_CREDENTIAL_REQUEST`, `sign`, `sign_event`, `reveal_master_seed`, `create_vault_backup`, `pair_begin`, `pair_seal_seed_for_device`, `generate_disclosure_card`) **MUST** fail closed with `ERR_ENCLAVE_LOCKED`.
2. **Dependent Identity Provisioning (`m/iyou/dependent/<index>` Parent Hub):** When `iyou_home` provisions a child/dependent handset or tablet under `RFC-005`, it generates a delegated leaf identity with `is_dependent_leaf: true`. The child enclave operates strictly using its leaf keypair and never receives the parent `root_seed`.

### 1.3 UI Parity & Clean Cockpit Invariant
Workstation node extensions in `iyou_home` must never compromise the visual clarity and focus of the primary enclave interface:
1. **Zero Daemon Clutter:** Daemons (bridge `:9001`, blossom `:9002`, relay `:9003`, xmpp `:5222`) must run as background support processes and be relegated strictly to a secondary "Workstation Node" / "Developer Tools" pane. They must not appear on the main identity screen.
2. **Visual Parity:** All three enclaves must present a unified visual language:
   - Clear lock/unlock posture indicator (amber/red pulse dot for locked; emerald pulse dot for unlocked).
   - Human-friendly persona cards displaying custom user labels alongside truncated DIDs.
   - Distinctive tier badges: `Level 0` (Anchor), `Level 1` (Public Primary), `Level 2+` (Contextual Burners).
   - Instant quick actions: **Scan QR**, **My Contact QR**, **Pair Device**, and **Lock Now**.
3. **Simple Mode Mandate:** Every enclave client **MUST** provide an optional **Simple Mode** toggle in settings. When enabled, technical details (hexadecimal keys, derivation paths, JSON payloads, and network URLs) are hidden. The interface adapts to high-legibility cards with plain-English prompts ("Show My Card", "Scan Friend's Code", "Lock Safe") designed for non-technical users, elders, and young family members.

---

## 2. Cryptographic Continuity & Zero Custom Crypto (`SEC-003`)

### 2.1 Pinned `did_rust` Anchor Invariant
To prevent cross-platform divergence, signature incompatibilities, or implementation bugs, all enclave clients **MUST** anchor their cryptographic operations to the identical, pinned canonical commit of `did_rust`:
- **Canonical Pinned Commit:** `1a7034a0965d53eeced6d1b1ff384de587ac9e0c`
- **Native Delivery Channels:**
  - **iOS (`iyou_mobile_swift`):** Native C/Rust FFI compiled into `DidRust.xcframework` with architecture slices for `ios-arm64`, `ios-arm64-simulator`, and `macos-x86_64`.
  - **Android (`iyou_mobile_kotlin`):** UniFFI JNI dynamic libraries (`libdid_rust_uniffi.so`) targeting `arm64-v8a`, `armeabi-v7a`, and `x86_64`.
  - **Desktop (`iyou_home`):** Direct Cargo workspace dependency linking `did_rust` into the Tauri Rust application core.

### 2.2 Deterministic Project Zero Derivation Parity
Enclaves derive all cryptographic keypairs from a single 32-byte master root seed using deterministic single-round SHA-256 derivation:

1. **W3C DID Keypair (Ed25519 `did:key:z6Mk...`):**
   $$\text{sub\_seed}_i = \text{SHA-256}(\text{root\_seed} \parallel \text{LE32}(i))$$
   Where $i$ is the 32-bit unsigned integer `derivation_index` encoded in Little-Endian byte order. The resulting 32-byte digest is the raw Ed25519 secret key, formatted into multicodec `0xed01` base58btc `did:key:z6Mk...`.
2. **Nostr Social Keypair (BIP-340 secp256k1 `npub...` / `nsec...`):**
   $$\text{nostr\_seed}_i = \text{SHA-256}(b\text{"secp256k1-nostr"} \parallel \text{root\_seed} \parallel \text{LE32}(i))$$
   The resulting 32-byte digest is clamped into a valid secp256k1 scalar in $[1, n-1]$, yielding a BIP-340 32-byte x-only public key (`npub`) and secret scalar (`nsec`).

### 2.3 Strict Zero-Custom-Crypto Rule
Under no circumstances may Swift, Kotlin, or TypeScript/React code implement cryptographic algorithms:
- **PROHIBITED:** Hand-rolled Ed25519, X25519, secp256k1, Schnorr, SHA-256, HMAC, HKDF, or Argon2id implementations.
- **PROHIBITED:** Custom JSON Canonicalization Scheme (RFC 8785) implementations in application code.
- **PROHIBITED:** Third-party unvetted cryptographic npm, CocoaPods, or Gradle packages.
- **MANDATED:** All key derivation, signing, verification, HKDF key expansion, Argon2id memory-hard key stretching, and AES-256-GCM authenticated encryption/decryption **MUST** execute strictly inside `did_rust` / `did_rust_uniffi`.

---

## 3. Project Zero Air-Gap & Selective Disclosure Invariants

### 3.1 Level 0 Root Anchor (`derivation_index = 0`) Air-Gap
The Level 0 Root Anchor persona represents the foundational sovereign identity and root of trust:
1. **Excluded from Routine Operations:** Level 0 **MUST NEVER** be included in standard persona selection pickers, web bridge signing dialogues, out-of-band OIDC challenges, or social publishing lists.
2. **Bridge Isolation:** The desktop bridge (`127.0.0.1:9001`) and mobile challenge handlers **MUST FAIL CLOSED** with `ERR_ANCHOR_AIRGAPPED` / `ERR_AIR_GAP_VIOLATION` if a satellite requests an assertion or signature from `derivation_index = 0`.
3. **Permitted Ceremonies:** Level 0 key material is accessible exclusively during two freshly authenticated, intentional ceremonies:
   - Signing a Level 0 ("Inner Circle") Selective Disclosure Attestation Card.
   - Performing an encrypted vault backup, restore, or device-to-device migration.

### 3.2 Level 1 Primary & Dynamic Multi-L2 Contextual Burners
- **Level 1 Primary (`derivation_index = 1`):** The primary daily public persona. Used for standard ecosystem single sign-on (SSO), profile publishing, and general Nostr communication.
- **Dynamic Multi-L2 Burners (`derivation_index >= 2`):** Enclaves must support dynamic generation of an unlimited number of contextual burner personas. Each L2 burner tracks:
  - `derivation_index`: Strict monotonic integer.
  - `profile_name`: User-defined label (e.g., "Work / Freelance", "Gaming Guild", "Classified").
  - `did_key`: Deterministically derived `did:key:z6Mk...`.
  - `nostr_pubkey_hex`: Associated Nostr identity.
  - `active`: Boolean activation status.
  Enclaves must never constrain the user to a single hardcoded L2 slot.

### 3.3 Graduated Contact Enclave (`contacts.json`)
Peer relationships are managed locally in `contacts.json` under an atomic, schema-validated envelope:

```json
{
  "contacts": [
    {
      "peer_id": "did:key:z6MkujsSdMm1j7QqUNaZo8U8kkcJNfFNikUQYJzmZX4wwgND",
      "display_name": "Alice Armstrong",
      "trust_level": "Level0_5",
      "disclosed_aliases": [
        "did:key:z6MkrKVmy9v6AmBquLbgUmwtWDNNTFj489bH63r6iP6mG48R"
      ],
      "attestation_receipt": "ey...",
      "nostr_pubkey_hex": "e8a1f2c4b69d801247a3e5c9b7d8f1e2a3b4c5d6e7f8091a2b3c4d5e6f7a8b9c",
      "is_mutual": true,
      "revoked_at": null,
      "created_at": 1763712000,
      "updated_at": 1763712000
    }
  ]
}
```

#### Trust Tier Semantics
1. **Level 1 ("Peer"):** Basic reciprocal contact established via one-tap QR exchange (`iyoucontact://add?did=...&name=...&pubkey=...`). Discloses only the public Level 1 identity. No sub-personas or anchor keys are revealed.
2. **Level 0.5 ("Trusted Alliance"):** Established via a signed W3C Verifiable Presentation (Disclosure Card) signed by Level 1 (`derivation_index = 1`). Discloses specified Level 2 contextual personas. **Level 0.5 must NEVER disclose the Level 0 Root Anchor.**
3. **Level 0 ("Inner Circle"):** Established via a biometric/passphrase-authenticated high-stakes ceremony. Signed by the Level 0 Anchor (`derivation_index = 0`). Discloses the sovereign anchor DID and associated persona tree to verified immediate family members or trusted partners.
4. **Attestation Revocation (Nostr Kind 9113):** Enclaves can emit and ingest signed revocation frames (`kind: 9113`) referencing the disclosure receipt ID. Upon receipt, the enclave sets `revoked_at = unix_timestamp()` and immediately severs trust.

---

## 4. Anti-Coercion Local Lock & Backend Enforcement Invariants

### 4.1 Three Mandatory Local Unlock Gate Modes
Enclaves must protect against both convenience attacks (casual theft) and compelled-coercion attacks (border control, legal search, or physical duress):

| Mode Identifier | UI Display Name | Primary Authentication | Anti-Coercion Properties |
|:---|:---|:---|:---|
| `biometric_only` | Touch ID / Face ID / Biometric | Hardware Biometrics | **Convenience default.** High security against device theft; vulnerable to compelled biometric presentation. |
| `passphrase_only` | PIN / Passphrase Only | Memorized Secret (≥ 6 chars) | **Anti-coercion gate.** Hardware biometrics are explicitly disabled. The seed is encrypted via Argon2id/HKDF-SHA256 + AES-256-GCM. An adversary cannot unlock the device by holding it to the owner's face or forcing a finger scan. |
| `biometric_plus_passphrase` | Biometric + PIN (2FA) | Biometrics + Secret | **High-assurance 2-Factor.** Requires biometric verification first, followed immediately by manual PIN entry. |

#### Key Derivation for Local Gate Wrapping
When in `passphrase_only` or `biometric_plus_passphrase` mode, the local passphrase/PIN wrapping pipeline is standardized across all three enclave clients inside `did_rust` / `did_rust_uniffi`:
- **Salt:** 16 bytes OS CSPRNG.
- **Memory-Hard KDF:** `Argon2id` (`m_cost = 65536` [64 MiB], `t_cost = 3`, `p_cost = 1`, 32-byte output).
- **Domain Expansion:** `HKDF-SHA256` with `info = b"iyou-mobile/local-gate/v1"`.
- **AEAD Cipher:** `AES-256-GCM` with 12-byte random nonce and AAD bound to `b"iyou-mobile/local-gate/v1"`.
- **Envelope Versioning (`ver: 2` with `ver: 1` Compatibility):**
  - Canonical `ver: 2` envelope structure:
    ```json
    {
      "ver": 2,
      "kdf": "argon2id",
      "params": {
        "m_cost": 65536,
        "t_cost": 3,
        "p_cost": 1
      },
      "salt_hex": "<32_hex_chars>",
      "nonce_hex": "<24_hex_chars>",
      "ciphertext_b64": "...",
      "tag_b64": "..."
    }
    ```
  - **Backward Compatibility:** Enclave clients **MUST** continue to accept and unwrap legacy `ver: 1` envelopes (HKDF-only derivation directly on passphrase). Upon the next successful unlock, PIN modification, or enclave re-seal, clients automatically upgrade the stored envelope to `ver: 2` Argon2id.
- The wrapped JSON ciphertext envelope is stored in the platform keychain or local file store; the raw seed is never stored in plain text.

### 4.2 True Backend Lock Enforcement (Zero Cosmetic Overlays)
Lock enforcement **MUST** exist in the native Rust core / cryptographic session actor, not merely as a frontend UI view controller:
1. **Locked by Default:** Upon process launch, the cryptographic core initializes in the `enclave_locked = true` state.
2. **Fail-Closed Private-Key Pipeline:** When locked, all signing functions, bridge RPC endpoints, and challenge resolvers immediately reject requests with `ERR_ENCLAVE_LOCKED`. Specifically, on `iyou_home`, `:9001` (`OMNI_SIGN_REQUEST`, `POLY_CREDENTIAL_REQUEST`, `sign`, `sign_event`, `reveal_master_seed`, `create_vault_backup`, `pair_begin`, `pair_seal_seed_for_device`, `generate_disclosure_card`) **MUST** fail closed.
3. **Read-Only Tier B Cache Exception:** Tier B read-only infrastructure endpoints (`:9002` local Blossom media cache, `:9003` local Nostr read cache, and pre-gate `ping` / `RESOLVE_PEER_ALIASES` lookups) may remain responsive while locked so satellite web apps do not lose cached media thumbnails or identity avatars.
4. **Memory Zeroization:** When transitioning to the locked state, the in-memory master root seed buffer (`SecureSeedBuffer`) must be immediately overwritten with zeroes and deallocated.
5. **No UI Bypass:** Dismissing a modal or injecting navigation routes cannot bypass the lock; cryptographic operations fail unconditionally until an explicit unlock ceremony succeeds.

#### Cold-Boot Public Metadata Split & Single-Prompt Hygiene
To achieve instant, responsive launch without exposing private key material or degrading user experience:
1. **Public Persona Cache (`persona_cache.json`):** Enclaves maintain a separate, unencrypted public metadata cache storing non-sensitive persona attributes:
   ```json
   {
     "cached_personas": [
       {
         "profile_id": "default-persona",
         "name": "David Byers",
         "level": 1,
         "derivation_index": 1,
         "did_key": "did:key:z6MkujsSdMm1j7QqUNaZo8U8kkcJNfFNikUQYJzmZX4wwgND",
         "nostr_pubkey_hex": "e8a1f2c4b69d801247a3e5c9b7d8f1e2a3b4c5d6e7f8091a2b3c4d5e6f7a8b9c",
         "is_dependent_leaf": false,
         "active": true
       }
     ]
   }
   ```
2. **Zero Private Key Material:** `persona_cache.json` contains strictly public handles and public keys. No seeds, private keys, or decrypted contact notes are stored here.
3. **Instant Cold-Boot Rendering:** On cold boot (`enclave_locked = true`), all three apps render cached persona badges, level tags, and public DID/npub pills immediately without unsealing the root seed or presenting an involuntary biometric challenge.
4. **Single-Prompt Hygiene:** When the user explicitly requests an action requiring enclave unsealing, unlocking executes at most **one** hardware biometric dialog (`LAContext.evaluatePolicy` on iOS, `BiometricPrompt.authenticate` on Android, or Windows Hello / Keychain prompt on desktop). Consecutive or stacked biometric prompts are strictly forbidden.

### 4.3 Grace Window & High-Stakes Re-Authentication
- **Grace Window Durations:** Users may configure an auto-lock inactivity timer:
  - Mobile: `immediate` (`0m`), `5m`, or `15m`.
  - Desktop: Configurable inactivity threshold (default `15m`).
- **Immediate Background Lock:** Transitioning to application background (`scenePhase == .background` on iOS, `onStop` on Android, or OS screen lock on desktop) wipes the in-memory seed and resets the session when `grace_window == immediate`.
- **High-Stakes Actions (Unconditional Re-Auth):** Regardless of an unexpired grace window, the following high-stakes actions **MUST ALWAYS** prompt for immediate, fresh biometric/PIN authentication:
  1. Viewing or revealing the raw 32-byte seed or mnemonic recovery phrase.
  2. Generating an encrypted `.iyoubackup` export.
  3. Modifying the local unlock mode setting (e.g. switching between biometric and passphrase).
  4. Signing a Level 0 ("Inner Circle") Selective Disclosure Card.
  5. Authorizing a companion device pairing handshake (`iyouhome://pair`).

---

## 5. Dual-Mode Pairing (`PairingManifestV2`) & Asynchronous Home Sync

### 5.1 Dual-Mode Pairing Wire Protocol
To pair a mobile pocket enclave with an `iyou_home` desktop vault, the clients support both an online encrypted signaling channel and an air-gapped optical channel:

```
  DESKTOP ENCLAVE (iyou_home)                     MOBILE ENCLAVE (iyou_mobile)
  ──────────────────────────                     ────────────────────────────
              │                                               │
              │ ── 1. Generates ephemeral X25519 keypair ──── │
              │    (frame_id, nonce_12, 6-char verify_code)   │
              │                                               │
              │ ── 2. Displays QR Code (iyouhome://pair) ───> │
              │       [or publishes kind: 24133 to relay]     │ (Mobile scans QR)
              │                                               │
              │ <── 3. Responds with Mobile X25519 Pub ────── │
              │        (via QR iyouhome://pair-ack or relay)  │
              │                                               │
              │ ── 4. Both verify 6-char verification code ── │
              │                                               │
              │ ── 5. Computes ECDH + HKDF-SHA256 ─────────── │
              │    (info = b"iyou-home/pair/v1")              │
              │    Seals PairingManifestV2 under AES-256-GCM  │
              │                                               │
              │ ── 6. Delivers Sealed Seed Envelope ────────> │
              │       (via QR iyouhome://pair-sealed or relay)│ (Mobile decrypts &
              │                                               │  seeds hardware vault)
```

#### Cryptographic Parameters
- **Key Exchange:** X25519 ECDH.
- **Key Derivation:** HKDF-SHA256 (`salt = nonce_12`, `info = b"iyou-home/pair/v1"`).
- **Authenticated Encryption:** AES-256-GCM (`aad = "{device_did}\0{frame_id}"`).
- **Nostr Relay Signaling:** Ephemeral encrypted Nostr events published under `kind: 24133` on `wss://relay.iyou.me`.

### 5.2 Air-Gapped Two-Way QR Fallback
When operating in air-gapped or offline environments, pairing executes via a 3-step visual exchange:
1. **Frame 1 (`iyouhome://pair`):** Desktop displays QR with `frame_id`, desktop `x25519_pub_hex`, `nonce_hex`, and `verification_code`.
2. **Frame 2 (`iyouhome://pair-ack`):** Mobile displays QR with `session_id`, mobile `x25519_pub_hex`, `device_did`, and matching `verification_code`.
3. **Frame 3 (`iyouhome://pair-sealed`):** Desktop scans Frame 2, seals the manifest, and displays QR with `frame_id`, `device_did`, `iv_b64`, and `ciphertext_b64`. Mobile scans Frame 3, decrypts the payload, and provisions its secure keystore.

### 5.3 `PairingManifestV2` Schema
The decrypted pairing manifest establishes 100% identity and contact graph parity:

```json
{
  "ver": 2,
  "type": "iyou-vault-backup/v1",
  "root_seed_hex": "e8a1f2c4b69d801247a3e5c9b7d8f1e2a3b4c5d6e7f8091a2b3c4d5e6f7a8b9c",
  "personas": [
    {
      "profile_id": "default-persona",
      "name": "David Byers",
      "level": 1,
      "derivation_index": 1,
      "handle": "dcbyers13",
      "nip05": "dcbyers13@iyou.me",
      "is_dependent_leaf": false,
      "active": true
    },
    {
      "profile_id": "burner-marketplace",
      "name": "Marketplace Buyer",
      "level": 2,
      "derivation_index": 2,
      "handle": "dcbyers13[1]",
      "nip05": "dcbyers13_1@iyou.me",
      "is_dependent_leaf": false,
      "active": true
    }
  ],
  "contacts": [
    { ...PeerContact JSON... }
  ],
  "exported_at": 1763712000
}
```

#### Optional RFC-006 Handle & NIP-05 Persona Metadata (`handle`, `nip05`)
Each non-L0 entry in `personas[]` (`level >= 1 && derivation_index >= 1 && !is_system_reserved`) supports optional `handle` and `nip05` string fields (omitted or `null` when unset) for full RFC-006 profile parity across `iyou_home`, `iyou_mobile_swift`, and `iyou_mobile_kotlin`:
- **Strict `Level 0` Exclusion:** `Level 0` Anchor personas (`derivation_index = 0`) **MUST NEVER** carry `handle` or `nip05` in `PairingManifestV2`; enclaves MUST strip or reject any such fields targeting Level 0.
- **Canonical Grammar & Derivation (`RFC-006`):** Normalized handles are trimmed, `@`-stripped, lowercase ASCII strings (max 48 chars) matching `^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$`. Canonical DNS-safe `nip05` is derived by replacing bracket runs `[\[\]]+` with `_`, trimming trailing `_`, and appending `@iyou.me` (e.g., `dcbyers13` → `dcbyers13@iyou.me`; `dcbyers13[1]` → `dcbyers13_1@iyou.me`).

#### Dependent Custody Leaf Flag (`is_dependent_leaf`)
`PairingManifestPersona` and mobile `Persona` models include an optional boolean field `is_dependent_leaf: bool` (default `false`). When a child or dependent handset/tablet is provisioned via `m/iyou/dependent/<index>` (`RFC-005`):
- The manifest or provisioned persona carries `is_dependent_leaf: true` for the assigned leaf persona.
- The dependent device operates exclusively with its delegated leaf keypair and **never receives the parent root seed**.
- If `is_dependent_leaf == true`, all anchor ceremonies (`derivation_index = 0`), master seed exports, and guardian derivation functions are strictly disabled and fail closed.

### 5.4 Asymmetric Sync & Offline Outbox
- **Mobile Outbox (`PendingSyncItem`):** When disconnected from the desktop node, mobile enclaves (`iyou_mobile_swift`, `iyou_mobile_kotlin`) record local modifications (new contacts scanned, nickname updates, new L2 personas derived, and L1/L2+ handle/NIP-05 updates) in an encrypted atomic outbox queue.
- **Inbound Delta Synchronization (`import_mobile_delta`):** Upon establishing a companion connection over local Wi-Fi or relay, the mobile enclave drains its outbox to `iyou_home`. `iyou_home` idempotently merges the delta records into its vault and contacts store.
  - **L2+ Handle & NIP-05 Validation + `profile_sync` Broadcast (`RFC-006` §9.2):** When `import_mobile_delta` carries `handle` or `nip05` updates for L1 or L2+ personas, `iyou_home` **MUST** enforce the Level 0 air-gap guard (rejecting/dropping any metadata targeting `level == 0`, `derivation_index == 0`, or `is_system_reserved`), normalize and validate `handle` against `^[a-z0-9_-]{3,32}(\[[1-9][0-9]*\])?$` (max 48 chars), locally re-derive DNS-safe `nip05` (`[\[\]]+` → `_`, trim trailing `_`, `+ @iyou.me`), atomically persist to `vault.json`, emit `profile://changed`, and rebroadcast `profile_sync` over Port `9001` (`wss://home.iyou.me:9001`) to all connected satellites.
- **Relay Mirroring:** `iyou_home` serves as the always-on archival node, fetching and caching public Blossom blobs, social posts, and Nostr feeds on behalf of the mobile companion.

### 5.5 Pairing Trust Boundary, Revocation & Break-Glass Semantics

#### 5.5.1 Full Root Equivalence Warning (`MUST`)
Full companion pairing via `PairingManifestV2` transmits the master 32-byte `root_seed_hex`. This confers complete cryptographic equivalence—including access to Level 0 Anchor derivation (`derivation_index = 0`), seed export, and all current and future persona lineages:
1. **Mandatory High-Impact Warning Dialog:** Both the sending enclave (`iyou_home`) and the receiving mobile enclave (`iyou_mobile_swift`, `iyou_mobile_kotlin`) **MUST** present an explicit, un-skippable security warning dialog before sealing or ingesting `PairingManifestV2`.
2. **Explicit Scope Distinctions:** The UI **MUST** explicitly clarify the difference between:
   - **Full Companion Pairing (`PairingManifestV2`):** Transfers root seed custody, granting full multi-device mirror status with permanent cryptographic equivalence.
   - **Dependent Leaf Provisioning (`RFC-005`):** Grants an isolated, non-custodial child keypair derived from `m/iyou/dependent/<index>` (`is_dependent_leaf = true`), which never possesses or derives root seed material.
   - **Out-of-Band Auth Verification (`iyouauth://sign`):** Merely signs an ephemeral, single-use authentication challenge and transmits zero private key material.
3. **Mandatory Fresh Re-Authentication:** Initiating, sealing, or ingesting a pairing manifest **MUST** require fresh local hardware authentication (biometrics or anti-coercion passphrase) regardless of any active auto-lock grace window.

#### 5.5.2 Mobile Enclave Consolidation Safeguard (`MUST`)
When a user pairs an `iyou_home` desktop vault with a mobile companion that has already generated an independent `root_seed` and local personas (a greenfield mobile enclave):
1. **Destructive Overwrite Warning:** The mobile enclave **MUST NOT** silently overwrite its existing root seed. It must display a prominent consolidation warning explaining that proceeding will replace its existing cryptographic root.
2. **Guidance on Persona Architecture:** The UI must educate users that sovereign privacy is achieved through derived `Level 2+` personas under a single root seed, rather than maintaining fragmented, un-paired `Level 0` roots across devices.
3. **One-Tap Pre-Pairing Backup:** The mobile enclave **MUST** offer a one-tap encrypted `.iyoubackup` export of the existing mobile identity before overwriting. The user must either complete the backup or check an explicit acknowledgment checkbox (*"I understand this replaces my existing local identity"*) before the new root seed is ingested.

#### 5.5.3 Session-Scoped Revocation & Physical Re-Authorization (`MUST`)
The primary desktop vault tracks all paired companions in `pairing.json` via `PairedDeviceRecord`:

```json
{
  "device_did": "did:key:z6MkpTHR8VNsBxYAAWHut2Geadd9jSwuBV8xRoAnwWsdvktH",
  "device_name": "Alice's iPhone 16 Pro",
  "paired_at": 1763712000,
  "last_synced_at": 1763715600,
  "revoked_at": null,
  "reauthorized_at": null
}
```

1. **Immediate Fail-Closed Synchronization Block:** Setting `revoked_at = unix_timestamp()` on a `PairedDeviceRecord` **MUST** immediately:
   - Reject and drop any subsequent `import_mobile_delta` payloads from that `device_did`.
   - Discard unprompted Nostr relay pairing frames (`kind: 24133`) matching that device DID.
   - Terminate active local network synchronization sessions with that device.
2. **Physical Re-Authorization Protocol:** A revoked device **MUST NOT** be quietly un-revoked via a simple UI toggle. To restore pairing trust (`revoked_at = null`, stamping `reauthorized_at = unix_timestamp()`):
   - The devices **MUST** execute a fresh, physical-presence pairing handshake requiring a newly generated, single-use `frame_id` (strict `300s` TTL).
   - Both devices **MUST** display and verify the matching 6-character visual `verification_code`.
   - The user must confirm an explicit sole-custody prompt confirming the device is physically secured and under sole possession.

#### 5.5.4 Symmetrical Mobile Companion Unpair (`MUST`)
A paired mobile pocket enclave must have full autonomy to sever its relationship with the desktop workstation:
1. **High-Friction Unpair Flow:** The mobile enclave settings must provide an **"Unpair & Wipe This Companion"** button located in the security sub-menu.
2. **Friction Controls:** Executing unpair requires:
   - Fresh biometric verification or local passphrase entry.
   - Typing confirmation keyword: `UNPAIR` (case-insensitive).
3. **Execution Semantics:**
   - **Local Storage Zeroization:** The enclave zeroizes in-memory seed buffers, deletes the keychain/keystore-sealed root seed envelope, and deletes `contacts.json`, `persona_cache.json`, and local SQLite vault stores, resetting the client back to greenfield onboarding state.
   - **Broadcast Self-Revocation Frame:** Immediately prior to local zeroization, the mobile enclave publishes a signed ephemeral Nostr event (`kind: 24133` on configured relays) with tags `["t", "iyou-device-unpair"]` and `["d", device_did]`.
   - **Automatic Desktop Stamping:** Upon receiving and verifying this signed self-revocation event, `iyou_home` automatically sets `revoked_at = unix_timestamp()` on the corresponding `PairedDeviceRecord`.

#### 5.5.5 Compromise Escalation & Break-Glass Protocol (`MUST`)
Setting `revoked_at` in `pairing.json` severs inbound synchronization and relay communication, but **cannot prevent offline cryptographic signing by an attacker who has physically extracted the root seed from the companion hardware**. 

Therefore, the revocation workflow on `iyou_home` **MUST** mandate a clear fork:
1. **Uncompromised Device Retirement:** (e.g., selling/trading an old phone after a factory wipe, upgrading handsets).
   - Action: `iyou_home` sets `revoked_at = unix_timestamp()`.
   - Result: Companion is permanently detached from the synchronization fabric. No root rotation required.
2. **Suspected Compromise / Theft / Lost Device:** (e.g., stolen phone, seized hardware, malware suspicion).
   - Action: The user marks the device as **"Compromised / Stolen"**. `iyou_home` immediately initiates the Sovereign Break-Glass workflow:
     1. **Public Persona Advance (`rotate_public_persona`):** Advance the derivation index of the primary public persona (`Level 1`) to a new slot (e.g. `derivation_index = 100` or next monotonic index) and migrate public profile records.
     2. **Broadcast Kind 9113 Attestation Revocations:** Issue Nostr `kind: 9113` cryptographic revocation events signed by Level 0 Anchor / old Level 1, repudiating old pairwise disclosure receipts and public credentials issued to or from the compromised device.
     3. **Contact Advisory Broadcast:** Send an automated signed notification frame to all mutual Level 0, Level 0.5, and Level 1 contacts alerting them of the compromised device DID and publishing the new Level 1 public key.
     4. **Vault Re-Key Warning:** Advise the user to generate a brand new Level 0 root seed and migrate assets if an unencrypted root seed compromise is suspected under physical hardware extraction.

---

## 6. Responsive Form-Factor Adaptation

### 6.1 Unified State Machine Invariant
Form-factor responsiveness must never bifurcate security logic. All enclave clients implement the Model-View-Intent (MVI) / unidirectional store architecture. Handset screens and desktop cockpits execute against the identical underlying `EnclaveStore`, `EnclaveViewState`, and `DidRustBridgeProtocol` instances.

```
┌────────────────────────────────────────────────────────┐
│                   EnclaveStore (MVI)                   │
│   [State: Locked/Unlocked, Personas, Contacts, Sync]   │
└───────────────────────────┬────────────────────────────┘
                            │
            ┌───────────────┴───────────────┐
            ▼                               ▼
┌───────────────────────┐       ┌───────────────────────┐
│ Compact Handset Shell │       │ Expanded Cockpit Shell│
│     (< 600pt width)   │       │    (≥ 600pt width)    │
├───────────────────────┤       ├───────────────────────┤
│ • Single-column stack │       │ • Two-column split    │
│ • Bottom nav tabs     │       │ • Persistent L rail   │
│ • Full-screen modals  │       │ • Interactive cockpit │
│ • Carousel card swipe │       │ • Grid contact matrix │
└───────────────────────┘       └───────────────────────┘
```

### 6.2 Layout Breakpoints
1. **Compact Handset Form Factor (`< 600pt`):**
   - Single-column vertical scroll with bottom navigation bar.
   - Persona cards rendered as an interactive horizontal paging carousel.
   - Sheets and QR scanners present as full-screen modal overlays.
   - Minimum interactive touch targets: 44x44pt.
2. **Expanded Tablet & Workstation Form Factor (`>= 600pt`):**
   - Master-detail split layout.
   - **Left Navigation Rail (320pt):** Persistent identity switcher, lock status banner, and quick actions.
   - **Right Detail Canvas (Flexible):** Deep persona inspector, full contact graph matrix with trust-tier filters, and live synchronization telemetry.

---

## 7. Mobile Sovereign Browser Bridge & Deep-Link Signing (`iyou_mobile`)

Because mobile operating systems (`iOS` / `Android`) prohibit background loopback daemons (`127.0.0.1:9001`), mobile pocket enclaves (`iyou_mobile_swift`, `iyou_mobile_kotlin`) bridge satellite web applications through two complementary Tier A channels:
1. **In-App Sovereign Mesh Browser (`window.__IYOU_NATIVE_BRIDGE__`)** — direct WebView RPC injection with zero localhost ports.
2. **External Mobile Browser / PWA Handoff (`iyouauth://sign` & `iyouauth://sign-event`)** — zero-custody deep-link handoff from mobile Safari, Chrome, or Home Screen PWAs.

### 7.1 In-App WebView Native Bridge Contract (`window.__IYOU_NATIVE_BRIDGE__`)
When `iyou_mobile` opens any `iyou_` satellite inside its embedded Sovereign Mesh Browser (`WKWebView` on iOS / `WebView` on Android), the native shell injects `window.__IYOU_NATIVE_BRIDGE__` prior to document script evaluation:

```ts
interface IyouNativeBridge {
  /**
   * Executes a canonical :9001-equivalent RPC frame directly against the native
   * mobile enclave core (`did_rust` / `did_rust_uniffi`) without opening any
   * TCP or WebSocket port.
   *
   * Resolves to a canonical bridge response frame (or rejects / resolves with
   * `{ type: "error", code: "ERR_ENCLAVE_LOCKED" | "ERR_ANCHOR_AIRGAPPED" | ... }`).
   */
  request(payload: Record<string, unknown>): Promise<Record<string, unknown> | string>;

  /**
   * Optional unsolicited push subscription (e.g. `enclave_lock_state`,
   * `profile_sync`, `signing_pending`). Shells may alternatively dispatch
   * `window.dispatchEvent(new CustomEvent("iyou:native_bridge_message", { detail: frame }))`.
   */
  onMessage?: (listener: (frame: Record<string, unknown> | string) => void) => void;
}
```

#### Detection & Transport Precedence (`bridge_client.js`)
1. Before opening a WebSocket to `wss://home.iyou.me:9001/`, `bridge_client.js` checks `typeof window.__IYOU_NATIVE_BRIDGE__?.request === "function"`.
2. When present, `bridge_client.js` **MUST NOT** open a `:9001` WebSocket. All outbound RPC frames are routed through `window.__IYOU_NATIVE_BRIDGE__.request(payload)` and dispatched through the identical `_handleMessage()` pipeline (`profile_sync`, `personas_list`, `signed_event`, `OMNI_SIGN_RESPONSE`, `POLY_CREDENTIAL_PRESENTATION`, `peer_aliases_resolved`, `enclave_lock_state`, `error`).
3. **Supported RPCs:**
   - `get_profile` → `profile_sync`
   - `list_profiles` / `LIST_PERSONAS` → `personas_list` / `profiles_list` / `LIST_PERSONAS_RESPONSE` (strictly excluding `derivation_index == 0`)
   - `set_active_profile` → `profile_sync` / `profile_activated` / `active_profile_changed` / `SET_ACTIVE_PERSONA_RESPONSE`
   - `sign` → `signed` (OIDC/VP challenge assertion)
   - `sign_event` → `signed_event` (BIP-340 secp256k1 Nostr event)
   - `OMNI_SIGN_REQUEST` → `OMNI_SIGN_RESPONSE` (governance ballot envelope)
   - `NIP04_ENCRYPT` → `NIP04_ENCRYPT_RESPONSE`
   - `NIP04_DECRYPT` → `NIP04_DECRYPT_RESPONSE`
   - `POLY_CREDENTIAL_REQUEST` → `POLY_CREDENTIAL_PRESENTATION`
   - `RESOLVE_PEER_ALIASES` → `peer_aliases_resolved`
4. **UI Status & Parity:** While connected via `window.__IYOU_NATIVE_BRIDGE__`, the enclave header status pill renders **`BRIDGE ONLINE · MOBILE ENCLAVE`** (`text-emerald-500`) and hydrates the full `L1` + `L2+` persona switcher identically to desktop `iyou_home`.
5. **Security Invariants:** Native WebView injection **MUST** enforce identical backend lock (`ERR_ENCLAVE_LOCKED`), Level 0 air-gap (`ERR_ANCHOR_AIRGAPPED`), and explicit user confirmation policies as `:9001`. The WebView bridge **MUST** be restricted to trusted `*.iyou.me` / `iyou.me` HTTPS origins.

### 7.2 External Mobile Browser / PWA Persona Switch Handoff (`iyouauth://sign`)
When neither `wss://home.iyou.me:9001/` nor `window.__IYOU_NATIVE_BRIDGE__` is reachable (e.g., mobile Safari or an installed Home Screen PWA):
1. `_persona_enclave.html` and `bridge_client.js` preserve the user's active session identity inside `#persona-list-container` via an actionable **Mobile / Remote Session** card showing display name / `@handle` (from template data attributes + fail-open `GET https://link.iyou.me/api/deck/by-did/<did>/`), truncated `did:key` / `npub`, and a 1-click **Copy DID** button.
2. Tapping **"Switch Persona in `iyou_mobile`"** mints a fresh challenge via `POST {IDP_BASE_PUBLIC_URL}/auth/challenge/` (body `{ "next": window.location.href }`) and navigates to:
   ```
   iyouauth://sign?ch=<uuid>&url=<encodeURIComponent(idp_origin)>&next=<encodeURIComponent(base64url(next_url))>
   ```
3. `iyou_mobile` presents the user's `L1` and `L2+` persona picker (never `L0`), signs the challenge with the selected persona, verifies via `POST /auth/mobile-verify/`, and redirects the browser straight back to `next_url`.

### 7.3 Deep-Link Event Signing Protocol (`iyouauth://sign-event`)
Satellite composers and governance ballot modals call `window.iyouSignEventWithFallback(unsignedEvent, options)`:
- **Connected Path:** If `:9001` or `window.__IYOU_NATIVE_BRIDGE__` is connected, the event is signed directly through the active enclave bridge (`bridgeClient.signEvent()`).
- **Deep-Link Fallback Path:** When no local or native bridge is connected, `bridge_client.js` extracts the canonical unsigned Nostr event fields:
  ```json
  {
    "kind": 1,
    "created_at": 1765650000,
    "tags": [],
    "content": "..."
  }
  ```
  UTF-8 base64url-encodes the compact JSON (no `=` padding, `+` → `-`, `/` → `_`), and navigates to:
  ```
  iyouauth://sign-event?event=<base64url_json>&return_url=<encodeURIComponent(window.location.href)>
  ```
- **Mobile Enclave Execution (`iyou_mobile_swift` / `iyou_mobile_kotlin`):**
  1. Decode and validate `event` (`kind`, `created_at`, `tags`, `content`) and verify `return_url` is an allowed `https:` `*.iyou.me` / `iyou.me` (or configured local dev) return target.
  2. Display a human-readable confirmation sheet showing the target persona (`L1` / `L2+`, never `L0`), event `kind`, content preview, and destination relay (`wss://relay.iyou.me`).
  3. Require hardware biometric / local unlock gate authorization per §4.
  4. Sign via `did_rust` / `did_rust_uniffi` secp256k1 BIP-340 Schnorr, broadcast `["EVENT", signedEvent]` to `wss://relay.iyou.me` (and configured user relays), and redirect back to `return_url`.

---

## 8. Compliance Checklist for Enclave Audits

Every sovereign enclave release candidate **MUST** pass this verification matrix before production deployment:

- [ ] **Pinned did_rust:** Verifiably links `did_rust` commit `1a7034a0965d53eeced6d1b1ff384de587ac9e0c`.
- [ ] **Zero Custom Crypto:** Grep verification confirms zero platform-native implementations of Ed25519, X25519, HKDF, or AES-GCM.
- [ ] **L0 Air-Gap:** Attempting to sign from `derivation_index = 0` via web bridge or challenge handler fails with `ERR_ANCHOR_AIRGAPPED`.
- [ ] **Backend Lock Enforcement:** While locked, bridge requests to `:9001` fail closed with `ERR_ENCLAVE_LOCKED`; memory seed buffer is zeroized.
- [ ] **Anti-Coercion Gate:** `passphrase_only` mode successfully operates with biometrics disabled; refuses unlock without passphrase.
- [ ] **High-Stakes Bypass:** Revealing root seed or exporting `.iyoubackup` prompts for biometric/PIN re-auth even within active grace window.
- [ ] **Pairing Interoperability:** Can successfully pair across platforms (`iyou_home` <-> `iyou_mobile_swift` and `iyou_home` <-> `iyou_mobile_kotlin`) via both relay and QR.
- [ ] **L0.5 Boundary:** Disclosure cards issued at `Level0_5` strictly exclude `derivation_index = 0`.
- [ ] **Contact Schema Parity:** `contacts.json` exports match the canonical `PeerContact` schema and validate without data loss.
- [ ] **Argon2id Local Gate (`ver: 2`):** Local gate wraps via Argon2id (64 MiB, t=3, p=1) + HKDF + AES-256-GCM, accepting `ver: 1` envelopes and upgrading on re-seal.
- [ ] **Cold-Boot Metadata Split:** `persona_cache.json` renders public persona cards instantly on launch without prompt; unlock consumes at most 1 biometric prompt.
- [ ] **Read-Only Cache vs Fail-Closed:** While locked, `:9002` Blossom and `:9003` Nostr read caches respond normally, while `:9001` signing endpoints return `ERR_ENCLAVE_LOCKED`.
- [ ] **Dependent Custody Isolation:** Dependent child devices provisioned with `is_dependent_leaf: true` hold leaf keypairs only and zero root seed.
- [ ] **Pairing Equivalence Warning & Fresh Auth:** Desktop and mobile warn of full root equivalence and require fresh biometric/PIN auth before sealing or ingesting `PairingManifestV2`.
- [ ] **Consolidation Safeguard:** Mobile warns before overwriting active root seed and offers one-tap `.iyoubackup` export.
- [ ] **Session-Scoped Revocation:** Setting `revoked_at` immediately fails closed against delta sync and unprompted relay frames from that `device_did`.
- [ ] **Physical Re-Authorization Handshake:** Re-authorizing a revoked companion requires fresh physical 6-char code verification with 300s TTL.
- [ ] **Symmetrical Companion Unpair:** Mobile "Unpair & Wipe" zeroes local storage and emits signed `kind: 24133` self-revocation event (`iyou-device-unpair`).
- [ ] **Compromise Escalation Flow:** Revocation UI distinguishes uncompromised retirement from suspected compromise, guiding users to L1 persona rotation and Kind 9113 attestation revocations.
- [ ] **Simple Mode:** Toggling Simple Mode hides hex keys and derivation paths, presenting human-readable labels.
- [ ] **In-App Sovereign Browser Bridge (`window.__IYOU_NATIVE_BRIDGE__`):** Mobile WebView shells inject `window.__IYOU_NATIVE_BRIDGE__.request(payload)` on trusted `iyou.me` / `*.iyou.me` origins, support all canonical RPCs without localhost ports, and enforce `ERR_ENCLAVE_LOCKED` and `ERR_ANCHOR_AIRGAPPED`.
- [ ] **Deep-Link Event Signing (`iyouauth://sign-event`):** Mobile enclaves decode base64url unsigned Nostr event payloads, display explicit confirmation UI, enforce biometric/PIN gate + `L0` exclusion, sign via `did_rust`, broadcast to `wss://relay.iyou.me`, and return to validated `return_url`.
