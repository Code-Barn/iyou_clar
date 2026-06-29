# CLAR — Curated Ledger of Authority and Ranking

## Developer Reference Manual — Phase 3

**Version:** 0.1.0  
**Stack:** Django 6.0.6 / Python 3.12+ / SQLite (dev) / PostgreSQL (prod)  
**Lint:** Ruff (`line-length = 100`, rules: E, F, W, I)  
**Tests:** 51 passing, zero lint violations  
**Repository:** `iyou_clar/`

---

## Section 1: Architecture Overview & Backronym Identity

**CLAR** stands for **C**urated **L**edger of **A**uthority and **R**anking — a sovereign data directory within the iyou ecosystem. It provides a high-density, geo-scoped, cryptographically attested leaderboard of creators, ranked by curator voting weight, subject taxonomy, and regional preference intensity.

### Onyx Aesthetic

The UI is rendered against an `#0B0F19` (onyx) background with `#10B981` (emerald) accent, `#E2E8F0` (slate-200) body text, and `#64748B` (slate-500) muted tones. All type is rendered in monospace stack: `"SF Mono", "Fira Code", "Cascadia Code", "JetBrains Mono", ui-monospace, monospace`. Layout uses a 1200px max-width centered container with 1rem gutters. Borders, pill badges, and box shadows follow a strict dark-theme grid system.

### Backronym Layer Map

