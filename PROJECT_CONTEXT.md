# Axora — Project Context

**Product / parent:** Axora AI Studio / Riaxel (both placeholders; not ROVminds).  
**Status:** Phases 0–2 approved planning/design deliverables. Owner approved PRD v1.0 and Architecture v1.0 on 2026-12-29; on 2026-12-30 approved D-083/D-086 amendments, consolidated [PRD v1.3](PRD.md), all D-057–D-090 decisions, five technical refinements and [API baseline v1.0.0](contracts/README.md). Phase 2 closure and integration evidence are tracked in [PHASES.md](PHASES.md) and promotion PRs. No application, migration or production deployment.
**Repository:** `joyskr/Axora` (default branch `main`).  
**Active phase:** Phase 3 — UI/UX Design; owner requested a complete navigable UI design review before exact visual decisions, deployed separately to Netlify. D-091 approved; remaining decisions follow review. Phase 4 not started.  
**Authoritative product baseline:** [PRD.md](PRD.md), especially §38 decision register and §39 deferred decisions. [ARCHITECTURE.md](ARCHITECTURE.md) and its 11 ADRs record approved D-046–D-056. [PHASES.md](PHASES.md) is the live progress tracker.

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
- D-032/033/044/083: provider-independent payments, configurable Indian tax and immutable invoices with international tax extensions; verified and idempotent payment events; no voluntary monetary refunds for change of mind or unused purchased credits. Authorized exceptional payment/error/service refunds and legally mandatory rights remain. Transaction-level freezes, chargeback deficits and risk-based restrictions; no unrelated confiscation. Failed-generation credit restoration unchanged.
- D-022/034/035: independent layered moderation, balanced creative freedom, mandatory safety checks and risk-based enforcement; serious sanctions human-reviewed, appeal and audit support.
- D-045/086: one verified 30-day deactivation/recovery lifecycle, no immediate self-service deletion; at deadline automatically initiate irreversible permanent cleanup. Stop renewals, revoke sessions, block generation, settle pending jobs/authorized exceptions; eligible credit recovery before deadline only; normal credit/media expiry, no automatic renewal restart or reissue of refunded credits. Retain only justified lawful records and handle mandatory legal requests exceptionally.

## Technical direction
- D-030: React/TypeScript/Vite/Tailwind frontend; Python FastAPI modular core; PostgreSQL/SQLAlchemy/Alembic/Pydantic; Redis-backed durable queue; separate Python GPU scheduler/workers; S3-compatible storage; JWT access/refresh; OpenAPI 3.1 source-of-truth contract. Vitest/Playwright/Pytest, Docker and GitHub Actions. Approved architecture baseline in Phase 1; exact dependency locks and tested queue implementation deferred to build/validation. Language-independent JSON messages and single ledger writer enable optional Spring Boot migration.
- D-020/021/031: engine/model/provider independence; ComfyUI candidate initial real engine; multi-cloud GPU scheduling, budgeted on-demand workers, failover, warm/idle policies, future owned GPUs. Mock inference first; no real paid provisioning without explicit authorization. Portable managed/local development (Netlify and Railway/Render candidates), isolated environments, backup, monitoring, rollback.
- D-036: proposed production platform targets defined in PRD §30 (including 99.9% availability, 15-minute RPO, 4-hour RTO); not customer guarantees. Inference targets require benchmarks.
- D-023/025: verify commercial licensing by exact model version; phased alpha → invite beta → limited public beta → commercial launch → international expansion.
- D-024/039: cyber/tech blue, black and cool white; dark default with light/system; centrally configurable placeholder branding; final name, domain, trademark, logo and tagline deferred.

## Phase 1 approved architecture (D-046–D-056)
- D-046/047: modular monolith + separate Python GPU scheduler and inference services in modular monorepo, independent builds, centralized language-neutral contracts; no direct GPU worker customer DB access.
- D-048/049: stable baseline + controlled upgrades (Node 24, React 19, Vite 8, Tailwind 4, Python 3.14 core, PostgreSQL 17, Redis 8 preferred); separate worker runtime, tested lockfiles later, domain-owned single database and single ledger writer.
- D-050/051: PostgreSQL jobs + transactional outbox, Redis dispatch, idempotency/leases/recovery; SSE with polling fallback; Redis Streams candidate; model-aware multi-provider on-demand/warm/owned/mock scheduler with budget caps, fallback and genuine queue status.
- D-052/053: private S3-compatible media, registry + local model cache/VRAM reuse; provider-neutral identity, secure sessions and granular RBAC/admin MFA; Google login proposed, team collaboration post-MVP.
- D-054/055: modular ledger-driven financial engine with provider-independent adapters; local-first containerized hybrid deployment, isolated environments and feature → develop → main approval gates.
- D-056: progressive OpenTelemetry-compatible monitoring, structured privacy-safe logs, GPU and financial alerts, encrypted backups and recovery objectives (not measured guarantees).
- Documentation review: 11/11 decisions individually approved; architecture cross-checked with unchanged PRD; diagram, trust boundaries, financial/retention rules and deferred items recorded. Documentation-only validation; runtime lint, tests, builds and deployment not applicable. No paid resources provisioned.

