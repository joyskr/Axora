# Phase 7 — Billing and credit engine implementation review

Status: implementation kickoff, 2027-01-02. Existing approved API and migrations remain frozen. This review is not a new decision or approval of a contract change.

## Existing baseline
- Wallet, immutable allocation/ledger entries, per-allocation projections and reservation records are the source of truth. Existing balance, allocation/history, plan/pack, subscription lifecycle and quote, payment order/checkout, invoice and provider webhook operations can be implemented against the frozen API.
- Personal-workspace owner access only at launch, preserving organization IDs and future tenant scope. Paid subscription and purchased credits may combine, subscription first and expiry-aware; paid and promotional never combine within a generation. Bulk is paid-only. Expired failed-job credit restoration follows D-042 (seven days, original funding class); it must not create an additional trial entitlement.
- Use integer credit units and money minor units, transactional conservation and deterministic locks; verified fulfillment source key deduplication; no voluntary monetary refunds except mandatory exceptions. Never infer successful settlement from a client redirect.
- First slice: scoped read-only balance, no-store, unavailable on missing wallet/projection, excludes expired unreserved credit while retaining reservations/frozen units. Real PostgreSQL and live Chromium verification required.

## D-105 additions — approval before additive API/migration
Existing promotional_campaigns and promotion_grants do not alone enforce the complete D-105 policy. Proposed scope for review:
- One trial activation per verified user across organizations, 24-hour window from activation, only one eligible low-cost image, no video/upscale/bulk. Track activation/consumption durably and atomically with generation dispatch. Credit-based campaign budget is not actual external spend; add a separately metered monetary spending cap with reservation, settlement and conservative provider failure treatment. No live trial until cost and cap are approved.
- Coupon discounts on eligible checkout with versioned pricing and expiry snapshot, usage-limit reservation, concurrent redemption handling and explicit tax treatment; coupons do not issue credits.
- Referral ownership and attribution with first qualifying successful verified payment, idempotent grant to both parties and abuse prevention. Chargeback/reversal semantics and qualifying payment details require review; exact grants not set.
- Mobile OTP and hard one-IP-one-account restriction not introduced. Use already approved abuse protections.
- Preserve previous API baselines; propose additive versioned API and forward migration, automated compatibility validation, then obtain owner approval before changing contracts. No production provider credentials or paid requests.

## Implementation sequence
1. Credit balance/allocations/history and tenant isolation.
2. Immutable transactional ledger mutations, deterministic allocation selection, expiry, conservation, idempotency and concurrent settlement tests.
3. Plans/packs and subscriptions, renewal and allocation schedule, proration and paid-period protection.
4. Provider-independent payment orders, sandbox verified webhook/reconciliation/invoice and mandatory exception handling.
5. Approved additive D-105 trial/coupon/referral contracts and implementation; generation reservation/settlement integration in Phases 8–9.
6. Real frontend integration, regression tests, security review and owner closure. Pricing, external spend, provider selection and production activation remain gated.

## Upgrade checkout binding (internal; runtime activation gated)

One current upgrade quote is bound to one pending purchase order under the same wallet lock used by the financial writer. The quote binds the original paid period/plan/price, current allocation cycle and target plan/price; expiry is bounded by both the paid period and allocation cycle. The pending order locks the quote, pre-tax amount, tax amount (trusted coordinator input), total, currency, and credit increment. Same-evidence retries return the same pending order; conflicting retries, another scheduled/pending change, or stale scope fail closed. Verified fulfillment must match the immutable order/payment chain, exact quote snapshot, captured time inside the quote window and unchanged period/cycle; no activation or grant at this stage. No public order/checkout or tax-rule implementation. Before activation, resolve tax-inclusive price treatment, durable expiry/capture reconciliation (including zero-charge upgrades and cancellation races), and ensure immediate upgrade entitlements, current-cycle incremental credits and future cycles use auditable provenance without replacing historical paid-period snapshots or changing anchor. No new endpoint, migration or production privileges.


## Verified immediate upgrade activation (internal only; validated)

