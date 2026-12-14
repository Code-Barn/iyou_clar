# Mobile & PWA Ecosystem Strategy and Expansive Roadmap (`OMNI-MOBILE-STRATEGY-V1`)

**Specification Identifier:** `OMNI-MOBILE-STRATEGY-V1`  
**Hub:** `omni_social`  
**Status:** Active Strategy / Future Roadmap (Deferred Implementation)  
**Published:** 2026-12-13  
**Target Implementers:** `omni_social`, `iyou_mobile_swift`, `iyou_mobile_kotlin`, `iyou_chat`, `iyou_meet`, `iyou_idp`, Satellite Fleet  
**Companion Specs:** `SOVEREIGN_ENCLAVE_CORE_SPEC.md` (`OMNI-ENCLAVE-SPEC-V1`), `ENCLAVE_VISUAL_LANGUAGE_SPEC.md` (`OMNI-ENCLAVE-UI-V1`), `RFC-007-unified-identity-enclave-and-trust-lens.md`, `STANDARD_UI_SPECIFICATION.md`, `COMMUNICATION_ESCALATION_SPEC.md`  
**License:** GPL-3.0-or-later — Copyright (C) 2026 David Byers dba Byers Brands  

---

## Abstract

This specification codifies the `iyou_` federation's two-tier mobile and Progressive Web App (PWA) strategy alongside the phased development plan for a future collapsible **Sovereign Browser** and always-on communications experience inside `iyou_mobile_swift` and `iyou_mobile_kotlin`.

Its core strategic mandate is **additive sovereignty without dilution**: keep the native Pocket Enclave focused, lightweight, and standards-compliant so standalone mobile PWAs and external third-party ecosystems thrive today, while establishing a clean, non-disruptive blueprint for future tabbed browsing, spatial federation navigation, unified notifications, and always-on `iyou_chat` / `iyou_meet` communications.

---

## 1. Two-Tier Mobile Strategy & Promotion Policy

### 1.1 Tier 1 (Officially Promoted Default): Pocket Enclave + Modular PWA Fleet

The officially promoted default mobile architecture pairs a lightweight native **Pocket Enclave** with modular, standalone **Progressive Web Apps (PWAs)** running in standard mobile browsers (iOS Safari, Android Chrome, and Home Screen installs):

- **Focused Native Key-Custody Signers (`iyou_mobile_swift` & `iyou_mobile_kotlin`):**
  - Default to **`Simple Mode`** (`OMNI-ENCLAVE-SPEC-V1` §1.3) for immediate accessibility, zero daemon clutter, and clear biometric/anti-coercion posture indicators.
  - Enforce hardware-backed root seed custody via pinned `did_rust` / `did_rust_uniffi`, strict **`L0` Anchor air-gap** (`derivation_index == 0`), and first-class **`L1` / `L2+` persona isolation**.
  - Maintain the local graduated contact vault (`contacts.json`, Trust Circles `0` / `0.5` / `1`) and pairwise selective-disclosure ceremonies.
  - Answer out-of-band authentication and signing handoffs strictly via standards-based deep links:
    - **`iyouauth://sign`** — OIDC/PKCE Verifiable Presentation login and cross-persona switching (`POST /auth/challenge/` → `POST /auth/mobile-verify/`).
    - **`iyouauth://sign-event`** — Biometric/PIN-gated Nostr event signing (`window.iyouSignEventWithFallback()`), broadcasting signed events to `wss://relay.iyou.me` and returning cleanly to the calling satellite URL.
- **Standalone Modular PWA Fleet (`*.iyou.me`):**
  - Users install or browse only the satellites they want (`wun`, `chat`, `meet`, `poly`, `link`, `clar`, `dine`, etc.) with zero app-store gatekeeping, instant web deployment, and independent update lifecycles.
  - When `:9001` is unreachable and no native WebView bridge is injected, `_persona_enclave.html` and `bridge_client.js` present the actionable **Mobile / Remote Session** card—preserving active identity metadata (`@handle`, truncated `did:key` / `npub`, 1-click **Copy DID**) and providing a direct **"Switch Persona in `iyou_mobile`"** handoff CTA.

### 1.2 External Ecosystem Portability

Keeping the Pocket Enclave simple, focused, and strictly aligned with open standards (`did:key`, W3C Verifiable Presentations, BIP-340 Nostr signatures, `iyouauth://` deep links) is a deliberate ecosystem multiplier:

- **Third-Party Adoption:** External native apps, independent community hubs, and non-`iyou_` websites can integrate `iyou_mobile` as a zero-custody DID signer and multi-tier (`L0` / `L1` / `L2+`) identity provider without coupling to `iyou_`-specific UI shells.
- **Zero Simplicity Dilution:** External integrators and everyday users interact with a clean, trustworthy cryptographic wallet rather than an opaque super-app, maximizing security auditability and onboarding clarity.

