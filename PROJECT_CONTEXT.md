# Axora — Project Context

**Product / parent:** Axora AI Studio / Riaxel (both placeholders; not ROVminds).  
**Status:** Phase 0 complete following owner approval of [PRD v1.0](PRD.md), 29 December 2026. No application implementation or API contract yet.  
**Repository:** `joyskr/Axora` (default branch `main`).  
**Next:** Phase 1 — System Architecture; scope and subsequent implementation require phase-specific approval.  
**Authoritative product baseline:** [PRD.md](PRD.md), especially §38 decision register and §39 deferred decisions. [PHASES.md](PHASES.md) is the live progress tracker.

## Vision and scope
India-first, globally extensible B2C + B2B creative SaaS; balanced affordability, quality, ease and control. Image + video-ready architecture; launch capabilities gated by validated compute, safety, licensing and economics. Long-term expansion to audio, editing, collaborative and developer tools.
- Image MVP (7): text-to-image, image-to-image, negative prompts, references, aspect/resolution, batch, upscaling.
- Video MVP (6): text-to-video, image-to-video, video-to-video, first/last frames, camera controls, duration/aspect.
- Workspace (9): Simple/Advanced, projects, history, private library, presets, favorites, downloads, progress/cancellation.
- Commerce (7): accounts/auth, subscriptions, independent credits, usage history, cost preview, payment/invoice history, failed-job refunds.
- Admin (8): users, models, GPU workers, queue, pricing, analytics, moderation, feature flags.
- Seven predefined access roles, granular permissions, multi-role staff, admin MFA and audit trails.
- Hybrid quick-generation/project workspace; model-driven controls; Advanced Mode not exclusively paid.

## Approved business policies (see PRD §10–15, §19–26)
- D-017/026/027/028: dynamic plan and credit pack engines; freemium, subscription, PAYG, monthly/annual allocation, configurable promotions and budget/abuse controls; INR-first, multi-currency ready.
- D-018/037: subscription credits expire by allocation cycle, purchased credits non-expiring subject to legal validation; promotional/compensation validity configurable. 1 credit = 1,000 integer units. Versioned quote is maximum charge; measurable model-specific partial billing rounded down. Cancel before inference without charge; disable active cancellation if metering cannot be validated.
- D-040: subscription + purchased credits can combine; promotional/free credits cannot mix with paid funds. Compensation preserves source class; eligible earliest-expiring allocations first, subscription before purchased in paid selection; no silent paid deduction.
- D-042: valid reservations survive expiry; system failures restore exact lost expired credits for seven days from restoration, with original funding class/eligibility; purchased credits restore without expiry. Voluntary cancellation after expiry does not extend expired unused credits.
- D-043: immediate prorated upgrade after verified payment; scheduled downgrade/cancellation at paid period end; annual billing may distribute monthly credits. Purchased credits unaffected.
- D-029/038/041: Free promotional output 24 hours from completion, Free paid-credit output initially seven days (configurable); paid plans configurable quotas/retention/grace. Temporary reference uploads default to deletion 24 hours after terminal job unless saved or required by active authorized job; explicit Save to Library/Add to Project counts toward quota.
- D-032/033/044: provider-independent payments, configurable Indian tax and immutable invoices with international tax extensions; verified and idempotent payment events; eligible unused-credit refunds, transaction-level freezes, chargeback deficits and risk-based restrictions, no unrelated confiscation; legal rights prevail.
- D-022/034/035: independent layered moderation, balanced creative freedom, mandatory safety checks and risk-based enforcement; serious sanctions human-reviewed, appeal and audit support.
- D-045: verified deletion, default 30-day recovery or separately verified immediate irreversible deletion; stop renewals, revoke sessions, settle jobs/refunds, delete eligible media/personal data, retain only justified lawful records. No reissue of refunded credits.

## Technical direction
- D-030: React/TypeScript/Vite/Tailwind frontend; Python FastAPI modular core; PostgreSQL/SQLAlchemy/Alembic/Pydantic; Redis-backed durable queue; separate Python GPU scheduler/workers; S3-compatible storage; JWT access/refresh; OpenAPI 3.1 source-of-truth contract. Vitest/Playwright/Pytest, Docker and GitHub Actions. Exact versions and queue implementation in Phase 1. Language-independent JSON messages and single ledger writer enable optional Spring Boot migration.
- D-020/021/031: engine/model/provider independence; ComfyUI candidate initial real engine; multi-cloud GPU scheduling, budgeted on-demand workers, failover, warm/idle policies, future owned GPUs. Mock inference first; no real paid provisioning without explicit authorization. Portable managed/local development (Netlify and Railway/Render candidates), isolated environments, backup, monitoring, rollback.
- D-036: proposed production platform targets defined in PRD §30 (including 99.9% availability, 15-minute RPO, 4-hour RTO); not customer guarantees. Inference targets require benchmarks.
- D-023/025: verify commercial licensing by exact model version; phased alpha → invite beta → limited public beta → commercial launch → international expansion.
- D-024/039: cyber/tech blue, black and cool white; dark default with light/system; centrally configurable placeholder branding; final name, domain, trademark, logo and tagline deferred.

## Pending, intentionally deferred (not Phase 0 blockers)
- Phase 1: exact dependencies, queue implementation, service boundaries, deployment, regions, hosting limits/costs, observability.
- Phase 2: schema, OpenAPI, RBAC permissions, state machines, allocation/proration/rounding and reconciliation edge cases, timeouts and cleanup schedules.
- Phase 3: detailed design system and accessibility validation.
- Phases 12–14: GPU/model selection, licenses, benchmark results, pricing, limits, provider choice, storage quotas and costs, refund eligibility windows, tax/accounting/legal validation.
- Before commercial release: actual moderation, payment and infrastructure integrations; legal documents, security and recovery validation; brand clearance and final release approval.

## Maintenance rule
After each approved completion, record phase, decisions, changes, test evidence, blockers and next step here; update `PHASES.md` in the same PR/commit. Never mark planning approval as implemented code. No paid resources without approval.
