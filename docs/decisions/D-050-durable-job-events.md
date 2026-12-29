# D-050 — Hybrid durable job and event architecture

**Status:** Approved (Option C)  
**Approval:** Project owner, 2026-12-29  
**Phase:** 1 — System Architecture  
**Baseline:** [PRD v1.0](../../PRD.md), §§14–15, 18, 27 · [Architecture v1.0](../../ARCHITECTURE.md)

## Decision
PostgreSQL durable jobs and transactional outbox, Redis dispatch and coordination, idempotent submission and processing, leases, retries, recovery and dead-letter handling. SSE progress with polling fallback. Redis Streams/consumer groups is a proposed implementation candidate, not a deployed or verified choice.

## Alternatives and rationale
Redis-only record loss risk depends on configuration; Kafka adds infrastructure before needed.

## Consequences and implementation boundaries
Queue loss must be recoverable from PostgreSQL; reconcile unreleased reservations and orphaned jobs; versioned job/event formats and precise states in Phase 2. At-least-once delivery requires deduplication.

Approval establishes architecture direction, not implemented or operational capability.
