# Axora API — Phase 5 foundation

Actual Python 3.14 / FastAPI / Pydantic 2 / SQLAlchemy 2 / Alembic 1 / Psycopg 3 core. PostgreSQL 17 is authoritative. Runtime and test dependencies are locked with uv; no hosted DB or GPU is provisioned.

## Local setup

From this directory:
```sh
uv sync --locked
uv run --locked ruff check src tests migrations
uv run --locked ruff format --check src tests migrations
uv run --locked mypy
uv run --locked pytest -m 'not postgres'
```

Use a local, isolated PostgreSQL 17 instance (for example Docker Compose or a locally installed server). For the actual integration tests, create a **disposable** database named `axora_test`, then set `AXORA_TEST_DATABASE_URL` to its PostgreSQL + psycopg DSN. Do not point tests at any shared or production database.
```sh
uv run --locked pytest -v
```
The PostgreSQL tests intentionally skip without this variable. GitHub Actions supplies a disposable PostgreSQL 17 service. Never treat a skipped PostgreSQL suite as runtime validation.

For local API startup set `AXORA_DATABASE_URL` (see `.env.example`), and for explicit migrations export `AXORA_MIGRATION_DATABASE_URL`. Migration credentials are independently configured (no runtime DSN fallback). Apply migrations before starting the core:
```sh
uv run --locked alembic upgrade head
uv run --locked uvicorn axora_api.main:create_app --factory --app-dir src --host 127.0.0.1 --port 8000
```
Production role grants, secret management, deployment and network boundaries must be validated before live use; local/CI DB owners are test credentials only. Never run application migrations automatically during API startup. Keep runtime credentials least privilege and separate from the migration owner; final grants and restore rehearsals are later implementation gates.

## Initial migration

`0001_phase2` is an immutable byte-identical snapshot of the approved 104-table Phase 2 schema (`docs/database/schema.sql`, SHA-256 `1031693b863ee0d14447c74b3cf08d3acd4565115ec85ddd3093597436174029`). It runs the unchanged DDL inside Alembic's PostgreSQL transaction, removing only the outer BEGIN/COMMIT and using a transaction-scoped advisory lock. A repeated upgrade is a no-op; do not manually stamp existing schemas. Destructive baseline downgrade and offline SQL rendering are deliberately disabled. Correct subsequent schema changes by reviewed forward migrations, and use tested backups/restores for catastrophic rollback. No customer DB migration has been performed.

## First actual service boundary

- `GET /api/v1/organizations` and `GET /api/v1/organizations/{org_id}` implement the existing frozen operation IDs only. SQLAlchemy executes bound PostgreSQL queries over identity/organization membership with active user, active organization and active owner membership. D-057: only the personal, owner-only workspace is active. Business orgs and team capabilities remain deferred. Cross-tenant IDs return indistinguishable not-found responses. UUIDv7 keyset cursor and bounded limit use the approved interface.
- Until Phase 6, the cookie-session principal dependency rejects every real request with the contract's 401 Error body. Test-only overrides exercise real SQL using isolated test identities; there is no production header/token bypass and no login simulation. The frontend still uses its existing test harness and is not switched to the real API prematurely.
- `/healthz` and `/readyz` are infrastructure probes, not customer contract operations. Readiness validates PostgreSQL 17 and the current Alembic revision; it reveals no DB connection details. Partial generated API docs are disabled; repository OpenAPI remains authoritative.
- Next milestones: database provisioning/role and seed design, transaction-safe account/personal organization provisioning, domain repositories/persistence, storage provider boundaries, and Phase 6 actual session/RBAC integration. No fake business endpoints, new payment semantics, contract changes, external services or production claim.

## Validation

Python 3.14.11, locked dependencies, static checks and the DB-independent foundation tests were executed locally. PostgreSQL 17 is not installed locally; the CI integration workflow runs the migration twice on disposable PostgreSQL 17, verifies table count and readiness, exercises real organization queries, tenant isolation, invalid cursor/limit and membership revocation. CI success must be observed before claiming runtime validation.

## D-101 pause and successor

Normal backend work resumed after owner approval of [learning amendment](../../docs/decisions/D-101-consent-based-preference-learning.md). Forward-only Alembic 0002_d101_learning uses a byte-identical, checksum-pinned additive SQL snapshot; do not modify 0001_phase2. D-105 internal trial, referral and coupon migrations 0003_d105_trial, 0004_d105_referrals and 0005_d105_coupons extend this baseline; readiness requires 0005. Learning has no routes, grants or collector yet and remains OFF. The D-105 tables are empty until trusted test/approved campaign configuration; no public routes or runtime writer grants.

