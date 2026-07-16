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

- [ ] **Rule 1 — Proxy Header:** Add `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` to `settings.py`
- [ ] **Rule 2 — Public Client:** Verify backend inherits `auth.Backend`, not `OIDCAuthenticationBackend`. Remove any `OIDC_RP_CLIENT_SECRET` references.
- [ ] **Rule 3 — Instance State Relay:** Verify callback view overrides `get_backend_kwargs()`, not `get()`. Verifier must flow through kwargs to backend.
- [ ] **Rule 4 — Sovereign Profile Anchoring:** Verify `get_username()` pinned to `sub` claim. No email-based lookup fallback.
- [ ] **Privilege evaluation:** Verify `ADMIN_DID` read via `os.environ.get("ADMIN_DID", "")`, not `getattr(settings)`.
- [ ] **Dirty-flag pattern:** Verify `user.save()` only executes when staff/superuser state actually changes.
- [ ] **Exception guard:** Verify `try/except requests.RequestException` on all back-channel HTTP calls.
- [ ] **Secret stripping:** Remove `OIDC_RP_CLIENT_SECRET` from container manifests (Helm values.yaml, Docker Compose .env).

## Layer 2 — App-Specific

- [ ] **Inline CSS debt:** Uses inline CSS instead of Tailwind classes. Needs conversion.

---