### 1.3 Graduation & Coexistence Policy (Permanent Non-Deprecation)

1. **Performance-Driven Promotion:** The **Tier 1 Pocket Enclave + Modular PWA** workflow remains the officially promoted default recommendation for as long as it is the superior path for usability, reliability, distribution freedom, and security.
2. **Permanent Coexistence Guarantee:** Even if the future expansive all-in-one mobile product (Section 2) eventually matures into the flagship recommendation for power users or mainstream onboarding, the lightweight **Pocket Enclave + Standalone PWA** workflow **MUST** remain permanently supported, tested, and actively encouraged.
3. **No Artificial Lock-In:** Satellites **MUST NEVER** degrade Safari/Chrome PWA usability, remove `iyouauth://sign` / `iyouauth://sign-event` fallbacks, or require the embedded Sovereign Browser to access core features.

---

## 2. Blueprint for the Future Expansive Mobile Product (Deferred)

> [!NOTE]
> The capabilities in this section are **architecturally specified for forward compatibility** and explicitly **deferred for implementation** until prerequisite milestones (Stage 1) are complete.

### 2.1 Zero-Dilution Entry & Collapsible Ergonomics

Expanding `iyou_mobile` into a richer sovereign workspace must never compromise the calm, single-purpose ergonomics of the Simple Signer:

- **Simple Signer as Permanent Home Screen:** Cold boot and foreground resume always center on the familiar **Simple Signer** cockpit (lock status, active persona carousel, Scan QR, My Contact QR, Pair Device, Lock Now).
- **Non-Intrusive Expansion Trigger:** A single, uncluttered **"Browse"** / **"Sign In"** button on the Simple Signer shell expands the custom-fitted **Sovereign Browser** workspace.
- **One-Tap Collapse with Zero State Loss:** A dedicated, always-reachable one-tap **Collapse** control immediately returns the user to the Simple Signer while preserving all open browser tabs, scroll positions, form drafts, and active media/comms sessions in memory.

### 2.2 Tabbed Browsing & Spatial Federation Navigation

Inside the expanded Sovereign Browser shell (`WKWebView` on iOS / `WebView` on Android):

- **Persistent Multi-Tab Workspace:** Users keep multiple `*.iyou.me` satellites and external web pages open side by side, eliminating lost scroll positions, discarded composer drafts, and reload thrashing when switching between satellites (e.g., referencing a `poly` docket while composing in `wun` or inspecting a `link` deck).
- **Integrated Layer 0 Ecosystem Bar & Radial Map:** Native-accelerated access to the canonical Layer 0 Ecosystem Bar and Interactive Radial Ecosystem Map (`ECOSYSTEM_CATALOG`) allows one-tap spatial navigation across all 28 satellites directly inside the browser chrome.
- **One-Tap `iyou.me` Authentication:** Deep integration with the local enclave eliminates manual copy/paste or QR round-trips when signing in across satellites.
- **Live Native Bridge Injection (`window.__IYOU_NATIVE_BRIDGE__`):** On trusted `https://iyou.me` and `https://*.iyou.me` origins, the shell injects `window.__IYOU_NATIVE_BRIDGE__.request(payload)` (`OMNI-ENCLAVE-SPEC-V1` §7.1). `bridge_client.js` detects the adapter automatically, marks the enclave pill **`BRIDGE ONLINE · MOBILE ENCLAVE`**, and hydrates live 1-tap `L1` + `L2+` persona switching, Nostr signing, NIP-04 crypto, Trust Lens alias unmasking, and governance ballot signing with **zero localhost TCP ports**—while enforcing identical backend `ERR_ENCLAVE_LOCKED` and `ERR_ANCHOR_AIRGAPPED` guards.

### 2.3 Cross-Ecosystem Notification System & Always-On Comms (`iyou_chat` / `iyou_meet`)

- **Unified Cross-Ecosystem Notification Radar:** Integrates directly with the upcoming Cross-Ecosystem Layer 1 Notification Aggregator so users browsing any satellite—or parked on the Simple Signer—never miss an incoming message, mention, governance vote, or call alert.
- **Always-On `iyou_chat` & `iyou_meet` Communications:** Provides seamless text (`iyou_chat`, XMPP/OMEMO E2EE) and live voice/video/rendezvous (`iyou_meet`, WebRTC) availability aligned with the Progressive Consensual Presence ladder (`COMMUNICATION_ESCALATION_SPEC.md`).
- **Flexible Implementation Surface:** The communication slots may be delivered either as **pinned, bridge-connected WebView tabs** (maximizing web parity and iteration velocity) or as **native Swift/Kotlin modules** (for background push/CallKit/ConnectionService ergonomics), while maintaining identical protocol wire formats and zero-custody key isolation.

---

## 3. Phased Development Plan (Stage 0 through Stage 3)

