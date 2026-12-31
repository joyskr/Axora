# D-094 — Adaptive Hybrid Navigation & Responsive Layout

**Status:** Owner-approved (2026-12-31)  
**Phase:** 3 — UI/UX Design  
**Decision:** Option C — Adaptive Hybrid, extending D-091–D-093.

## Approved direction

- Public website: light, horizontal primary navigation; adapt links and actions without turning the marketing site into an app shell.
- Desktop workspace: grouped persistent sidebar, workspace context, current-page indication, clear route to account/billing and studio tools. Studio: generation controls and separate output preview side by side.
- Administration: dedicated navigation context with separate management destinations. Backend RBAC remains authoritative; navigation does not grant permissions.
- Narrow workspace/admin screens: collapsible drawer and backdrop; single-column studio with preview and controls, responsive cards/media grids. Retain logical, accessible focus and reading order; ensure actions remain reachable.
- Desktop/mobile continuity: preserve work context when navigating where feasible; prefer local overflow for wide tables, never page-wide horizontal overflow. Maintain readable touch targets and keyboard access. Avoid duplicate navigation.

## Existing review prototype reference

- Public top links compact/wrap into a scrollable row on small screens; workspace and admin sidebars use distinct menus and context.
- CSS reference: sidebar collapses to off-canvas drawer at 1000px and below; studio stacks with preview first at 710px and below, with responsive controls and contained table scroll. These are prototype thresholds, not mandatory exact production breakpoints.
- Initial narrow-viewport studio/media and drawer smoke checks were previously recorded in the [review README](../../design/phase-3/README.md). No claim of full-route, cross-browser, keyboard/focus-trap, screen-reader, or accessibility validation. Review these before phase closure.

## Alternatives

A — Top Navigation; B — Sidebar First; C — Adaptive Hybrid (approved).

## Evidence and implementation

Existing [CSS](../../design/phase-3/prototype/styles.css) and [view/router source](../../design/phase-3/prototype/app.js) match the approved direction. [Live preview](https://axora-ui-preview.netlify.app/) remains the previous UI snapshot `d7664ac` / deploy `6b3553ed622644f714c9c61d`; no UI byte changes, new browser test or redeployment needed for this documentation lock. Preserve all approved product, architecture, database and API v1.0.0 baselines. No merge to develop/main before consolidated Phase 3 approval.

[D-095 — Public Website Design](D-095-cinematic-product-hybrid-public-website.md) subsequently approved; next D-096 — Creative Studio Design.
