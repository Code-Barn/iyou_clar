# TODO — iyou_clar (Directory Ledger)

**Orchestrated from:** `omni_social` (central hub)
**Last synced:** 2026-07-14

---

## Layer 0 — Ecosystem Standardization

> Templates generated via `omni_social/generate_templates.py`. Do not edit
> `_ecosystem_bar.html` or `_standard_header.html` manually — changes will be
> overwritten on next regeneration. Edit the canonical source in omni_social instead.

- [x] Templates regenerated — **Done 2026-07-13**
- [x] 51/51 tests passing, zero inline style attributes — **Done 2026-07-12**

## Layer 1 — PKCE / Auth — Public PKCE Alignment

> Canonical spec: `omni_social/docs/OMNI_SOCIAL_AUTH_STANDARDIZATION.md`
> Reference module: `omni_social/templates/utils/auth_pkce.py`

Current state: `apps/core/auth_pkce.py` with zero-secret `PKCEAuthenticationBackend`, `PkceAuthMixin`-style `oidc_states` management. Session reload to prevent cross-tab overwrite. Needs alignment to canonical pattern.

- [ ] **Scope alignment:** Verify `OIDC_RP_SCOPES = "openid profile email"` in settings.py. Not `"openid"` alone — matches IDP default scope set.
- [ ] **Rule 1 — Proxy Header:** Add `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` to `settings.py`
- [ ] **Rule 2 — Public Client:** Verify backend inherits `auth.Backend`, not `OIDCAuthenticationBackend`. Remove any `OIDC_RP_CLIENT_SECRET` references.
- [ ] **Rule 3 — Instance State Relay:** Verify callback view overrides `get_backend_kwargs()`, not `get()`. Verifier must flow through kwargs to backend.
- [ ] **Rule 4 — Sovereign Profile Anchoring:** Verify `get_username()` pinned to `sub` claim. No email-based lookup fallback.
- [ ] **Privilege evaluation:** Verify `settings.ADMIN_DID` (not `os.environ.get`). Uses `save(update_fields=[...])`.
- [ ] **Dirty-flag pattern:** Verify `user.save()` only executes when staff/superuser state actually changes.
- [ ] **Exception guard:** Verify `try/except requests.RequestException` on all back-channel HTTP calls.
- [ ] **Secret stripping:** Remove `OIDC_RP_CLIENT_SECRET` from container manifests (Helm values.yaml, Docker Compose .env).
- [ ] **Rule 5 — Logout View:** Add `path("oidc/logout/", OIDCLogoutView.as_view(), name="oidc_logout")` to config/urls.py. Set `LOGOUT_REDIRECT_URL = "/"` in settings.

## Layer 2 — App-Specific

- [ ] **Inline CSS debt:** Uses inline CSS instead of Tailwind classes. Needs conversion.
- [ ] **Ecosystem Doc Organization:** Standardize repo layout to match iyou_wun precedent — root: `AGENT.md`, `README.md`; `docs/`: `DEVELOPER_GUIDE.md`, `DESIGN_DOC.md`, `TODO.md`, `ecosystem_shared/`, `archive/`.

---

## Phase 4 Roadmap — Sovereign Creator Directory & Discovery Mesh

**Status:** Completed (100% Green, 73/73 Tests Passing)

---

### 1. Baseline Hygiene & Test Integrity
- [x] **Fix `base.html` Template Syntax**: Add `{% load static %}` to line 1 of `apps/core/templates/core/base.html`.
- [x] **Verify 56/56 Baseline**: Confirm all unit tests pass with zero regressions.

---

### 2. The Sovereign Platform Link Hub ("How to Find Me")
- [x] **Enrich `SocialPlatform` Model**:
  - Added `icon_slug`, `base_url_pattern`, `order_rank`.
- [x] **Enrich `SocialLink` Model**:
  - Added `handle_display`, `is_primary`, `is_verified`.
- [x] **Seed Canonical Platform Registry**:
  - Idempotent migration `0006_seed_canonical_platforms.py` and management command `seed_platforms.py` (18 platforms seeded).

