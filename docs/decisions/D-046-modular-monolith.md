# D-046 — Modular monolith + independent AI services

**Status:** Approved (Option C)  
**Approval:** Project owner, 2026-12-29  
**Phase:** 1 — System Architecture  
**Baseline:** [PRD v1.0](../../PRD.md), §§16–18, 27 · [Architecture v1.0](../../ARCHITECTURE.md)

## Decision
Keep business domains in a FastAPI modular monolith; independently deploy Python GPU scheduler and inference workers. PostgreSQL is authoritative for financial and job records; worker reports are not financial writes.

## Alternatives and rationale
Microservices from day one create distributed transaction and operational complexity; a single deployment including GPU inference couples scaling and faults.

## Consequences and implementation boundaries
Explicit domain interfaces; workers access only scoped internal contract and media; use versioned JSON messages and a single ledger writer. Optional gradual Java Spring Boot migration.

Approval establishes architecture direction, not implemented or operational capability.
