# Consolidated Phase 2 review — 2026-12-30

**Status:** Corrected review candidate 0.2.0; all five owner-approved technical corrections implemented and independently validated; pending consolidated owner sign-off, not integrated into develop/main. PRD v1.3 includes individually approved decisions, pending consolidated review. No application or infrastructure implementation.

Deliverables: 34 decision records (register), relational DDL design (104 tables across seven schemas), state/transaction specification, modular OpenAPI 3.1 (110 paths, 134 operations, 162 named schemas), access matrix (52 admin operations), JSON event and worker-job schemas, feature traceability (37/37). Table/route counts are design inventory, not deployed features.

## Validation actually performed
- Generated bundle from modular refs, exact equality checked.
- FastAPI OpenAPI model parsed; all internal references resolved; 162 JSON Schema syntax checks.
- Unique operation IDs/path parameters and 52 administrative permission mappings verified; worker-only route security and required idempotency checks.
- Positive/negative representative JSON tests: promotional batch rejected, paid batch accepted structurally, manual model requires ID, no mixed funding, no change-of-mind monetary refund, no immediate deletion.
- Event and worker-job examples validated by Draft 2020-12 with format checking and negative tests.
- All 37 feature IDs mapped to existing operation IDs.
- Static DDL table references and six shared state enums aligned.