## Internal account provisioning

The service accepts trusted validated inputs inside a caller-owned transaction, uses a savepoint, and relies on unique identity constraints for concurrent duplicate protection. It resolves the latest effective published FREE plan by internal catalog code and validates the frozen Entitlements shape, then creates personal ownership, billing account, empty wallet, storage usage/quota, preferences and minimal audit metadata. Free is catalog fallback when no paid subscription exists; no artificial subscription/charge or automatic credit grant. Missing/invalid config fails closed; no production plan seed or unapproved commercial limits. The future Phase 6 auth service must establish password hashing, current terms verification, email verification, anti-abuse, session issuance and transaction integration. The internal function is not a public registration endpoint. Tests use synthetic data only and a fresh disposable CI DB.

## Workspace metadata and restricted runtime privileges

Five frozen project metadata operations implement list/get/create/rename/delete. Every query is scoped to active personal owner membership; project UUID is never sufficient authorization. Create uses actor + organization + operation + request key, request hash and an atomic 201 response snapshot; 24-hour engineering replay window (expired keys reject until scheduled cleanup is implemented), no public name/content logs. Delete soft-deletes project metadata, clears its create replay body and removes links in a transaction with audit, not underlying media. Future link operations must lock the same project and enforce storage/retention; they and presets are not implemented here. Real cookie authentication and Origin/session-bound CSRF remain fail-closed until Phase 6; unit/integration tests override only isolated dependencies.

`deployment/workspace_runtime_grants.sql` is an operator-run group role bootstrap after migrations, not an Alembic migration: no LOGIN, passwords, owner grants, application-schema DDL privilege, direct credential access, wallet/ledger/learning access, raw media access, or audit read. The database administrator must attach a separate least-privileged login, verify no inherited/existing elevated grants, prevent access from workers and keep migration/admin credentials separate. This grouping covers only current organization/project routes and readiness, not account provisioning or future services. SQL tenant predicates remain mandatory (this is not RLS). Tests apply the script twice on disposable PostgreSQL and execute project operations as the restricted role. Production role assignment, backup/restore rehearsal and central idempotency cleanup remain pending.

