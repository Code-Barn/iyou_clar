# CLAR Developer Guide
**Curated Ledger of Authority and Ranking (`iyou_clar`)**  
*Sovereign Creator Directory, Cryptographic Attestation Ledger & Anti-Silo Discovery Mesh*

---

## 1. System Architecture & Ecosystem Context

`iyou_clar` is the core registry pillar within the **Sovereign Mesh Ecosystem** (`iyou.me`). While traditional Web2 discovery algorithms trap creators in centralized algorithmic silos, `iyou_clar` provides a decentralized, mathematically verifiable directory ledger where curators and creators attest authority, taxonomy, and connectivity across sovereign protocols.

```mermaid
graph TD
    User([Sovereign Curator / User]) -->|PKCE Auth / OIDC| OmniSocial[omni_social / Auth Hub]
    User -->|BIP-340 / NIP-07 Attestation| ClarWeb[iyou_clar Web & API]
    ClarWeb -->|PostgreSQL / SQLite| DB[(CLAR Database Ledger)]
    ClarWeb -->|Kind 30024 Replaceable Event| NostrRelay[Nostr Mesh Relays]
    ClarWeb -->|BUD-01 Media Hashing| BlossomCDN[Blossom CDN Blob Storage]
    ClarWeb -->|Subdomain Locality Stamping| LocalityEngine[EcosystemLocalityMiddleware]
    ClarWeb -->|Public Search & Manifest API| Satellites[Satellites: iyou_show / iyou_muse / iyou_hear / iyou_life]
```

### Ecosystem Cross-Satellite Roster
| Application | Domain / Purpose | Interaction with `iyou_clar` |
|---|---|---|
| **`omni_social`** | Central sovereign identity & OIDC provider | Issues PKCE/DID session claims and staff posture |
| **`iyou_clar`** | Curated Ledger of Authority and Ranking | Hosts directory listings, link hubs, and curator votes |
| **`iyou_show`** | Sovereign zero-custody video platform | Consumes creator search & manifests for video channels |
| **`iyou_hear`** | Sovereign audio & V4V streaming | Consumes manifests for Bandcamp, Spotify, RSS podcast feeds |
| **`iyou_muse`** | Attribution-first gallery & visual art | Consumes manifests for visual portfolios and exhibition links |
| **`iyou_life`** | Sovereign biography & memorial archive | Preserves archival, defunct, and in-memoriam listings |
| **`iyou_wun`** | Sovereign mesh node & networking | Ingests node telemetry and routing indexes |
| **`iyou_fyi`** | Global knowledge graph & intelligence ledger | Synchronizes subject taxonomy and entity knowledge |
| **`iyou_pay`** | Lightning & ecash micro-settlement hub | Facilitates V4V and curator tipping rails |
| **`iyou_feed`** | Syndicated decentralized feed consumer | Ingests verified creator feeds via RSS & Nostr |
| **`iyou_media`** | Blossom BUD-01 media store | Hosts creator avatars and media blobs via SHA-256 hashes |

---

## 2. Core Models & Anti-Vandalism Governance

### Schema Inventory (`apps/core/models.py`)

#### 1. `Creator`
The primary authority record representing an artist, broadcaster, or ensemble:
- `id`: UUID primary key.
- `name`: Canonical creator name.
- `entity_kind`: `INDIVIDUAL` (Soloist), `SHOW_BRAND` (Show / Media Brand), `GROUP_ENSEMBLE` (Group / Ensemble).
- `lifecycle_status`: `ACTIVE`, `IN_MEMORIAM`, `DEFUNCT_ARCHIVAL`. Locked against ownership claims when inactive.
- `successor_to`: Self-referential ForeignKey linking legacy or rebranded creator entities.
- `members`: ManyToManyField to self representing group/ensemble rosters.
- `bio`: Markdown or plain-text biographical summary.
- `is_verified`: Boolean cryptographic ownership state.
- `verification_token`: UUID challenge token for bio and Nostr cryptographic claims.
- `claimed_by_did`: DID string (e.g., `nostr:<64-char-hex-pubkey>`).
- `avatar_url`: Remote image URL.
- `avatar_blossom_hash`: SHA-256 hash of media on Blossom (BUD-01) blob storage servers.
- `created_by`: ForeignKey to `User` tracking uploader provenance (hidden from verified dossiers).
- `upstream_aliases`: JSONField list of raw titles discovered by scrapers (e.g. `["Original Artist Name"]`).
- `previous_slugs`: JSONField list of historical slugs preserved for backwards-compatible permalink resolution.
- `is_disputed`: Boolean flag indicating active community naming or identity dispute.
- `categories` & `tags`: Hierarchical taxonomy relationships.

