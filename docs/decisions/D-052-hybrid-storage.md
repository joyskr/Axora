# D-052 — Hybrid intelligent storage

**Status:** Approved (Option C)  
**Approval:** Project owner, 2026-12-29  
**Phase:** 1 — System Architecture  
**Baseline:** [PRD v1.0](../../PRD.md), §§16–17, 19–20, 33 · [Architecture v1.0](../../ARCHITECTURE.md)

## Decision
Private S3-compatible media/artifact storage, central model registry, persistent worker-local cache where supported, verified model artifact checksums and runtime VRAM reuse.

## Alternatives and rationale
Central-only weights cause transfers; local-only weights create drift and recovery issues.

## Consequences and implementation boundaries
Preserve PRD retention and active dependencies, quotas, signed access, temporary cleanup; never store weights in Git or assume VRAM persists after shutdown.

Approval establishes architecture direction, not implemented or operational capability.
