# Axora Phase 2 contracts — DRAFT for owner review

- `openapi/openapi.yaml` is the modular source, with domain paths and named schemas. `generated/openapi.bundle.yaml` is a derived review bundle (do not edit by hand). Client routes are `/api/v1`; `/internal/v1` is private to authenticated worker/control-plane clients, never public developer API.
- `events/event-envelope.v1.schema.json` and `jobs/worker-job.v1.schema.json` describe versioned messages/specs. Preserve compatibility; no raw credentials or private media in event payloads. Worker job spec is only returned to a scoped authenticated live attempt.
- `access-matrix.yaml` defines proposed platform permission assignments, organization membership and service isolation. All authorizations verified server-side. Browser cookie mutations require CSRF protection. Refresh uses separate rotating refresh session. Native payment provider signature/mandate and checkout mapping require provider-specific approval.
- `TRACEABILITY.md` maps all 37 MVP features to proposed operation IDs.
- `../docs/database/schema.sql` is target relational DDL, not yet applied; `../docs/database/LIFECYCLES.md` defines transaction and state invariants. DB ownership/composite tenant FKs are required; actual migrations and permission/concurrency testing later.
- `../docs/decisions/PHASE-2.md` records D-057–D-090.

Validation: `python scripts/validate_contract.py` from repository root with Python, PyYAML, jsonschema and FastAPI available. `--bundle` regenerates the derived bundle from modular source first. Structural and representative example tests are not equivalent to live PostgreSQL migration tests, security tests, or deployed API conformance. Proposed defaults and exact enums/routes require consolidated owner approval. No paid resources required.
