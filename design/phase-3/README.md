# Axora Phase 3 — Full UI design review

The owner requested a complete navigable design before finalizing exact visual decisions, with a separate Netlify test deployment and no main integration. The approved [D-091](../../docs/decisions/D-091-adaptive-futuristic-hybrid.md) direction is presented as an intentionally buildless HTML/CSS/JavaScript design prototype (not the production frontend). The approved Phase 4 React/TypeScript/Vite/Tailwind stack is unchanged.

## Review

Run from the repo root:
```sh
python3 -m http.server 8080 --directory design/phase-3/prototype
```
Open http://localhost:8080. The prototype contains 32 routes:

- Public: landing, features, pricing, help, login, signup and policy preview.
- Workspace: dashboard, image/video studios, upscale, projects/project details, media library, favorites, history, presets, billing/credits and settings.
- Administration: overview, jobs, workers, users, models, pricing/credits, subscriptions, payments, storage, moderation, feature flags, analytics and audit.

Dark/light/system themes, Simple/Advanced studio controls, local reference-selection affordances, sample output inspection, paid/promotional isolation, simulated job states and cancellation, project/preset mock creation, billing/storage previews and admin filtering are interactive. Video artwork is a still storyboard, not a generated video. Four original AI-generated illustrative WebP images are bundled for design review, not presented as Axora model output. No API requests, live accounts, uploads, generation, payment, real pricing or commercial licenses are implied. All sample figures, mark, copy, exact colors, typography and component choices remain design candidates.

## Netlify

[Live Axora UI preview](https://axora-ui-preview.netlify.app/) — dedicated Netlify project `axora-ui-preview` (deploy `6b354c0f40d87e6ab303526f`, published). The static bundle contains the seven UI files verified against feature branch commit `cd847a35c328ae5cdf0a2c57d8497c12ac3cb0b9`, plus deployment-only `_headers` generated from root `netlify.toml`. Manual deployment was used because connecting Git requires renewed GitHub authentication; future pushes are not automatically deployed. To enable Git CD later, connect `joyskr/Axora`, choose branch `feature/phase-3-ui-ux`, publish directory `design/phase-3/prototype`, no build command. Hash navigation needs no rewrite. No custom domain or paid service; no changes to main or develop. Noindex discourages indexing but is not access control; the link is public, contains no private customer data, and is for design review only.

## Validation

- JavaScript syntax: `node --check design/phase-3/prototype/app.js`.
- Desktop browser review: landing, studio, light admin; theme switching, Simple/Advanced, paid bulk vs promotional single-output quote, simulated cancellation, project creation, media search, admin filtering/details, storage downgrade restriction and account-deactivation confirmation. No horizontal overflow in reviewed desktop views.
- Narrow CSS viewport (390px outer / 375px content): image studio and media library render without horizontal overflow; navigation drawer opens and navigates.
- Repeatable Playwright smoke script: `design/phase-3/tests/smoke.py` (requires Python Playwright, Chromium and served prototype). Full automated run unavailable in current executor because Chromium is missing; comprehensive device/browser, accessibility/contrast, and integration testing remain pending. These checks do not validate any production service.
- Hosted browser check: landing renders; image studio and all five displayed images load without horizontal overflow, light theme and Advanced mode work, demo generation completes without inference, and administration overview loads without horizontal overflow. No actual payment or GPU calls.
- No API contract or database changes.
