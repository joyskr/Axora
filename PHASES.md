# Axora — Phase Checklist

**Legend:** [x] approved/completed deliverable · [ ] pending. Check a phase only when acceptance criteria and tests are verified. Phases 0 and 1 are complete (approved planning/design deliverables); [PRD v1.0](PRD.md) and [Architecture v1.0](ARCHITECTURE.md) approved by the owner on 2026-12-29. Phase 2 is owner-approved with frozen API v1.0.0 and local regression validation; this closure revision is promoted only after successful CI and approved PR integration. Phase 3 design and owner review complete; PR #7 merged into develop and PR #8 merged into main. Phase 4 — Frontend Development is in progress on its feature branch. Phases 5–15 remain pending.

## Phase 0 — Product discovery (COMPLETE)
- [x] Brand, audience, positioning and image/video-ready scope agreed.
- [x] MVP, roles, UX, monetization, credit validity and cancellation decisions captured.
- [x] Model strategy, hybrid GPU scheduling, moderation, licensing, visual direction and staged launch approved.
- [x] Additional decisions D-026–D-039 captured (branding deferred).
- [x] D-040–D-045 credit isolation, upload retention, expiry restoration, subscription transitions, refunds/chargebacks and account deletion approved.
- [x] Consolidated PRD v1.0 reviewed and approved by project owner.
- [x] PRD.md, PROJECT_CONTEXT.md and AGENTS.md reconciled; outstanding validations explicitly deferred in PRD §39.
- [x] Phase 0 signed off; Phase 1 subsequently approved and complete.

## Phase 1 — System architecture (COMPLETE)
- [x] [D-046 — Modular monolith + independent AI services](docs/decisions/D-046-modular-monolith.md).
- [x] [D-047 — Modular monorepo](docs/decisions/D-047-modular-monorepo.md).
- [x] [D-048 — Stable baseline + controlled upgrades](docs/decisions/D-048-dependency-strategy.md).
- [x] [D-049 — Modular PostgreSQL database](docs/decisions/D-049-modular-postgresql.md).
- [x] [D-050 — Hybrid durable job and event architecture](docs/decisions/D-050-durable-job-events.md).
- [x] [D-051 — Intelligent hybrid GPU scheduler](docs/decisions/D-051-hybrid-gpu-scheduler.md).
- [x] [D-052 — Hybrid intelligent storage](docs/decisions/D-052-hybrid-storage.md).
- [x] [D-053 — Provider-independent hybrid authentication](docs/decisions/D-053-hybrid-auth.md).
- [x] [D-054 — Modular ledger-driven financial engine](docs/decisions/D-054-financial-engine.md).
- [x] [D-055 — Portable containerized hybrid deployment](docs/decisions/D-055-portable-deployment.md).
- [x] [D-056 — Progressive hybrid observability and disaster recovery](docs/decisions/D-056-observability-recovery.md).
- [x] Consolidated architecture diagrams, data flows, service boundaries and trust boundaries reviewed against PRD v1.0.
- [x] Architecture v1.0 individually and collectively approved by owner; governance documentation and decisions included in Phase 1 closure changes.
- [x] Documentation checks completed; runtime implementation, actual compatibility, deployment and commercial validation deferred.

