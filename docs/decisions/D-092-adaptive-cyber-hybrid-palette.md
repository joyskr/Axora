# D-092 — Adaptive Cyber Hybrid Color Palette & Theme System

**Status:** Owner-approved (2026-12-30)  
**Phase:** 3 — UI/UX Design  
**Decision:** Option C — retain the current Adaptive Cyber Hybrid palette in the deployed review prototype, refining D-091's visual direction and resolving PRD §32.4.

## Approved palette and current token mapping

The application's primary background, panel, action, accent and text colors are the exact values approved in the review. The existing supporting semantic colors are retained in the current prototype, not independently redesigned.

| Semantic role / CSS token | Dark | Light |
|---|---|---|
| Application background (`--bg`) | #080C12 | #F5F8FC |
| Panel (`--panel`) | #0E1621 | #FFFFFF |
| Secondary surface (`--surface`) | #111B29 | #EDF3FA |
| Elevated surface (`--raised`) | #172436 | #E2ECF7 |
| Input background (`--input`) | #0A111D | #F7FAFF |
| Border (`--line`) | #26374B | #C9D8E7 |
| Subtle separator (`--soft`) | #202D3D | #DDE7F0 |
| Primary text (`--text`) | #EFF6FF | #0C2340 |
| Secondary text (`--muted`) | #A6B7CB | #435D79 |
| Tertiary text (`--subtle`) | #8498AF | #586F88 |
| Brand/interactive blue (`--blue`) | #00B8FF | #0075D9 |
| Secondary blue (`--blue2`) | #0075D9 | #005DB3 |
| Accent (`--accent`) | #62D3FF | #0068B5 |
| Primary action foreground (`--on`) | #031722 | #FFFFFF |
| Primary action (`--primary`) | #00B8FF | #006FC5 |
| Keyboard focus (`--focus`) | #79DBFF | #005EB2 |
| Success (`--green`) | #70E4B8 | #08764D |
| Warning (`--amber`) | #F6CA85 | #875008 |
| Error/danger (`--red`) | #FF9BB1 | #B32648 |

- Dark theme defaults for new users; Light and System are supported; persist the user's selection.
- Use centralized semantic tokens rather than page-specific hardcoded UI colors. Cinematic artwork and marketing hero overlays may retain their intentionally dark image-specific treatment. Preserve differentiable semantic states and keyboard focus.
- Landing: cinematic; studio: immersive; admin: restrained and professional. Selective glow, never at the expense of readability.
- Typography and component direction are resolved by [D-093](D-093-adaptive-hybrid-typography-components.md). Final logo/brand, packaged font verification, responsive refinements and complete accessibility/contrast audit remain pending.

## Alternatives considered

A — Cyberpunk (pure black, vivid glow). B — Corporate Tech (restrained navy). C — Adaptive Cyber Hybrid (approved).

## Evidence and implementation

- [Current prototype stylesheet](../../design/phase-3/prototype/styles.css); [live preview](https://axora-ui-preview.netlify.app/) from UI source `d7664ac` / Netlify deploy `6b3553ed622644f714c9c61d`.
- Exact core color tokens matched the existing stylesheet. Existing browser checks confirmed theme switching and persistence in the design prototype. Sample core color-pair contrast calculation (WCAG relative luminance method): text/bg: 18.01:1 dark, 14.82:1 light; text/panel: 16.70:1 dark, 15.79:1 light; muted/panel: 8.88:1 dark, 6.82:1 light; accent/panel: 10.63:1 dark, 5.76:1 light; on/primary: 8.09:1 dark, 5.15:1 light. This is not a full accessibility audit.
- No UI bytes changed; no redeployment necessary. Do not merge the design feature branch before consolidated approval.
- Preserve PRD, Architecture and frozen API v1.0.0. Next: D-094 — Navigation & Responsive Layout (D-093 approved).
