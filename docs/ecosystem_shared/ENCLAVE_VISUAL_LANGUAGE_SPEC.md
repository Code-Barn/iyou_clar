# Sovereign Enclave Visual Language Specification (`OMNI-ENCLAVE-UI-V1`)

**Specification Identifier:** `OMNI-ENCLAVE-UI-V1`  
**Hub:** `omni_social`  
**Status:** Living Canonical Standard  
**Published:** 2026-11-21  
**Target Implementers:** `iyou_home` (Desktop / Tauri), `iyou_mobile_swift` (iOS / SwiftUI), `iyou_mobile_kotlin` (Android / Jetpack Compose)  
**Cross-References:** `OMNI-ENCLAVE-SPEC-V1` (`SOVEREIGN_ENCLAVE_CORE_SPEC.md`), `STANDARD_UI_SPECIFICATION.md`  

---

## Abstract

This specification codifies the authoritative design system, surface architecture, typography rules, component behaviors, and responsive layouts shared across our three sovereign enclave clients: `iyou_home`, `iyou_mobile_swift`, and `iyou_mobile_kotlin`.

Sovereign identity management requires zero visual ambiguity, uncompromising accessibility, and clear security posturing. When dealing with hardware root seeds and cryptographic keys, visual hierarchy is a safety-critical concern. This specification bans platform-default controls that degrade legibility, mandates an immutable Obsidian Slate foundation that prevents hostile OS theme bleeding, standardizes high-contrast controls across mobile and desktop, and defines responsive layouts that scale seamlessly from compact handsets to multi-monitor workstations.

---

## 1. Color & Surface Token Contract (Obsidian Slate & Sovereign Violet)

### 1.1 The Immutable Dark Foundation Invariant
All sovereign enclave applications **MUST** enforce the Obsidian Slate dark theme unconditionally across all surfaces, navigation bars, and modal sheets:
- **Zero OS Light Bleed:** Host operating systems set to "Light Mode" **MUST NOT** invert backgrounds or force black text onto dark backgrounds. System appearance overrides (`overrideUserInterfaceStyle = .dark` in SwiftUI, `isAppearanceLightStatusBars = false` in Android Compose, dark canvas background in Tauri/HTML) are strictly mandatory.
- **Visual Assurance:** A user must instantly recognize that they are operating inside an insulated, hardware-backed sovereign security enclave, distinct from routine operating system apps.

### 1.2 Surface & Semantic Palette

```
┌────────────────────────────────────────────────────────────────────────┐
│ PRIMARY CANVAS BACKGROUND: Obsidian Slate (#0B0F19)                    │
│                                                                        │
│   ┌────────────────────────────────────────────────────────────────┐   │
│   │ ELEVATED CARD SURFACE: Slate-900 (#111827)                     │   │
│   │ Hairline Border: 1px Slate-700/60 (#334155)                    │   │
│   │ Corner Radius: 16pt / 16dp / rounded-2xl                       │   │
│   │                                                                │   │
│   │  [ SOVEREIGN VIOLET ACCENT ]  [ EMERALD STATUS ] [ AMBER WARN] │   │
│   │    #7C3AED / #8B5CF6             #10B981            #F59E0B    │   │
│   └────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────────┘
```

| Token Name | Hex Value | Semantic Role | Tailwind / CSS | SwiftUI (`Color`) | Compose (`Color`) |
|:---|:---|:---|:---|:---|:---|
| `canvas_bg` | `#0B0F19` | Root window & scroll canvas | `bg-[#0B0F19]` | `Color(hex: 0x0B0F19)` | `Color(0xFF0B0F19)` |
| `surface_card` | `#111827` | Primary elevated card & sheet container | `bg-slate-900` | `Color(hex: 0x111827)` | `Color(0xFF111827)` |
| `surface_subtle` | `#1E293B` | Inset wells, button tracks, input fields | `bg-slate-800` | `Color(hex: 0x1E293B)` | `Color(0xFF1E293B)` |
| `border_card` | `#334155` | 1px hairline card & separator border | `border-slate-700/60`| `Color(hex: 0x334155)` | `Color(0xFF334155)` |
| `accent_violet` | `#7C3AED` | Primary brand & sovereign action fill | `bg-violet-600` | `Color(hex: 0x7C3AED)` | `Color(0xFF7C3AED)` |
| `accent_violet_light`| `#8B5CF6` | Hover, focus ring & active gradients | `text-violet-400`| `Color(hex: 0x8B5CF6)` | `Color(0xFF8B5CF6)` |
| `accent_peer_blue` | `#2563EB` | Public peer contacts & scan triggers | `bg-blue-600` | `Color(hex: 0x2563EB)` | `Color(0xFF2563EB)` |
| `status_unlocked` | `#10B981` | Enclave unlocked, active grace pulse | `bg-emerald-500` | `Color(hex: 0x10B981)` | `Color(0xFF10B981)` |
| `status_locked` | `#F59E0B` | Enclave locked, inactive seed state | `bg-amber-500` | `Color(hex: 0xF59E0B)` | `Color(0xFFF59E0B)` |
| `status_danger` | `#EF4444` | Panic lock, air-gap breach, revocation | `bg-red-500` | `Color(hex: 0xEF4444)` | `Color(0xFFEF4444)` |