## Phase 2 — Database & API contract (COMPLETE on approved integration)
- [x] [D-083 — No voluntary monetary refunds with mandatory exceptions](docs/decisions/D-083-no-voluntary-refunds.md) approved; PRD v1.1 and related docs aligned (included in Phase 2 closure).
- [x] [D-086 — Single 30-day deactivation and automatic permanent deletion lifecycle](docs/decisions/D-086-account-deletion.md) approved; PRD v1.2 and related docs aligned (included in Phase 2 closure).
- [x] [D-057–D-090](docs/decisions/PHASE-2.md) individually approved (34/34).
- [x] Review draft relational DDL, lifecycle documentation, OpenAPI, event/job contracts, permission and traceability maps prepared; offline structural checks passed.
- [x] Independent bundled OpenAPI validation and PostgreSQL 17.12 DDL/representative constraint testing passed ([CI run](https://github.com/joyskr/Axora/actions/runs/52747215445)); reserved index identifier corrected.
- [x] All five [contract-level review findings](docs/database/REVIEW.md) approved by owner and implemented in corrected review candidate 0.2.0.
- [x] Corrected candidate independently retested (104 tables, 134 operations, 162 schemas, expanded SQL constraint and contract tests): [CI success](https://github.com/joyskr/Axora/actions/runs/52769169332).
- [x] First API v1.0.0 compatibility baseline frozen; four local regression test methods passed; subsequent changes require approval and compatibility review.
- [x] Consolidated Phase 2 owner sign-off and branch promotion authorized on 2026-12-30; CI and successful integration required before merger of this closure revision. Application-service tests deferred until implementation.

## Phase 3 — UI/UX Design (COMPLETE)
- [x] [D-091 — Adaptive Futuristic Hybrid](docs/decisions/D-091-adaptive-futuristic-hybrid.md) approved by owner.
- [x] [Complete navigable UI review prototype](design/phase-3/README.md) implemented on the Phase 3 feature branch: 32 routes; initial desktop and narrow-viewport interaction review completed.
- [x] Netlify static preview configuration prepared (feature branch only; noindex).
- [x] [Netlify hosted preview](https://axora-ui-preview.netlify.app/) deployed and key live interactions verified from UI snapshot `cd847a3`; manual deployment, no Git CD.
- [x] Owner-requested preview/full-quality/source-video-upscale UI refinement implemented and local desktop/narrow-screen browser tested; real inference and commercial values remain deferred.
- [x] Refined video UI manually redeployed to [same Netlify preview](https://axora-ui-preview.netlify.app/#/studio/video) (`6b3553ed622644f714c9c61d`, source `d7664ac`); preview-to-upscale and quote checked live.
- [x] Owner consolidated review approved on 2026-12-31, following the D-091–D-100 design decisions and prototype refinements.
- [x] D-091 visual preview and later D-092–D-100 refinements accepted in consolidated owner approval.
- [x] [D-092 — Adaptive Cyber Hybrid Color Palette & Theme System](docs/decisions/D-092-adaptive-cyber-hybrid-palette.md) approved; current palette matches the deployed prototype.
- [x] [D-093 — Adaptive Hybrid Typography & Component Styling](docs/decisions/D-093-adaptive-hybrid-typography-components.md) approved; existing CSS verified (font packaging/full accessibility testing pending).
- [x] [D-094 — Adaptive Hybrid Navigation & Responsive Layout](docs/decisions/D-094-adaptive-hybrid-navigation-responsive-layout.md) approved; existing prototype direction verified (full responsive/accessibility audit pending).
- [x] [D-095 — Cinematic Product Hybrid Public Website](docs/decisions/D-095-cinematic-product-hybrid-public-website.md) approved; current public routes reviewed in source (verified commercial assets/copy and full UI QA pending).
- [x] [D-096 — Adaptive Dual-Mode Creative Studio](docs/decisions/D-096-adaptive-dual-mode-creative-studio.md) approved; studio direction and three video workflows verified in existing source (actual inference and complete interaction/accessibility QA pending).
- [x] [D-097 — Hybrid Project & Media Workspace](docs/decisions/D-097-hybrid-project-media-workspace.md) approved; current mock library flows refined with funding-specific expiry, corrected retention copy and source image upscale (real storage/access enforcement pending).
- [x] [D-098 — Modular Account & Billing Dashboard](docs/decisions/D-098-modular-account-billing-dashboard.md) approved; modular billing and settings refinements implemented in mock-only prototype (production integration and full UI QA pending).
- [x] [D-099 — Modular Operations Dashboard](docs/decisions/D-099-modular-operations-dashboard.md) approved; existing admin modules enhanced with access/security, deletion lifecycle and session-local review audit. 34 desktop/mobile routes and focused mock interactions passed; same Netlify preview redeployed.
- [x] [D-100 — Comprehensive UI Validation, Accessibility & Developer Handoff](docs/decisions/D-100-ui-validation-accessibility-handoff.md) approved; design-level responsive, automated accessibility and keyboard verification plus frozen-contract mapping completed; [developer handoff](design/phase-3/HANDOFF.md). 340 reflow checks, 136 axe scans, six interactive-state scans, 34 desktop/mobile smoke routes, regression/compatibility checks passed; final small copy/shadow focused replay passed. Actual cross-browser/physical device, human assistive-technology and production accessibility verification deferred to implementation QA (not certified).
- [x] Consolidated design approval granted 2026-12-31; promotion via feature → develop → main authorized. Completed via [PR #7](https://github.com/joyskr/Axora/pull/7) and [PR #8](https://github.com/joyskr/Axora/pull/8); main merge `44f3fa9c8a55de57c1a4fa1737e1effa92471d8f`.

## Phase 4 — Frontend Development (IN PROGRESS)
- [x] Scaffold approved React 19 / TypeScript / Vite 8 / Tailwind CSS 4 web application under `apps/web`; lock dependencies and validate build/lint/types/tests.
- [x] Initial responsive design-system and public/workspace/admin shells; 34 route destinations and dark/light/system theme, preserving Phase 3 prototype separately. Feature implementation and full accessibility review remain pending.
- [x] Initial contract-generated browser types, schema-valid fixture adapter and mock-only workspace demo integration; authenticated scope/CSRF/error simulation under frozen API v1.0.0. 126 typed browser operations, 148 schemas, 144 reusable validators, 19 implemented fixture operations; remaining operation-specific fixtures and workflows are pending the feature milestone.
- [x] Initial Image Studio and image upscale route with Simple/Advanced controls, synthetic source/reference catalog, contract-based quote/submit/poll/cancel, isolated mock credit reservation/settlement, output previews and responsive workflow checks. Full source upload/signed media persistence, production capabilities and actual image processing remain pending. Project/history subsequently integrated in shared workspace milestone.
- [x] Initial Video Studio mock workflow: low-resolution preview, direct full quality, text/image/video-to-video, frame/camera controls, independent quotes, shared job/credit lifecycle and gated source-based upscale review. Actual inference, dedicated upscale contract and source upload/persistence remain pending.
- [x] Initial shared in-memory workspace with project CRUD/asset association, automatic library publication, favorites, media search/filter/source reuse, history, prompt presets and overview counts; cross-route demo state, retention and credit reuse tested. Real upload/download, physical deletion, durable persistence, pagination and production storage policy enforcement remain pending.
- [x] Initial account/billing mock dashboard: profile/preferences, session and 30-day deletion impact preview, plan/credit pack catalog, allocation ledger and job-linked history, subscription quotes/scheduled change acceptance/cancel, pending order/checkout and attempt history. No verified payment, issued invoice, actual entitlement/deletion activation or durable accounting; remaining backend and signed file transfers deferred.
- [x] Admin Dashboard: 15 isolated synthetic operation screens, scoped preview reads and staged fictional actions, audit and protected boundaries.
- [x] Public website: seven D-095 routes, truthful pricing/help/policy and synthetic sign-in/registration previews.
- [x] Media transfer/cleanup UI: four frozen mock operations, metadata-only transfer, retention, shared quota and dependency-protected asynchronous cleanup.
- [x] Performance optimization: nine lazy validator modules, lazy public/workspace routes, bundle budgets, and reduced background refresh. All 144 validation roots retained; 62 unit tests, cold-route payload checks and full local Chromium workflow regressions passed.
- [ ] Final accessibility, QA and consolidated review preview; owner approval before promotion.
- [ ] Real inference, payment, auth and GPU services remain deferred; source video upscale explicitly gated pending approved capability/contract representation.

## Development phases

**Approved implementation sequence (2027-01-01):** freeze Phase 4 mock business behavior after frontend QA. Develop actual backend services and progressively integrate frontend modules against frozen API v1.0.0 during Phases 5–10. Simulate only external dependencies as necessary and use test doubles in tests; do not build a second mock business API. Real GPU/model and paid provider deployment remain separately gated.
- [x] **Phase 1 — System architecture:** architecture, trust boundaries, data flows, cloud-neutral scheduler and interfaces approved.
- [x] **Phase 2 — Database & API contract:** schema, versioned OpenAPI spec, credit ledger/job state machine and compatibility tests approved.
- [x] **Phase 3 — UI/UX:** cyber-blue adaptive responsive designs and owner sign-off.
- [ ] **Phase 4 — Frontend:** landing, studios, hybrid workspace, dashboard; mock-integrated.
- [ ] **Phase 5 — Backend:** Actual API, services, PostgreSQL persistence, storage and validation; progressively integrate ready frontend modules.
- [ ] **Phase 6 — Auth & RBAC:** Actual sessions, MFA, granular permissions and audit logs; integrate and test frontend authentication/authorization.
- [ ] **Phase 7 — Billing & credits:** Actual subscriptions, atomic credit ledger, idempotency and frontend integration; payment sandbox/webhooks tested.
- [ ] **Phase 8 — GPU scheduler & queue:** Actual scheduling, queue and provider adapters; budgets, cold-start, recovery and simulated external scaling tested.
- [ ] **Phase 9 — Mock inference:** Actual backend end-to-end image/video job lifecycle, progress, cancellation and credit restoration; simulated inference worker and test media, frontend integration.
- [ ] **Phase 10 — Admin & analytics:** Actual admin services and frontend integration: moderation, users, model flags, workers, usage and financial reporting.
- [ ] **Phase 11 — Security & integrated testing:** auth, storage, abuse limits, concurrency, recovery and CI.
- [ ] **Phase 12 — Model benchmarking:** quality, licenses, VRAM, speed and unit economics verified.
- [ ] **Phase 13 — Real GPU integration:** approved cloud provisioning, ComfyUI/engine adapters, production job trials.
- [ ] **Phase 14 — Performance & pricing:** load testing, costs, subscription limits, margins and launch readiness.
- [ ] **Phase 15 — Controlled launch:** internal alpha, invite beta, limited public beta, commercial release and region expansion gates.

## Completion log
| Date | Phase/task | Evidence | Notes |
|---|---|---|---|
| 2026-12-29 | Phase 0 product decisions | Owner approvals in planning conversation | Initial foundation documentation | 
| 2026-12-29 | Phase 0 closure | [PRD v1.0 §38–42](PRD.md#38-approved-decision-register); owner approval in planning conversation | All 37 feature requirements and 42 sections reconciled; documentation-only change; runtime tests not applicable; later validations deferred |

| 2026-12-29 | Phase 1 architecture approval and closure | [Architecture v1.0](ARCHITECTURE.md), linked D-046–D-056 ADRs, owner sign-off in planning conversation; feature/phase-1-architecture | 11/11 decisions approved; PRD preserved; design/documentation review and link checks only; runtime and provider validation deferred; next Phase 2 |

| 2026-12-30 | D-083 scoped policy amendment | [PRD v1.1 §22](PRD.md#22-payment-refunds-and-chargebacks--d-044-amended-by-d-083), [ADR D-083](docs/decisions/D-083-no-voluntary-refunds.md); owner approval in planning conversation | Supersedes voluntary unused-credit refund eligibility in D-044; preserves mandatory exceptions, chargebacks and generation credit restoration. Phase 2 not closed. |

| 2026-12-30 | D-086 scoped policy amendment | [PRD v1.2 §26](PRD.md#26-account-deletion-and-recovery--d-045-amended-by-d-086), [ADR D-086](docs/decisions/D-086-account-deletion.md); owner approval in planning conversation | Supersedes immediate self-service deletion under D-045; single verified 30-day recovery period, automatic permanent cleanup thereafter. Phase 2 not closed. |

| 2026-12-30 | Phase 2 review draft | [D-057–D-090](docs/decisions/PHASE-2.md), [contracts](contracts/README.md), [schema](docs/database/schema.sql) | Individually approved decisions and draft specs; static checks passed; full validation/owner sign-off pending. Not phase closure. |

| 2026-12-30 | Phase 2 independent validation | [CI run 52747215445](https://github.com/joyskr/Axora/actions/runs/52747215445), [review findings](docs/database/REVIEW.md) | PostgreSQL 17.12 DDL + constraint tests and external OpenAPI validator passed. Review corrections pending approval; phase remains open. |

| 2026-12-30 | Phase 2 five approved technical corrections | [Final review](docs/database/REVIEW.md), [corrected CI success](https://github.com/joyskr/Axora/actions/runs/52769169332) | Auth/CSRF, per-output retry, downgrade quota, version publication and relational hardening implemented in design; reviewed DDL and spec passed. Consolidated sign-off pending. |

| 2026-12-30 | Phase 2 final approval / v1.0.0 freeze | [Approved baseline](contracts/README.md), [review](docs/database/REVIEW.md), owner sign-off and promotion PRs | 34/34 decisions, 5/5 corrections, 4 local compatibility test methods passed; closure revision requires green CI before approved feature → develop → main merge. Design only; next Phase 3, not started. |

| 2026-12-30 | D-091 design direction | [Approved decision](docs/decisions/D-091-adaptive-futuristic-hybrid.md), [prototype validation](design/phase-3/README.md) | Direction approved; initial mock-only design foundation and desktop smoke checks complete. Visual review and remaining design decisions pending. |

| 2026-12-30 | Phase 3 complete UI review prototype | [Design preview and validation](design/phase-3/README.md) | Owner requested full UI before design decisions are finalized, Netlify review and no main integration. 32 routes with local mock interactions; initial browser checks completed; comprehensive tests and owner approval pending. |

| 2026-12-30 | Phase 3 Netlify preview | [Live UI](https://axora-ui-preview.netlify.app/) · [source snapshot](https://github.com/joyskr/Axora/commit/cd847a35c328ae5cdf0a2c57d8497c12ac3cb0b9) | Dedicated project, published Netlify deploy `6b354c0f40d87e6ab303526f`; verified UI asset hashes before manual upload; live landing, theme, advanced controls, mock completion and admin checked. Git continuous deployment remains unlinked; no approval or phase closure. |

| 2026-12-30 | Phase 3 video preview and upscale refinement | [Live Video Studio](https://axora-ui-preview.netlify.app/#/studio/video) · [UI source](https://github.com/joyskr/Axora/commit/d7664ac774c77cd489b3ace58af1bcc0823c9b04) | Three modes, source lineage, illustrative incremental quotes and Media Library actions. Desktop/narrow-screen browser smoke; live deploy `6b3553ed622644f714c9c61d` confirmed. Frozen API compatibility passed; no real video processing. |

| 2026-12-30 | D-092 palette approval | [D-092](docs/decisions/D-092-adaptive-cyber-hybrid-palette.md) · [live preview](https://axora-ui-preview.netlify.app/) | Existing core tokens verified against stylesheet; dark/light/system retained. Documentation-only, no redeploy; complete accessibility audit and remaining design decisions pending. |

| 2026-12-31 | D-093 typography and component approval | [D-093](docs/decisions/D-093-adaptive-hybrid-typography-components.md) · [current UI](https://axora-ui-preview.netlify.app/) | Existing stylesheet static verification; documentation only. Inter is preferred but is not bundled; complete accessibility and packaged font validation remain pending. |

| 2026-12-31 | D-094 navigation and responsive layout approval | [D-094 — Adaptive Hybrid Navigation & Responsive Layout](docs/decisions/D-094-adaptive-hybrid-navigation-responsive-layout.md) · [current UI](https://axora-ui-preview.netlify.app/) | Static source verification of existing responsive layout; docs only, no redeploy. Full responsive and accessibility audit remains pending. |

| 2026-12-31 | D-095 public website design approval | [D-095 — Cinematic Product Hybrid Public Website](docs/decisions/D-095-cinematic-product-hybrid-public-website.md) · [current UI](https://axora-ui-preview.netlify.app/) | Existing landing, tools, pricing, help, auth/policy preview verified in source; documentation only, no redeploy. Real showcase output, commercial details, final legal copy and complete QA pending. |

| 2026-12-31 | D-096 creative studio design approval | [D-096 — Adaptive Dual-Mode Creative Studio](docs/decisions/D-096-adaptive-dual-mode-creative-studio.md) · [current Video Studio](https://axora-ui-preview.netlify.app/#/studio/video) | Existing Simple/Advanced, quote, mock job and source-based upscale controls verified in source; docs only. Real inference/model capabilities/temporal quality and full QA pending. |

| 2026-12-31 | D-097 project/media workspace approval | [D-097 — Hybrid Project & Media Workspace](docs/decisions/D-097-hybrid-project-media-workspace.md) · [current library](https://axora-ui-preview.netlify.app/#/library) | Static verification of optional project, library, favorites, filters, history, presets and reuse actions. Existing general 24h copy needs promotional/paid-credit distinction; per-asset expiry UI and actual storage/retention enforcement pending. Docs only; no new deploy. |

| 2026-12-31 | D-098 account/billing design approval and D-097 refinements | [D-098 — Modular Account & Billing Dashboard](docs/decisions/D-098-modular-account-billing-dashboard.md) · [UI source](https://github.com/joyskr/Axora/commit/6f429a23f6752f9a076bc8651438353a3a813f2c) | D-091–D-097 source-level design audit; mock overview, renewal/credit expiry, usage, sample PDF, retention and image source actions updated. JS syntax, Node mock logic, parsed PDF and 32 desktop / 32 mobile route checks, video and account/workspace tests passed; mobile layout visually corrected and retested. Published Netlify deploy `6b35c6bde66aef38584a1e17`; live source hashes match. Full accessibility/production checks pending. |

| 2026-12-31 | D-099 admin dashboard approval and UI refinements | [D-099](docs/decisions/D-099-modular-operations-dashboard.md) · [UI source](https://github.com/joyskr/Axora/commit/252b88cb7f83cb995f94e3377323db9c4829469b) · [live admin](https://axora-ui-preview.netlify.app/#/admin) | 15 admin / 34 total routes, scoped mock review, deletion, finalization, audit and responsive filter. 34 desktop + 34 mobile route checks, focused admin, account/video regressions and static checks passed; Netlify deploy `6b35cdbae2484a9f3f25c382` current, live JS/CSS hashes match. Full QA and owner consolidated review pending. |

| 2026-12-31 | D-100 validation and handoff | [D-100](docs/decisions/D-100-ui-validation-accessibility-handoff.md) · [handoff](design/phase-3/HANDOFF.md) · [source](https://github.com/joyskr/Axora/commit/b463d23028692eca1897e369022c1967096b1065) | Responsive/keyboard/copy and contract-state corrections; 340 reflow checks, 136 axe scans (0 detected violations), 6 interactive scans, 34 desktop/mobile smoke and regression; 126 browser operation IDs mapped; frozen baseline and 4 compatibility tests unchanged/passed. Netlify `6b362851fa2d005b0574a6f8` current, live hashes verified. Video upscale remains design-only pending model/contract approval. Consolidated owner sign-off pending. |

| 2026-12-31 | Phase 3 consolidated approval / closure | [Handoff](design/phase-3/HANDOFF.md), [D-100 review](docs/decisions/D-100-ui-validation-accessibility-handoff.md), [approved preview](https://axora-ui-preview.netlify.app/); owner approval in planning conversation | 10/10 decisions, D-100 responsive/accessibility and mock interaction evidence; static and frozen contract recheck. Approved design-only closure upon PR integration; actual browser/device, live service and video-upscale gate deferred. Phase 4 authorized. |

Update this log and both project docs **after each approved completed task**; never tick unfinished or mock-only production milestones.

| 2026-12-31 | Phase 3 approved integration | [PR #7](https://github.com/joyskr/Axora/pull/7), [PR #8](https://github.com/joyskr/Axora/pull/8) | Owner explicitly approved main promotion; main merge `44f3fa9c8a55de57c1a4fa1737e1effa92471d8f`. Existing Netlify design preview unchanged. |
| 2026-12-31 | Phase 4 frontend foundation | [apps/web](apps/web/README.md), feature/phase-4-frontend | Node 24.24.0, locked dependencies; lint, TypeScript, four unit tests, production build and npm audit (0 vulnerabilities) passed locally. Chromium: 34 routes at 1440/390/320px (102 checks), keyboard drawer, theme persistence, direct navigation/404, no unexpected API requests. Contract-backed features, physical-device/cross-browser and full accessibility testing remain pending. |

| 2026-12-31 | Phase 4 contract/mock foundation | [apps/web](apps/web/README.md), [generator](apps/web/scripts/generate-contract.mjs), [client tests](apps/web/src/api/client.test.ts) | 126 typed browser operations, 148 reachable schemas, 144 deduplicated standalone validators; deterministic byte-identical regeneration; 19 mock operations. Lint/types/22 Vitest tests/build, zero reported npm audit vulnerabilities, frozen-contract structural checks and 4 compatibility tests pass; 102 Chromium route/reflow checks plus demo load/clear at 3 widths with strict local test CSP, no API/internal calls or sensitive persistence. No live auth or GPU integration. Lazy validation chunk still warns at ~970 kB minified/~68 kB gzip; partition in implementation QA. |

| 2026-12-31 | Phase 4 Image Studio mock milestone | [Studio](apps/web/src/features/studio/ImageStudio.tsx), [generation mock](apps/web/src/api/generation-mock.ts), [browser test](apps/web/tests/image_studio.py) | 24 implemented mock operations; quote/submit/status/cancel, text/image-to-image and source upscale fixture modes, paid bulk vs promo single, idempotency, allocation order, cancellation/failure restoration, finalization protection, sample media registry. Lint/types/build, 29 Vitest tests, frozen structural and 4 compatibility tests passed. Chromium 102 route/reflow checks and desktop/390px/320px focused studio workflows under strict local test CSP passed; no real API calls or sensitive browser persistence. No actual output processing, uploads, persistent projects or commercial estimates. Existing lazy validator size warning remains. |

| 2026-12-31 | Phase 4 Video Studio mock milestone | [Studio](apps/web/src/features/studio/ImageStudio.tsx), [video fixture tests](apps/web/src/api/video.test.ts), [browser test](apps/web/tests/video_studio.py) | 24 mock operations (no new endpoint); preview/full resolution/duration quotes, text/image/video-to-video, source/frame/camera controls, shared credit/job lifecycle, illustrative storyboard and disabled source-upscale review. Lint/types/build, 33 Vitest tests, frozen structural/semantic and four compatibility tests passed. Focused Video and Image Studio Chromium tests, 102 route/reflow regression checks passed under strict local CSP; desktop/mobile screenshots reviewed. No actual generation, upload, persistent jobs, commercial prices or GPU. Lazy validator size warning remains. |

| 2026-12-31 | Phase 4 shared projects/media workspace milestone | [Workspace screens](apps/web/src/features/workspace/WorkspacePages.tsx), [workspace test](apps/web/src/api/workspace.test.ts), [browser scenario](apps/web/tests/workspace.py) | 38 fixture operations; shared route-local SPA client/session, optional project at quote/submit, automatic library/project publication, idempotent association, unlink/delete project without deleting asset, media filters/favorites/expiry/source reuse, history and prompt preset CRUD. Lint/types/build, 37 Vitest tests, frozen structural/semantic and four compatibility tests passed. Focused workspace/Image/Video Studio Chromium and 102 route/reflow checks passed under strict local CSP; desktop/mobile screenshots reviewed. No new API, real uploads/downloads, deletion cleanup, production storage enforcement, durable persistence, or GPU. First 100 items in current workspace views; validator chunk warning remains. |

| 2026-12-31 | Phase 4 account & billing mock milestone | [Billing UI](apps/web/src/features/billing/BillingPage.tsx), [Account UI](apps/web/src/features/billing/AccountPage.tsx), [credit ledger](apps/web/src/api/credit-mock.ts), [billing tests](apps/web/src/api/billing.test.ts), [browser scenario](apps/web/tests/billing.py) | 55 fixture operations; shared allocation-ledger projection, job-linked movements, class-isolated reservation/expiry/restoration, sample plans and quote/renewal/storage controls, pending nonpayable checkout, synthetic account/deletion preview. Lint/types/build, 44 Vitest tests, four compatibility tests and frozen structural checks passed. Focused billing/workspace/image/video Chromium tests and 102 route/reflow checks passed under strict local CSP; desktop/mobile screenshots reviewed. No commercial prices, verified payment, invoice issuance/download, actual upgrade/downgrade execution, security or deletion, durable persistence or paid GPU. Existing validator size warning and full QA pending. |

| 2026-12-31 | Phase 4 Admin Dashboard mock milestone | [Admin UI](apps/web/src/features/admin/AdminPage.tsx), [permissions](apps/web/src/api/admin-permissions.ts), [admin tests](apps/web/src/api/admin.test.ts), [browser scenario](apps/web/tests/admin.py) | 15 routes; 52 frozen permission mappings, 21 read and seven staged fictional operations with isolated MFA/personas, reason/idempotency/audit, finalization and recovery protection; no real privileges, customer changes, GPU/financial actions or publication. Lint/types/build, 50 Vitest tests, frozen structural/semantic and four compatibility tests passed; 45 admin route/reflow checks, focused review/scope/draft workflows and 102 overall Chromium route/reflow checks passed under strict local CSP. Desktop/mobile screenshots reviewed; narrow-screen tables scroll locally. Validator chunk warning and full QA remain pending. |

| 2026-12-31 | Phase 4 public website milestone | [Public pages](apps/web/src/features/public/PublicPages.tsx), [content](apps/web/src/features/public/content.ts), [browser scenario](apps/web/tests/public.py) | Seven D-095 routes, cinematic landing, qualitative access comparison without unapproved rates, searchable help, policy summary, fixed synthetic sign-in through shared mock, non-registering signup preview, noindex. No new operation handler or public catalog endpoint. Lint/types/build, 53 Vitest tests, frozen structural/semantic and four compatibility tests passed; 42 public responsive/theme checks and focused workflows, 102 overall Chromium route/reflow checks under strict local CSP passed. Desktop/mobile screenshots reviewed. No real credentials, account creation, payment, terms acceptance or deployment. Validator chunk warning and full QA remain pending. |

| 2026-12-31 | Phase 4 media transfer & cleanup mock milestone | [Media registry](apps/web/src/api/media-mock.ts), [UI](apps/web/src/features/workspace/MediaTransfer.tsx), [unit tests](apps/web/src/api/media.test.ts), [browser scenario](apps/web/tests/media.py) | 59 customer fixture operations; synthetic grant/metadata transfer/quarantine/active, reservation and used-byte accounting, temporary references, one-time illustrative saved policy, 24h post-terminal dependency retention, scoped sample download, idempotent deletion and async cleanup with protected active references. Lint/types/build, 60 Vitest tests, frozen structural/semantic and four compatibility tests passed; focused media workflow, workspace/image/video/billing regressions and 102 overall Chromium route/reflow checks passed under strict local CSP; final media/smoke rerun passed. Desktop/mobile screenshots reviewed. No actual bytes, signed URLs, scan, cloud storage, scheduler or durable cleanup. Existing validator chunk warning and full QA remain pending. |

| 2027-01-01 | Phase 4 performance optimization and backend-first implementation sequence | [Web performance checks](apps/web/README.md), [cold-route tests](apps/web/tests/performance.py) | 62 Vitest tests, frozen contract checks and four compatibility tests; 102 route/viewport smoke checks, public/admin and all studio/workspace/billing/media workflows passed under strict local CSP. Cold raw JS loaded: landing 295→276 kB, workspace 1304→709 kB, Image Studio 1321→721 kB, billing 1319→764 kB, admin 1302→719 kB. Image Studio estimated gzip 175→140 kB. All JS chunks below 500 kB; 3,312 representative validator comparisons equivalent. Real network/device timing and final accessibility QA pending. Owner-approved actual backend integration sequence recorded; no contract changes or paid resources. |
