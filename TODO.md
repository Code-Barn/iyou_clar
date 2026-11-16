# TODO — iyou_clar (Directory Ledger)

**Orchestrated from:** `omni_social` (central hub)  
**Last synced:** 2026-11-15 (v1.0 Milestone Baseline)  
**Test Suite:** 173 / 173 passing (100% Green)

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

- [x] **Scope alignment:** Verify `OIDC_RP_SCOPES = "openid profile email"` in settings.py.
- [x] **Rule 1 — Proxy Header:** `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` in `settings.py`.
- [x] **Rule 2 — Public Client:** Backend inherits `auth.Backend`, zero-secret public client.
- [x] **Rule 3 — Instance State Relay:** Callback view overrides `get_backend_kwargs()`.
- [x] **Rule 4 — Sovereign Profile Anchoring:** `get_username()` pinned to `sub` claim.
- [x] **Privilege evaluation:** `settings.ADMIN_DID` evaluation with `update_fields`.
- [x] **Dirty-flag pattern:** `user.save()` only executes when state actually changes.
- [x] **Exception guard:** Exception handling on all back-channel HTTP calls.
- [x] **Secret stripping:** Zero secret in runtime configs.
- [x] **Rule 5 — Logout View:** `path("oidc/logout/", OIDCLogoutView.as_view(), name="oidc_logout")` in `config/urls.py`, `LOGOUT_REDIRECT_URL = "/"`.

## Layer 2 — App-Specific & Hygiene

- [x] **Tailwind CSS Standardization:** Zero raw inline CSS styles; responsive typography and drawer panels compiled via `npm run build:css`.
- [x] **Ecosystem Doc Organization:** Standardized layout with root `AGENT.md`, `README.md`, `CLAR_DEVELOPER_GUIDE.md`, `docs/CLAR_DEVELOPER_GUIDE.md`, and `docs/ecosystem_shared/`.

---

## Phase 4 Roadmap — Sovereign Creator Directory & Discovery Mesh

**Status:** Completed

### 1. Baseline Hygiene & Test Integrity
- [x] **Fix `base.html` Template Syntax**: Add `{% load static %}` to line 1 of `apps/core/templates/core/base.html`.
- [x] **Verify 56/56 Baseline**: Confirm all unit tests pass with zero regressions.

### 2. The Sovereign Platform Link Hub ("How to Find Me")
- [x] **Enrich `SocialPlatform` Model**: Added `icon_slug`, `base_url_pattern`, `order_rank`.
- [x] **Enrich `SocialLink` Model**: Added `handle_display`, `is_primary`, `is_verified`.
- [x] **Seed Canonical Platform Registry**: Idempotent migration `0006_seed_canonical_platforms.py` and management command `seed_platforms.py` (18 platforms seeded).

### 3. Multi-Tier Taxonomy & Attestation Engine
- [x] **`SubjectTag` Hierarchical Schema**: Fields: `label`, `slug`, `tier` (`PILLAR`, `SUBGENRE`, `NICHE`), `parent`.
- [x] **Tag Attestation & Consensus Logic**: `CreatorTagAttestation` schema with `UniqueConstraint(creator, tag, user)`, `Creator.get_consensus_tags(threshold=3)`.

### 4. Anti-Silo Discovery & Table UI Upgrades
- [x] **Multi-Axis View Navigation**: `[ 🌐 Global ]`, `[ 🔥 Velocity ]`, `[ 👥 Curators ]`, `[ ⭐ My Registry ]`.
- [x] **High-Density Row Accordion / Drawer**: Expandable `<tr class="drawer-panel">` displaying bio, link hub matrix, verification status, and tag attestation tallies.
- [x] **Inline Monochromatic Platform Badges**: Rendered compact platform badges in the primary table row.

---

## Phase 5 — Multi-Vector Search & Curator Tag Consensus

- [x] **Tokenized Monospace Search Engine (`registry_filter.js`)**: Real-time token parsing for `tag:<slug>`, `#<slug>`, `platform:<slug>`, `@<platform>`, `geo:<locality>`, `did:<key>`, and free text.
- [x] **Interactive Dossier Drawer & Attestations**: Dynamic attestation tally badges `[#<slug> · N★]` and rapid tagging dropdown.

---

## Phase 6 — Priority Sequencer, Nostr Kind 30024 Export & Instant Claim Handshake

- [x] **Nostr Kind 30024 Curator Set Serializer (`apps/core/nostr.py`)**: NIP-33 parameterized replaceable event compilation.
- [x] **Cryptographic Nostr Claim Flow**: Endpoint `POST /creator/<creator_id>/claim/nostr/` (`NostrClaimVerifyView`).
- [x] **Batch Priority Normalization & Sequencer**: Endpoint `POST /registry/reorder/` (`BatchReorderRegistryView`).

---

## Phase 7 — Repository Hardening & Blossom BUD-01 Media Support

- [x] **Schema Enrichment: Blossom BUD-01 Media**: Added `avatar_url` and `avatar_blossom_hash` to `Creator`.
- [x] **Docker & Environment Packaging**: Multi-stage `Dockerfile` with `uv` and unprivileged runtime user.
- [x] **Canonical Documentation**: Authored `CLAR_DEVELOPER_GUIDE.md`.

---

## Phase 8 — Smart Creator Scout (Milestones 6A - 6D)