### 1.3 Typography Hierarchy

Typography enforces high legibility and unambiguous separation between human-friendly metadata and cryptographic identifiers:

| Level | Token / Spec | Size / Weight | Target Hex | Usage |
|:---|:---|:---|:---|:---|
| **Title 1 / Large Title** | `text-2xl font-bold` | 24–28pt / Bold (700) | `#F8FAFC` (`slate-50`) | Screen titles, enclave posture headings |
| **Title 2 / Card Header** | `text-lg font-semibold` | 18–20pt / Semibold (600) | `#F8FAFC` (`slate-50`) | Persona names, modal sheet titles |
| **Body / Interactive Label** | `text-sm font-medium` | 14–15pt / Medium (500) | `#E2E8F0` (`slate-200`) | Primary button labels, form field values |
| **Caption / Metadata** | `text-xs font-normal` | 12–13pt / Regular (400) | `#94A3B8` (`slate-400`) | Timestamps, trust tier descriptions, hints |
| **Cryptographic Monospace** | `font-mono text-xs` | 11–12pt / Monospace | `#CBD5E1` (`slate-300`) | Truncated `did:key:z6Mk...`, `npub1...`, hex hashes |

> [!IMPORTANT]
> **Monospace Guard:** Raw hexadecimal keys, `did:key`, and `npub` strings **MUST NEVER** be rendered in proportional fonts. Monospace typography (`JetBrains Mono`, `SF Mono`, or platform monospace fallback) is strictly required to prevent character confusion (e.g. `0` vs `O`, `1` vs `l`). In **Simple Mode**, cryptographic strings are hidden completely.

---

## 2. Custom High-Contrast Controls & Header Rules

### 2.1 The OS Default Segmented Control Ban
Native segmented pickers (`UISegmentedControl` on iOS, stock tab layouts on Android) calculate background contrasts assuming standard OS grey palettes. On custom dark canvases (`#0B0F19`), they frequently render low-contrast grey-on-grey text, wash out selected tabs, or cause unreadable inverted focus states.

**Mandate:** All segmented selections across all three clients—including:
1. **Grace Window Selector** (`Immediate (0m)` / `5m` / `15m`)
2. **Unlock Gate Selector** (`Biometric` / `PIN Only` / `Biometric + PIN`)
3. **Persona / Level Switcher** (`Level 1` / `Level 2+` / `All`)

**MUST** use custom high-contrast pill components following this exact specification:

```
┌────────────────────────────────────────────────────────────────────────┐
│ CUSTOM HIGH-CONTRAST SEGMENTED PILL TRACK                              │
│ Background: #111827 (Slate-900)  │  Border: 1px #334155 (Slate-700)     │
│ Height: 44pt / 48dp              │  Padding: 4px                        │
├──────────────────────────────────┬─────────────────────────────────────┤
│   ACTIVE PILL (Selected)         │    INACTIVE PILL (Unselected)       │
│   • Background: #FFFFFF (White)  │    • Background: Transparent        │
│   • Text: #0B0F19 (Bold)         │    • Text: #E2E8F0 (Medium)         │
│   • Shadow: Subtle 0 1px 3px     │    • Hover: #1E293B                 │
└──────────────────────────────────┴─────────────────────────────────────┘
```

#### SwiftUI Implementation Reference
```swift
struct EnclaveSegmentedControl<T: Hashable & CustomStringConvertible>: View {
    let items: [T]
    @Binding var selection: T

    var body: some View {
        HStack(spacing: 4) {
            ForEach(items, id: \.self) { item in
                Button(action: { selection = item }) {
                    Text(item.description)
                        .font(.system(size: 13, weight: selection == item ? .bold : .medium))
                        .foregroundColor(selection == item ? Color(hex: 0x0B0F19) : Color(hex: 0xE2E8F0))
                        .padding(.vertical, 8)
                        .frame(maxWidth: .infinity)
                        .background(selection == item ? Color.white : Color.clear)
                        .clipShape(Capsule())
                }
            }
        }
        .padding(4)
        .background(Color(hex: 0x111827))
        .clipShape(Capsule())
        .overlay(Capsule().stroke(Color(hex: 0x334155), lineWidth: 1))
    }
}
```