## Pending, intentionally deferred (not Phase 2 blockers)
- Applicable implementation/validation phases: exact compatible dependencies, queue implementation library/recovery tests, hosting limits/costs, providers and regions, observability tool deployment; no claim of live compatibility.
- Phase 2 design approved; schema/OpenAPI/permissions/state machines and compatibility baseline established. Proposed operational/commercial values and application financial/concurrency tests remain deferred as documented.
- Phase 3: exact design system, navigation, responsive layouts and accessibility validation in progress.
- Phases 12–14: GPU/model selection, licenses, benchmark results, pricing, limits, provider choice, storage quotas and costs, exceptional refund claim windows, tax/accounting/legal validation.
- Before commercial release: actual moderation, payment and infrastructure integrations; legal documents, security and recovery validation; brand clearance and final release approval.

## Maintenance rule
After each approved completion, record phase, decisions, changes, test evidence, blockers and next step here; update `PHASES.md` in the same PR/commit. Never mark planning approval as implemented code. No paid resources without approval.

## Phase 2 approved baseline
- D-057–D-090 individually approved (34/34); unified org ownership, UUIDv7, ledgers, versioned pricing, scoped access, job attempts, versioned contracts, refined billing and retention rules.
- D-088/089: independent paid outputs can retry/settle individually; promotional requests count=1. D-090: lower paid-plan activation requires quota compliance; cancellation/expiry never blocked; protected retention and disclosed eligible excess cleanup.
- Corrected candidate: 104 relational tables, 110 API paths / 134 operations / 162 schema components, 52 admin permission mappings and 37/37 feature traceability; +3 tables for attempt-output associations and provider/budget policy versions, +3 named schema components, no new endpoints. All five technical corrections owner-approved on 2026-12-30 and incorporated. MVP browser cookie-only auth/CSRF handshake; internal service bearer tokens separate, public/client bearer issuance deferred. D-088 per-output candidate/retry records; D-090 exact storage excess preview; domain publication immutability; payment, credit and verified deletion integrity.
- Validation: [corrected CI run 52769169332](https://github.com/joyskr/Axora/actions/runs/52769169332) passed on tested commit `b55c34f7fc602098a7658275c35aefbf6bcc9e6e`: independent OpenAPI, PostgreSQL 17.12 DDL, original and expanded SQL constraint fixtures (rolled back), offline schema/permission/features and negative checks. Earlier reserved index identifier fix retained. See [final review](docs/database/REVIEW.md). No application, real payment, moderation, GPU or security/load/concurrency tests yet; all provider/commercial values deferred. Owner consolidated approval received; OpenAPI version 1.0.0 and frozen snapshots established; local regression tests passed. Final CI and integration evidence are in promotion PRs. Next: Phase 3 design, after approved integration and scope approval. No paid provisioning.

## Phase 3 — UI/UX design
- [D-091 Option D — Adaptive Futuristic Hybrid](docs/decisions/D-091-adaptive-futuristic-hybrid.md) owner-approved 2026-12-30: futuristic landing, immersive low-clutter studio, professional controls/admin, selective glow and stable dark/light/system themes.
- [Complete navigable UI review prototype](design/phase-3/README.md) implemented on feature/phase-3-ui-ux: 32 public, studio/workspace, account and admin routes with browser-local mocks, original illustrative sample assets and candidate theme tokens. Initial desktop and narrow-screen interaction checks completed. Dedicated [Netlify UI preview](https://axora-ui-preview.netlify.app/) published from verified feature-branch UI snapshot `cd847a3` (manual static deploy; Git import required fresh GitHub sign-in, so automatic deployment is not connected). Live landing, studio, theme switch, advanced controls, simulated completion and admin navigation verified. Comprehensive accessibility/mobile testing, exact visual tokens and owner review remain pending. No API changes or paid provisioning.
- Workflow: owner reviews full navigable design on separate Netlify preview, then refinements and design decisions are recorded incrementally. Design-only feature branch remains separate until consolidated owner approval; no merge into main or develop before approval.
