# Consolidated Phase 2 review — 2026-12-30

**Status:** Draft for owner sign-off, not integrated into develop/main. PRD v1.3 includes individually approved decisions, pending consolidated review. No application or infrastructure implementation.

Deliverables: 34 decision records (register), relational DDL design (101 tables across seven schemas), state/transaction specification, modular OpenAPI 3.1 (110 paths, 134 operations, 159 components named schemas), access matrix (52 admin operations), JSON event and worker-job schemas, feature traceability (37/37). Table/route counts are design inventory, not deployed features.

## Validation actually performed
- Generated bundle from modular refs, exact equality checked.
- FastAPI OpenAPI model parsed; all internal references resolved; 159 JSON Schema syntax checks.
- Unique operation IDs/path parameters and 52 administrative permission mappings verified; worker-only route security and required idempotency checks.
- Positive/negative representative JSON tests: promotional batch rejected, paid batch accepted structurally, manual model requires ID, no mixed funding, no change-of-mind monetary refund, no immediate deletion.
- Event and worker-job examples validated by Draft 2020-12 with format checking and negative tests.
- All 37 feature IDs mapped to existing operation IDs.
- Static DDL table references and six shared state enums aligned.

Re-run in a prepared environment: python scripts/validate_contract.py. Exact external linter, bundler/type generation and breaking-change CI setup pending. No prior version of this API exists for baseline diff. No PostgreSQL server/psql available in review environment; SQL execution, FK/check behavior, transactions, concurrency, isolation, tests against a running API and provider verification are not complete. Do not treat this as production or a closed Phase 2.

## Review assumptions / decisions still to verify
- Proposed defaults: 15-minute access JWT, 30-day refresh-session maximum, 5-minute quote, 15-minute cumulative wait/provision, 30/90-minute image/video execution, 10-minute finalization and 15-minute cleanup sweep. Actual GPU limits benchmark; avoid indefinite reservations.
- Monetary proration rounding to minor units half-up is a review proposal. Tax treatment, exception refunds, chargeback and actual recurring authorization rules require professional/provider review. Cross-tier upgrade between different allocation frequencies is not auto-enabled until entitlement/anchor calculation is agreed.
- Commercial values not selected: actual prices, promotional grants, quota, paid retention, downgrade grace duration and eligible cleanup policy details, model limits, provider and licensing. Contract supports versioned configuration; no example price is a commitment.
- Draft endpoints, schema field names, status enums, permission combinations and internal transport design require consolidated review; application-specific endpoints may not be invented without contract change.
- Storage degradation after downgrade may still impose cost until guaranteed purchased media retention expires. No forced automatic higher renewal.
- This is a target schema, not a mandate to deploy all 101 tables before phase-specific implementation. Use approved migration sequence and tests.
