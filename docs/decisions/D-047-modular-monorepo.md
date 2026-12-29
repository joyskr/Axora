# D-047 — Modular monorepo

**Status:** Approved (Option C)  
**Approval:** Project owner, 2026-12-29  
**Phase:** 1 — System Architecture  
**Baseline:** [PRD v1.0](../../PRD.md), §§27, 36 · [Architecture v1.0](../../ARCHITECTURE.md)

## Decision
One repository with independently buildable web, API, scheduler and inference worker modules, centralized contracts, infrastructure, tests and documentation.

## Alternatives and rationale
Separate repositories increase contract drift; flat layout obscures boundaries.

## Consequences and implementation boundaries
Dependency/build isolation, affected CI checks, no model weights or secrets in Git; phase-specific scaffolding later.

Approval establishes architecture direction, not implemented or operational capability.