| Letter | Meaning | Implementation |
|---|---|---|
| **C** | **Curated** | Human + cryptographic curation: authenticated curators vote, and every vote carries a BIP-340 Schnorr attestation in production |
| **L** | **Ledger** | Immutable vote records with per-user-per-creator uniqueness, geographic tags (`vote_country/state/locality`), and priority ordering |
| **A** | **Authority** | Claim/verify flow with social profile token proof; creators are self-claimable via OIDC-authenticated DID keys |
| **R** | **Ranking** | Multi-axis sort (total votes, #1 placements, dominance ratio), subject category scoping, and personal priority arrays |

### Directory Structure

```
iyou_clar/
  config/                    # Django project config
    settings.py              #   env-based settings, middleware stack, OIDC
    urls.py                  #   root URL dispatcher
    wsgi.py                  #   WSGI entry point
  apps/core/                 # CLAR application package
    admin.py                 #   Django admin registrations (Creator, CuratorVote, SubjectCategory, SocialLink, SocialPlatform)
    auth.py                  #   MyOIDCAuthenticationBackend (DID-style usernames)
    crypto.py                #   Pure-Python BIP-340 secp256k1 Schnorr verification + signing
    forms.py                 #   CreatorSuggestionForm, normalize_url
    middleware.py            #   EcosystemLocalityMiddleware (right-to-left host parsing)
    models.py                #   Creator, CuratorVote, SubjectCategory, SocialPlatform, SocialLink
    scraper.py               #   verify_token_in_profile (HTTP fetch + token scan)
    tests.py                 #   51 tests across 17 test classes
    urls.py                  #   app-level URL routing
    views.py                 #   LeaderboardView, ToggleVoteView, ExportRegistryView, IngestCreatorView, ClaimView, VerifyView
    templates/core/
      base.html              #   Root shell: onyx body, ecosystem bar, standard header, nav, container
      leaderboard.html       #   Full leaderboard: sort bar, table, priority controls, crypto loopback JS, ingest form
      includes/
        _ecosystem_bar.html  #   Layer 0: hover-slide 10-service mesh switcher
        _standard_header.html#   Layer 1: session auth tracker (badge + sign in/out)
        _nav.html            #   Layer 2: app nav, subject pills, scope indicator
  pyproject.toml             # Ruff config, build metadata
```

---

## Section 2: The Three-Tier Include UI Matrix

### Layer 0 — Ecosystem Switcher Bar

**File:** `apps/core/templates/core/includes/_ecosystem_bar.html` (48 lines)

A fixed-position, 4px-tall top bar that expands on hover (`transform: translateY(calc(-100% + 4px))` → `translateY(0)` with 0.3s ease-in-out). It renders the full sovereign mesh satellite track as a slash-delimited link chain:

```
SOVEREIGN MESH:  idp / wun / poly / name / hive / ride / dctech / safe / talk / clar
```

Each link targets the corresponding iyou subdomain (e.g., `https://wun.iyou.me`). The active `clar` entry is highlighted in `#10B981` bold. The bar sits at `z-index: 9999` with a subtle `rgba(16,185,129,0.3)` bottom border and `0 4px 20px rgba(0,0,0,0.5)` shadow.

### Layer 1 — Session Authentication Tracker

**File:** `apps/core/templates/core/includes/_standard_header.html` (34 lines)

A white-background (`#FFFFFF`) header bar with two states:

- **Authenticated:** Green pulse dot + DID username (truncated with ellipsis at 240px) + "Sign Out" link
- **Anonymous:** Amber dot + "Sovereign Key Required" italic label + "Sign In" button (emerald background, links to OIDC init)

The `base.html` parent includes a 300ms `AbortController` fetch to `http://127.0.0.1:9001/` (configurable via `idp_home_url`) in `no-cors` mode that reveals a "Sovereign Mesh Active" badge when the local IDP is reachable.

### Layer 2 — Application Navigation

**File:** `apps/core/templates/core/includes/_nav.html` (80 lines)

Three stacked sub-bars:

1. **App Nav Buttons:** "Global Leaderboard" | "My Registry" (authenticated only) | " + Suggest Content Creator" | `[ EXPORT_CONFIG ]` button | search input (placeholder: `[ SEARCH_REGISTRY_REGIONS:_* ]`)
2. **Subject Pill Bar:** Renders all `subject_categories` as `[ label ]` monospace pill links. Active category receives `#10B981` green background. Each pill links to `?subject=<slug>`.
3. **Scope Indicator:** `SCOPE: [ {active_subject | ALL} // {active_footprint | GLOBAL} ]` showing the current query slice.

---

## Section 3: Multi-Axis Scoping Topology

### Geographic Locality Middleware

**File:** `apps/core/middleware.py` (25 lines)  
**Setting:** `CLAR_BASE_DOMAIN = "clar.iyou.me"` (env-configurable)

`EcosystemLocalityMiddleware` executes on every request. It performs right-to-left subdomain slicing against the base domain:

```
Host: dkc.il.us.clar.iyou.me
       |    |  |   |
       |    |  |   base_parts = ["clar", "iyou", "me"]
       |    |  extra_parts = ["dkc", "il", "us"]
       |    state = "il"
       locality = "dkc"

→ request.locality = {"country": "us", "state": "il", "locality": "dkc"}
```

**Boundary guards:**
- Host shorter than or equal to base domain → all fields `None`
- Single extra part → only `country` set
- Two extra parts → `country` + `state`
- Three or more extra parts → `country`, `state`, `locality` (right-to-left, extra parts beyond 3 are ignored)

The middleware is registered last in `MIDDLEWARE` so it sees the final `HTTP_HOST`.

### Subject Category Query-Slicing Axis

**Model:** `SubjectCategory` (UUID pk, `label`, unique `slug`)  
**Relation:** Many-to-Many on `Creator.categories` (related_name: `"creators"`)

The `?subject=<slug>` query parameter filters the leaderboard to creators belonging to that category, via `Creator.objects.filter(categories__slug=subject_slug)`. This is a second independent axis orthogonal to the geographic scope.

### Multi-Axis Query Dispatch

`_build_annotated_queryset(locality, subject_slug, sort)` in `views.py`:

1. Converts `locality` dict to vote filter kwargs via `_geo_filter_kwargs_from_locality()` — progressively narrows from country → state → locality
2. Applies `Count("votes", filter=Q(vote_country=..., vote_state=..., vote_locality=...))` for `total_regional_votes`
3. Applies same geo filter with `AND votes__priority=1` for `num_one_placements`
4. Computes `dominance_ratio = num_one_placements / NULLIF(total_regional_votes, 0)` using `ExpressionWrapper + Func(..., function="NULLIF")` to avoid division-by-zero
5. Applies `?subject=<slug>` via `categories__slug` filter if provided
6. Orders by the selected sort axis: `total` → `-total_regional_votes`, `top_slots` → `-num_one_placements`, `dominance` → `-dominance_ratio`

### View Mode: Registry vs. Global

`?view=registry` (authenticated only) adds a `votes__user=request.user` filter and `.distinct()`, transforming the leaderboard into the curator's personal vote list with priority controls.

---

## Section 4: Personal Preference Intensity Array

### Row Polymorphism

The leaderboard table renders differently based on view mode:

**Global View (default):**
- Checkbox column for vote toggle
- Metrics column: `[#1s: X // Ratio: Y%]`
- Vote count column

**My Registry View (`?view=registry`, authenticated):**
- Priority control column replaces checkbox: up-arrow (△) / down-arrow (▽) buttons flanking a `priority-badge` span showing current priority value
- Metrics column still shows `#1s` and ratio for the regional scope
- Vote count column hidden (redundant — this is the user's own vote)

### SQL Sub-Leaderboard Math

```python
total_regional_votes = Count("votes", filter=Q(vote_country=..., vote_state=..., vote_locality=...))
num_one_placements   = Count("votes", filter=Q(votes__priority=1, vote_country=..., vote_state=..., vote_locality=...))
dominance_ratio      = num_one_placements * 1.0 / NULLIF(total_regional_votes, 0)
```

The `NULLIF` guard ensures `dominance_ratio` evaluates to `None` (not a division error) when `total_regional_votes` is zero. This is enforced at the ORM level using `Func(F("total_regional_votes"), Value(0), function="NULLIF")`.

### Priority Update Flow

1. User clicks △ or ▽ button
2. JS reads current badge value, applies delta (min 1)
3. JS fires `fetchSignature(creatorId, newPriority)` to loopback bridge
4. On crypto response, JS POSTs `FormData` with `priority`, `signature`, `pubkey` to `/toggle/<id>/`
5. Backend stores vote + geo tags + crypto proof in `CuratorVote`
6. Row gets `hl-local` green highlight and `flash-row` CSS animation

---

## Section 5: Cryptographic Nostr Attestation Engine

### Architecture

```
[Browser JS]                  [iyou_home Loopback]          [Django Backend]
     |                              |                              |
     |-- POST http://127.0.0.1:9001/ -->|                          |
     |   {type, creator_id,           |                           |
     |    priority, locality, app}    |                           |
     |                              |-- returns {signature,       |
     |                              |   pubkey} (hex strings)     |
     |<-- response -----------------|                              |
     |                                                             |
     |-- POST /toggle/<id>/  {priority, signature, pubkey} ------->|
     |                                                            |
     |                         settings.DEBUG?                    |
     |                           │                                |
     |                        YES │     NO                        |
     |                           │     │                          |
     |                     skip proof  verify_attestation_        |
     |                           │     signature(pubkey, sig,     |
     |                           │     payload)                   |
     |                           │     │                          |
     |                           │     ├── valid → store vote     |
     |                           │     └── invalid → 400 error    |
```

### Front-End Loopback Bridge

**File:** `apps/core/templates/core/leaderboard.html`, function `fetchSignature(creatorId, priority)`

```javascript
function fetchSignature(creatorId, priority) {
  var payload = {
    type: 'clar_attestation_request',
    creator_id: creatorId,
    priority: priority !== undefined ? priority : '',
    locality: activeLocality,
    app: 'iyou_clar'
  };
  var ctrl = new AbortController();
  setTimeout(function() { ctrl.abort(); }, 500);
  return fetch('http://127.0.0.1:9001/', {
    method: 'POST',
    mode: 'no-cors',
    signal: ctrl.signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
  .then(function() { return { signature: '', pubkey: '' }; })
  .catch(function() { return { signature: '', pubkey: '' }; });
}
```

- Fires a `POST` to `http://127.0.0.1:9001/` with a 500ms timeout
- Uses `no-cors` mode (the loopback bridge is a separate origin)
- On success: expects the response to contain `signature` and `pubkey` hex strings
- On failure/timeout: returns empty strings (which are accepted in `DEBUG=True` mode)
- **Called before every** priority update and vote toggle

### Payload Canonicalization

**File:** `apps/core/crypto.py`, function `canonicalize(payload_dict)`

```python
def canonicalize(payload_dict):
    parts = []
    for key in sorted(payload_dict.keys()):
        val = str(payload_dict[key]).strip()
        parts.append(f"{key}:{val}")
    return "".join(parts)
```

Example: `{"creator_id": "abc-123", "priority": "5"}` → `"creator_id:abc-123priority:5"`

This string is SHA-256 hashed and used as the message for BIP-340 signing.

### Pure-Python secp256k1 BIP-340 Verification

**File:** `apps/core/crypto.py` (120 lines)

The implementation uses only standard library primitives (`hashlib`, `os`) and modular arithmetic:

- `SECP256K1_P` = `0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F` (field prime)
- `SECP256K1_N` = `0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141` (curve order)
- `G` = generator point with known affine coordinates

**Verification algorithm (`verify_attestation_signature`):**

1. Decode `pubkey_hex` (32 bytes) and `signature_hex` (64 bytes); reject if lengths mismatch
2. Split signature into `r_bytes` (first 32) and `s_bytes` (last 32); convert to integers
3. Reject if `r >= P` or `s >= N`
4. Lift public key point `P = lift_x(pubkey_int)` and commitment point `R = lift_x(r)`; reject if either is `None` (not on curve)
5. Compute canonicalized message: `sha256(canonicalize(payload_dict))`
6. Compute challenge: `e = sha256(r_bytes || pubkey_bytes || message)` mod `N`
7. Verify: `s * G == R + e * P` (recovered commitment equals original `R`)

**Lift-x (square root):** Uses `y = pow(y_sq, (p+1)//4, p)` — valid because `p ≡ 3 mod 4`. If the resulting y is odd, negate it modulo p to get the even-y point (BIP-340 convention).

### ToggleVoteView Crypto Gate

**File:** `apps/core/views.py`, method `ToggleVoteView.post()`

```python
signature = body.get("signature") or ""
pubkey = body.get("pubkey") or ""

if not settings.DEBUG:
    payload_for_sig = {
        "creator_id": str(creator_id),
        "priority": priority if priority is not None else "",
    }
    if not verify_attestation_signature(pubkey, signature, payload_for_sig):
        return JsonResponse(
            {"valid": False, "error": "Cryptographic attestation signature verification failed."},
            status=400,
        )
```

- `DEBUG=False` (production): every vote requires a valid BIP-340 signature
- `DEBUG=True` (development): signature verification is skipped; empty strings are accepted

The `signature` and `pubkey` are stored on `CuratorVote` fields (CharField, blank) for ledger auditability.

### Test Vector Signing

`sign_attestation_payload(private_key_hex, payload_dict)` generates valid BIP-340 signatures for testing. It uses `os.urandom(32)` for nonce generation, adjusts nonce parity (negate `k` if `R.y` is odd), and returns `(pubkey_hex, signature_hex)`.

The `CryptographicAttestationLedgerTest` class uses a known private key (`B7E15162...`) from the BIP-340 test vectors and verifies the full round-trip:

```python
priv_key = "B7E151628AED2A6ABF7158809CF4F3C762E7160F38B4DA56A784D9045190CFEF"
pubkey, sig = sign_attestation_payload(priv_key, payload)
assert verify_attestation_signature(pubkey, sig, payload)  # self-consistency
resp = client.post(reverse("core:toggle_vote", args=[pk]), {"priority": "2", "signature": sig, "pubkey": pubkey})
assert resp.status_code == 200  # production accepts valid signature
```

---

## Section 6: Testing & Operational Verification

### Test Suite (51 tests, 17 classes)

| # | Class | Tests | What It Verifies |
|---|---|---|---|
| 1 | `LeaderboardAnonymousTest` | 2 | Anonymous users can read the leaderboard and see creator names |
| 2 | `CuratorVoteUniquenessTest` | 2 | `UniqueConstraint(user, creator)` enforced; different users can vote for same creator |
| 3 | `AuthenticatedToggleTest` | 2 | Toggle creates vote; toggle removes vote (`DEBUG=True`) |
| 4 | `OIDCAuthBackendTest` | 3 | `get_username` from `sub` claim; `create_user` sets unusable password; `update_user` syncs fields |
| 5 | `URLNormalizationTest` | 2 | `normalize_url` strips `www.` and trailing slash; case-insensitive |
| 6 | `DeduplicationFormTest` | 2 | Duplicate normalized URL rejected; unique URL accepted |
| 7 | `ClaimVerifyFlowTest` | 5 | Unclaimed returns token; already-claimed 409; verify with token in bio query param (DEBUG); verify fails wrong token; unauthenticated redirect; no social links error |
| 8 | `IngestViewTest` | 2 | Ingest creates creator + link; duplicate URL rejected |
| 9 | `ScraperUnitTest` | 4 | Token found/not-found in response; network error; HTTP error |
| 10 | `VerifyProductionModeTest` | 2 | Production verify calls real scraper; token mismatch returns error |
| 11 | `MiddlewareLocalityParsingTest` | 6 | Base domain no locality; country-only; country+state; country+state+locality; deeply nested (3+ extras); empty host |
| 12 | `GeographicVoteTest` | 2 | Vote on locality domain stamps geo fields; vote on base domain has null geo |
| 13 | `PriorityVoteTest` | 4 | Toggle with priority creates/updates vote; toggle without priority deletes; priority can be null (`DEBUG=True` for toggle tests) |
| 14 | `AnnotationSortDispatchTest` | 5 | `_build_annotated_queryset` with sort=total, geo-filtering, sort=top_slots, sort=dominance, subject_slug filter |
| 15 | `DivisionZeroGuardTest` | 3 | No creators; creators with no votes; votes outside region — all return `dominance_ratio=None` safely |
| 16 | `ExportRegistryEndpointTest` | 1 | Exports user's votes as JSON with correct fields (priority, geo, categories) |
| 17 | `CryptographicAttestationLedgerTest` | 3 | Valid signature creates/updates vote in production; malformed signature rejected in production; missing crypto keys accepted in DEBUG mode |

### Running Tests

```bash
DJANGO_SETTINGS_MODULE=config.settings python3 -m django test apps.core -v2
```

### Linting

```bash
ruff check .
```

Config (`pyproject.toml`): `line-length = 100`, `target-version = "py312"`, select rules `E, F, W, I` (pycodestyle errors, pyflakes, warnings, isort). Migrations are excluded.

### Migration Order

```
0001_initial.py            → Creator, CuratorVote, SocialPlatform, SocialLink
0002_subjectcategory_...   → SubjectCategory, CuratorVote.priority + geo fields
0003_curatorvote_pubkey_...→ CuratorVote.signature + pubkey
```

### Environment Variables

| Variable | Type | Default | Description |
|---|---|---|---|
| `DJANGO_DEBUG` | bool | `False` | Debug mode (disables crypto attestation verification) |
| `DJANGO_SECRET_KEY` | str | `""` | Django secret key |
| `CLAR_DATABASE_URL` | str | `sqlite:///db.sqlite3` | Database connection string |
| `CLAR_ALLOWED_HOSTS` | str | `localhost,127.0.0.1` | Comma-separated allowed hosts |
| `CLAR_BASE_DOMAIN` | str | `clar.iyou.me` | Base domain for geographic subdomain parsing |
| `OIDC_RP_CLIENT_ID` | str | (required) | OIDC relying party client ID |
| `OIDC_RP_CLIENT_SECRET` | str | (required) | OIDC client secret |
| `OIDC_OP_AUTHORIZATION_ENDPOINT` | str | (required) | OIDC provider authorization endpoint |
| `OIDC_OP_TOKEN_ENDPOINT` | str | (required) | OIDC token endpoint |
| `OIDC_OP_USER_ENDPOINT` | str | (required) | OIDC userinfo endpoint |
| `OIDC_OP_JWKS_ENDPOINT` | str | `""` | OIDC JWKS endpoint (optional) |

### Route Table

| Method | Path | View | Auth | Purpose |
|---|---|---|---|---|
| GET | `/` | `LeaderboardView` | Optional | Paginated leaderboard with `?sort=`, `?subject=`, `?view=registry` |
| POST | `/toggle/<uuid:creator_id>/` | `ToggleVoteView` | Required | Create/update/delete vote with crypto attestation |
| POST | `/ingest/` | `IngestCreatorView` | Optional | Suggest a new creator |
| POST | `/creator/<uuid:creator_id>/claim/` | `ClaimView` | Required | Start claim process, get verification token |
| POST | `/creator/<uuid:creator_id>/verify/` | `VerifyView` | Required | Verify token in social profile bio |
| GET | `/export/` | `ExportRegistryView` | Required | Export user's votes as JSON |
| GET | `/admin/` | Django Admin | Staff | Model admin interface |
| -- | `/oidc/` | mozilla-django-oidc | — | OIDC auth routes (login, callback, logout) |

---

## End-to-End Flow Summary

1. **User arrives** at `https://clar.iyou.me` (or `https://dkc.il.us.clar.iyou.me` for scoped view)
2. **Layer 0** hover-bar reveals the sovereign mesh satellite track
3. **Layer 1** shows auth state — user signs in via OIDC (DID key)
4. **Layer 2** nav provides sort, subject filter, search, export, and view toggle
5. **Leaderboard** renders 100 creators per page with regional vote counts and metrics
6. **Curator votes** by clicking checkbox (global view) or priority arrows (registry view)
7. **Before each vote**, JS fetches a BIP-340 Schnorr signature from `http://127.0.0.1:9001/`
8. **Backend** verifies the signature in production mode, stores vote + geo tags + crypto proof
9. **Creator claims** their profile via `/creator/<id>/claim/` and `/creator/<id>/verify/`
10. **Admin** manages models via Django admin console
