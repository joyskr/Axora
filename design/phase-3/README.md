# Axora Phase 3 — Full UI design review

The owner requested a complete navigable design before finalizing exact visual decisions, with a separate Netlify test deployment and no main integration. The approved [D-091](../../docs/decisions/D-091-adaptive-futuristic-hybrid.md) direction is presented as an intentionally buildless HTML/CSS/JavaScript design prototype (not the production frontend). The approved Phase 4 React/TypeScript/Vite/Tailwind stack is unchanged.

The approved color tokens are already implemented in the deployed UI; no visual code change or redeploy was required for D-092. Full accessibility validation remains pending.

The current adaptive navigation and responsive layout direction is approved in [D-094](../../docs/decisions/D-094-adaptive-hybrid-navigation-responsive-layout.md); public top nav, dedicated workspace/admin menus, mobile drawer, split desktop studio, preview-first narrow layout and localized table scrolling are already present. Exact breakpoints are prototype references, not immutable production specifications. Full responsive and keyboard/accessibility audit remains pending.

The public website direction is approved in [D-095](../../docs/decisions/D-095-cinematic-product-hybrid-public-website.md): cinematic landing plus clear tool, mode, workspace and access information, direct studio CTAs and public pricing/help/auth/policy pages. All current artwork and commercial/legal/auth information are illustrative; verified outputs, approved commercial details and final legal content are needed before launch.

The creative studio direction is approved in [D-096](../../docs/decisions/D-096-adaptive-dual-mode-creative-studio.md): Simple/Advanced controls, capability-aware generation and separate source-based upscale with transparent cost, funding eligibility and job feedback. Existing three video pathways are retained. Actual control compatibility, temporal fidelity, pricing and production integration must be validated; the static prototype uses only synthetic jobs and still artwork.

The project/media workspace direction is approved in [D-097](../../docs/decisions/D-097-hybrid-project-media-workspace.md): optional projects, one private media registry, favorites, filters, history, presets, source reuse/upscale and visible storage/expiry. Existing demo shows local sample assignment and workspace actions. D-098 follow-up corrects retention copy (24h Free promotional outputs; initially configurable 7 days for eligible Free paid-credit outputs), adds session-local generated sample expiry details and source image upscale. Bundled illustrations have no live expiry. No real storage or retention enforcement; preserve the approved PRD.

The account and billing direction is approved in [D-098](../../docs/decisions/D-098-modular-account-billing-dashboard.md). Modular overview, subscription, credits, usage and payments sections; mock renewal/cancellation and storage eligibility; sample credit expiry and job-link records; sample-only downloadable PDF; security session, profile, appearance, storage and 30-day account lifecycle previews. No real transaction, account, invoice or allocation is created.

## D-091–D-098 consistency review (2026-12-31)

| Decision | Prototype status |
|---|---|
| D-091–D-095 | Existing visual direction, theme, typography, responsive navigation and public pages retained; full accessibility, packaged font and final commercial content pending. |
| D-096 | Existing Simple/Advanced studios and preview/full/source-upscale video paths retained; real model behavior pending. |
| D-097 | Added mock image completions in media library, funding-specific expiry for image/video samples, accurate retention copy and image upscale from asset detail. |
| D-098 | Added modular billing overview and details, allocation expiry examples, subscription transition/cancellation previews, job-linked usage, sample invoice PDF and session revocation preview. |

