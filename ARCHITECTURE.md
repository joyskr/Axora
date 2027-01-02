# Axora — System Architecture v1.4

**Status:** Owner-approved, 2026-12-29 (Phase 1, design baseline)  
**Product / parent:** Axora AI Studio / Riaxel (placeholders; not ROVminds)  
**Product baseline:** PRD v1.0 at Phase 1 approval; [PRD v1.3](PRD.md) consolidates owner-approved Phase 2 policy amendments (30 December 2026).  
**Repository:** joyskr/Axora  
**Market:** India-first, internationally extensible B2C + B2B  
**Amendments:** D-101 consent architecture approved and backend resumed 2027-01-01; D-102 API-first commercial launch + progressive hybrid infrastructure approved 2027-01-01.

This document implements the approved architectural direction D-046–D-056. It is a design specification, not evidence of running software or production readiness. The PRD controls product and business rules; approved API and event contracts (Phase 2) control wire interfaces. Material changes require owner approval. Architecture supports the original 37 MVP requirements plus D-103 WRK-10 (38 total), without adding post-MVP features. Real model, infrastructure, commercial and security validation remain launch gates.

## 1. Approved decision register

| Decision | Outcome |
|---|---|
| [D-046](docs/decisions/D-046-modular-monolith.md) | Modular monolith + independent AI services |
| [D-047](docs/decisions/D-047-modular-monorepo.md) | Modular monorepo |
| [D-048](docs/decisions/D-048-dependency-strategy.md) | Stable baseline + controlled upgrades |
| [D-049](docs/decisions/D-049-modular-postgresql.md) | Modular PostgreSQL database |
| [D-050](docs/decisions/D-050-durable-job-events.md) | Hybrid durable job and event architecture |
| [D-051](docs/decisions/D-051-hybrid-gpu-scheduler.md) | Intelligent hybrid GPU scheduler |
| [D-052](docs/decisions/D-052-hybrid-storage.md) | Hybrid intelligent storage |
| [D-053](docs/decisions/D-053-hybrid-auth.md) | Provider-independent hybrid authentication |
| [D-054](docs/decisions/D-054-financial-engine.md) | Modular ledger-driven financial engine |
| [D-055](docs/decisions/D-055-portable-deployment.md) | Portable containerized hybrid deployment |
| [D-056](docs/decisions/D-056-observability-recovery.md) | Progressive hybrid observability and disaster recovery |
| [D-102](docs/decisions/D-102-api-first-progressive-hybrid.md) | API-first commercial launch; progressive hybrid execution |
| [D-103](docs/decisions/D-103-multilingual-prompt-assistant.md) | Multilingual prompt assistant; provider-independent LLM |
| [D-104](docs/decisions/D-104-verification-first-registration.md) | Verification-first signup; additive API v1.3.0 |

## 2. System topology and service boundaries

```mermaid
flowchart TD
  Client["Creative studio / admin web"] -->|HTTPS| API["FastAPI business core"]
  API --> PG["PostgreSQL: authoritative jobs and ledger"]
  API --> Obj["Private S3-compatible media"]
  API --> Pay["Payment provider adapters"]
  API --> Prompt["Prompt assistant domain: quota / task / review"]
  Prompt --> LLM["Provider-independent LLM adapter: approved text-only API"]
  Pay -->|Verified webhook| API
  PG --> Outbox["Transactional outbox dispatcher"]
  Outbox --> Redis["Redis dispatch / coordination"]
  Redis --> Router["Execution router: hosted API or GPU"]
  Router --> Scheduler["Independent GPU scheduler"]
  Router --> Adapter["Independent hosted inference adapter"]
  Adapter --> Hosted["Approved hosted model API"]
  Hosted -->|Verified result / status; poll or callback| Adapter
  Adapter -->|Private output ingestion| Obj
  Adapter -->|Authenticated attempt report| API
  Scheduler <-->|Authenticated control / status| API
  Scheduler --> Providers["Cloud provisioning adapters / owned capacity"]
  Worker["Independent inference workers: mock or real"] -->|Outbound authenticated claim / progress / heartbeat| Scheduler
  Worker -->|Scoped output upload| Obj
  Worker --> Engines["ComfyUI / custom Python / mock adapters"]
  Worker -->|Authenticated report via control plane| API
  API -->|SSE or polling| Client
```