### Executed independent validation of the original candidate
- [First CI run](https://github.com/joyskr/Axora/actions/runs/52747004552) passed the independent OpenAPI validator but failed actual PostgreSQL DDL at the reserved index identifier `session_user`. Renamed the index to `sessions_user_expiry_idx`; no data model or API behavior changed.
- [Second CI run](https://github.com/joyskr/Axora/actions/runs/52747215445), commit `7d961dd83e69ba3f97cf3d622461f0bc144d19d3`: **success**. External `openapi-spec-validator 0.7.2` accepted the bundled OpenAPI 3.1.0 document; PostgreSQL **17.12** created all 101 tables and committed the DDL.
- The disposable database then passed [representative SQL constraint tests](../../tests/database/phase2_constraints.sql): one personal organization, nonnegative balance, funding class verification, purchased no-expiry, ledger update/delete rejection and duplicate movement, cross-tenant project asset rejection, single promotional output, quote one-use, one active attempt, 30-day account recovery interval. Test fixtures rolled back. No customer or production data.
- Re-run via [CI workflow](../../.github/workflows/phase2-contract.yml) or locally with the stated dependencies. Only structural and representative database tests ran, not the future transaction implementation, concurrency, authorization enforcement, live API or provider integrations. The initial draft has no prior approved OpenAPI baseline for breaking-change comparisons; a compatibility gate must be configured against the first approved baseline.

### Prior contract-level findings (owner approved all corrections on 2026-12-30)
1. **Auth session handshake (D-060):** cookie security schemes and conditional CSRF request header exist, but auth responses do not specify cookie issuance attributes or CSRF-token delivery/rotation. Browser cookie flow needs a complete contract for login, MFA completion, refresh and logout; explicitly define bearer access issuance or defer client bearer support. Never expose refresh tokens to frontend JavaScript.
2. **Per-output retries (D-070/D-088):** worker specs list output numbers and uploads have an output number, but result refs/outcome are aggregate and no durable attempt-to-output assignment exists in the DDL. Define durable attempt-scoped output assignments and per-output result status/ref/error, preserving one active attempt authority per job and indivisible-workflow settlement. No parallel execution or new product feature required.
3. **Storage downgrade UX (D-090):** the change quote gives only `storage_eligible`; current storage endpoint has current quota, not target quota. Explicitly return target quota, used/reserved and excess bytes, plus blocking reason if applicable. Keep cancellation/expiry unconditional and protect previous retention.
4. **Version publication persistence (D-061/D-068/D-069):** some admin list/create/publish routes promise versioned drafts, publication and effective dates, but several registries (e.g., GPU provider/budget settings) lack consistent version metadata. Align the existing registry records and admin contract, without introducing a general dynamic configuration platform. Immutable published versions and transactional activation must have a defined owner.
5. **Financial and identity relational hardening (D-059/D-062/D-064/D-086):** representative checks pass, but constraints alone do not prove invariants. Add targeted checks for credit-kind/original-kind provenance, payment-to-order consistency for fulfillment, and verified deactivation/deadline state; clarify tenant-scoped references and single-writer/service responsibilities. Allocation reconciliation, aggregate balances, reservations, cancellation/finalization races and real concurrent enforcement still require application service tests.

These are technical refinements of approved behavior, not changes to product scope or commercial decisions.

### Corrected review candidate 0.2.0
The five approved refinements are implemented in the modular spec, derived bundle, relational DDL, lifecycle rules and test fixtures: browser auth/CSRF handshake; durable per-output result associations; exact byte-based downgrade preview and recheck; ten domain-owned version publication guards, provider/budget policy versions; strengthened tenant, source provenance, payment/fulfillment and verified deletion constraints. Added three tables: jobs.attempt_outputs, compute.gpu_provider_versions, compute.gpu_budget_policy_versions. Added three API schema components: AuthenticatedSession, MfaChallenge, WorkerOutputResult. No new endpoints or MVP features. Candidate counts: 104 tables, 110 paths, 134 operations, 162 named schemas. Browser bearer issuance deferred, internal service bearer retained. Local structural/JSON negative tests passed. **Corrected candidate validation: [CI run 52769169332](https://github.com/joyskr/Axora/actions/runs/52769169332) — SUCCESS**, tested commit `b55c34f7fc602098a7658275c35aefbf6bcc9e6e`. Independent OpenAPI 3.1 validator 0.7.2 accepted the bundle. PostgreSQL 17.12 executed and committed all 104 tables; both original and expanded representative SQL suites passed and synthetic fixtures rolled back. Local and CI schema/example checks passed (162 schemas, 134 unique operations, 52 admin permission mappings, 37 feature mappings). No deployment or actual service implementation.

| Correction | Review result / evidence |
|---|---|
| Auth | Cookie-only MVP routes, required CSRF on every authenticated mutation, strict authenticated/MFA response variants, token/CSRF rotation and session-family uniqueness/deadline tests. |
| Per-output retry | Durable composite attempt-output foreign keys, immutable terminal candidate result, scoped upload uniqueness, candidate success/failure schema tests and retry association. Idempotent fencing, exact output-number set equality and actual settlement still require services. |
| Storage downgrade | Explicit target/used/reserved/excess bytes and blocking reason; eligible/ineligible shape checks passed. Arithmetic, atomic recheck and expiration cleanup must be tested with the backend. |
| Publication | 10 domain publication guards, version metadata, child immutability, mock provider/budget history and same-scope budget reservation tests. Activation and cumulative cap enforcement are service-level obligations. |
| Relational integrity | Original-class compensation provenance, exact verified payment/order/amount/currency fulfillment, tenant membership and verified 30-day deletion/recovery/cleanup boundaries tested. Concurrent reservations, payment events and full credit restoration require service integration tests. |

Corrected candidate is ready for consolidated review. First approved contract baseline and future breaking-change comparison must be fixed at sign-off; there is no older approved public contract against which to claim backward compatibility. No paid resource provisioned.

## Review assumptions / decisions still to verify
- Proposed defaults: 15-minute access JWT, 30-day refresh-session maximum, 5-minute quote, 15-minute cumulative wait/provision, 30/90-minute image/video execution, 10-minute finalization and 15-minute cleanup sweep. Actual GPU limits benchmark; avoid indefinite reservations.
- Monetary proration rounding to minor units half-up is a review proposal. Tax treatment, exception refunds, chargeback and actual recurring authorization rules require professional/provider review. Cross-tier upgrade between different allocation frequencies is not auto-enabled until entitlement/anchor calculation is agreed.
- Commercial values not selected: actual prices, promotional grants, quota, paid retention, downgrade grace duration and eligible cleanup policy details, model limits, provider and licensing. Contract supports versioned configuration; no example price is a commitment.
- Draft endpoints, schema field names, status enums, permission combinations and internal transport design require consolidated review; application-specific endpoints may not be invented without contract change.
- Storage degradation after downgrade may still impose cost until guaranteed purchased media retention expires. No forced automatic higher renewal.
- This is a target schema, not a mandate to deploy all 101 tables before phase-specific implementation. Use approved migration sequence and tests.