Activation consumes exact verified upgrade fulfillment under the wallet lock in one savepoint. Applied changes record an immutable-in-practice entitlement and payment provenance snapshot; the original period and cycle remain untouched. Effective plan reads and later quotes select the applied overlay. Current-cycle prorated credits and later due-cycle full increments are separate paid allocations linked to the upgrade payment, not the original subscription payment. No future credit issuance in advance. Incompatible allocation cadence or lower units are gated; storage rechecked, original anchor retained and old-rate auto-renew disabled. API role gets only necessary read columns. This is not live checkout approval: tax-inclusive conversion, mandate authorization, capture reconciliation and zero-charge handling still gate external use. [CI 53261453731](https://github.com/joyskr/Axora/actions/runs/53261453731) at d894125: 44 backend tests (one existing warning, no skips), Ruff lint/format/mypy, 67 frontend tests, explicit live build, one real Chromium/HTTPS/PostgreSQL scenario, 40 WCAG scans, 60 reflow checks and independent Compose restore passed.


## Internal capture coordinator (validated)

Internal provider-neutral capture coordinator verifies through a trusted injected adapter before writes; wallet/order/attempt locks, event payload hash deduplication and global provider transaction reference uniqueness bind exact org/order/attempt/provider/amount/currency. Exact pending timely capture atomically fulfills and invokes existing credit/subscription/renewal/upgrade writers; conflicting correlation/replay rejects. Extra, late, mismatched or blocked captures are retained with open reconciliation (no automatic refund); expected business failure rolls back fulfillment/credits but preserves capture and reconciliation. Caller must commit before provider ACK. Test-only signed adapter, no provider secrets/live endpoint or checkout; tax/mandate authorization, locked order creation for remaining purchase types, provider-specific verification, invoice/exception resolution and production grants remain open.

[CI 53262427630](https://github.com/joyskr/Axora/actions/runs/53262427630) at 68bdba1 passed 47 backend tests (3 new verified capture integration scenarios, one existing warning, no skips), Ruff lint/format/mypy, 67 frontend tests, explicit live build, one Chromium/HTTPS/PostgreSQL authentication regression, 40 WCAG scans, 60 reflow checks and independent Compose restore. Renewal dispatch is wired to the previously tested renewal writer; full coordinator renewal scenario remains pending.


## Locked catalog purchase and checkout preparation (validated)

Internal owner-scoped current catalog purchase-order creation for credit packs and initial paid subscriptions. Wallet lock, actor/operation/key idempotency and current published regional version prevent stale pricing and duplicate orders; order snapshot preserves exact catalog amount, units/plan, trusted tax assessment and published rule provenance. No guessed rates; pack tax treatment explicitly supplied by trusted resolver and subscription inclusive/exclusive flag enforced. Checkout checks the owner and exact authorized amount/currency, enabled provider configuration, pending unexpired order and no active/captured attempt, reserves one local CREATED attempt and separately binds trusted remote checkout reference; late binding retained as EXPIRED for capture reconciliation. No provider calls, secrets, public endpoints or production grants. Provider submission must commit local attempt first and reuse stable provider idempotency/correlation; native adapter and authorization delivery remain gated. Custom-credit pricing, renewal/manual or mandate authorization and upgrade checkout wiring remain open.

[CI 53280701459](https://github.com/joyskr/Axora/actions/runs/53280701459) at 5b9e906 passed 50 backend tests (3 new locked checkout integration scenarios, one existing warning, no skips), Ruff lint/format/mypy, 67 frontend tests, explicit live build, one real Chromium/HTTPS/PostgreSQL authentication regression, 40 WCAG scans, 60 reflow checks and independent Compose restore.

## Manual renewal and authorized upgrade checkout (validated)

Owner-scoped exact order/checkout preparation extends existing catalog flow. Renewal starts only at original elapsed boundary, rechecks current version, scheduled change and storage, and prevents competing unresolved orders. Upgrade preserves exact locked quote and stores actor/tax provenance separately on the change snapshot; inclusive/mixed price conversion remains gated. Both recheck eligibility during checkout reservation and provider-reference binding; blocked late responses are retained as EXPIRED for reconciliation. Synthetic signed capture, cancellation, amount, replay and inclusive renewal tests passed; no live spending, mandate, public routes or schema/API changes.

[CI 53284896380](https://github.com/joyskr/Axora/actions/runs/53284896380) at dabffca: 53 backend tests (3 new integration scenarios, one existing warning, no skips), Ruff lint/format/mypy, 67 frontend tests, explicit live build, one real Chromium/HTTPS/PostgreSQL authentication regression, 40 WCAG scans, 60 reflow checks and independent Compose restore passed. First two CI runs stopped at test formatting and upgrade tax type-check respectively; both corrected before final full success.


## Capture-exception reconciliation and unfulfilled refund foundation (validated)

Internal capture-exception reconciliation only for verified unfulfilled payments. MFA-bound finance permission checks, wallet-first locking, actor-scoped idempotency and audited reason required. Verified zero-value capture can close without monetary movement; a positive unfulfilled capture may request only its full exact amount/currency under an existing eligible exception reason (duplicate/error/undelivered service). Requests, approval, stable local PROCESSING reservation and signed verified refund completion preserve immutable capture/fulfillment and unrelated paid credits. Provider event payload hash and provider/ref correlation guard replay; provider refund reference serialized across tenants. Funded/disputed payments, partial refunds, unclassified captures, refund failure/rejection/retry and cancellation are deferred to dedicated reconciliation/ledger flows; no native provider submission, automatic money movement, public routes, production grants, new schema or contract changes. Test-only signed adapter; actual payment/refund/tax obligations remain gated.

[CI 53286716120](https://github.com/joyskr/Axora/actions/runs/53286716120) at 1c11de2 passed 56 backend tests (three new PostgreSQL scenarios, one existing warning, no skips), Ruff lint/format/mypy, 67 frontend tests, explicit live build, one real Chromium/HTTPS/PostgreSQL authentication regression, 40 WCAG scans, 60 reflow checks and independent Compose restore.


## Full purchased-credit chargeback holds (validated)

Verified full purchased-credit chargeback for one original nonexpiring paid allocation. Signed provider evidence and immutable original fulfillment/amount/currency/transaction correlation, event replay and globally unique dispute reference; wallet-first locking and journaled available-to-frozen movement, redirect unused active job reservations into matching hold, terminal outcome waits for pending reservations to settle. WON releases held units; LOST revokes them and records consumed units as deficit without altering usage history or unrelated credit balances. Concurrent duplicate opening, successful/failed job settlement replay, invalid signature, mismatched amount/currency and conflicting outcomes validated. No native provider or public routes, no spending, no new schema/API/production grants. Partial and subscription disputes, funded refunds, prior/overlapping refunds, derived lots, early terminal events and dispute recovery/risk enforcement require separate reconciliation. Terminal event with active reservations fails closed for retry; no durable pending terminal event queue yet.

[CI 53291268181](https://github.com/joyskr/Axora/actions/runs/53291268181) at 1ab99af passed 59 backend tests (three new PostgreSQL tests, one existing warning, no skips), Ruff lint/format/mypy, 67 frontend tests, explicit live build, one real Chromium/HTTPS/PostgreSQL authentication regression, 40 WCAG scans, 60 reflow checks and independent Compose restore.
