# D-093 — Adaptive Hybrid Typography & Component Styling

**Status:** Approved by owner (2026-12-31)  
**Phase:** 3 — UI/UX Design  
**Decision:** Option C — retain premium display typography with a clean, readable interface system; differentiated density instead of heavy effects. Extends D-091/D-092.

## Approved direction

- Landing: bold cinematic display headings and clear hierarchy; studio: clean, readable controls; administration: compact, professional typography and data tables.
- Prefer Inter for the UI with the existing system sans-serif fallback stack. Keep the display treatment through scale, weight and spacing; a separate display font is not required. Verify actual font assets, packaging and applicable license before introducing a bundled font in Phase 4.
- Use consistent spacing and moderate rounded corners; selective glow for important primary actions, subtle depth for panels, restrained transitions, and semantic state indicators that do not rely on color alone.
- Visible keyboard focus, adequate contrast, meaningful accessible labels, responsive layouts, reduced-motion support. Full audit remains pending.

## Existing design prototype reference

| Element | Reference styling (existing CSS, not a new requirement for every viewport) |
|---|---|
| Font family | Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif |
| Landing hero | Responsive 3.25–6.45rem, weight 750, tight tracking |
| Main heading | Responsive 1.75–2.55rem, weight 730 |
| Body / secondary text | .94rem / .79rem, 1.55 base line height |
| Admin/data table | .84rem text, scroll-contained on narrow screens |
| Standard action | .875rem, weight 650, 9px radius, 42px minimum height |
| Standard panel/card | 13px radius with semantic borders and surfaces |
| Focus/motion | 2px focus outline with 3px offset; reduced-motion media query disables transitions and animations |

The current prototype specifies Inter but does **not** bundle or externally fetch its font files. Rendering therefore depends on local font availability and falls back to system fonts. Exact packaged font and full font/contrast/keyboard/accessibility verification are Phase 4 or later validation tasks, not completed production work.

## Alternatives considered

A — Minimal Professional (uniform, flat); B — Futuristic Cyber (strong visual effects across interface); C — Adaptive Hybrid (approved).

## Evidence and implementation

The [prototype stylesheet](../../design/phase-3/prototype/styles.css) already applies this approach, including responsive heading sizes, differentiated display/data typography, moderate rounding, selective glow, keyboard focus and a reduced-motion rule. No visual code change or redeployment was needed. Existing UI remains available at [Netlify](https://axora-ui-preview.netlify.app/); prior browser smoke evidence is in [Phase 3 README](../../design/phase-3/README.md). Static source verification only for this documentation lock, not a new comprehensive browser/accessibility test.

Preserve PRD v1.3, architecture, frozen API v1.0.0 and Phase 4 stack. [D-094 — Navigation & Responsive Layout](D-094-adaptive-hybrid-navigation-responsive-layout.md) subsequently approved; next D-095 — Public Website Design. Feature branch only until consolidated owner approval.
