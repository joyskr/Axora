# Axora — Agent Instructions

1. Read `PROJECT_CONTEXT.md`, `PHASES.md`, `PRD.md`, `ARCHITECTURE.md` (including ADRs), and the approved API contract (once available) before changes. Treat approved PRD, architecture and decisions as requirements, not invitations to redesign.
2. Work only on the active approved phase. Keep changes small and scoped; ask for approval before changing product scope, architecture, billing, policy, or API contracts.
3. Follow the versioned API contract strictly: routes, schemas, enums, errors, auth, credits, and job states. Never invent or silently change endpoints or payloads. Until the draft Phase 2 contract receives consolidated approval, use clearly marked mocks/interfaces only; do not treat the draft as a finalized interface.
4. Protect customer media and secrets. Enforce server-side auth/RBAC, private storage, moderation, idempotent credit accounting, audit logs, and budget caps. Never commit credentials or real customer data.
5. Preserve modular service boundaries, authoritative PostgreSQL/ledger ownership and interchangeable inference/GPU adapters. Use mock workers before paid GPUs; do not provision paid infrastructure without explicit approval.
6. Before declaring completion, run available lint, typecheck, tests, and build checks; report what actually ran and what remains unverified. Never claim a mocked feature is production-ready.
7. After **each completed, approved task/phase**, update `PROJECT_CONTEXT.md` with decisions, architecture, blockers, and next step; update `PHASES.md` checkboxes with evidence/commit or PR. Do not tick incomplete work.
8. Use feature branches, then PR to `develop`, then approved promotion to `main` once branches exist. Avoid direct feature work on `main`; foundation docs may initialize it.
9. Keep documentation concise and in sync. `PRD.md` (v1.3 review draft consolidating D-057–D-090 individually approved decisions) and `ARCHITECTURE.md` (v1.0 with D-083/D-086 policy alignment) are approved baselines; version and obtain owner approval for material changes. Distinguish deferred decisions from approved requirements.
