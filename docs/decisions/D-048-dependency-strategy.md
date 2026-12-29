# D-048 — Stable baseline + controlled upgrades

**Status:** Approved (Option C)  
**Approval:** Project owner, 2026-12-29  
**Phase:** 1 — System Architecture  
**Baseline:** [PRD v1.0](../../PRD.md), §27 · [Architecture v1.0](../../ARCHITECTURE.md)

## Decision
Node 24 LTS, React 19.x, compatible TypeScript, Vite 8.x, Tailwind 4.x; Python 3.14.x core, FastAPI/Pydantic 2, SQLAlchemy 2, Alembic 1, Psycopg 3, PostgreSQL 17, Redis 8 preferred. Exact compatible versions locked after installation tests; separately validate Python/PyTorch/CUDA/ComfyUI on AI workers.

## Alternatives and rationale
Always-latest adds churn; permanently frozen dependencies block security fixes.

## Consequences and implementation boundaries
npm and uv lockfiles; controlled upgrade PRs, vulnerability scans, lint/types/test/build checks and rollback. No version compatibility claim before tests.

Approval establishes architecture direction, not implemented or operational capability.