The core owns business decisions, all customer identity and entitlement checks, job acceptance and finalization, financial writes, pricing, media authorization, and moderation. It is a modular monolith. Scheduler and inference worker deploy independently and scale independently. Scheduler owns worker matching, provisioning, leases, budgets, scaling and recovery; it cannot independently debit customer credits. Inference workers only execute an authorized attempt, read permitted model artifacts and job inputs, upload scoped output, and report health, progress, usage and outcome. They have no direct customer DB or payment access. Provider adapters isolate cloud, payment, storage and inference vendor-specific implementation details. Mock inference is the first implementation. D-102 routes initial real commercial work through approved hosted inference adapters, not cloud VM provisioning; GPU scheduling remains independently usable for later routes.

| Domain | Business ownership / boundary |
|---|---|
| Identity/users | Accounts, verification, sessions, RBAC, account lifecycle |
| Subscription/entitlements | Plan versions, time periods, feature access and limits |
| Pricing/credits | Quotes, funding selection, atomic credit ledger, reservations and settlements |
| Payments/tax/invoices | Verified payment events, provider adapters, immutable issued invoices, reconciliation/refunds |
| Projects/media | Ownership, history, private asset metadata, signed access, retention and cleanup |
| Generation | Job acceptance, job state, cancellation, result validation, settlement coordination |
| Model registry | Model/version/capabilities/workflows, licenses, benchmark and cost settings, feature flags |
| Moderation/enforcement | Input and output policy, review, risk-based enforcement, appeals |
| Administration/analytics | Permission-scoped configuration, audit and usage/revenue views |
| GPU scheduler (service) | Provider capacity, model compatibility, resource leases, cost/availability reports |
| Inference worker (service) | Engine execution, resource and metering reports, scoped artifact access |

No direct cross-domain writes that bypass the owning domain. Single database transactions may span core domains when needed for job acceptance and financial consistency. Future Java Spring Boot migration is optional; language-independent APIs/events, contract tests and single authoritative ledger writer must remain intact during migration.

## 3. Modular monorepo (planned, not scaffolded)

```text
Axora/
├── apps/
│   ├── web/
│   └── api/
├── services/
│   ├── gpu-scheduler/
│   └── inference-worker/
├── contracts/
│   ├── openapi/
│   ├── events/
│   └── jobs/
├── infrastructure/
│   ├── docker/
│   └── deployment/
├── tests/
├── scripts/
├── docs/
│   ├── architecture/
│   ├── decisions/
│   └── runbooks/
├── .github/workflows/
├── .env.example
├── .gitignore
├── compose.yaml
├── AGENTS.md
├── PRD.md
├── ARCHITECTURE.md
├── PROJECT_CONTEXT.md
├── PHASES.md
└── README.md
```

Independent build/deploy and dependency locks per application as appropriate; shared contracts not runtime coupling. Organize API modules by business ownership and keep migrations ordered and reviewable. Build affected components plus integration/contract compatibility checks. Do not commit secrets, real customer data, GPU model weights or generated customer media.

## 4. Stable technology baseline and upgrade policy

| Layer | Approved baseline / implementation candidate |
|---|---|
| Frontend | Node 24 LTS, React 19.x, TypeScript compatible stable, Vite 8.x, Tailwind CSS 4.x |
| Backend | Python 3.14.x, compatible FastAPI, Pydantic 2, SQLAlchemy 2, Alembic 1, Psycopg 3 |
| Persistence | PostgreSQL 17; Redis 8 preferred subject to hosting compatibility |
| Dispatch | Redis-backed queue, PostgreSQL durability; Redis Streams/consumer groups proposed candidate |
| GPU | Independent Python environments; ComfyUI candidate real engine, mock and custom pipeline adapters |
| Storage | S3-compatible private object storage and local model cache |
| Contracts | OpenAPI 3.1; versioned language-independent JSON events/job schemas |
| Authentication | JWT access/rotating refresh architecture; provider-neutral OAuth/OIDC adapters |
| Quality | ESLint, Prettier, TypeScript, Ruff, mypy, Vitest, Pytest, Playwright; npm audit/pip-audit |
| Build/deploy | Docker, Docker Compose for local, GitHub Actions |
| Observability | OpenTelemetry-compatible telemetry; progressive monitoring providers |