#### 2. `CreatorNameProposal` (Anti-Vandalism Rename Consensus)
Protects indexed creators against single-actor defacement or malicious renaming:
- `creator`: Target `Creator` instance.
- `proposed_name`: Suggested new canonical name.
- `proposed_by`: Suggesting `User`.
- `supporters`: ManyToManyField of `User` curators endorsing the rename.
- `status`: `PENDING`, `APPLIED`, `REJECTED`.
- **Consensus Rule:** When $\ge 3$ distinct curators support a proposal (`POST /creator/<id>/propose-name/`), `creator.rename_canonical()` is automatically enacted, archiving previous slug(s) to `previous_slugs` and clearing dispute flags.

#### 3. `CreatorTagAttestation` (Community Taxonomy Consensus)
- Unique constraint: `(creator, tag, user)`.
- Curators cast tag attestations via `POST /creator/<id>/tag/<slug>/attest/`.
- **Consensus Rule:** When $\ge 3$ distinct curators attest a tag (`Creator.get_consensus_tags(threshold=3)`), the tag automatically promotes into canonical `creator.tags`.

#### 4. `SocialPlatform` & `SocialLink`
- 18 seeded canonical platforms (`youtube`, `bandcamp`, `spotify`, `soundcloud`, `x_twitter`, etc.).
- `SocialLink` records URLs, `handle_display`, `is_primary`, and `is_verified` (via `rel="me"` or domain proofs).

#### 5. `CuratorVote`
- Priority-weighted curator attestation (`1..N`) with tier buckets: `1` = `★ #1 Pick` (one per curator), `2` = `Top Tier`, `5` = `Mid Tier`, `NULL` = `Unranked` (counts as a full vote but is excluded from `Avg #`).
- Geographic locality stamping (`vote_country`, `vote_state`, `vote_locality`).
- BIP-340 Schnorr signature validation in production.

---

## 3. Cryptographic Verification & Identity Engine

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
   - The client signs a challenge event (`kind: 27235`) via local desktop bridge (`127.0.0.1:9001`) or NIP-07 browser extension (`window.nostr.signEvent`).
   - The endpoint validates the Schnorr signature against the event ID and confirms challenge token inclusion.
   - Upon success, the creator record is stamped with `is_verified=True` and `claimed_by_did="nostr:<hex>"`.
3. **Global NIP-05 Identity Resolution (`GET /.well-known/nostr.json`)**:
   - Implements Nostr NIP-05 discovery mapping `<handle>@clar.iyou.me` to hex pubkeys for verified creators.
4. **SSRF-Safe Domain & `rel="me"` Backlink Verification (`POST /creator/<creator_id>/verify-backlink/`)**:
   - Verifies creator ownership of custom domain websites via cryptographic `rel="me"` backlinks or domain `/.well-known/nostr.json` proofs.
   - Enforces strict SSRF guards blocking private, loopback, and carrier-grade NAT addresses.

---

## 4. Nostr Relay Broadcast (`kind: 30024`) & Inbound Curator Import

`iyou_clar` exposes standardized export, live relay broadcast, and inbound roster import for interoperability across the Nostr ecosystem.

### Kind 30024: Parameterized Replaceable Curator Registry
Curator registry state is packaged as a NIP-33 parameterized replaceable event:

```json
{
  "kind": 30024,
  "pubkey": "3bf0c63fcb93463407af97b5e0903dcc3cedb50a4d429cb7381d30528f374f3c",
  "created_at": 1774184400,
  "tags": [
    ["d", "iyou-clar-registry"],
    ["title", "CLAR Curated Registry — did:key:z6MkhaX..."],
    ["client", "iyou_clar"],
    ["creator", "550e8400-e29b-41d4-a716-446655440000", "Veritasium", "1"],
    ["creator", "7b13e9a0-62dc-4db2-9426-382902f5a6b1", "Jack Mallers", "2"],
    ["t", "science"],
    ["t", "technology"]
  ],
  "content": "[{\"creator_id\": \"550e8400-...\", \"name\": \"Veritasium\", \"priority\": 1}]"
}
```

### Relays & Inbound Import
- **Outbound Broadcast**:
  - `GET /api/v1/registry/nostr-payload/` generates unsigned Kind 30024 event payload and relay URLs.
  - The frontend client attempts signing via desktop bridge enclave (`127.0.0.1:9001`) or browser NIP-07 extension (`window.nostr`) before broadcasting directly to configured relays (`wss://relay.damus.io`, `wss://nos.lol`, `wss://relay.nostr.band`).
- **Inbound Import**:
  - `POST /registry/import-nostr/` accepts a curator `npub` or pubkey hex, queries Nostr relays for their latest `kind: 30024` event (`d=iyou-clar-registry`), and imports their ranked roster with duplicate resolution.

---

## 5. Public Curation & Curators Directory

