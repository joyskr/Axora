# Axora — Agent Instructions

1. Read `PROJECT_CONTEXT.md`, `PHASES.md`, `PRD.md`, `ARCHITECTURE.md` (including ADRs), and the approved API contracts (frozen v1.0.0 + D-101 v1.1.0 + D-103 v1.2.0 + D-104 v1.3.0) before changes. Treat approved PRD, architecture and decisions as requirements, not invitations to redesign.
2. Work only on the active approved phase. Keep changes small and scoped; ask for approval before changing product scope, architecture, billing, policy, or API contracts.
3. Follow the versioned API contract strictly: routes, schemas, enums, errors, auth, credits, and job states. Never invent or silently change endpoints or payloads. Preserve the frozen v1.0.0 snapshots; run structural and compatibility checks. Any contract change requires explicit approval, a versioned successor and compatibility review. Use clearly marked mocks until real implementation is validated.
4. Protect customer media and secrets. Enforce server-side auth/RBAC, private storage, moderation, idempotent credit accounting, audit logs, and budget caps. Never commit credentials or real customer data.
5. Preserve modular service boundaries, authoritative PostgreSQL/ledger ownership and interchangeable inference/GPU adapters. Freeze existing frontend mock business behavior as a UI/test harness. Implement actual backend modules against the approved contracts and integrate frontend features as prerequisites become ready; simulate external services (GPU, payments, email/storage as needed) and use test doubles in tests. Do not provision paid infrastructure without explicit approval.
6. Before declaring completion, run available lint, typecheck, tests, and build checks; report what actually ran and what remains unverified. Never claim a mocked feature is production-ready.
7. After **each completed, approved task/phase**, update `PROJECT_CONTEXT.md` with decisions, architecture, blockers, and next step; update `PHASES.md` checkboxes with evidence/commit or PR. Do not tick incomplete work.
8. Use feature branches, then PR to `develop`, then approved promotion to `main` once branches exist. Avoid direct feature work on `main`; foundation docs may initialize it.
9. Keep documentation concise and in sync. `PRD.md` (v1.7) and `ARCHITECTURE.md` (v1.4) are approved baselines; version and obtain owner approval for material changes. Distinguish deferred decisions from approved requirements.

10. D-101: keep learning consent OFF by default; require explicit opt-in, tenant/actor scope, verified rights, finite retention and revocation/purge. No raw content in logs, no training/export, no paid infrastructure. Validate both immutable v1.0.0 and additive v1.1.0 contracts.

11. D-102: API-first launch; keep GPU scheduler and adapters portable. No fake GPU properties/states for hosted APIs, no vendor secrets in clients, no paid API calls without approval. Preserve frozen schema/contracts; review additive successor before implementation. Enforce provider spending, customer credit settlement, rights and durable request reconciliation separately.

12. D-103: multilingual prompt assistance is user-initiated, feature OFF until validated. Separate quota/vendor caps, no generation credit debit or automatic generation, no raw content logs/training/export. Preserve all frozen interfaces; review forward-only migration and validate v1.2.0.

13. D-104: verification-first registration via additive v1.3.0; generic acknowledgement, trusted Origin and throttling, no unverified session or raw challenge in responses. Frozen legacy register remains inactive; real email requires approval.