---

### 3. Multi-Tier Taxonomy & Attestation Engine
- [x] **`SubjectTag` Hierarchical Schema**:
  - Fields: `label`, `slug`, `tier` (`PILLAR`, `SUBGENRE`, `NICHE`), `parent`.
  - Relation on `Creator.tags`.
  - Data migration `0005_migrate_subject_categories_to_tags.py`.
- [x] **Tag Attestation & Consensus Logic**:
  - `CreatorTagAttestation` schema with `UniqueConstraint(creator, tag, user)`.
  - `Creator.get_consensus_tags(threshold=3)`.
  - `ToggleTagAttestationView` endpoint with consensus promotion.

---

### 4. Anti-Silo Discovery & Table UI Upgrades
- [x] **Multi-Axis View Navigation (Layer 2 Sub-nav)**:
  - `[ 🌐 Global ]`, `[ 🔥 Velocity ]`, `[ ⭐ My Registry ]`, deck pills for tiered tags.
- [x] **High-Density Row Accordion / Drawer**:
  - Expandable `<tr class="drawer-panel">` displaying bio, link hub matrix, verification status, and tag attestation tallies.
- [x] **Inline Monochromatic Platform Badges**:
  - Rendered compact platform badges in the primary table row.

---

### 5. Phase 5 — Multi-Vector Search & Curator Tag Consensus
- [x] **Tokenized Monospace Search Engine (`registry_filter.js`)**:
  - Real-time token parsing for `tag:<slug>`, `#<slug>`, `platform:<slug>`, `@<platform>`, `geo:<locality>`, `did:<key>`, and free text.
  - Toggles `.sr-hidden` across creator rows and drawer panels.
  - Displays `# NO MATCHING RECORDS IN LOCAL REGISTRY` indicator row when empty.
- [x] **Interactive Dossier Drawer & Attestations**:
  - Dynamic attestation tally badges `[#<slug> · N★]`.
  - Authenticated toggling via `/creator/<creator_id>/tag/<tag_slug>/attest/`.
  - Quick `+ Attest Tag...` select dropdown for rapid tagging.
  - `[OWNER]` badge for claimed creators.

---

### 6. Phase 6 — Priority Sequencer, Nostr Kind 30024 Export & Instant Claim Handshake
- [x] **Nostr Kind 30024 Curator Set Serializer (`apps/core/nostr.py`)**:
  - NIP-33 parameterized replaceable event compilation (`serialize_curator_registry_event`).
  - Schnorr signature verification over challenge tokens (`verify_nostr_claim_signature`).
  - Bech32 npub decoding helper (`decode_npub`).
- [x] **Cryptographic Nostr Claim Flow**:
  - Endpoint `POST /creator/<creator_id>/claim/nostr/` (`NostrClaimVerifyView`).
  - Instant claim handshake from drawer UI (`⚡ Claim with Nostr Key`).
- [x] **Batch Priority Normalization & Sequencer**:
  - Endpoint `POST /registry/reorder/` (`BatchReorderRegistryView`).
  - Live reordering controls `[▲]` / `[▼]` with client-side synchronization (`registry_reorder.js`).
  - Export endpoint support for `?format=nostr_30024`.
- [x] **100% Green Test Suite & Lint Integrity**:
  - 78/78 tests passing (`uv run python manage.py test apps.core`).
  - 0 ruff lint errors (`uv run ruff check .`).

---

### 7. Phase 7 — Repository Hardening, Blossom Support & Developer Guide
- [x] **Schema Enrichment: Blossom BUD-01 Media**:
  - Added `avatar_url` (URLField) and `avatar_blossom_hash` (CharField, max 64) to `Creator`.
  - Applied migration `0008_creator_avatar_fields.py`.
  - Enriched `leaderboard.html` drawer to render creator avatars and Blossom BUD-01 badges.
