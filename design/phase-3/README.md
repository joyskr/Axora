# Axora Phase 3 — Full UI design review

The owner requested a complete navigable design before finalizing exact visual decisions, with a separate Netlify test deployment and no main integration. The approved [D-091](../../docs/decisions/D-091-adaptive-futuristic-hybrid.md) direction is presented as an intentionally buildless HTML/CSS/JavaScript design prototype (not the production frontend). The approved Phase 4 React/TypeScript/Vite/Tailwind stack is unchanged.

The approved color tokens are already implemented in the deployed UI; no visual code change or redeploy was required for D-092. Full accessibility validation remains pending.

The current adaptive navigation and responsive layout direction is approved in [D-094](../../docs/decisions/D-094-adaptive-hybrid-navigation-responsive-layout.md); public top nav, dedicated workspace/admin menus, mobile drawer, split desktop studio, preview-first narrow layout and localized table scrolling are already present. Exact breakpoints are prototype references, not immutable production specifications. Full responsive and keyboard/accessibility audit remains pending.

The public website direction is approved in [D-095](../../docs/decisions/D-095-cinematic-product-hybrid-public-website.md): cinematic landing plus clear tool, mode, workspace and access information, direct studio CTAs and public pricing/help/auth/policy pages. All current artwork and commercial/legal/auth information are illustrative; verified outputs, approved commercial details and final legal content are needed before launch.

The creative studio direction is approved in [D-096](../../docs/decisions/D-096-adaptive-dual-mode-creative-studio.md): Simple/Advanced controls, capability-aware generation and separate source-based upscale with transparent cost, funding eligibility and job feedback. Existing three video pathways are retained. Actual control compatibility, temporal fidelity, pricing and production integration must be validated; the static prototype uses only synthetic jobs and still artwork.

The project/media workspace direction is approved in [D-097](../../docs/decisions/D-097-hybrid-project-media-workspace.md): optional projects, one private media registry, favorites, filters, history, presets, source reuse/upscale and visible storage/expiry. Existing demo shows local sample assignment and workspace actions. Pending design refinement: display asset-specific expiry and clarify that 24h applies to Free promotional outputs, whereas eligible Free paid-credit outputs initially have configurable 7-day retention. No real storage or retention enforcement; preserve the approved PRD.

## Review

Run from the repo root:
```sh
python3 -m http.server 8080 --directory design/phase-3/prototype
```
Open http://localhost:8080. The prototype contains 32 routes:

- Public: landing, features, pricing, help, login, signup and policy preview.
- Workspace: dashboard, image/video studios, upscale, projects/project details, media library, favorites, history, presets, billing/credits and settings.
- Administration: overview, jobs, workers, users, models, pricing/credits, subscriptions, payments, storage, moderation, feature flags, analytics and audit.

Dark/light/system themes, Simple/Advanced studio controls, local reference-selection affordances, sample output inspection, paid/promotional isolation, simulated job states and cancellation, project/preset mock creation, billing/storage previews and admin filtering are interactive. Video artwork is a still storyboard, not a generated video. Four original AI-generated illustrative WebP images are bundled for design review, not presented as Axora model output. No API requests, live accounts, uploads, generation, payment, real pricing or commercial licenses are implied. All sample figures, mark and copy remain design candidates. Typography and component direction are approved in [D-093](../../docs/decisions/D-093-adaptive-hybrid-typography-components.md); the current CSS uses a preferred Inter family with system fallbacks, no bundled font. Exact packaged font and complete accessibility validation remain pending. The current color palette and theme policy are approved in [D-092](../../docs/decisions/D-092-adaptive-cyber-hybrid-palette.md).

## Video Studio refinement

- Preview-first workflow (default) uses illustrative 480p and a lower mock quote. A completed demo preview adds a session-local storyboard to Media Library, with an **Upscale this preview** or **Refine prompt** action.
- Direct full-quality generation may skip preview; example 720p/1080p choices. Source-based upscale selects a storyboard or local video filename, exposes eligible higher target resolutions (example 720p/1080p/4K), and presents a separate illustrative quote. A 1080p source exposes only 4K. The upscale flow omits prompt/camera/duration regeneration inputs; it carries source lineage, aspect ratio, duration and camera metadata forward. Local video metadata is unknown, and only a filename is selected, not uploaded or analyzed.
- Media Library and asset details expose upscale actions for eligible video storyboards. Real footage, super-resolution output, temporal consistency, exact resolution support and commercial metering are not validated; all demo output artwork is still, session-local and explicitly labelled synthetic. No actual video generation or credit debiting.
- Verified in browser: 480p preview (9:16, extended, pan) to 1080p upscale preserving the example source metadata, gallery results/source actions, 1080p→4K target restriction, local-file-required gating, direct 720p full-quality paid quote for two outputs, promotional single-output and mock cancellation; three modes and upscale on 390px CSS viewport without horizontal overflow. Repeatable focused script: `tests/video_workflow.py` (not executed independently: Chromium binary absent). Published to existing Netlify preview (deploy `6b3553ed622644f714c9c61d`, source `d7664ac774c77cd489b3ace58af1bcc0823c9b04`); live preview-to-upscale source selection, target and quote verified. Scope is design-only, no production API or DB change.

## Netlify

[Live Axora UI preview](https://axora-ui-preview.netlify.app/) — dedicated Netlify project `axora-ui-preview` (current deploy `6b3553ed622644f714c9c61d`, published). The static bundle contains the seven UI files from feature branch snapshot `d7664ac774c77cd489b3ace58af1bcc0823c9b04`, plus deployment-only `_headers` generated from root `netlify.toml`. Manual deployment was used because connecting Git requires renewed GitHub authentication; future pushes are not automatically deployed. To enable Git CD later, connect `joyskr/Axora`, choose branch `feature/phase-3-ui-ux`, publish directory `design/phase-3/prototype`, no build command. Hash navigation needs no rewrite. No custom domain or paid service; no changes to main or develop. Noindex discourages indexing but is not access control; the link is public, contains no private customer data, and is for design review only.

## Validation

- JavaScript syntax: `node --check design/phase-3/prototype/app.js`.
- Desktop browser review: landing, studio, light admin; theme switching, Simple/Advanced, paid bulk vs promotional single-output quote, simulated cancellation, project creation, media search, admin filtering/details, storage downgrade restriction and account-deactivation confirmation. No horizontal overflow in reviewed desktop views.
- Narrow CSS viewport (390px outer / 375px content): image studio and media library render without horizontal overflow; navigation drawer opens and navigates.
- Repeatable Playwright smoke script: `design/phase-3/tests/smoke.py` (requires Python Playwright, Chromium and served prototype). Full automated run unavailable in current executor because Chromium is missing; comprehensive device/browser, accessibility/contrast, and integration testing remain pending. These checks do not validate any production service.
- Hosted browser check: landing renders; image studio and all five displayed images load without horizontal overflow, light theme and Advanced mode work, demo generation completes without inference, and administration overview loads without horizontal overflow. No actual payment or GPU calls.
- No API contract or database changes.