Use npm and uv lockfiles, independent worker lock/environment, fixed tested dependency resolutions, controlled update PRs (including security patches), compatibility and rollback checks. Exact patch versions, installation/build checks and supported production host versions are deferred to the applicable implementation phase. AI worker Python/PyTorch/CUDA/ComfyUI combinations are independently benchmarked against actual models and GPUs; no assumption that core Python version is the correct worker version.

## 5. Persistence, queue and recovery

PostgreSQL is authoritative for account, credit, job, payment, model and media metadata. Domain-owned logical schemas/tables keep one database initially; division into separate services/databases requires future approved migration. Migrations use Alembic; all monetary amounts use integer minor currency units and credits use integer thousandths. Maintain private object bytes outside the database. Redis is dispatch/cache/coordination, never the only record of an accepted job or customer balance.

In one transaction, validate the locked quote and eligibility, reserve exact eligible allocations, persist accepted job and transactional outbox event. After commit, dispatcher publishes to Redis; delivery can repeat. Idempotent consumers and transaction-linked deduplication/attempt IDs are mandatory. A crash between publish and outbox acknowledgement must not duplicate job execution authority or settlement. Redis loss or outage requires recovery/reconciliation from durable job/outbox records. Redis Streams with consumer groups is the proposed candidate; queue library, message schemas, claim/ack/replay details must be validated before implementation.

Worker leases/attempt ownership and fencing or equivalent stale-attempt protection prevent late/duplicate reports from changing the active attempt or accounting. Heartbeats, bounded timeouts, controlled retry/backoff, dead-letter or equivalent quarantine, reconciliation and cancellation are mandatory. Pending accepted jobs and reservations remain recoverable on queue outage; service may pause new submissions if safe acceptance/recovery cannot be ensured. Priority and concurrency must follow entitlement with starvation controls. SSE status updates with polling fallback reflect actual measured stages/progress, not fabricated percentages.

## 6. Generation lifecycle and trust boundaries

```mermaid
sequenceDiagram
  participant U as Customer
  participant A as API
  participant DB as PostgreSQL
  participant Q as Dispatcher/Queue
  participant S as Scheduler
  participant W as Worker
  participant O as Private Media Storage
  U->>A: Request quote and submit
  A->>A: Auth, policy, eligibility and input checks
  A->>DB: Atomic credit reservation + job + outbox
  A-->>U: Accepted job status
  DB-->>Q: Durable outbox
  Q->>S: Dispatch eligible job
  S->>S: Match capacity, budget and lease
  W->>S: Authenticated claim / heartbeat
  S-->>W: Authorized attempt and scoped inputs
  W->>W: Load model and execute
  W->>O: Scoped output upload
  W-->>A: Report result and verified attempt metadata
  A->>A: Output validation and moderation
  A->>DB: Atomic valid finalization and credit settlement/restoration
  A-->>U: Authorized status and output
```

Conceptual stages: submitted/validating, queued, waiting for GPU, provisioning, loading model, running, post-processing, uploading, moderating output, settling, completed, retry scheduled, failed, cancelled. Exact enum values, legal transitions, terminal behavior, cancellation race resolution and error payloads are defined by the approved Phase 2 contracts; conceptual stage labels above are not API identifiers. Mark success only after accepted output validation/moderation, storage and financial settlement. On failure, settle or restore under PRD policy; reconcile partial external effects, orphan uploads, duplicate events and stale attempts. Retry is not an additional customer charge.

| Trust boundary | Required control |
|---|---|
| Browser → API | TLS, rate limits, validated requests, session and authorization checks; no trusted client-side balance, price or role |
| Payment provider → API | Signature verification, event deduplication, verified amount/currency/identity, reconciliation |
| Core → scheduler | Authenticated narrow internal service interface; explicit allowed capabilities, quotas and job ownership |
| Hosted adapter ↔ upstream API | Secret-store credentials, scoped media transfer, authenticated request/reconciliation, verified callback or polling, private ingest; no direct client access |
| Worker → control plane | Outbound authenticated access, least privilege, revocable scoped identity, validated attempt/lease and progress |
| Worker/API → storage | Scoped object permissions or expiring signed URLs; no unrestricted customer-library access |
| Admin → sensitive actions | Mandatory MFA, granular permission checks, verified action and audit; justified limited private media access |
| Environments | Isolated credentials, DB, storage, GPU/payment permissions; no production customer data in test environments |

## 7. Intelligent GPU orchestration