### 2.2 Modal Sheets & Touch Target Hygiene
1. **Toolbar Styling:** Modal sheets and dialogs must render with dark background `#0B0F19` or `#111827`, matching the main canvas. Translucent light system navigation bars are prohibited.
2. **Touch Targets:** Interactive buttons, pills, and list rows **MUST** provide a minimum touch target bounding box of:
   - iOS: `44pt × 44pt`
   - Android: `48dp × 48dp`
   - Desktop: `36px × 36px` with distinct hover background (`#1E293B`).
3. **Destructive Actions:** Destructive buttons (e.g., "Lock Now", "Revoke Contact", "Purge Persona") must use `#EF4444` (Crimson) text or fill with `#FFFFFF` text to maintain WCAG AAA contrast.

---

## 3. Unified Information Architecture & Iconography

### 3.1 Brand Lockup & Trademark Hygiene
- **Strictly Lowercase Brand:** The brand identifier is strictly lowercase `iyou` or `iyou_`. CamelCase strings (such as `IYou` or `iYou`) are strictly prohibited in user interfaces, assets, and code.
- **Triskelion Crest:** The brand logo is the official triskelion squircle crest (`EcosystemLogo`). It appears at `28pt`/`32dp` in the top posture bar.

### 3.2 Top Posture Header
Every enclave interface anchors to a unified posture header displaying instantaneous security posture:

```
┌────────────────────────────────────────────────────────────────────────┐
│  [Logo] iyou_enclave       (●) Unlocked · 14m left     [Lock]  [⚙️]    │
└────────────────────────────────────────────────────────────────────────┘
```

1. **Lock Posture Indicator:**
   - **Unlocked:** Glowing Emerald dot (`#10B981`) with label: `"Unlocked · {remaining}m left"`.
   - **Locked:** Pulsing Amber dot (`#F59E0B`) with label: `"Enclave Locked"`.
   - **Compromise / Panic:** Solid Crimson dot (`#EF4444`) with label: `"Hardware Isolated"`.
2. **Immediate Lock Trigger:** High-visibility "Lock Now" button with lock icon. One tap zeroizes in-memory seed buffers and transitions to the locked state immediately.
3. **Settings Gear:** Direct access to Unlock Gate configuration, Grace Window duration, Simple Mode toggle, and Backup Vault.

### 3.3 Primary Quick Action Bar
Located immediately beneath the active persona card, the Quick Action bar provides instant one-tap workflows:

```
┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│   [📷 QR]    │  │   [📇 My]    │  │   [🔗 Pair]  │  │   [👥 Book]  │
│   Scan QR    │  │    My QR     │  │  Pair Device │  │   Contacts   │
└──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘
```

- **Scan QR:** Launches camera scanner for `iyoucontact://add`, `iyouhome://pair`, and `iyouauth://sign`.
- **My QR:** Opens full-screen Level 1 contact card with high-contrast QR code (`#FFFFFF` on `#000000` quiet zone).
- **Pair Device:** Launches companion pairing flow (`PairingManifestV2`).
- **Contacts:** Opens graduated contact book with trust-tier filters.

### 3.4 Simple Mode Presentation Rules
When the user toggles **Simple Mode** in Settings:
1. **Plain-English Copy:** Technical jargon is translated into human-friendly language:
   - `did:key:z6Mk...` → *"Sovereign Identity Card"*
   - `derivation_index: 2` → *"Shopping Profile"*
   - `Sign OIDC VP Challenge` → *"Approve Website Login"*
   - `PairingManifestV2` → *"Connect My Computer"*
   - `Lock Safe Buffer` → *"Lock Safe"*
2. **Key Material Concealment:** Monospace hashes, public keys, and derivation paths are hidden from view.
3. **Accessibility & Dynamic Type:**
   - UI elements **MUST** support scaling up to `200%` Dynamic Type (iOS) and Android Font Scale.
   - Text containers must wrap gracefully without clipping or ellipsis truncation on primary action buttons.

---

## 4. Responsive Layout Breakpoints

Form-factor responsiveness guarantees that the Model-View-Intent (MVI) state machine remains 100% unified while UI presentation adapts to the screen geometry:

```
                                 DISPLAY WIDTH
              ┌────────────────────────┬────────────────────────┐
              │     < 600pt / 600dp    │    ≥ 600pt / 600dp     │
              │     (Compact Handset)  │    (Expanded Cockpit)  │
              └────────────────────────┴────────────────────────┘
```

