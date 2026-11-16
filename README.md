# iyou_clar — Curated Ledger of Authority and Ranking

**Sovereign Creator Directory, Cryptographic Attestation Ledger & Anti-Silo Discovery Mesh**

Part of the **Sovereign Mesh Ecosystem** (`iyou.me`).

---

## Overview

Traditional Web2 algorithms trap creators inside proprietary algorithmic silos. `iyou_clar` provides a decentralized, mathematically verifiable authority and ranking ledger where curators and creators attest relevance, taxonomy, and platform connectivity across sovereign protocols.

### Key Capabilities

- **Sovereign Authority Ledger:** Curators cast priority-weighted attestations (1..N) cryptographically signed via BIP-340 Schnorr / Nostr keys.
- **Cross-Satellite Ecosystem Hub:** Dossier drawers render instant deep-links to sister satellites:
  - 📺 `[ Open Channel on iyou_show ↗ ]` for zero-custody video
  - 🎧 `[ Listen on iyou_hear ↗ ]` for sovereign audio & V4V streams
  - 🖼️ `[ View Gallery on iyou_muse ↗ ]` for attribution-first exhibitions
  - 🕯️ `[ Memorial on iyou_life ↗ ]` for archival & in-memoriam listings
- **Smart Creator Scout:** AI-assisted deterministic harvester crawling seed links, link-in-bio aggregators, MusicBrainz, and Wikidata with an anti-hallucination verification gate.
- **Public Cross-Satellite Search API:** Fast directory query endpoint enabling satellites and external mesh clients to discover and autocomplete creators.
- **Decentralized Manifests & Exports:** Canonical `OMNI-CREATOR-SPEC-V1` JSON manifests and NIP-33 Parameterized Replaceable Events (Nostr Kind 30024).

---

## Public APIs

### 1. Cross-Satellite Creator Search (`GET /api/v1/creators/search/`)

Public read-only search and autocomplete endpoint with CORS enabled (`Access-Control-Allow-Origin: *`).

#### Query Parameters
| Parameter | Type | Default | Description |
|---|---|---|---|
| `q` | `string` | `""` | Substring match against canonical name, handle, bio, or social link URLs. |
| `pillar` | `string` | `""` | Filter by pillar slug or label (e.g. `music`, `podcasts`, `visual-art`, `video`). |
| `lifecycle` | `string` | `""` | Filter by lifecycle status (`ACTIVE`, `IN_MEMORIAM`, `DEFUNCT_ARCHIVAL`). |
| `media` | `string` | `""` | Filter by media type (`video`, `audio`, `visual`). |
| `limit` | `int` | `20` | Results limit, clamped between `1` and `50`. |

#### Example Response (`OMNI-CREATOR-SPEC-V1`)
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

### 2. Global NIP-05 Identity Resolution (`GET /.well-known/nostr.json`)
Resolves claimed Nostr creators via `<handle>@clar.iyou.me` per the Nostr NIP-05 standard.

#### Query Parameters
- `?name=<handle>`: Filter to specific creator handle (returns empty object if unmatched).

### 3. Canonical Creator Manifest (`GET /api/v1/creators/by-handle/@<handle>/manifest.json`)
Fetches full `OMNI-CREATOR-SPEC-V1` manifest including lineage, affiliations, full platforms array, taxonomy consensus tags, and cryptographic verification posture.

### 4. Public Curators Directory & Roster Pages
- `GET /curators/`: Public browsable directory of sovereign curators, their ranked attestations, and `#1 Pick` highlight cards.
- `GET /curator/@<username>/`: Shareable public curator profile permalink with one-click list import into your own registry.

---

## Development & Verification

### Setup & Migrations
```bash
uv run python manage.py migrate
uv run python manage.py seed_platforms
```

### Run Local Server
```bash
uv run python manage.py runserver 8027
```

### Run Linter & Tests (173 Tests Passing)
```bash
uv run ruff check .
uv run python manage.py test
```

For complete architectural specifications, see [`docs/CLAR_DEVELOPER_GUIDE.md`](docs/CLAR_DEVELOPER_GUIDE.md).
