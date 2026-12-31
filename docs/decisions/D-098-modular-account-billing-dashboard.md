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

[Final source snapshot](https://github.com/joyskr/Axora/commit/6f429a23f6752f9a076bc8651438353a3a813f2c). Final source `6f429a23f6752f9a076bc8651438353a3a813f2c`, published Netlify deploy `6b35c6bde66aef38584a1e17`; live JS/CSS blob hashes match GitHub. Browser tests rerun on identical local UI snapshot using alternate Chromium: 32 desktop + 32 mobile routes, video workflow and account/workspace tests all passed; focused 390px visual inspection fixed cramped billing cards and rechecked stacked panels. Full cross-browser/accessibility and real backend validation remain pending. JS syntax, Node mock logic and PDF parse also passed; deployment and test evidence in Phase 3 README and PHASES.md.

## Alternatives

A — Minimal; B — Detailed all-in-one; C — Modular Dashboard (approved).

Feature branch only until consolidated Phase 3 approval. Next: D-099 — Admin Dashboard Design.