```
Stage 0 (Current Baseline) ──▶ Stage 1 (Prerequisite) ──▶ Stage 2 (Deferred A) ──▶ Stage 3 (Deferred B)
Pocket Enclave + PWA Fleet     Layer 1 Notification        Collapsible Tabbed       Always-On iyou_chat &
(iyouauth://sign &             Aggregator across           Sovereign Browser +      iyou_meet Comms +
 sign-event + Remote Card)     omni_social & Fleet         __IYOU_NATIVE_BRIDGE__   Unified Alert Radar
```

| Stage | Status | Primary Repos | Core Deliverables | Gate / Exit Criteria |
|:---|:---|:---|:---|:---|
| **Stage 0** | **Active Baseline** | `omni_social`, `iyou_mobile_swift`, `iyou_mobile_kotlin`, Satellite Fleet | Lightweight Pocket Enclaves (`Simple Mode` default) + Safari/Chrome PWA fleet; actionable **Mobile / Remote Session** enclave card (`_persona_enclave.html`); `iyouauth://sign` persona switching; `iyouauth://sign-event` via `window.iyouSignEventWithFallback()`; forward-compatible `window.__IYOU_NATIVE_BRIDGE__` hook in `bridge_client.js`. | Zero-regression PWA signing & persona switching across iOS Safari & Android Chrome; `OMNI-ENCLAVE-SPEC-V1` §7 parity verified. |
| **Stage 1** | **Prerequisite (Next)** | `omni_social`, `iyou_chat`, `iyou_wun`, Satellite Fleet | **Cross-Ecosystem Layer 1 Notification Aggregator:** canonical notification envelope, unread counter fan-out, right-edge drawer mutual exclusion (`iyou:chat:state`, `iyou:chat:unread_update`), and satellite subscription hooks. | Users receive consistent cross-satellite notification counts and drawer alerts across desktop and mobile PWAs without polling loops. |
| **Stage 2** | **Expansive Milestone A (Deferred)** | `iyou_mobile_swift`, `iyou_mobile_kotlin`, `omni_social` | **Collapsible Tabbed Sovereign Browser:** non-intrusive "Browse" / "Sign In" launcher from Simple Signer; one-tap collapse preserving tab state; multi-tab `WKWebView` / `WebView` manager; integrated Layer 0 Ecosystem Bar + Radial Map; trusted-origin `window.__IYOU_NATIVE_BRIDGE__` RPC implementation (`BRIDGE ONLINE · MOBILE ENCLAVE`). | All canonical RPCs (`get_profile`, `list_profiles`, `set_active_profile`, `sign`, `sign_event`, `OMNI_SIGN_REQUEST`, `NIP04_*`, `POLY_CREDENTIAL_REQUEST`, `RESOLVE_PEER_ALIASES`) pass conformance with `ERR_ENCLAVE_LOCKED` & `ERR_ANCHOR_AIRGAPPED` enforcement; Simple Signer cold-boot unaffected. |
| **Stage 3** | **Expansive Milestone B (Deferred)** | `iyou_mobile_swift`, `iyou_mobile_kotlin`, `iyou_chat`, `iyou_meet`, `omni_social` | **Always-On Unified Comms:** persistent `iyou_chat` (text/OMEMO) and `iyou_meet` (voice/video) surfaces—via pinned bridged tabs or native Swift/Kotlin modules—wired into the Stage 1 unified notification radar and OS notification/call delivery. | Reliable message & call delivery while browsing any satellite or collapsed in Simple Signer; standalone PWA workflow remains fully supported and unencumbered. |

---

## 4. Architectural Guardrails & Non-Negotiable Invariants

1. **Zero Custom Crypto (`SEC-003`):** Every stage executes key derivation and signing exclusively inside the pinned `did_rust` / `did_rust_uniffi` core.
2. **Level 0 Air-Gap & Backend Lock:** Neither `iyouauth://` deep links nor `window.__IYOU_NATIVE_BRIDGE__` may ever expose `derivation_index == 0` or bypass backend lock state (`ERR_ENCLAVE_LOCKED`).
3. **Origin Restriction for Native Injection:** `window.__IYOU_NATIVE_BRIDGE__` **MUST** only be injected into verified `https://iyou.me` and `https://*.iyou.me` origins (plus explicit local developer builds), never arbitrary untrusted third-party tabs.
4. **Permanent PWA First-Class Support:** No satellite or hub change may regress Tier 1 Safari/Chrome PWA authentication, persona switching, or event signing.

---

## 5. Document History

- **2026-12-13 (v1.0.0):** Initial canonical strategy and roadmap specification (`OMNI-MOBILE-STRATEGY-V1`) codifying the two-tier mobile/PWA promotion & permanent coexistence policy, the deferred collapsible Sovereign Browser & always-on comms blueprint, and the Stage 0–3 phased development plan.