[Final source snapshot](https://github.com/joyskr/Axora/commit/6f429a23f6752f9a076bc8651438353a3a813f2c). Local JS syntax, mock logic/render checks (`tests/account_workspace_static.cjs`) and PDF parser validation pass. After initial Chromium launch failure, alternate Chromium was installed temporarily outside the repo; `tests/smoke.py` (32 desktop + 32 mobile routes), `tests/video_workflow.py` and `tests/account_workspace.py` all passed on the final local snapshot. Screenshots of billing and library reviewed, mobile billing panels stacked and rechecked at 390px. Live deploy `6b35c6bde66aef38584a1e17`, JS and CSS hashes verified. Live-browser navigation from executor was network-blocked; the local snapshot matches live UI. Comprehensive cross-browser/accessibility and production API/DB integration remain pending.

## Review

Run from the repo root:
```sh
python3 -m http.server 8080 --directory design/phase-3/prototype
```
Open http://localhost:8080. The prototype contains 34 routes:

- Public: landing, features, pricing, help, login, signup and policy preview.
- Workspace: dashboard, image/video studios, upscale, projects/project details, media library, favorites, history, presets, billing/credits and settings.
- Administration: overview, jobs, workers, users, access/security, models, pricing/credits, subscriptions, payments, storage, account deletion, moderation, feature flags, analytics and audit.

Dark/light/system themes, Simple/Advanced studio controls, local reference-selection affordances, sample output inspection, paid/promotional isolation, simulated job states and cancellation, project/preset mock creation, billing/storage previews and admin filtering are interactive. Video artwork is a still storyboard, not a generated video. Four original AI-generated illustrative WebP images are bundled for design review, not presented as Axora model output. No API requests, live accounts, uploads, generation, payment, real pricing or commercial licenses are implied. All sample figures, mark and copy remain design candidates. Typography and component direction are approved in [D-093](../../docs/decisions/D-093-adaptive-hybrid-typography-components.md); the current CSS uses a preferred Inter family with system fallbacks, no bundled font. Exact packaged font and complete accessibility validation remain pending. The current color palette and theme policy are approved in [D-092](../../docs/decisions/D-092-adaptive-cyber-hybrid-palette.md).

## Video Studio refinement

- Preview-first workflow (default) uses illustrative 480p and a lower mock quote. A completed demo preview adds a session-local storyboard to Media Library, with an **Upscale this preview** or **Refine prompt** action.
- Direct full-quality generation may skip preview; example 720p/1080p choices. Source-based upscale selects a storyboard or local video filename, exposes eligible higher target resolutions (example 720p/1080p/4K), and presents a separate illustrative quote. A 1080p source exposes only 4K. The upscale flow omits prompt/camera/duration regeneration inputs; it carries source lineage, aspect ratio, duration and camera metadata forward. Local video metadata is unknown, and only a filename is selected, not uploaded or analyzed.
- Media Library and asset details expose upscale actions for eligible video storyboards. Real footage, super-resolution output, temporal consistency, exact resolution support and commercial metering are not validated; all demo output artwork is still, session-local and explicitly labelled synthetic. No actual video generation or credit debiting.
- Verified in browser: 480p preview (9:16, extended, pan) to 1080p upscale preserving the example source metadata, gallery results/source actions, 1080p→4K target restriction, local-file-required gating, direct 720p full-quality paid quote for two outputs, promotional single-output and mock cancellation; three modes and upscale on 390px CSS viewport without horizontal overflow. Repeatable focused script: `tests/video_workflow.py` (not executed independently: Chromium binary absent). Published to existing Netlify preview (deploy `6b3553ed622644f714c9c61d`, source `d7664ac774c77cd489b3ace58af1bcc0823c9b04`); live preview-to-upscale source selection, target and quote verified. Scope is design-only, no production API or DB change.

## Netlify

[Live Axora UI preview](https://axora-ui-preview.netlify.app/) — dedicated Netlify project `axora-ui-preview` (current deploy `6b362851fa2d005b0574a6f8`, published). The static bundle contains the seven verified UI files from feature branch snapshot `b463d23028692eca1897e369022c1967096b1065`; root `netlify.toml` supplies noindex and security headers. Uploaded through the existing Netlify project via the connector deployment command; Git CD is not connected, so future pushes must be deployed explicitly. To enable Git CD later, connect `joyskr/Axora`, choose branch `feature/phase-3-ui-ux`, publish directory `design/phase-3/prototype`, no build command. Hash navigation needs no rewrite. No custom domain or paid service; no changes to main or develop. Noindex discourages indexing but is not access control; the link is public, contains no private customer data, and is for design review only.

## Validation

- JavaScript syntax: `node --check design/phase-3/prototype/app.js`.
- Desktop browser review: landing, studio, light admin; theme switching, Simple/Advanced, paid bulk vs promotional single-output quote, simulated cancellation, project creation, media search, admin filtering/details, storage downgrade restriction and account-deactivation confirmation. No horizontal overflow in reviewed desktop views.
- Narrow CSS viewport (390px outer / 375px content): image studio and media library render without horizontal overflow; navigation drawer opens and navigates.
- Repeatable Playwright smoke script: `design/phase-3/tests/smoke.py` (requires Python Playwright, Chromium and served prototype). Final runs passed using a temporary alternate Chromium executable; comprehensive cross-browser/device, accessibility/contrast, and production integration testing remain pending. These checks do not validate any production service.
- Hosted browser check: landing renders; image studio and all five displayed images load without horizontal overflow, light theme and Advanced mode work, demo generation completes without inference, and administration overview loads without horizontal overflow. No actual payment or GPU calls.
- No API contract or database changes.

## D-099 — Modular operations dashboard

[D-099](../../docs/decisions/D-099-modular-operations-dashboard.md) approved 2026-12-31. Added scoped access/security and 30-day deletion lifecycle, explicit mock review dialogs requiring fictional reasons, session-local audit samples, fixed cancellation finalization guard, scheduler budget review, finance/moderation policy context, analytics placeholders and responsive filter layout. Existing admin pages retained (15 administrative, 34 total). No real changes to accounts, permissions, jobs, provider budgets, financial transactions or deletion. JS syntax, static Node billing/workspace tests, 34 desktop and 34 mobile route checks, focused video/account workflows and `tests/admin_operations.py` passed; desktop and 390px mobile visual check, adjusted filter layout and reran focused admin test. Published deploy `6b35cdbae2484a9f3f25c382` verified current; hosted JS and CSS Git blob hashes match snapshot `252b88cb7f83cb995f94e3377323db9c4829469b`. Full cross-browser/accessibility and consolidated owner review remain open.

## D-100 — Validation & developer handoff

[D-100](../../docs/decisions/D-100-ui-validation-accessibility-handoff.md) owner-approved 2026-12-31. [Developer handoff](HANDOFF.md) maps all 126 public browser operation IDs; no internal worker/webhook exposed. UI fixes: matched accessible names, corrected mobile admin reflow, keyboard drawer isolation/escape, focus and status announcements, contract-specific deletion/moderation states, read-only admin deletions and explicit gating of source video upscale. 340 reflow checks across 34 routes, two themes and five CSS widths; 136 axe-core WCAG-tag scans at 390/1440 (zero detected violations); six interactive-state scans and keyboard tests; 34 desktop/mobile route smoke and focused video/account/admin, static checks and four contract compatibility tests passed. Final minor copy and drawer-shadow refinement followed by final complete reflow and focused keyboard/axe + video rerun. Published deploy `6b362851fa2d005b0574a6f8`, source snapshot `b463d23028692eca1897e369022c1967096b1065`; live JS/CSS hashes, CSP, noindex verified.

Reproduce locally with Python Playwright, Chromium, PyYAML and axe-core 4.14.1 (install external dependency separately, do not bundle with UI). Serve prototype and set CHROMIUM_PATH and AXORA_PREVIEW_URL; set AXE_CORE_PATH to local axe.min.js. Run `python design/phase-3/tests/design_audit.py`, `python design/phase-3/tests/keyboard_audit.py`, `python design/phase-3/tests/contract_handoff.py`, existing smoke/account/video/admin tests and Node static test. The audit uses Chromium only; no physical devices, Firefox/Safari, human assistive technology, complete WCAG certification or runtime/API production validation. Video upscale remains a design mock until model capabilities and contract representation are explicitly resolved. Owner consolidated review is pending; Phase 3 not yet complete.

## Consolidated owner approval — 2026-12-31

Owner approved Phase 3 design-only closure and authorized Phase 4. Promote via feature → develop → main; maintain separate static Netlify preview as the design reference. All D-091–D-100 decisions approved. No real identity, commerce, GPU provisioning, inference or model benchmarking; cross-browser/device and human accessibility remain implementation-stage QA. See [handoff](HANDOFF.md).