- [x] **Milestone 6A: Priority Sequencer Controls & Kind 30024 Export** (Drag-and-drop handles, `?format=nostr_30024`).
- [x] **Milestone 6B: Public Curator Permalinks, Manifest API & OG Cards** (`/@<handle>/`, `/u/<did>/`, `OMNI-CREATOR-SPEC-V1` JSON manifest).
- [x] **Milestone 6C: Deterministic Link Harvester & Smart Scout Drawer** (SSRF-safe client, MusicBrainz, Odesli, grounded LLM extractor, anti-hallucination gate).
- [x] **Milestone 6D: Batch 50 Scout Queue** (Multi-tab batch UI, parallel background scouting, deduplication commit).

---

## Phase 9 — Cross-Satellite Drawer Integration (`HEAR_BASE_URL` & Jump Pills)

- [x] **`HEAR_BASE_URL` Configuration**: Added `HEAR_BASE_URL` in `config/settings.py`, `.env.example`, and `apps/core/context_processors.py`.
- [x] **Dossier Drawer Cross-Satellite Pills**: Added `[ 🎧 Listen on iyou_hear ↗ ]` alongside `iyou_show`, `iyou_muse`, and `iyou_life` pills in `<tr class="drawer-panel">` in both `leaderboard.html` and `curator_roster.html`.

---

## Phase 10 — Public Cross-Satellite Creator Search & Directory API

- [x] **`CreatorSearchApiView` (`GET /api/v1/creators/search/`)**:
  - Full substring matching on `canonical_name`, `slug_or_handle`, `bio`, and `SocialLink.url`.
  - Filter parameters: `?pillar=`, `?lifecycle=`, `?media=`, `?limit=`.
  - CORS enabled (`Access-Control-Allow-Origin: *`) for satellite consumption.
  - Formatted strictly according to `OMNI-CREATOR-SPEC-V1`.

---

## Phase 11 — Global NIP-05 & SSRF-Safe `rel="me"` Backlink Verification

- [x] **Global NIP-05 Endpoint (`GET /.well-known/nostr.json`)**:
  - Implemented `Nip05WellKnownView` in `config/urls.py` resolving verified Nostr creators (`<handle>@clar.iyou.me`).
- [x] **SSRF-Safe Backlink Verifier (`POST /creator/<creator_id>/verify-backlink/`)**:
  - Validates creator ownership of personal website links via `rel="me"` bidirectional links or domain `/.well-known/nostr.json` proofs.
  - Strict IP safety checks preventing SSRF against internal/private infrastructure.

---

## Phase 12 — Live Nostr Relay Broadcast (`kind: 30024`) & Inbound Import

- [x] **Live Nostr Relay Broadcast**:
  - Implemented `NostrCurationPayloadView` (`GET /api/v1/registry/nostr-payload/`) generating unsigned `kind: 30024` payloads.
  - Added signing handshake in `nostr_registry.js` with local bridge client (`127.0.0.1:9001`) and NIP-07 fallback.
- [x] **Inbound Nostr Import (`POST /registry/import-nostr/`)**:
  - Accepts curator `npub` or pubkey hex, fetches Kind 30024 sets from Nostr relays, and imports attestations idempotently.

---

## Phase 13 — Leaderboard Row Readability Polish & Existing Listing Guard

- [x] **Row Visual Hierarchy**: Inline circular avatar badge, enlarged canonical name typography (`text-base sm:text-lg font-extrabold`), max 6 platform link cap with `+N more` expander pill.
- [x] **Smart Scout Guard**: Disables renaming existing listings from Smart Scout staged review cards to prevent accidental overwrite.

---

## Phase 14 — Anti-Vandalism Name Governance & Dispute System

- [x] **Schema Additions**:
  - Added `created_by`, `upstream_aliases`, `previous_slugs`, and `is_disputed` to `Creator`.
  - Created `CreatorNameProposal` model with status choices `PENDING`, `APPLIED`, `REJECTED`.
- [x] **Consensus Renaming Mechanism**:
  - Endpoint `POST /creator/<creator_id>/propose-name/` (`ProposeCreatorNameView`).
  - Automatically enacts rename when $\ge 3$ distinct curators support the proposal, archiving old slug to `previous_slugs`.
- [x] **Dispute Flagging**:
  - Endpoint `POST /creator/<creator_id>/flag-dispute/` (`FlagCreatorDisputeView`).
- [x] **Dossier UI Integration**:
  - Placed governance & uploader provenance controls inside drawer `•••` action menu, keeping verified artist headers clean.

---

## Phase 15 — Public Shareable Curator Roster Pages & One-Click Import

- [x] **Public Curator Roster (`GET /curator/@<username>/` & `/curator/<username>/`)**:
  - Implemented `PublicCuratorPageView` rendering clean public showcase with `#1 Pick` spotlight and verified `npub` beads.
- [x] **One-Click List Import**:
  - Added authenticated `[ 📥 Import to My Registry ]` action with priority preservation and duplicate resolution.

---

## Phase 16 — Public Curators Directory (`/curators/`) & NIP-07 Signing Fallback

- [x] **Public Curators Directory (`GET /curators/`)**:
  - Implemented `CuratorsIndexView` querying all active curators and bulk prefetching their `#1 Pick` cards in $O(1)$ query cost.
  - Added `[ 👥 Curators ]` navigation pill in `_nav.html`.
- [x] **NIP-07 Browser Extension Signing Fallback**:
  - Supported `window.nostr.signEvent` for both registry broadcast (`nostr_registry.js`) and profile claims (`leaderboard.html`).
  - Enhanced server verification in `NostrClaimVerifyView` to validate NIP-07 signed challenge events.
