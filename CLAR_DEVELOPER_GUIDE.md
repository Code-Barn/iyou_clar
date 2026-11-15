# CLAR Developer Guide
**Curated Ledger of Authority and Ranking (`iyou_clar`)**  
*Sovereign Creator Directory, Cryptographic Attestation Ledger & Anti-Silo Discovery Mesh*

---

## 1. System Architecture & Ecosystem Context

`iyou_clar` is a core pillar within the **11-App Sovereign Ecosystem** orchestrated by `omni_social`. While traditional Web2 discovery algorithms trap creators in centralized algorithmic silos, `iyou_clar` provides a decentralized, mathematically verifiable directory ledger where curators and creators attest authority, relevance, and connectivity across sovereign protocols.

```mermaid
graph TD
    User([Sovereign Curator / User]) -->|PKCE Auth / OIDC| OmniSocial[omni_social / Auth Hub]
    User -->|BIP-340 Attestation| ClarWeb[iyou_clar Web & API]
    ClarWeb -->|PostgreSQL / SQLite| DB[(CLAR Database Ledger)]
    ClarWeb -->|NIP-33 Replaceable Event| NostrRelay[Nostr Mesh Relays (Kind 30024)]
    ClarWeb -->|BUD-01 Media Hashing| BlossomCDN[Blossom CDN Blob Storage]
    ClarWeb -->|Subdomain Locality Stamping| LocalityEngine[EcosystemLocalityMiddleware]
```

### 11-App Ecosystem Roster
| Application | Domain / Purpose | Interaction with `iyou_clar` |
|---|---|---|
| **`omni_social`** | Central sovereign identity & OIDC provider | Issues PKCE/DID session claims and staff posture |
| **`iyou_clar`** | Curated Ledger of Authority and Ranking | Hosts directory listings, link hubs, and curator votes |
| **`iyou_wun`** | Sovereign mesh node & networking | Ingests node telemetry and routing indexes |
| **`iyou_fyi`** | Global knowledge graph & intelligence ledger | Synchronizes subject taxonomy and entity knowledge |
| **`iyou_pay`** | Lightning & ecash micro-settlement hub | Facilitates V4V and curator tipping rails |
| **`iyou_feed`** | Syndicated decentralized feed consumer | Ingests verified creator feeds via RSS & Nostr |
| **`iyou_media`** | Blossom BUD-01 media store | Hosts creator avatars and media blobs via SHA-256 hashes |
| **`iyou_chat`** | E2EE Nostr NIP-17 messaging | Enables direct curator-creator communication |
| **`iyou_music`** | Sovereign music & audio registry | Aggregates Bandcamp, SoundCloud, and Spotify links |
| **`iyou_cast`** | Podcasting 2.0 & RSS directory | Streams Value-for-Value audio feeds |
| **`iyou_id`** | DID key registrar & BIP-340 keystore | Anchors Nostr `npub` / `nsec` cryptographic identities |

---

## 2. Cryptographic Verification Engine

