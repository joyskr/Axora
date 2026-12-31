# D-098 — Modular Account & Billing Dashboard

**Status:** Owner-approved (2026-12-31)  
**Phase:** 3 — UI/UX Design  
**Decision:** Option C — modular overview and dedicated account/billing sections. Owner requests adapting existing UI whenever approved requirements do not match; preserve matching screens.

## Approved direction

- Account: profile, appearance preferences, security/MFA and sessions, storage/quota and media retention, verified 30-day deactivation/recovery then permanent cleanup; no immediate self-service deletion.
- Billing: simple overview plus subscription, credits, usage and payment/invoice history sections. Display active plan, renewal/billing period, upgrade/downgrade/cancellation eligibility and applicable proration, pricing protection, storage eligibility and controlled cleanup per D-043/D-076–D-079/D-090. Cancellation/expiry cannot be blocked by storage; no voluntary monetary refunds, mandatory exceptions preserved (D-083).
- Credits: clearly distinguish promotional, subscription and purchased balances, allocation expiry and restored credits; present job-linked usage and restoration history and independent pack purchase. Use server-authoritative allocations/quotes and ledger. Promotional funding may not mix with paid funding; subscription-first expiry-aware settlement and purchased non-expiry subject to approved rules.
- Payments/invoices: transparent transactions and valid downloadable issued invoices once connected. During design preview all sample records, quantities, dates and downloaded PDF must be explicitly synthetic, non-issued and non-payable; no customer data, actual charges or invented prices/tax numbers.
- Use existing D-091–D-097 cyber adaptive design and keep the API contract, business rules and approval gates intact.

## Implementation and audit

Reviewed prior D-091–D-097 against current prototype. D-091–D-096 already match approved design direction; no unnecessary redesign. Refined D-097 funding-specific media retention text (Free promotional 24h; eligible Free paid-credit initially configurable 7 days), asset-level demo expiry, session-local completed image sample records and image-source upscale. Refined D-098 overview, renewal/plan management, cancellation mock, credit lots with sample expiries, job-linked usage/restoration, payment example PDF and security/session previews. No backend or payable transaction.

[Source snapshot](https://github.com/joyskr/Axora/commit/4c3128ada01dccdf606e54886852fd8eb1bdb4f6); local JS syntax, browser-independent mock logic and PDF parse passed. Playwright initially blocked by missing Chromium; complete browser and accessibility validation and real commercial/API integration remain pending. Current deployment state and further test evidence tracked in Phase 3 README and PHASES.md.

## Alternatives

A — Minimal; B — Detailed all-in-one; C — Modular Dashboard (approved).

Feature branch only until consolidated Phase 3 approval. Next: D-099 — Admin Dashboard Design.
