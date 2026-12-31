# D-099 — Modular Operations Dashboard

**Status:** Approved by project owner, 2026-12-31 (Option C).  
**Phase:** 3 — UI/UX design.

## Decision
Keep an independent administration shell with a compact operations dashboard, modular list/detail views, searchable and filterable states, and scoped review paths. Retain the adaptive cyber-blue dark/light theme, responsive drawer, and local table scrolling.

- Overview: queue and generation activity, readiness, provider and security/deletion shortcuts.
- Jobs and GPU workers: independent job/execution state, cancellation boundary, failure/retry review, provider-neutral capacity and expenditure controls; no provider provisioning until validated.
- Users and access: granular scopes, least privilege, MFA and revocable sessions.
- Models: versioned capability/quality/license/workflow release gates.
- Pricing, subscriptions, payments: versioned configuration, promotional budgets, isolated credits, paid-period protection, ledger reconciliation, mandatory refund exceptions and chargebacks.
- Storage and deletion: policy-driven retention, storage-eligible downgrade, 30-day recoverable deactivation and asynchronous cleanup.
- Moderation: independent reviews, enforcement and appeals.
- Feature flags, analytics and audit: isolated local switches, placeholder commercial metrics, reason-based review audit illustration.

## Prototype and constraints
Existing 13 administrative routes retained; dedicated access/security and deletion routes added (15 admin, 34 total). Inspect and staged review dialogs use synthetic records; fictional review reasons create a session-local audit example only. No actual role grant, job cancellation/retry, model release, refund, account deletion, payment, infrastructure provisioning or persisted service mutation. Finalizing jobs cannot stage cancellation; active recovery-window deletion cannot stage cleanup. Real admin APIs, authenticated authorization, MFA, immutable audit, user data, spending thresholds, verified commercial figures and licensing are deferred. Do not change the frozen API/DB baseline.

## Validation
Feature branch UI and regression tests snapshot `252b88cb7f83cb995f94e3377323db9c4829469b`. JS syntax, Node static billing/workspace tests, 34 desktop and 34 mobile route checks, existing focused video/account workflows and new `design/phase-3/tests/admin_operations.py` passed; desktop and 390px mobile admin review performed, mobile filter refined and focused tests rerun. Full accessibility/cross-browser review and owner consolidated approval pending. Phase 3 remains in progress. No main/develop merge.

**Next:** D-100 — design validation, accessibility and handoff.