Eligibility: required model/version/workflow, feature flag and license approval, VRAM/RAM, resolution/duration and other capabilities, worker health, current load, quota, budget, provider constraints and data handling. Model-aware routing weighs estimated completion, cache/VRAM residency, capacity and cost. Prefer economic compatible warm workers; consider owned/hybrid resources and authorized on-demand provider fallback rather than blind provisioning. Never silently exceed quoted customer cost.

Scheduler supports mock, on-demand, scheduled warm capacity, always-on, and hybrid overflow. Query providers before provisioning; bound wait and provisioning times, retry and idle policies. Admin-configurable max workers, concurrency, hourly/daily/monthly spending, idle timeouts, emergency stop, and explicit provisioning authorization. Track estimated/committed spend plus actual reported costs; avoid uncontrolled concurrent provisioning and runaway retries. Detect lost workers and reconcile leases and jobs; no guarantee that a cloud GPU is always available, or that scaling is instantaneous. Show genuine queue/provisioning state; permit cancellation per PRD, limit admissions when capacity is insufficient.

Worker reports capabilities (GPU/VRAM/RAM, loaded model versions, health, utilization and availability), heartbeat, attempt progress and measured generation usage. Workers use outbound authenticated communication, allowing future self-hosted machines without exposing a public inference port. Do not grant customers direct access to ComfyUI; no business logic in workflows. Provisioning and model loading time are not billable inference usage. Actual provider adapters, timeout/scaling thresholds, VRAM requirements, real benchmark and warm capacity economics remain deferred.

## 8. Hybrid media and model storage

Media objects private by default; metadata/ownership/quota/retention recorded in PostgreSQL. Use signed expiring access after authorization, object-specific worker permissions, upload type/size and security scanning, image/video previews, controlled multipart upload where appropriate. No model training without explicit opt-in. Cleanup must protect active authorized job dependencies and reconcile incomplete uploads.

| Media type | Approved policy |
|---|---|
| Free promotional generated media | 24 hours from successful completion |
| Free account eligible paid-credit output | Initially seven days, configurable subject to validation |
| Paid plan content | Applicable plan retention/quota and downgrade/grace policy |
| Temporary reference | Delete 24h after terminal job unless explicitly saved or required by another active authorized job |
| Saved reference / project media | Saved explicitly, counts toward applicable quota and retention |
| Abandoned upload / worker temp | Separate configurable cleanup policy |
| Financial records/history | Separate from media expiry; subject to lawful account deletion/retention rules |

Capture retention policy at job acceptance; do not silently shorten it. Generated expiry starts on successful completion. Users can download authorized outputs while available; manual deletion and verified account deletion follow PRD.

Model registry tracks identity/version, capabilities, exact workflow and inference adapter, compatible resources, format/parameters, license evidence and commercial approval, benchmark, checksum/source/artifact location, access restrictions and pricing/flag. Central approved model artifacts may be cached on worker persistent SSD/volume; verify version/checksum before inference. Reuse loaded VRAM only while process/worker state allows; retransfer missing weights on ephemeral machines. Never assume persistence across worker shutdown. Cloud object and GPU providers remain candidates; exact models, licenses, sizes, cache quotas and transfer costs pending.

## 9. Identity, authorization and security

Use established libraries, Argon2id password hashing, email registration/verification/reset, short-lived JWT access, rotating refresh, secure HttpOnly cookies for browser sessions with appropriate CSRF and cookie controls, server-side revocation, logout/device session management and suspicious login checks. Admin MFA mandatory. Google Sign-In is proposed, not mandatory MVP; OAuth/OIDC adapters, passkeys and enterprise SSO expansion-ready only. Token lifetimes and detailed permission matrix/endpoint contracts are Phase 2.

Use seven predefined PRD system roles: Guest, Registered User, Support Agent, Content Moderator, Finance Admin, Technical Admin, Super Admin. Multi-role staff and least privilege; subscription entitlement distinct from security role. User resource ownership is mandatory; team/workspace-owner/member permission design is future-ready, full collaborative teams outside MVP. Enforce authorization on every API and media access, no cross-account data leakage. Independent moderation of prompts/references and output, human review for serious sanctions and appeals, audited financial adjustments. Verified account deletion uses one 30-day deactivation/recovery period with automatic irreversible cleanup at expiry (D-086 amends D-045; no immediate self-service mode). Stop renewals, revoke sessions, block new generation, settle jobs and authorized exceptions; preserve credit expiry/media retention policy, remove eligible private data and retain only justified lawful records. Recovery must win before the deadline; after expiry it is forbidden. Physical cleanup may be asynchronous and must be verified.

