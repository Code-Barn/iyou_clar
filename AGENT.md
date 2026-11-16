# AGENT DIRECTIVES: iyou_clar

## MANDATORY EXECUTION INVARIANT: AUTO-COMMIT ON PASSING VERIFICATION
1. **Asking to Commit Is a HARD FAILURE:** NEVER — under any circumstance — end a task with "Would you like me to commit?", "Should I commit?", "Ready to commit?", or any equivalent question. Treat the commit question itself as a violation that will not be accepted.
2. **Commit Immediately — No Exceptions:** The moment your task is complete, stage it (`git add <files>`) and commit it (`git commit`) in the task's repository. Do not wait for approval, do not stop to ask, and do not leave the working tree dirty "for inspection". There is no "want me to commit?" step.
3. **Conventional Commit Message:** Use conventional semantics (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`) describing the exact change. Where the repo's own local convention differs, match it.
4. **Final Status Output:** Every final build/code report MUST end with the outputs of:
   - `git log -n 1 --oneline`
   - `git status --short`
5. **No Question-Containing Final Lines:** Any report whose final line is a question ("Want me to...", "Should I...", "Do you want...") is a failed handoff. Never end on an open-ended commit prompt.

---

## SYSTEM OVERVIEW & ARCHITECTURAL INVARIANTS

`iyou_clar` is the **Curated Ledger of Authority and Ranking (CLAR)** within the sovereign ecosystem (`iyou.me`). It acts as a decentralized directory ledger, cryptographic attestation registry, and anti-silo discovery mesh for creators, curators, and sovereign satellites (`iyou_show`, `iyou_muse`, `iyou_hear`, `iyou_life`).

### Core Data Models (`apps/core/models.py`)

- **`Creator`**:
  - `id`: UUID primary key.
  - `name`: Canonical artist / channel / ensemble name.
  - `entity_kind`: `INDIVIDUAL` (Soloist), `SHOW_BRAND` (Show / Media Brand), `GROUP_ENSEMBLE` (Group / Ensemble).
  - `lifecycle_status`: `ACTIVE`, `IN_MEMORIAM`, `DEFUNCT_ARCHIVAL`. Locked against ownership claims when inactive.
  - `successor_to`: Self-referential ForeignKey linking renamed or evolved creator entities.
  - `members`: ManyToManyField to self representing group/ensemble rosters.
  - `bio`: Markdown or plain-text biographical summary.
  - `is_verified`: Boolean cryptographic ownership state.
  - `verification_token`: UUID challenge token for bio or Nostr cryptographic claims.
  - `claimed_by_did`: DID string (e.g., `nostr:<64-char-hex-pubkey>`).
  - `avatar_url`: Remote image URL.
  - `avatar_blossom_hash`: SHA-256 hash of media on Blossom (BUD-01) blob storage servers.
  - `created_by`: ForeignKey to `User` tracking uploader provenance (hidden from verified dossiers).
  - `upstream_aliases`: JSONField list of raw titles discovered by scrapers (e.g. `["Original Artist Name"]`).
  - `previous_slugs`: JSONField list of historical slugs preserved for permalink backwards compatibility.
  - `is_disputed`: Boolean flag indicating active community naming or identity dispute.
  - `categories` & `tags`: Hierarchical taxonomy relationships.

- **`CreatorNameProposal`**:
  - Community anti-vandalism governance mechanism for existing creator listings.
  - `creator`: Target `Creator` instance.
  - `proposed_name`: Suggested new canonical name.
  - `proposed_by`: Suggesting `User`.
  - `supporters`: ManyToManyField of `User` curators endorsing the rename.
  - `status`: `PENDING`, `APPLIED`, `REJECTED`.
  - When $\ge 3$ distinct curators support a proposal, `creator.rename_canonical()` is automatically enacted, archiving previous slug(s) to `previous_slugs` and clearing dispute flags.

- **`CreatorTagAttestation`**:
  - Curator attestation ledger for community taxonomy tags.
  - Unique constraint: `(creator, tag, user)`.
  - When $\ge 3$ distinct curators attest a tag (`Creator.get_consensus_tags(threshold=3)`), the tag automatically promotes into canonical `creator.tags`.

- **`SocialPlatform` & `SocialLink`**:
  - 18 seeded canonical platforms (`youtube`, `bandcamp`, `spotify`, `soundcloud`, `x_twitter`, etc.).
  - `SocialLink` records URLs, `handle_display`, `is_primary`, and `is_verified` (via `rel="me"` or domain proofs).

- **`CuratorVote`**:
  - Priority-weighted curator attestation (`1..N`).
  - Geographic locality stamping (`vote_country`, `vote_state`, `vote_locality`).
  - BIP-340 Schnorr signature validation in production.

---

### Core HTTP Endpoints (`apps/core/urls.py` & `config/urls.py`)

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/` | Anonymous | Global directory leaderboard & curator registry views (`?view=registry`, `?sort=velocity`). |
| `GET` | `/api/v1/creators/search/` | Anonymous (CORS) | Public Cross-Satellite Creator Search & Directory API (`?q=`, `?pillar=`, `?lifecycle=`, `?media=`, `?limit=`). |
| `GET` | `/.well-known/nostr.json` | Anonymous | Global NIP-05 creator identity resolution endpoint (`?name=<handle>`). |
| `GET` | `/api/v1/creators/<id>/manifest.json` | Anonymous | Canonical `OMNI-CREATOR-SPEC-V1` JSON manifest by UUID. |
| `GET` | `/api/v1/creators/by-handle/@<handle>/manifest.json` | Anonymous | Canonical manifest by handle or historical slug. |
| `POST` | `/creator/<id>/claim/` | Authenticated | Generate challenge verification token for creator profile claim. |
| `POST` | `/creator/<id>/claim/nostr/` | Authenticated | Cryptographic Nostr claim verification (BIP-340 / NIP-07 signed event). |
| `POST` | `/creator/<id>/verify-backlink/` | Authenticated / Owner | SSRF-safe `rel="me"` and domain `nostr.json` backlink verification. |
| `POST` | `/creator/<id>/propose-name/` | Authenticated | Submit or endorse community rename proposal (consensus threshold $\ge 3$). |
| `POST` | `/creator/<id>/flag-dispute/` | Authenticated | Flag listing for community dispute (`is_disputed=True`). |
| `GET` | `/api/v1/registry/nostr-payload/` | Authenticated | Generate unsigned Kind 30024 event payload and relay list for desktop bridge client. |
| `POST` | `/registry/import-nostr/` | Authenticated | Preview or import inbound curator Kind 30024 attestations from Nostr relays by `npub`. |
| `GET` | `/curator/@<username>/` | Anonymous | Public shareable curator roster permalink with one-click list import. |
| `GET` | `/curators/` | Anonymous | Public browsable curators directory showing active curators and #1 picks. |
| `POST` | `/toggle/<id>/` | Authenticated | Cast or update curator vote priority (1..N). |
| `POST` | `/registry/reorder/` | Authenticated | Atomic batch priority sequencer. |
| `POST` | `/creator/<id>/tag/<slug>/attest/` | Authenticated | Toggle curator tag attestation with consensus promotion. |
| `POST` | `/api/v1/scout/preview/` | Authenticated | Multi-source deterministic harvester and staged candidate preview. |
| `POST` | `/api/v1/scout/commit/` | Authenticated | Atomic commit and deduplicated enrichment gate for staged candidates. |

---

### Verification & Testing Invariants

- **Test Suite Status:** 173 / 173 tests passing green (`uv run python manage.py test`).
- **Linter Status:** 0 errors on `uv run ruff check .`.
- **System Check:** Clean on `uv run python manage.py check`.
- **Frontend Assets:** Bundled with Tailwind CSS (`npm run build:css`).