1. **Public Curator Roster Permalinks (`GET /curator/@<username>/` & `GET /curator/<username>/`)**:
   - Publicly accessible curator showcase rendering ranked authority picks, `#1 Pick` spotlight cards, and verified Nostr `npub` badges.
   - Includes **One-Click List Import** (`POST /curator/@<username>/` with action `import`) allowing authenticated users to clone or merge another curator's ranked registry.
2. **Public Curators Directory (`GET /curators/`)**:
   - Browsable registry index displaying all active sovereign curators, their total attested creators, `#1 Pick` cards, and direct links to their rosters.
   - Accessible from top-level navigation pill `[ 👥 Curators ]`.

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
| `GET` | `/` | Anonymous | Leaderboard and Registry discovery views (`?view=registry`, `?sort=velocity`) |
| `GET` | `/curators/` | Anonymous | Public Curators Directory showing active curators and `#1 Picks` |
| `GET` | `/curator/@<username>/` | Anonymous | Shareable public curator roster permalink & list import |
| `GET` | `/@<handle>/` | Anonymous | Legacy curator roster permalink by handle |
| `GET` | `/u/<did>/` | Anonymous | Legacy curator roster permalink by sovereign DID |
| `GET` | `/.well-known/nostr.json` | Anonymous | Global NIP-05 creator identity resolution endpoint |
| `GET` | `/api/v1/creators/search/` | Anonymous (CORS) | Public Cross-Satellite Creator Search & Directory API (`?q=`, `?pillar=`, `?lifecycle=`, `?media=`, `?limit=`) |
| `GET` | `/api/v1/creators/<id>/manifest.json` | Anonymous | Canonical Creator Manifest API (`OMNI-CREATOR-SPEC-V1`) |
| `GET` | `/api/v1/creators/by-handle/@<handle>/manifest.json` | Anonymous | Canonical Creator Manifest API by handle or historical slug |
| `POST` | `/api/v1/scout/preview/` | Authenticated | Harvest and scout candidate creators (batch of 1-50) |
| `POST` | `/api/v1/scout/commit/` | Authenticated | Atomically save staged creators, links, tags & votes |
| `POST` | `/toggle/<uuid:creator_id>/` | Authenticated | Cast or update curator vote with priority/signature |
| `POST` | `/registry/reorder/` | Authenticated | Batch reorder curator registry priorities (`ranked_ids` → 1..K; legacy `order` → 1..N) |
| `POST` | `/registry/set-tier/` | Authenticated | Set one vote to `crown`(1) / `top`(2) / `mid`(5) / `unranked`(NULL); crown demotes prior #1 to 2 |
| `POST` | `/creator/<uuid:creator_id>/tag/<slug:tag_slug>/attest/` | Authenticated | Toggle curator tag attestation with consensus promotion |
| `POST` | `/creator/<uuid:creator_id>/claim/` | Authenticated | Generate challenge verification token for creator listing |
| `POST` | `/creator/<uuid:creator_id>/claim/nostr/` | Authenticated | Cryptographic Nostr Schnorr / NIP-07 claim verification |
| `POST` | `/creator/<uuid:creator_id>/verify/` | Authenticated | Scraper-based bio token verification |
| `POST` | `/creator/<uuid:creator_id>/verify-backlink/` | Authenticated / Owner | SSRF-safe `rel="me"` and domain `nostr.json` backlink verifier |
| `POST` | `/creator/<uuid:creator_id>/propose-name/` | Authenticated | Submit or endorse rename proposal ($\ge 3$ curators consensus) |
| `POST` | `/creator/<uuid:creator_id>/flag-dispute/` | Authenticated | Flag listing for community dispute (`is_disputed=True`) |
| `POST` | `/creator/<uuid:creator_id>/lineage/` | Authenticated / Staff | Update entity kind, lifecycle status, successor and members |
| `POST` | `/ingest/` | Anonymous | Submit new creator suggestion (pending review) |
| `GET` | `/export/` | Authenticated | Export registry JSON |
| `GET` | `/export/?format=nostr_30024` | Authenticated | Export registry as Nostr Kind 30024 replaceable event |
| `GET` | `/api/v1/registry/nostr-payload/` | Authenticated | Generate unsigned Kind 30024 event payload & relay list |
| `POST` | `/registry/import-nostr/` | Authenticated | Preview or import inbound curator Kind 30024 registry from Nostr relays |

---

## 8. Test Suite Matrix & Verification Commands

### Running Unit & Integration Tests (187 Tests Passing)
```bash
uv run python manage.py test apps.core -v2
```

### Running Linter & Code Standards
```bash
uv run ruff check .
```

### Building Frontend Assets
```bash
npm run build:css
```

### Seeding Canonical Platform Fixtures
```bash
uv run python manage.py seed_platforms
```
