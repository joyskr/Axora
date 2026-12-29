# Axora — Project Context

**Product:** Axora AI Studio, by **Riaxel** (not ROVminds).  
**Status:** Phase 0 decisions captured; PRD v1.0 draft pending owner review. No application implementation or API contract yet.  
**Repository:** `joyskr/Axora` (default branch `main`).

## Vision
An India-first, globally extensible creative AI SaaS for individuals/creators and small businesses. Positioning: balanced affordability, quality, simple UX, and advanced controls. Product branding: cyber/tech blue + black + cool-white palette; default dark with light/system themes.

## Approved decisions
- **D-001:** Image + video ready architecture; commercial availability gated by model/GPU validation.
- **D-008:** Axora is a Riaxel product.
- **D-012 / D-013:** B2C + B2B; balanced creative platform.
- **D-014:** 37 MVP features across image, video, workspace, commerce, and administration. Full scope to be detailed in PRD.
- **D-015 / D-016:** Granular RBAC, multiple roles, MFA for admins, audit trails; hybrid quick-generation + projects, private media library.
- **D-017 / D-018:** Freemium + subscription + independent credit packs. Subscription credits expire at cycle end; purchased credits have no expiry; promo/compensation configurable.
- **D-019:** Processing-stage user cancellation uses measurable proportional billing; disable such cancellation where unmeasurable; system failures fully refund.
- **D-020 / D-021:** Model/engine independent registry and adapters; hybrid multi-cloud GPU scheduler, automatic scaling, fallback, budget controls, future owned GPUs; mock first.
- **D-022 / D-023:** Independent layered moderation; flexible commercially authorized model licensing, free commercial-use models preferred.
- **D-024:** Adaptive cyber-blue/black/whitish UI, dark default; exact palette, logo, tagline not final.
- **D-025:** Internal alpha → invite beta → limited public beta → commercial launch → international expansion.

## Product boundaries
- Image MVP: text-to-image, image-to-image, negative prompts, references, aspect/resolution, batch, upscaling.
- Video MVP: text-to-video, image-to-video, video-to-video, first/last frames, camera controls, duration/aspect.
- Workspace: Simple/Advanced, projects, history, private library, presets, favorites, downloads, progress/cancellation.
- Commerce: account/auth, subscriptions, purchased credits, ledger/history, cost quote, invoices, failed-job refunds.
- Admin: users, models, GPU workers, queue, pricing, analytics, moderation, feature flags.

## Technical principles (technology selection pending)
- Frontend and core backend first; Railway or Render considered for backend and Netlify for frontend preview, but deployment decisions not yet final.
- Queue/scheduler, storage, model registry, provider adapters, ComfyUI candidate initial engine; GPU and specific model selection deferred.
- Reserve quoted credits atomically, settle idempotently, and refund/release appropriately; prevent double charges and budget overruns.
- No external AI model/commercial launch claims until license, performance, provider integration, safety, costs, and legal checks pass.

## Pending decisions / blockers
- PRD v1.0 approval; versioned API contract and stack; pricing, plans, limits and storage lifecycle.
- GPU/model benchmark and verified licensing; cloud provider inventory/costs; payment gateway.
- Legal/privacy policy review, domain/trademark, definitive logo and exact design tokens.
- Detailed moderation and billing edge-case policies.

## Maintenance rule
After each approved completion, record phase, decisions, changed components, test evidence, blockers and next step here; update `PHASES.md` checklist in the same PR/commit. Do not mark planning approval as implemented code.
