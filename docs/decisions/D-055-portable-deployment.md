# D-055 — Portable containerized hybrid deployment

**Status:** Approved (Option C)  
**Approval:** Project owner, 2026-12-29  
**Phase:** 1 — System Architecture  
**Baseline:** [PRD v1.0](../../PRD.md), §§28, 36 · [Architecture v1.0](../../ARCHITECTURE.md)

## Decision
Local-first development, Docker-based independently deployable services, environment isolation, provider adapters and controlled feature → develop → main release workflow.

## Alternatives and rationale
Cloud-only adds recurring costs/vendor dependency; self-host-only requires hardware immediately.

## Consequences and implementation boundaries
Preview/mock workers and payment sandbox; no unintended paid provisioning; Netlify/Railway/Render candidates, provider selection deferred. Docker Compose first; Kubernetes only if later justified.

Approval establishes architecture direction, not implemented or operational capability.