TLS, encryption at rest appropriate to resources, rate limits, strict input/file validation, secret management, dependency scans, anti-injection/XSS/CSRF defense, security audit and recovery testing. No raw prompts/private media/auth tokens/card data in diagnostic logs by default. Necessary access to private data has justified narrow authorization and audit.

## 10. Modular financial engine

Use payment gateway adapters (Razorpay India candidate, additional providers later), hosted/tokenized checkout without storing raw card data, verified event processing and idempotent reconciliation. Pricing/subscription/credits/tax/invoice/refunds are independent modules but the core remains the one authoritative ledger writer. Multi-currency minor units and regional pricing/tax extensions; actual India and international tax/legal/accounting treatment subject to validation. Issued financial records preserve original identity and pricing versions.

Quote is a locked maximum charge with input/model/version/funding class/expiry and pricing provenance. Ledger is append-only (grant, purchase, reserve, settle, release, refund/restore, expire, adjustment, reversal conceptual operations); corrections use audited compensating entries rather than editing transaction history. Atomic operations, idempotency and concurrent overspend prevention. 1 credit = 1,000 integer units; no floating point money/credit arithmetic. Exact ledger schema, unique keys and settlement transitions in Phase 2.

| Policy | Rule |
|---|---|
| Funding classes | Subscription + purchased can mix; free/promotional cannot mix with paid. Campaign compatibility explicit; compensation keeps source class and eligibility |
| Allocation | Eligible earliest-expiry selection; subscription before purchased within paid selection; no silent paid deduction |
| Success | Consume authorized quoted credits |
| Pre-inference cancellation | No generation charge; unexpired/non-expiring unused reservations released, expired unused allocations lapse if voluntary cancellation after expiry |
| Active cancellation | Verified proportional usage rounded down and capped at quote; provisioning/loading excluded; disable active cancellation until reliable metering validated |
| System failure | Full applicable restoration, valid allocations restored in original class; exact expired lost credits restored for seven days from restoration; purchased credits retain non-expiry subject to legal validation |
| Internal retry | No additional customer charge |
| Subscription transition | Verified immediate prorated upgrade; scheduled downgrade/cancellation at period end; configurable annual allocation cycle; purchased unaffected |
| Refunds/chargebacks | D-083: no voluntary monetary refunds for unused purchased credits/change of mind; authorized payment/error/service and mandatory exceptions only. Transaction-level freeze/deficit tracking and risk restrictions, no unrelated confiscation; legal rights prevail |

No reissue of refunded credits and no untracked balance modification. Quote, payment, provider webhook, job and ledger identifiers support reconciliation. Finance dashboards and adjustments permission/audit controlled.

## 11. Deployment and environments

| Environment | Purpose | Worker/payment mode |
|---|---|---|
| Local | Development with Docker Compose, local PostgreSQL/Redis/S3-compatible storage | Mock and payment sandbox |
| CI | Automated checks, contract and integration tests | Mock/test |
| Preview | Design review | Mock/test |
| Staging | Integration / approved beta testing | Mock; real only explicitly authorized |
| Production | Validated commercial operation | Approved hosted inference APIs initially; GPU routes and live payments only after separate gates |

Independent container builds, environment configuration, secrets outside Git, health checks, migration/backup/rollback plan. Candidate web hosting Netlify; API Railway/Render or self-hosted; managed or local PostgreSQL/Redis; S3-compatible storage (R2, S3, Backblaze B2 and compatible self-hosted options are candidates). Provider/region/cost and free-tier availability not finalized or guaranteed. Use Docker Compose first; Kubernetes only when justified. No paid resources, hosted API spend, GPU reservation, live payment activation or license purchase without owner authorization. Development may simulate failures and unavailable capacity.

Branch workflow: feature/phase → PR to develop → approved promotion to main. Run lint, type checks, tests, build and contract/security checks as applicable; report actual evidence and limitations. Production deployment is a separate explicit gate, never implied by merging documentation. Update PROJECT_CONTEXT and PHASES after every approved completed task.

## 12. Progressive observability and recovery

