# D-051 — Intelligent hybrid GPU scheduler

**Status:** Approved (Option C)  
**Approval:** Project owner, 2026-12-29  
**Phase:** 1 — System Architecture  
**Baseline:** [PRD v1.0](../../PRD.md), §§16–18, 28 · [Architecture v1.0](../../ARCHITECTURE.md)

## Decision
Model-aware multi-provider routing across warm workers, cloud on-demand, future owned GPUs and mock workers; resource compatibility, estimated completion, cost, health, quotas, provisioning and fallback.

## Alternatives and rationale
Single-provider dependency risks unavailable capacity; cloud-only limits ownership migration.

## Consequences and implementation boundaries
Support scheduled warm, on-demand, always-on and hybrid modes; worker outbound authenticated communications, leases/heartbeat; strict budgets, idle shutdown and emergency stop. No guaranteed availability without validated capacity.

Approval establishes architecture direction, not implemented or operational capability.
