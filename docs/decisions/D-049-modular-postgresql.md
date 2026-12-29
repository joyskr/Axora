# D-049 — Modular PostgreSQL database

**Status:** Approved (Option C)  
**Approval:** Project owner, 2026-12-29  
**Phase:** 1 — System Architecture  
**Baseline:** [PRD v1.0](../../PRD.md), §§14–15, 18, 27 · [Architecture v1.0](../../ARCHITECTURE.md)

## Decision
One authoritative PostgreSQL database, domain-owned schemas/tables and single transactional boundary where needed for jobs, reservations, settlement and financial operations.

## Alternatives and rationale
Unstructured shared schema weakens ownership; database-per-service complicates consistency and early deployment.

## Consequences and implementation boundaries
Avoid cross-domain direct writes outside defined interfaces; migrations via Alembic; Redis not financial authority; GPU worker no direct customer DB access. Schema and constraints in Phase 2.

Approval establishes architecture direction, not implemented or operational capability.