`iyou_clar` implements **BIP-340 Schnorr Signatures** over the `secp256k1` elliptic curve without external heavy C-extensions, executing pure Python scalar arithmetic defined in [`apps/core/crypto.py`](file:///Users/macuser/CODE_BASE/iyou_clar/apps/core/crypto.py) and [`apps/core/nostr.py`](file:///Users/macuser/CODE_BASE/iyou_clar/apps/core/nostr.py).

### Elliptic Curve Verification Math
Given public key $P \in E(\mathbb{F}_p)$ (lifted from 32-byte $X$-coordinate) and signature $(R, s) \in \mathbb{F}_p \times \mathbb{F}_n$:
1. $e = \text{SHA-256}(r \parallel P_x \parallel m) \pmod n$
2. $sG \stackrel{?}{=} R + eP$

### Verification Workflows
1. **Curator Vote Attestation**:
   - In production (`DEBUG=False`), `POST /toggle/<creator_id>/` requires BIP-340 Schnorr signature over canonicalized payload `{"creator_id": "<uuid>", "priority": "<int>"}`.
2. **Instant Nostr Creator Claim (`POST /creator/<creator_id>/claim/nostr/`)**:
   - The creator requests a challenge token via `POST /creator/<creator_id>/claim/`.
   - The creator signs the challenge token using their Nostr private key.
   - The verify endpoint decodes `pubkey` (supporting both raw hex and `npub1...` Bech32 formats) and validates the Schnorr signature.
   - Upon success, the creator record is stamped with `is_verified=True` and `claimed_by_did="nostr:<hex>"`.

---

## 3. Multi-Tier Taxonomy & Consensus Mechanics

Taxonomy is structured into three discrete hierarchical tiers:

```
[PILLAR] Music / Tech / Science
    └── [SUBGENRE] Electronic / Web3 / Astrophysics
            └── [NICHE] Modular Synth / Nostr Relays / Dark Energy
```

### Consensus Rules
1. **Self-Attestation (Owner)**:
   - When a listing is claimed (`claimed_by_did` matches authenticated user), owner-selected tags appear with the `[OWNER]` badge.
2. **Curator Community Attestation**:
   - Curators can cast community tag attestations on any creator via `POST /creator/<creator_id>/tag/<tag_slug>/attest/`.
   - Each user can cast 1 attestation per `(creator, tag)` pair (`CreatorTagAttestation` unique constraint).
   - When $\ge 3$ distinct curators attest a tag, the consensus threshold is met and the tag is automatically promoted into `creator.tags`.
3. **Consensus Query Method**:
   - `Creator.get_consensus_tags(threshold=3)` returns all tags that are either directly linked or have $\ge 3$ community attestations.

---

## 4. Nostr Kind 30024 & Kind 1112 Specifications

`iyou_clar` exposes standardized export payloads for interoperability across the Nostr ecosystem.

### Kind 30024: Parameterized Replaceable Curator Registry
Curator registry state can be exported as a NIP-33 parameterized replaceable event:

```json
{
  "kind": 30024,
  "pubkey": "3bf0c63fcb93463407af97b5e0903dcc3cedb50a4d429cb7381d30528f374f3c",
  "created_at": 1774184400,
  "tags": [
    ["d", "iyou_clar_registry"],
    ["title", "CLAR Curated Registry - did:key:z6MkhaX..."],
    ["creator", "550e8400-e29b-41d4-a716-446655440000", "Veritasium", "1"],
    ["creator", "7b13e9a0-62dc-4db2-9426-382902f5a6b1", "Jack Mallers", "2"],
    ["t", "science"],
    ["t", "technology"]
  ],
  "content": "[{\"creator_id\": \"550e8400-...\", \"name\": \"Veritasium\", \"social_links\": [...], \"tags\": [...]}]"
}
```

---

## 5. Subdomain Routing & Geographic Vote Stamping

[`EcosystemLocalityMiddleware`](file:///Users/macuser/CODE_BASE/iyou_clar/apps/core/middleware.py) parses inbound host headers to scope queries and vote attestation locality:

```
locality.state.country.clar.iyou.me -> {locality: "austin", state: "tx", country: "us"}
state.country.clar.iyou.me          -> {locality: None, state: "tx", country: "us"}
country.clar.iyou.me                -> {locality: None, state: None, country: "us"}
clar.iyou.me                        -> {locality: None, state: None, country: None} (GLOBAL)
```

When a curator submits a vote on a regional domain, `vote_country`, `vote_state`, and `vote_locality` are stamped onto the `CuratorVote` record, allowing multi-axis regional filtering.

---

## 6. Smart Creator Scout (AI-Assisted Link & Tag Harvester)

The Smart Creator Scout (`apps/core/harvester.py` & `apps/core/scout.py`) automates creator onboarding and deduplicated enrichment while preserving strict grounding:

```mermaid
flowchart TD
    Input[Seed URL or Creator Query] --> Harvester[Deterministic Harvester]
    Harvester -->|DNS/IP Filter| SSRFCheck{SSRF Guard}
    SSRFCheck -->|Blocked IP| Error[Reject Target]
    SSRFCheck -->|Public IP| Fetch[Safe HTTP Fetch]
    Fetch --> HTMLParse[HTML Parser: Meta, rel=me, JSON-LD sameAs]
    Fetch --> MusicBrainz[MusicBrainz Artist API]
    Fetch --> Odesli[Odesli / Songlink Music API]
    HTMLParse & MusicBrainz & Odesli --> HarvestedPool[(Harvested Candidate URLs)]
    HarvestedPool --> LLMExtractor[Grounded LLM Extractor]
    LLMExtractor --> AntiHallucinationGate{Anti-Hallucination Gate}
    AntiHallucinationGate -->|Prune Unharvested URLs| StagedReview[Staged Review Drawer]
    StagedReview --> Deduplication[Duplicate & Enrichment Detector]
    Deduplication --> AtomicCommit[Atomic Commit & Curator Vote]
```

1. **Deterministic SSRF-Safe Harvester (`apps/core/harvester.py`)**:
   - `validate_public_url` resolves DNS and blocks loopback, private (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), link-local (`169.254.0.0/16`), CGNAT, and multicast IPs.
   - 3.0s timeout, max 3 redirects (with re-validation on every hop), and a 512KB body cap.
   - Strips tracking query parameters (`utm_*`, `si`, `fbclid`, `feature`).
2. **Grounded LLM Extractor & Hard Anti-Hallucination Gate (`apps/core/scout.py`)**:
   - Optional pluggable LLM via `SCOUT_LLM_BASE_URL`, `SCOUT_LLM_API_KEY`, and `SCOUT_LLM_MODEL`.
   - Hard validator gate prunes any LLM-suggested URL not present in the harvested set.
   - Deterministic fallback runs if the LLM is unconfigured, unreachable, or times out.
3. **Staged Review & Duplicate Enrichment**:
   - Matches candidate URLs against existing `SocialLink` and `Creator` rows.
   - For existing creators, marks newly found links for enrichment (`uq_social_link_per_creator`) rather than creating duplicate profiles.

---

## 7. HTTP Endpoint Inventory

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/` | Anonymous | Leaderboard and Registry discovery views |
| `GET` | `/@<handle>/` | Anonymous | Shareable public curator roster permalink by handle |
| `GET` | `/u/<did>/` | Anonymous | Shareable public curator roster permalink by sovereign DID |
| `GET` | `/.well-known/nostr.json` | Anonymous | Global NIP-05 creator identity resolution endpoint |
| `GET` | `/api/v1/creators/search/` | Anonymous | Public Cross-Satellite Creator Search & Directory API (`?q=`, `?pillar=`, `?lifecycle=`, `?media=`, `?limit=`) |
| `GET` | `/api/v1/creators/<id>/manifest.json` | Anonymous | Canonical Creator Manifest API (`OMNI-CREATOR-SPEC-V1`) |
| `GET` | `/api/v1/creators/by-handle/@<handle>/manifest.json` | Anonymous | Canonical Creator Manifest API by handle |
| `POST` | `/api/v1/scout/preview/` | Authenticated | Harvest and scout candidate creators (batch of 1-50) |
| `POST` | `/api/v1/scout/commit/` | Authenticated | Atomically save staged creators, links, tags & votes |
| `POST` | `/toggle/<uuid:creator_id>/` | Authenticated | Cast or update curator vote with priority/signature |
| `POST` | `/registry/reorder/` | Authenticated | Batch reorder curator registry priorities (1..N) |
| `POST` | `/creator/<uuid:creator_id>/tag/<slug:tag_slug>/attest/` | Authenticated | Toggle curator tag attestation with consensus logic |
| `POST` | `/creator/<uuid:creator_id>/claim/` | Authenticated | Generate challenge verification token for creator listing |
| `POST` | `/creator/<uuid:creator_id>/claim/nostr/` | Authenticated | Cryptographic Nostr Schnorr claim verification |
| `POST` | `/creator/<uuid:creator_id>/verify/` | Authenticated | Scraper-based bio token verification |
| `POST` | `/creator/<uuid:creator_id>/verify-backlink/` | Authenticated / Owner | SSRF-safe rel='me' and domain nostr.json backlink verifier |
| `POST` | `/creator/<uuid:creator_id>/lineage/` | Authenticated / Staff | Update entity kind, lifecycle status, successor and members |
| `POST` | `/ingest/` | Anonymous | Submit new creator suggestion (pending review) |
| `GET` | `/export/` | Authenticated | Export registry JSON |
| `GET` | `/export/?format=nostr_30024` | Authenticated | Export registry as Nostr Kind 30024 replaceable event |
| `GET` | `/api/v1/registry/nostr-payload/` | Authenticated | Generate unsigned Kind 30024 event payload & relay list for enclave signing |
| `POST` | `/registry/import-nostr/` | Authenticated | Preview or idempotently commit inbound curator Kind 30024 registry from Nostr relays |

### Public Cross-Satellite Creator Search API (`GET /api/v1/creators/search/`)

Enables sister satellites (`iyou_show`, `iyou_muse`, `iyou_hear`) and mesh clients to discover and autocomplete creators without guessing exact handles.

**Query Parameters:**
- `q`: Case-insensitive substring match across canonical name, handle, bio, or social link URLs.
- `pillar`: Filter by pillar slug or label (e.g., `music`, `podcasts`, `visual-art`, `video`).
- `lifecycle`: Filter by lifecycle status (`ACTIVE`, `IN_MEMORIAM`, `DEFUNCT_ARCHIVAL`).
- `media`: Optional filter (`video`, `audio`, `visual`) matching creators with relevant platform links or pillar tags.
- `limit`: Capped between 1 and 50 (default 20).

**CORS Support:** `Access-Control-Allow-Origin: *` for all `GET` and `OPTIONS` requests.

**Example Response (`OMNI-CREATOR-SPEC-V1`):**
```json
{
  "spec": "OMNI-CREATOR-SPEC-V1",
  "count": 1,
  "results": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "handle": "dev-lemons",
      "canonical_name": "Dev Lemons",
      "pillar": "MUSIC",
      "entity_kind": "INDIVIDUAL",
      "lifecycle_status": "ACTIVE",
      "is_verified": false,
      "avatar_url": "https://example.com/avatar.jpg",
      "manifest_url": "https://clar.iyou.me/api/v1/creators/by-handle/@dev-lemons/manifest.json",
      "platforms": ["youtube", "bandcamp", "spotify", "x_twitter"],
      "curation": {
        "total_attested_curators": 2,
        "number_one_picks": 1
      }
    }
  ]
}
```

---

## 8. Test Suite Matrix & Verification Commands

### Running Unit & Integration Tests
```bash
uv run python manage.py test apps.core -v2
```

### Running Linter & Code Standards
```bash
uv run ruff check .
```

### Seeding Canonical Platform Fixtures
```bash
uv run python manage.py seed_platforms
```
