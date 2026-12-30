# D-054 — Modular ledger-driven financial engine

**Status:** Approved (Option C)  
**Approval:** Project owner, 2026-12-29  
**Phase:** 1 — System Architecture  
**Baseline:** [PRD v1.0](../../PRD.md), §§9–15, 21–23 · [Architecture v1.0](../../ARCHITECTURE.md)

## Decision
Provider-neutral payment adapters and modular pricing, subscription, credit, tax, invoice, refund and reconciliation engine. PostgreSQL atomic idempotent immutable transaction history; integer minor currency units and 1,000 units per credit.

## Alternatives and rationale
Gateway-centric rules create lock-in; independent financial microservices complicate settlement.

## Consequences and implementation boundaries
Preserve D-040–044, signed webhook verification, no raw card data; lock quote and pricing version, provenance, controlled refunds/chargebacks; pricing, tax and legal validation deferred.

Approval establishes architecture direction, not implemented or operational capability.

## Subsequent policy amendment (2026-12-30)
[D-083](D-083-no-voluntary-refunds.md) supersedes voluntary unused-credit monetary refunds under D-044. Financial architecture, mandatory exceptions, payment reconciliation, failed-generation credit restoration and transaction-specific chargeback controls remain unchanged.