Start with structured logs and correlation IDs across request, job, attempt, provider event, credit settlement and storage. OpenTelemetry-compatible instrumentation; tool candidates Prometheus, Grafana, Loki, Alertmanager, Sentry/equivalent and DCGM/NVML subject to actual environment compatibility. Monitor API/error/DB health, worker/VRAM/GPU health and utilization, queue age, cold-start/model load/generation durations, retries and failure rates, verified GPU and storage cost, financial reconciliation/chargebacks, security and moderation risk, backups/restore. Protect logs from unnecessary private data. Configure alerts and budget/availability guards; isolate affected operations on financial inconsistency, pause unsafe dispatch, recover stale leases, alert on backup failure and audit interventions.

| Engineering target (PRD §30) | Proposed production goal |
|---|---:|
| LCP p75 | ≤ 2.5s |
| INP p75 | ≤ 200ms |
| CLS p75 | ≤ 0.1 |
| Standard read API p95 | ≤ 300ms |
| Standard write API p95 | ≤ 500ms |
| Job submission acknowledgement | ≤ 1s |
| Credit settlement / status propagation | ≤ 2s each |
| Monthly platform availability | 99.9% |
| RPO | 15 minutes |
| RTO | 4 hours |
| Duplicate financial settlements / unauthorized cross-account exposure | Zero tolerated |

External payment processing, media transfer and inference latency excluded from standard API latency where applicable. Minimum daily encrypted backups, point-in-time recovery, regular recovery testing, backup separation/access control and documented restore/reconciliation/rollback procedures. Recover durable PostgreSQL records and object metadata/bytes as applicable, then reconstruct dispatch and reconcile provider/job/credit events before resuming. Targets are not measured results or guarantees; chosen infrastructure and tests must establish feasibility.

## 13. PRD consistency and deferred work

- Phase 1 was approved against PRD v1.0. Scoped Phase 2 policy amendments are consolidated in PRD v1.3; consolidated Phase 2 review was approved on 2026-12-30; no structural architecture or MVP scope change. Approved scope: 37 requirements; full collaborative teams, public developer API, enterprise SSO, audio and editing are not MVP requirements. Optional Google login is not mandatory.
- Exact dependency resolution/compatible installation, deployment regions, providers/costs, and queue implementation tests remain deferred to the relevant build/validation phases; baseline approved, not operationally validated.
- Phase 2: database schema/constraints/migrations design, versioned OpenAPI and job/event contracts, RBAC permissions, state transitions, idempotency/error standards, allocation/proration/rounding and reconciliation, reservation/cancellation/restore/cleanup and account lifecycle edge cases.
- Phases 3–11: approved design, scaffolding/build, mock integration, security, financial concurrency, recovery and contract tests. No paid infrastructure unless explicitly approved.
- Phases 12–14: hosted API license and data-use verification, quality/speed/cost benchmarks, API integration and capacity tests, storage quota economics, monetization, payment sandbox/live gates, tax/legal verification and performance validation. The proposed additive schema/contract successor must be approved before implementation.
- Phase 15: API-first phased release gates, final branding/domain/legal readiness, production security/monitoring/recovery tests and owner launch approval. Image-only launch permitted if video isn't validated. Phases 16–17: separately approved rented GPU benchmarking/hybrid execution and owned GPU infrastructure/optimization.

## 14. Phase 1 approval and acceptance

- [x] D-046–D-056 individually approved (11/11).
- [x] Architecture, component/data-flow and trust boundaries documented.
- [x] Technology baseline, environment/deployment and security/finance/recovery design documented.
- [x] PRD consistency reviewed; scope clarifications and deferred validations recorded.
- [x] Consolidated System Architecture v1.0 approved by owner on 2026-12-29.
- [x] Individual ADRs and project governance documentation prepared for approved integration.

Phase 1 is design/documentation only. No application, schema, API contract, infrastructure deployment or operational compatibility tests are represented as complete. Phase closure is tracked in [PHASES.md](PHASES.md); subsequent work requires approved phase scope. No paid provisioning authorized.

## Phase 2 contract refinement (approved)
D-057 organization-first ownership places all MVP customers in a single-member personal organization; full team functionality remains deferred. D-058 UUIDv7, D-059 scoped permissions, D-070 job/attempt separation, D-072 versioned hybrid communications and D-075 contract-first modular schemas are documented in [Phase 2 decisions](docs/decisions/PHASE-2.md) and [contracts](contracts/README.md). PRD v1.3 incorporates D-076–D-090 policy refinements. No structural deployment change or production activation. Consolidated owner approval received 2026-12-30.


