# Axora — Phase Checklist

**Legend:** [x] approved/completed deliverable · [ ] pending. Check a phase only when acceptance criteria and tests are verified. Phase 0 is complete; [PRD v1.0](PRD.md) approved by the owner on 2026-12-29. Phases 1–15 remain pending.

## Phase 0 — Product discovery (COMPLETE)
- [x] Brand, audience, positioning and image/video-ready scope agreed.
- [x] MVP, roles, UX, monetization, credit validity and cancellation decisions captured.
- [x] Model strategy, hybrid GPU scheduling, moderation, licensing, visual direction and staged launch approved.
- [x] Additional decisions D-026–D-039 captured (branding deferred).
- [x] D-040–D-045 credit isolation, upload retention, expiry restoration, subscription transitions, refunds/chargebacks and account deletion approved.
- [x] Consolidated PRD v1.0 reviewed and approved by project owner.
- [x] PRD.md, PROJECT_CONTEXT.md and AGENTS.md reconciled; outstanding validations explicitly deferred in PRD §39.
- [x] Phase 0 signed off; next phase is Phase 1 — System Architecture (not started).

## Development phases
- [ ] **Phase 1 — System architecture:** architecture, trust boundaries, data flows, cloud-neutral scheduler and interfaces approved.
- [ ] **Phase 2 — Database & API contract:** schema, versioned OpenAPI spec, credit ledger/job state machine and compatibility tests approved.
- [ ] **Phase 3 — UI/UX:** cyber-blue adaptive responsive designs and owner sign-off.
- [ ] **Phase 4 — Frontend:** landing, studios, hybrid workspace, dashboard; mock-integrated.
- [ ] **Phase 5 — Backend:** API, services, persistence, storage and validation.
- [ ] **Phase 6 — Auth & RBAC:** sessions, MFA, granular permissions and audit logs tested.
- [ ] **Phase 7 — Billing & credits:** subscriptions, payment sandbox/webhooks, atomic credit ledger and idempotency tested.
- [ ] **Phase 8 — GPU scheduler & queue:** provider adapters, budgets, cold-start, recovery and simulated scaling tested.
- [ ] **Phase 9 — Mock inference:** end-to-end image/video jobs, progress, cancellation, refunds, test media.
- [ ] **Phase 10 — Admin & analytics:** moderation, users, model flags, workers, usage and financial reporting.
- [ ] **Phase 11 — Security & integrated testing:** auth, storage, abuse limits, concurrency, recovery and CI.
- [ ] **Phase 12 — Model benchmarking:** quality, licenses, VRAM, speed and unit economics verified.
- [ ] **Phase 13 — Real GPU integration:** approved cloud provisioning, ComfyUI/engine adapters, production job trials.
- [ ] **Phase 14 — Performance & pricing:** load testing, costs, subscription limits, margins and launch readiness.
- [ ] **Phase 15 — Controlled launch:** internal alpha, invite beta, limited public beta, commercial release and region expansion gates.

## Completion log
| Date | Phase/task | Evidence | Notes |
|---|---|---|---|
| 2026-12-29 | Phase 0 product decisions | Owner approvals in planning conversation | Initial foundation documentation | 
| 2026-12-29 | Phase 0 closure | [PRD v1.0 §38–42](PRD.md#38-approved-decision-register); owner approval in planning conversation | All 37 feature requirements and 42 sections reconciled; documentation-only change; runtime tests not applicable; later validations deferred |

Update this log and both project docs **after each approved completed task**; never tick unfinished or mock-only production milestones.
