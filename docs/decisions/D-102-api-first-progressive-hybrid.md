# D-102 — API-first commercial launch + progressive hybrid infrastructure

- Status: **Approved by project owner, 2027-01-01**
- Scope: launch sequencing; complements D-020, D-021, D-031, D-046, D-050, D-051 and D-101.
- Context: rented GPU availability and dedicated infrastructure cost are uncertain; owner's near-term hardware budget is committed. Validate demand before committing capacity.

## Decision

1. Launch initial validated image and video capabilities using approved hosted inference APIs. Wan and LTX are candidate video model families; provider and exact model versions are not selected. Image models/providers are also unselected. Disable unsupported/unvalidated features; image-only release is allowed if video readiness fails.
2. Keep Axora's own product UI, API, authentication, media registry, moderation, entitlement, pricing/quote, credit ledger, job orchestration, analytics and preference domain authoritative. Do not expose provider secrets or bypass the core.
3. Preserve the intelligent GPU scheduler, worker interfaces, ComfyUI candidate engine and portability for future rented and owned GPU routes. Continue local/simulated development in parallel; any paid experiment requires separately approved budget. Demand, quality, reliability and measured unit economics determine real infrastructure investment.
4. Start India-first, maintain global-ready architecture, pricing and data-handling controls. No provider lock-in; alternative execution routes must match approved model/parameters, verified rights and quoted cost. When unavailable, defer within deadline or fail and settle under existing credit rules; do not silently substitute a different model.
5. Provider API charges and customer credit settlement are distinct. Reserve vendor spend before submission, reconcile uncertain outcomes, enforce budgets and emergency stop. No double paid request on timeout. No voluntary monetary refunds; existing mandatory exceptions and failed-job credit restoration remain intact.
6. Hosted provider terms, commercial downstream use/resale rights, exact-model licensing, privacy/region/retention, output rights and any permitted preference data collection must be validated before activation. D-101 opt-in OFF; no training/export. Do not send real customer data for unapproved testing.
7. Phases 6–11 remain unchanged in purpose; common execution boundary is provider-neutral. Phase 12 hosted API benchmarking; Phase 13 approved hosted inference integration; Phase 14 commercial validation; Phase 15 API-first controlled launch; Phase 16 rented GPU benchmarking/hybrid execution; Phase 17 owned GPU infrastructure/optimization.

## Consequences and gates

- Phase 5 remains active pending separate owner sign-off; no promotion implied.
- No new MVP feature, provider choice, price, budget, paid API activation, hardware expenditure or launch authorization.
- [Technical impact review](../database/API-FIRST-IMPACT.md) identifies additive design work. Exact schema, versioned API changes, migrations and implementation require review before applicable Phase 8/13 work. Do not rewrite existing baseline migrations or contract snapshots.
- API-first reduces up-front capital and provisioning risk but exposes Axora to API variable prices, quotas, upstream outages, cancellation limitations and provider terms. Measure rather than assume stronger margins or availability; use approved independent fallback only when compatible and safe.
