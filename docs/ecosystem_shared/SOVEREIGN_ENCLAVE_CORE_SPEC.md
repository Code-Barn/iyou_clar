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
      "is_dependent_leaf": false,
      "active": true
    },
    {
      "profile_id": "burner-marketplace",
      "name": "Marketplace Buyer",
      "level": 2,
      "derivation_index": 2,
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

#### Dependent Custody Leaf Flag (`is_dependent_leaf`)
`PairingManifestPersona` and mobile `Persona` models include an optional boolean field `is_dependent_leaf: bool` (default `false`). When a child or dependent handset/tablet is provisioned via `m/iyou/dependent/<index>` (`RFC-005`):
- The manifest or provisioned persona carries `is_dependent_leaf: true` for the assigned leaf persona.
- The dependent device operates exclusively with its delegated leaf keypair and **never receives the parent root seed**.
- If `is_dependent_leaf == true`, all anchor ceremonies (`derivation_index = 0`), master seed exports, and guardian derivation functions are strictly disabled and fail closed.

### 5.4 Asymmetric Sync & Offline Outbox
- **Mobile Outbox (`PendingSyncItem`):** When disconnected from the desktop node, mobile enclaves record local modifications (new contacts scanned, nickname updates, new L2 personas derived) in an encrypted atomic outbox queue.
- **Inbound Delta Synchronization:** Upon establishing a companion connection over local Wi-Fi or relay, the mobile enclave drains its outbox to `iyou_home`. `iyou_home` idempotently merges the delta records into its SQLite vault and contacts store.
- **Relay Mirroring:** `iyou_home` serves as the always-on archival node, fetching and caching public Blossom blobs, social posts, and Nostr feeds on behalf of the mobile companion.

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

## 7. Compliance Checklist for Enclave Audits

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
- [ ] **Simple Mode:** Toggling Simple Mode hides hex keys and derivation paths, presenting human-readable labels.