### 4.1 Compact Handset Form Factor (`< 600pt` / `< 600dp`)
- **Single-Column Vertical Flow:** Stacked layout with top posture header, horizontal persona carousel, quick actions, and recent activity.
- **Card Carousel:** Persona cards render with fixed width (`width: calc(100vw - 48pt)`) with snapping horizontal pagination.
- **Modal Overlays:** QR scanner, contact inspector, and pairing sheets open as native modal sheets.
- **Minimum Tap Targets:** 44pt (iOS) / 48dp (Android).

```
┌──────────────────────────────────────┐
│ [Logo] iyou_mobile   (●) Safe   [🔒] │
├──────────────────────────────────────┤
│ ┌──────────────────────────────────┐ │
│ │  David Byers                     │ │
│ │  Level 1 · Sovereign Primary     │ │
│ │  did:key:z6Mkujs... [Copy]       │ │
│ └──────────────────────────────────┘ │
│                • ○ ○                 │
├──────────────────────────────────────┤
│ [📷 Scan] [📇 My QR] [🔗 Pair] [👥]  │
├──────────────────────────────────────┤
│ RECENT ACTIVITY                      │
│ • Logged in to iyou_wun (2m ago)     │
│ • Contact added: Alice (1h ago)      │
└──────────────────────────────────────┘
```

### 4.2 Expanded Cockpit Form Factor (`>= 600pt` / `>= 600dp`)
Targeted at iPads, Android tablets, foldables in tablet mode, and `iyou_home` desktop workstations:
- **Two-Column Master-Detail Cockpit:**
  - **Left Enclave Rail (360–400pt fixed width):**
    - Posture status header with lock toggle.
    - Vertical list of all personas (Level 1 Primary + all dynamic L2 burners).
    - Quick action bar and unlock mode indicator.
  - **Right Workspace Canvas (Flexible width):**
    - Selected persona deep inspector with selective disclosure details.
    - Full graduated contact matrix with search and trust-level chips (`Level 0`, `Level 0.5`, `Level 1`).
    - Workstation telemetry (active bridge clients, Nostr relay connection, local Blossom cache health).

```
┌─────────────────────────┬────────────────────────────────────────────┐
│ [Logo] iyou_home   [🔒] │ Persona Deep Inspector: David Byers        │
│ (●) Unlocked · 14m left │ ────────────────────────────────────────── │
├─────────────────────────┤ Level 1 Sovereign Primary                  │
│ PERSONAS                │ DID: did:key:z6MkujsSdMm1j7QqUNaZo8U8kkc...│
│ ┌─────────────────────┐ │ npub: npub1e8a1f2c4b69d801247a3e5c9b7d8... │
│ │ ▶ David Byers (L1)  │ │                                            │
│ │   Active Daily      │ │ GRADUATED CONTACTS (3 Total)               │
│ ├─────────────────────┤ │ [All] [Level 0] [Level 0.5] [Level 1]      │
│ │   Freelance (L2)    │ │ ┌────────────────────────────────────────┐ │
│ ├─────────────────────┤ │ │ Alice Armstrong · Level 0.5            │ │
│ │ + Add Burner L2     │ │ ├────────────────────────────────────────┤ │
│ └─────────────────────┘ │ │ Bob Miller · Level 1                   │ │
│                         │ └────────────────────────────────────────┘ │
│ [📷 Scan] [🔗 Pair] [⚙️]│ Tier B Services: Bridge:9001 ● Blossom:9002│
└─────────────────────────┴────────────────────────────────────────────┘
```

---

## 5. Visual Verification & Audit Checklist

Every enclave UI implementation must verify compliance against this matrix:

- [ ] **Dark Canvas Enforcement:** Canvas renders `#0B0F19` and card surfaces render `#111827` regardless of host OS Light/Dark setting.
- [ ] **OS Segmented Control Ban:** Grace window, unlock gate, and persona tabs use custom high-contrast pills (`#FFFFFF` active on `#111827`).
- [ ] **Lock Posture Dot:** Header displays emerald pulse when unlocked, amber when locked, and crimson on panic/isolation.
- [ ] **One-Tap Lock Button:** Dedicated "Lock Now" button is permanently accessible in header.
- [ ] **Monospace Identifier Hygiene:** Truncated `did:key` and `npub` strings use monospace typography.
- [ ] **Simple Mode Parity:** Toggling Simple Mode hides raw keys, shows plain-English cards, and scales cleanly at 200% font scale.
- [ ] **Responsive Breakpoint Parity:** Single-column layout on `< 600pt`; two-column split rail on `>= 600pt`.
- [ ] **Touch Target Bounds:** All interactive elements meet `44pt` (iOS) / `48dp` (Android) / `36px` (Desktop) minimums.
- [ ] **Brand Lockup Compliance:** Logo uses official triskelion crest with strictly lowercase `iyou` / `iyou_`.
