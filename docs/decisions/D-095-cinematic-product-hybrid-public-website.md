# D-095 — Cinematic Product Hybrid Public Website

**Status:** Owner-approved (2026-12-31)  
**Phase:** 3 — UI/UX Design  
**Decision:** Option C — Cinematic Product Hybrid, extending D-091–D-094.

## Approved direction

- Hero with cinematic imagery and direct Start creating / Explore tools actions. Combine a premium creative showcase with clear, concise product information.
- Present distinct image and video generation workflows, creative workspace, upscaling and Simple/Advanced modes without promising unavailable models or capabilities. Follow approved image/video-ready product scope and staged release gates.
- Explain promotional access, subscriptions and independent credit purchases, including applicable credit/retention restrictions. Do not publish unapproved rates or entitlements.
- Provide landing, tools/features, pricing, help, sign-in, sign-up and privacy/terms pages. Keep mobile navigation, theme consistency and accessibility aligned with D-092–D-094.
- Use original illustrative assets with truthful labels during design review. Replace or supplement them with verified licensed Axora model outputs once benchmarked; never misrepresent third-party illustrative artwork, still storyboards or mock generation as actual live output. Final name/domain, brand, legal documents, commercial pricing, production authentication and SEO readiness require later approval/validation.

## Existing prototype evidence

The [public view source](../../design/phase-3/prototype/app.js) has a cinematic landing, image/video/workspace cards, guided vs advanced studio section, access options, public tools/pricing/help routes, demo sign-in/registration and policy preview. Prominent CTAs navigate to studios and billing previews; actual charges, accounts and generation are not connected. Current artwork is illustrative and the private preview is noindex. No dedicated production landing or real customer service is asserted.

## Alternatives

A — Product-first; B — Showcase-first; C — Cinematic Product Hybrid (approved).

Existing [Netlify review](https://axora-ui-preview.netlify.app/) already follows the approved direction. Static source verification only; no UI byte change, new browser test or redeployment required. Preserve approved PRD, architecture, DB and API v1.0.0. Feature branch only pending consolidated Phase 3 approval.

[D-096 — Creative Studio Design](D-096-adaptive-dual-mode-creative-studio.md) subsequently approved; next D-097 — Project & Media Workspace Design.