- [x] **Docker & Environment Packaging**:
  - Hardened multi-stage `Dockerfile` with `uv` and unprivileged runtime user.
  - Created `.env.example` covering all required Django, OIDC, Locality, and Blossom variables.
- [x] **Canonical Documentation**:
  - Authored comprehensive [`CLAR_DEVELOPER_GUIDE.md`](file:///Users/macuser/CODE_BASE/iyou_clar/CLAR_DEVELOPER_GUIDE.md) detailing architecture, 11-app roster, cryptography, multi-tier taxonomy, Nostr Kind 30024, geographic vote stamping, and endpoint matrix.
- [x] **Verified & Hardened Test Suite**:
  - **79 / 79 tests passing** (`uv run python manage.py test apps.core`).
  - **0 ruff lint errors** (`uv run ruff check .`).

---

## Phase 8 — Smart Creator Scout & Phase 6 Curator Milestones (Upcoming Blueprint)
*Governed by [`docs/SMART_SCOUT_AND_PHASE6_SPEC.md`](docs/SMART_SCOUT_AND_PHASE6_SPEC.md)*

### Milestone 6A: Priority Sequencer & Nostr 30024 Export
- [x] **Baseline Template Path Alignment**:
  - Configured `TEMPLATES[0]["DIRS"] = [BASE_DIR / "templates"]` in `config/settings.py` resolving canonical `templates/includes/_persona_enclave.html` cleanly across authenticated template renders (all tests pass green).
- [x] **Priority Sequencer Controls (`?view=registry`)**:
  - Integrated HTML5 drag-and-drop handles and accessible `[ ▲ ]` / `[ ▼ ]` controls in `leaderboard.html` and `registry_reorder.js`.
  - Atomic priority updates via `POST /registry/reorder/` updating `CuratorVote.priority` (`1..N`).
  - Client-side dynamic recalculation of `#1` Dominance Ratios with `.flash-row` feedback animation.
- [x] **Nostr Kind 30024 Compliance**:
  - Export endpoint `GET /export/?format=nostr_30024` serializes NIP-33 event dictionary with `["d", "iyou_clar_registry"]`, ranked `["creator", id, name, priority]`, `["link", id, url, platform]`, and `["t", slug]` tags compliant with `OMNI-CREATOR-SPEC-V1` §3.3.

### Milestone 6B: Public Curator Permalinks, Manifest API & OG Cards
- [x] **Public Roster URL Routing**:
  - Implemented `/@<str:handle>/` (`curator_roster_by_handle`) and `/u/<path:did>/` (`curator_roster_by_did`) routes in `apps/core/urls.py` dispatching to `CuratorPublicRosterView`.
  - Resolves curators by `@handle`, plain username, or `did:key:...` identifier.
- [x] **Public Read-Only Curation Template**:
  - Authored `apps/core/templates/core/curator_roster.html` rendering curator header, ranked priority picks, pillar filter pills (`?pillar=<slug>`), niche tags, platform link hub, and export button.
  - Added `[ 🔗 Copy Public Roster Link ]` button in `leaderboard.html` (`?view=registry`).
- [x] **Social Unfurling Open Graph / Twitter Cards**:
  - Injected dynamic meta tags in `base.html` (`{% block meta_og %}`) and `curator_roster.html`: `og:title`, `og:description` ("Curated by @alice: #1 Pick · #2 Pick..."), `og:type="profile"`, `og:url`, and `twitter:card="summary_large_image"`.
- [x] **Canonical Creator Manifest API (`OMNI-CREATOR-SPEC-V1` §3.2)**:
  - Implemented `GET /api/v1/creators/<uuid:creator_id>/manifest.json` and `GET /api/v1/creators/by-handle/@<str:handle>/manifest.json` returning schema-compliant metadata, verified taxonomy, platform links, and curation dominance ratios.
- [x] **Lazy-Loaded Dossier Previews**:
  - Created pure-Python helper `apps/core/media_embeds.py` safely deriving embed URLs for YouTube (`youtube-nocookie.com`), Spotify (`open.spotify.com/embed`), and SoundCloud without network calls.
  - Added `[ ▶ Load Sample Preview ]` button inside dossier drawers (`<tr class="drawer-panel">`) in both `leaderboard.html` and `curator_roster.html`, injecting sandboxed `<iframe>` only on explicit click.
- [x] **Comprehensive Test Suite**:
  - Added 14 new tests in `apps/core/tests.py` covering public rosters, manifest API, media embeds helper, and OG unfurling; 93/93 tests passing green with 0 ruff errors.

### Milestone 6C: Deterministic Link Harvester & Smart Scout Drawer
- [x] **Deterministic Harvester Engine (`apps/core/harvester.py`)**:
  - Implemented SSRF-safe HTTP client (`validate_public_url` blocking loopback, private, carrier-grade NAT, multicast, and link-local ranges; 3.0s timeout, max 512KB payload, max 3 redirects).
  - Multi-source link extraction from seed pages parsing `<title>`, OpenGraph metadata, `<a href>`, `<link rel="me">`, and Schema.org JSON-LD `sameAs` arrays.
  - Integrated Odesli / Songlink API (`resolve_odesli_links`) and MusicBrainz API (`search_musicbrainz_artist`) for cross-platform music ID resolution.
  - Platform normalization & parameter hygiene (`clean_tracking_params`) stripping `utm_*`, `si`, `fbclid`, and resolving canonical URLs to 18 seeded `SocialPlatform`s.
- [x] **Grounded LLM Extractor & Anti-Hallucination Gate (`apps/core/scout.py`)**:
  - Pluggable provider adapter supporting `SCOUT_LLM_BASE_URL`, `SCOUT_LLM_API_KEY`, and `SCOUT_LLM_MODEL` (Gemini, OpenAI-compatible, Ollama).
  - Grounded prompt enforcing extraction strictly from harvested URLs.
  - Hard validator gate pruning any LLM candidate URL absent from the deterministic harvested set (zero blind hallucinations).
  - Deterministic fallback when LLM is unconfigured, unreachable, or returns invalid payloads.
  - Automatic existing creator deduplication & enrichment matching against database URLs and names.
- [x] **Interactive Staged Review & Duplicate Enrichment Gate**:
  - Interactive Scout preview drawer in `leaderboard.html` allowing curators to check/uncheck candidate links, edit bio, and select tags.
  - Dedicated API endpoints: `POST /api/v1/scout/preview/` and `POST /api/v1/scout/commit/`.
  - Atomic database commit logic: enriches existing `Creator` records by merging new links (`uq_social_link_per_creator`) without duplication, creates tags & attestations, and records user's `CuratorVote`.

### Milestone 6D: Batch 50 Scout Queue
- [x] **Batch Input Parser & Queue**:
  - Multi-tab UI in `leaderboard.html`: `[ ⚡ Single Scout ]`, `[ 📋 Batch 50 ]`, `[ ✍️ Manual Entry ]`.
  - Client-side line counter and limit enforcement (`0 / 50 items`) in `smart_scout.js`.
  - Parallel background scouting via `concurrent.futures.ThreadPoolExecutor` in `ScoutPreviewView`.
- [x] **Bulk Staged Review & Ingest**:
  - Staged review cards rendering candidate badges (`[ NEW LISTING ]` vs `[ EXISTING · MERGES NEW LINKS ]`), link selection checkboxes, editable name/pillar inputs.
  - Bulk atomic commit via `POST /api/v1/scout/commit/` saving all staged creators and redirecting to `?view=registry`.
- [x] **Comprehensive Test Suite & Quality Assurance**:
  - Added 17 unit & integration tests covering SSRF safety, tracking parameter removal, HTML metadata parsing, Odesli / MusicBrainz mock resolution, LLM anti-hallucination pruning, deterministic fallback, preview validation, and atomic commit/enrichment logic.
  - **110 / 110 tests passing** (`uv run python manage.py test`).
  - **0 ruff lint errors** (`uv run ruff check .`).