Validation evidence: [CI 53127978744](https://github.com/joyskr/Axora/actions/runs/53127978744) passed 10/10 tests with no skips using PostgreSQL 17, including the restricted-role lifecycle and concurrent project idempotency tests. The existing Starlette/httpx TestClient deprecation warning is unchanged.

## Private media foundation

The frozen listMedia/getMedia/getStorageUsage operations read owner-scoped PostgreSQL metadata, hide expired/deleting/deleted items, and never expose object keys, signed grants or bytes. Pending upload metadata records expected bytes; completed metadata records verified bytes. Storage reads show used/reserved/quota, including excess, but the grace deadline remains null until the billing/retention service exists. The operator-run media read group grants only the required metadata columns (no object key or write access).

Internal upload service atomically reserves quota, streams bytes into a private, service-owned local filesystem through a provider-independent adapter, verifies actual size and SHA-256, settles reservation once and quarantines the object. No scanner is simulated; quarantined objects never become ACTIVE via this service. Expired OPEN uploads have an internal idempotent removal routine that blocks references and active holds, removes bytes before releasing quota, and records tombstones. Service-owned directories must not be writable by untrusted processes. Upload MIME policy is declared metadata only, not content validation. Future reference/hold writers must coordinate with lifecycle locking. No public start/complete/download/delete routes, upload idempotency contract integration, actual signed URLs, cloud adapter, activation, scheduled cleanup, generated-media retention or production write roles are provided yet. No policy defaults or commercial configuration are invented. Local checks passed; PostgreSQL integration CI pending.

Validation: [CI 53129113563](https://github.com/joyskr/Axora/actions/runs/53129113563) passed 14/14 tests, zero skips, one existing TestClient deprecation warning. PostgreSQL 17 actual upload lifecycle, restricted read role and concurrent quota reservation passed; local private-byte and symlink tests passed. Both frozen contract gates passed locally.

## Workspace associations and presets

Thirteen additional frozen operations provide project association list/link/unlink, favorites list/add/remove, library list/save/unsave, and preset list/create/update/delete. Metadata writes are atomic, tenant-owner scoped, and append content-free audit records only on actual changes (preset updates record their action). Project link requests use the existing 24-hour scoped idempotency store with project + asset hash; a replay does not recreate an explicitly removed link. All association lists expose only active unexpired assets; removing a link never removes bytes or changes retention/usage. Explicit saves and links of generated media require existing expiry and available quota; already-associated records may be replayed without a second quota check. Uploaded-reference saves/new project links fail closed pending approved saved-reference retention policy; favorites do not imply a save. Library lists the saved registry (future generation finalization must atomically publish eligible generated assets there). Preset settings are opaque JSON, not executable or automatically supplied to a model; downstream generation validation is still required.

Lock order in this module: project, media, storage projection. Future lifecycle/mutation paths must coordinate these locks; current production write privilege design is not yet assigned (CI uses disposable fixture DB role). Existing read grants are not expanded to write media rows. Public auth/CSRF remains fail closed. No automatic generation publication, provider integration, raw content in audit records, D-101 capture or commercial policy changes. Local checks passed; PostgreSQL integration CI pending.

Validation: [CI 53136618928](https://github.com/joyskr/Axora/actions/runs/53136618928) passed all 15 tests, zero skips (existing TestClient warning), PostgreSQL 17 and static checks. Frozen contract gates passed locally. Association/preset tests use isolated fixtures, not a production runtime role.

## Model catalog and generation history foundation

Four frozen read APIs: listModels/getModel and listGenerations/getGeneration. Catalog uses current paid-period entitlement snapshot or effective Free configuration; latest effective published enabled model revision, verified approved license records and enabled workflow/resource profile, capability shape validation and entitlement filtering. Unresolved license restrictions fail closed (only empty restrictions eligible until policy evaluation is implemented). No candidate model, approval, benchmark or production config is seeded. Catalog eligibility is not execution readiness: available remains false until approved activation and runtime integration. Admin model publishing/version mutations, exact workflow selection for jobs, pricing, license restriction interpretation, benchmark validation and capability parameter validation on quotes are later work.

History reads canonical persisted job, reservation, active attempt/stage progress, output and sanitized error metadata in one statement. Missing reservation fails closed, no internal attempt refs, raw prompts or signed URLs; only terminal successful generated outputs with live expiry and active media can expose an asset ID. Cancellation stays false until atomic cancellation/settlement is implemented. No job creation, queue publishing, metering, learning event capture, actual inference or provider calls. Auth still fails closed, CI fixture role only; production metadata/read grants require review. Local checks passed; real PostgreSQL CI pending.

Validation: [CI 53146053072](https://github.com/joyskr/Axora/actions/runs/53146053072) passed 16/16 tests (zero skips, existing TestClient deprecation warning). PostgreSQL 17 catalog and generation-history integration fixture passed; Ruff/mypy and frozen gates passed. No model was activated.

## Local backend hardening (development only)

The combined operator-run API role inherits the existing metadata/project grants and adds exact column grants for implemented association/preset/catalog/history operations. It cannot mutate asset state, quotas, financial ledger, licensing, jobs or learning tables, read credentials, object keys, workflow refs or raw generation prompts. PostgreSQL row locks require an UPDATE privilege, so two boolean-only fixed SQL lock helpers are owned by a dedicated NOLOGIN non-inherited lock executor, not the API login. They verify owner/tenant and acquire row locks, never write rows. Reapplication requires a trusted DB administrator; verify helper ownership, fixed search_path, grants and no PUBLIC execute. This is not RLS; application authorization stays mandatory, and provisioning/storage writes remain separate trusted future roles.

Linux Docker Compose (local only, no cloud resources):

```sh
cd apps/api
python deployment/prepare_local.py
export AXORA_LOCAL_UID=$(id -u) AXORA_LOCAL_GID=$(id -g)
docker compose up -d --wait db
docker compose run --rm --build migrate
docker compose up -d --build --wait api
curl http://127.0.0.1:8000/readyz
```

Run as a non-root host user. Compose reads random secrets from ignored .secrets files; never share these or put secrets into build arguments. The database is not published, API binds localhost, API container has only its runtime secret and runs with non-root UID, read-only filesystem and no Linux capabilities. Migrate one-shot uses distinct local admin secret and rerunnable role grants. Docker Desktop/Windows host UID and file permissions may differ; WSL/Linux recommended for this development configuration. No auth bypass or seeded commercial config. Stop with docker compose down (data retained); down -v is destructive, only for disposable volumes.

Backup rehearsal: sh deployment/restore_rehearsal.sh only in a disposable Compose stack. It inserts a synthetic marker, pg_dump custom-format, restores into a new isolated database (refuses an existing target), reapplies ACLs/security-definer ownership and checks 114 tables, revision, marker and privileges. No real customer data. Do not serve the restored database or copy secrets from backups. Production requires encrypted offsite daily backups, PITR, verified object-store recovery, access/retention controls, job/credit/payment reconciliation, and timed disaster-recovery exercises; no production restore performed. Frozen migration snapshots remain immutable, destructive downgrade disabled.

CI now includes restricted role verification and actual local Compose build/probe/logical restore rehearsal. Not yet independently production-hardened, no commercial launch.

Validation: [CI 53146888230](https://github.com/joyskr/Axora/actions/runs/53146888230) backend 18/18 passing with zero skips, existing TestClient warning; restricted role and actual row-lock concurrency passed. Independent local-compose-restore job built the container, migrated twice, tested readiness and unauthenticated rejection, verified 109-table synthetic restore and ACL ownership. Both frozen contract gates passed locally. No production backup or RPO/RTO validation.

## Phase 5 foundation closure review (2027-01-01)

Owner authorized closure after review of 27 scoped operations, 109 migrated tables, 18/18 PostgreSQL backend tests and independent restricted-login Compose restore (CI 53146888230). Later commits before D-103 change only documentation. This is foundation completion, not full backend completion or production readiness. Phase 6 auth/CSRF, later billing/dispatch, signed media transfer/scan/retention, learning, admin and production privileges/backup remain pending. D-103 additive contract is design only; no LLM adapter, task migration or live endpoint enabled. Phase 6 next after successful integration.

## Phase 6 identity persistence (first milestone)

`identity/session_store.py` is a trusted internal service, not a public auth API. Use caller-owned identity transactions; lock user row before mutating challenges/sessions, including later password reset, deactivation, role/MFA changes. Email verification issues hashed single-use token and invalidates prior challenge (provisional 15-minute TTL); consume only active unverified user and valid token, never issue session implicitly. Session creation requires already verified credentials by future trusted caller, verified active user and no staff/configured MFA; never call by untrusted user ID. Refresh/CSRF secrets are cryptographic random 32-byte values with only SHA-256 hashes persisted, no raw secrets in logs. Validate Origin before rotation, match cookie/header and bound CSRF, preserve absolute 30-day family deadline, revoke entire family on valid stale refresh replay. Caller must commit replay revocation before returning denial. Future verified JWT subject/session ID checks active non-rotated, unrevoked, unexpired session and account state. No JWT, password verification, provider mail, HTTP cookie issuance, new grants, migrations or public endpoints yet; baseline fail-closed auth seam retained. No use against real accounts. Local static/compile checks passed; independent CI pending for three PostgreSQL integration scenarios. Later phase work implements approved contract, password/secret services, rate limits, staff MFA and actual frontend integration.

## Phase 6 credential and access-token foundation

Use `identity/passwords.py` (argon2-cffi, fixed RFC 9106 low-memory Argon2id parameters 64 MiB, 3 iterations, parallelism 4; bound hash parameters and input; benchmark concurrency limits before enabling), `identity/credentials.py` (email normalization, terms check, atomic pending-verification workspace, password proof then user lock and session issuance), and `identity/access_tokens.py` (PyJWT HS256 fixed algorithm, explicit issuer/audience/token use, UUIDv7 subjects, 15-minute access max, session-bound DB recheck, three separate Secure/SameSite=Lax cookies). No default signing key, use secret store and generate high-entropy signing key for deployment; never store in source. No public endpoint or login bypass; caller must enforce trusted Origin, rate/concurrency limits, independent identity grants and secure delivery. Only issue cookies after committed authorized session. Frozen register 201 LoginResult lacks a pending-email state; see [registration contract review](../../docs/database/AUTH-REGISTRATION-REVIEW.md) before public registration. Local nine tests/static checks pass, actual PostgreSQL CI pending. No production deployment or spend.

## Phase 6 — D-104 registration HTTP boundary

Implemented `POST /api/v1/auth/registration-requests` (generic 202), `verify-email` (204), and `resend-verification` (empty generic 202); old register is not mounted. No session issuance or live email. Default create_app exposes disabled auth routes (503); only explicitly injected RegistrationService with an isolated identity engine, exact HTTPS Origin, current terms, region/currency and test adapter enables test execution. Password/challenge validation, atomic workspace, duplicate without mutation, one-use token, resend cooldown, bounded per-process throttling and 2 concurrent KDF/delivery slots. Mail is sent after commit; one retry for confirmed not-sent, none for ambiguous result. No raw credentials in logs or HTTP. Restricted NOLOGIN registration group and fixed catalog lock function installed by trusted operator scripts (not migrations); no member on normal API role or actual signup login provisioned. Shared distributed throttling, trusted edge/proxy/body limits, durable asynchronous outbox/delivery and timing-enumeration hardening, real provider, legal config, production privilege audit and frontend tests remain launch gates. Do not enable on a public server. No spend. Local Ruff passed; [CI 53168728308](https://github.com/joyskr/Axora/actions/runs/53168728308) confirms 30/30 tests, Ruff/mypy and independent Compose restore (109 tables); existing TestClient warning. No production activation.

## Phase 6 — Ordinary browser session HTTP boundary

Five frozen operations implemented: login, refresh, logout, list own sessions, revoke own session (family). AuthenticatedSession metadata only; separate host-only secure access/refresh/CSRF cookies. Exact HTTPS Origin and matching single cookie/header plus database-bound CSRF; JWT validated against active current session and verified account on every request. Access and refresh rotate atomically, fixed family deadline, valid old refresh replay commits family revocation before 401. Logout clears matching paths after commit; revoking another device leaves current cookies intact. Ordinary personal-workspace routes use actual authentication when BrowserSessions is explicitly injected; normal default app stays fail-closed. No real signing key or login role provisioned; separate session NOLOGIN group (not registration or business role), scoped grants and minimal session creation/revocation audit. Shared limits, production proxy and secret/key rotation, MFA/staff session paths, recovery, comprehensive RBAC/audit, frontend automatic refresh/cross-tab coordination, and final security review remain pending. MFA-required accounts currently denied; no bypass/fabricated challenge. No contract/schema change. Local Ruff checks passed; [CI 53170455866](https://github.com/joyskr/Axora/actions/runs/53170455866) confirms 32/32 tests, Ruff/mypy, actual restricted PostgreSQL and Compose restore (109 tables). First run had a privilege assertion lookup failure in intentionally denied commerce schema, test corrected. Existing TestClient warning.

## Phase 6 — Recovery, MFA and granular RBAC

Frozen forgot/reset, MFA setup/verify, redacted admin user directory and protected role assignment endpoints implemented. Reset is generic accepted, hashed one-use 15-minute challenge, rehash and revoke all sessions/challenges atomically; existing MFA remains. Test-only recovery delivery, no new session from reset. TOTP enrollment uses an injected secret-reference store, 5-minute one-attempt challenge bound to originating live session, confirmed enrollment revokes prior sessions; TOTP step marker prevents reuse under user row lock. Login challenge or inline code, MFA session timestamp carried on refresh, active verified factor and DB binding required. No raw factor secrets persisted to DB; provisioning URI only authorized no-store response. Test adapter only, no production vault/real mail. Final operational durations/limits subject to security validation. All 52 frozen permissions mapped to explicit roles; runtime requires active MFA and current DB membership + allowlisted mapping; SUPER_ADMIN has only explicit security permissions. User directory redacts email; role assignment requires reason, idempotency, verified target MFA for grants, denies self assignment, row-locks and revokes affected sessions/challenges, writes audit. First admin bootstrap separately reviewed offline; no automatic staff grants. Isolated NOLOGIN RBAC group, no password or factor-secret read, normal business role unchanged. Future admin business endpoints must use same gate plus resource checks in their planned phase; no new contracts or schema migrations. Local Ruff passed; [CI 53173114906](https://github.com/joyskr/Axora/actions/runs/53173114906) confirms 36/36 tests, Ruff/mypy, PostgreSQL 17 integrated security and exhaustive 52 permissions across roles, separate Compose restore (109 tables). Initial run had an accidental default probe argument error corrected in tests; existing TestClient warning. Production vault/delivery, shared rate limiting, cleanup, durable secrets/rotation, edge hardening, final privilege audit and frontend integration remain gated.
