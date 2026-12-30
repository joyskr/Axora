# Phase 2 — Approved decisions D-057–D-090

Status: 34 decisions individually approved by owner; consolidated Phase 2 design and API v1.0.0 approved on 2026-12-30. D-083 and D-086 supersede portions of D-044 and D-045 in PRD respectively. D-088–090 refine product behavior. No implementation or commercial activation is approved by this document alone.

| Decision | Approved outcome |
|---|---|
| D-057 B | Unified organization-centric ownership; one automatically created single-member personal organization in MVP. Future multi-member organizations are not activated. |
| D-058 C | UUIDv7 core entity IDs; independent invoice numbers and provider refs. |
| D-059 C | Hybrid scoped RBAC; code-recognized permissions, protected roles, database assignments and organization scope. |
| D-060 C | JWT + authoritative PostgreSQL sessions + Redis rate limits/cache; rotating refresh token hashes, revocation and admin MFA. |
| D-061 C | Immutable plan versions, prices and entitlements with scheduled effective dates; purchased-period snapshot. |
| D-062 C | Allocation-based append-only credit ledger and transactional rebuildable projections. |
| D-063 C | Hybrid versioned pricing and locked quote; parameter-based cost rules and separate actual GPU costs. |
| D-064 C | Modular orders, attempts, verified payments, events, refunds, disputes, invoices and reconciliation. |
| D-065 C | Independent coordinated payment/subscription/refund/chargeback state machines. |
| D-066 C | Unified organization media registry, separate physical objects/variants and relational links. |
| D-067 C | Policy-driven retention and verified asynchronous cleanup, revised by D-086 for deletion. |
| D-068 C | Versioned capability-driven model/workflow/artifact/licensing registry. |
| D-069 C | Persistent GPU registry, Redis live telemetry, spending reservations and reconciled costs. |
| D-070 C | Customer job separate from execution attempts; stale attempts fenced. |
| D-071 C | Adaptive fair scheduling, aging and concurrency limits; no priority preemption. |
| D-072 C | Hybrid internal REST and versioned JSON events; durable outbox and deduplication. |
| D-073 C | Versioned client REST, SSE with polling fallback, scoped direct media transfer. |
| D-074 C | Typed success, structured HTTP errors, request IDs, scoped idempotency, cursor pagination. |
| D-075 C | Modular contract-first OpenAPI 3.1 with bundling and automated compatibility validation. |
| D-076 B | New pricing at next renewal only; monthly/annual purchased period protected. Notice and required authorization. |
| D-077 C | Separate paid billing-period and credit-allocation-cycle proration. |
| D-078 B | Billing frequency changes scheduled at end of current paid period; same-frequency tier upgrades immediate after confirmed payment. |
| D-079 C | Plan-version-configured allocation frequency with anchored expiry cycles. |
| D-080 B | Explicit manual choice of paid or promotional funding; no per-lot choice, no silent paid deduction. |
| D-081 B | Stage-based global timeouts with image and video execution limits. Proposed defaults require benchmark validation. |
| D-082 B | Subscription-first, expiry-aware settlement across reserved allocations. |
| D-083 D | No voluntary monetary refund; mandatory exceptional refunds, transaction-specific chargeback controls and system-failure credit restoration preserved. |
| D-084 B | Fixed finalization boundary with transactional cancellation protection; active cancellation only with verified metering. |
| D-085 B | Dedicated moderation, enforcement and appeal records. |
| D-086 revised B | Single verified 30-day deactivation/recovery period followed by automatic irreversible cleanup; no immediate user deletion mode. |
| D-087 B | Centralized scheduled cleanup with asynchronous deletion; proposed 15-minute sweep, access expiry enforced immediately. |
| D-088 C | Controlled retry and per-output settlement when individually priced and validated; indivisible output uses all-or-nothing. |
| D-089 B | Single output for promotional funding; bulk available for eligible paid funding including Free-plan PAYG; capability and entitlement limits apply. |
| D-090 D | Lower paid-plan downgrade requires storage eligibility; no forced higher renewal, expiry/cancellation allowed with restricted storage and controlled cleanup respecting purchased retention. |

Refer to PRD §§10–26 and ARCHITECTURE for unchanged constraints. Exact commercial amounts, limits, provider selection, license, grace duration and deployment metrics are intentionally unapproved pending validation. Proposed engineering defaults and contract-level choices are in the lifecycle specification, with operational defaults subject to subsequent benchmark and implementation validation.


## Owner-approved technical refinements — 2026-12-30
Owner approved all five review corrections. D-060 cookie-only browser session handshake, CSRF and separate internal service authentication; D-070/D-088 durable fenced per-output assignments and candidate result records; D-090 target storage preview/recheck; D-061/D-068/D-069 domain-specific publication metadata/immutable versions and budget policy links; D-059/D-062/D-064/D-086 reinforced provenance, fulfillment and verified deletion constraints. No business decision or MVP feature added. See [lifecycle contract](../database/LIFECYCLES.md) and [review evidence](../database/REVIEW.md). Consolidated approval received on 2026-12-30; frozen baseline v1.0.0.