### Owner-approved Phase 2 technical refinements
The five contract-level corrections were approved on 30 December 2026. Browser cookie JWT/refresh with session-bound CSRF (same-origin proxy if separately hosted) is the MVP client transport; internal service bearer auth remains isolated. Fenced durable attempt-output assignments, downgrade storage previews, domain-owned immutable publication metadata, GPU budget-policy provenance and financial/identity checks are specified in [Phase 2 lifecycle invariants](docs/database/LIFECYCLES.md). No architecture boundary, product scope or billing policy change; public developer/API-token issuance remains deferred. The approved v1.0.0 baseline governs implementation and future contract changes.

## D-101 — Preference intelligence (additive architecture)

Independent learning domain in the modular monolith, separate from diagnostics, billing, moderation and worker APIs. Authoritative PostgreSQL stores consent epochs, verified execution-route rights, eligible job references, explicit/implicit preference events and prompt revision links. Reference operational lineage without duplicating customer content. Server-side consent/eligibility checks and scheduled purge are required; feature flag default OFF. No model training, dataset export, extra public token endpoints or worker DB access. [Decision](docs/decisions/D-101-consent-based-preference-learning.md) · [Lifecycle](docs/database/LEARNING.md) · [API successor](contracts/README.md). Original architecture and immutable migration remain intact.

## D-102 — API-first execution and hybrid evolution

The shared core accepts a quoted, authorized job, reserves credits and storage, persists an attempt and dispatches through a provider-neutral execution route. A hosted adapter submits, polls or consumes verified callbacks, reconciles ambiguous submissions and imports results into private storage for validation/moderation and core-controlled publication/settlement. Do not impersonate a GPU worker or use GPU cold-start/provisioning statuses for opaque API queues; unknown progress remains unknown. Model capabilities, route and pricing are versioned, with independent vendor spend reservations/reconciliation and customer credit accounting. No silent model substitution or double submission after timeout; stop dispatch when caps, provider rights or availability fail. API provider secrets, task references and remote media URLs remain internal. Provider licensing, customer asset retention, processing regions, transfer and learning rights require explicit verification; D-101 remains OFF by default. See [technical impact review](docs/database/API-FIRST-IMPACT.md) for precise prospective data/contract changes. This is an approved strategy, not approval of an unreviewed DDL or API successor. Existing v1.0.0 and v1.1.0 remain frozen, no vendor activated.

## D-103 — Multilingual prompt assistance (approved 2027-01-01)

Core-owned independent quota and cost admission, durable async task with scoped status polling, versioned model-aware prompt templates, validated structured output, server-only LLM adapter. No GPU requirement, generation job, automatic credit debit or client secrets. Do not send media, hidden account data or tools; treat text as untrusted, moderate input/output, reconcile uncertain upstream requests. Admin policy uses existing technical.flags.manage + MFA; feature flag default OFF; separate verified spend caps and approved provider route. User reviews and applies suggestions to existing quote/submit. Short-lived private content; D-101 optional lineage requires consent, both route rights and reviewed purge; no automatic preference capture or training. [Decision](docs/decisions/D-103-multilingual-prompt-assistant.md) · [database design](docs/database/PROMPT-ASSISTANT.md) · [API successor](contracts/README.md). Auth/entitlements prerequisites Phases 6–7; actual service/test adapter/UI Phase 9, admin Phase 10, security Phase 11, provider benchmark/activation Phases 12–13 only with separate spend approval.

## D-104 — Verification-first registration (approved 2027-01-01)

Registration requests use an additive unauthenticated endpoint guarded by trusted Origin and rate limits. Atomically create pending identity, personal organization and hashed verification challenge for an eligible new account; duplicate emails receive the same 202 acknowledgement without mutation. Deliver via a server-owned adapter after commit, with bounded safe retry. Existing verification/resend and sign-in remain separate; only verified active identities may initiate a session or the applicable MFA challenge. No tokens, cookies, or account identifiers in registration acknowledgement. The incompatible legacy register operation stays frozen and inactive; no new tables or business feature count. Runtime gated on grants, Origin/CSRF, delivery and end-to-end security tests. [Decision](docs/decisions/D-104-verification-first-registration.md).
