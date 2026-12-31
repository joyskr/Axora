# Axora web — Phase 4 frontend

This React application is **not the Phase 3 static prototype**. Phase 3 remains the independently hosted design reference (see [handoff](../../design/phase-3/HANDOFF.md)). This development build contains no real accounts, uploads, generation, pricing, payments or GPU provisioning. Admin routes are not security boundaries; real authorization belongs to future server implementation.

## Local development

Node.js 24 LTS; independently locked npm dependencies.

```sh
npm ci
npm run dev
npm run check
```

React 19, TypeScript 5.9, Vite 8, Tailwind 4, React Router and Vitest. BrowserRouter uses clean frontend routes; configure SPA rewrites on any future dedicated preview. The Phase 3 Netlify configuration is unchanged. Illustrative design images are bundled by Vite, not real generated results. Only theme preference is persisted locally.

## Frozen contract adapter

- `npm run generate:contract` verifies the frozen v1.0.0 bundle against its SHA-256 manifest and generates TypeScript request/response types, an operation allowlist and standalone JSON Schema 2020-12 validators. Generation is integrated into lint, typecheck, tests, dev and build. Generated files under `src/api/generated/` are deliberately not committed.
- 126 approved browser operations, 148 reachable schemas and 144 deduplicated standalone validators. Internal worker URLs and the payment webhook are excluded. TypeScript checks request types; runtime validation enforces conditionals, UUIDv7, schema shapes, exact HTTP statuses and structured error payloads. Browser numbers outside the safe integer range are rejected rather than silently rounded.
- `src/api/client.ts` uses operation IDs, not caller-defined URLs. `FixtureTransport` is in-memory only and implements the original 19 sample operations plus five shared generation-workflow operations: login, verifyMfa, refresh, logout, getAccount, getPreferences, setPreferences, listOrganizations, getOrganization, listModels, getModel, getCreditBalance, getStorageUsage, listGenerations, listProjects, listLibrary, listMedia, listFavorites, listPresets, quoteGeneration, submitGeneration, getGeneration, cancelGeneration and getMedia. Other operations explicitly reject as not implemented; no real payment or inference.
- Session controller models synthetic login/MFA, refresh rotation, signout, scope and CSRF binding. Credentials are synthetic fixtures; do not enter real account credentials. No browser tokens/cookies are stored and no HTTP calls are made. Real HttpOnly cookie issuance, Origin/CSRF enforcement, RBAC, admin MFA and revocation remain Phase 5/6 backend work; no frontend security guarantees.
- `/app` includes a deliberately labeled demo-data load/clear action for organization, balances, storage, model catalog and live demo workflow counts. It loads the shared mock client lazily. Image Studio, Image Upscale, Video Studio and workspace feature pages use the same in-memory adapter. Account/commerce/admin and other unfinished public surfaces remain placeholders.
- Verification: `npm run check`; for Chromium browser smoke run the built `npm run preview` and `CHROMIUM_PATH=/path/to/chromium python tests/smoke.py` (Python Playwright installed). Browser test injects a strict local test CSP without unsafe-eval; this is not a deployment security audit. The generated validation chunk is large (~970 kB minified, ~68 kB gzip), lazy-loaded on demo action; partition validators by feature before production performance sign-off.

## Image Studio milestone

- `/studio/image` and `/upscale` offer Simple/Advanced text-to-image, image variation and source image upscale workflows with synthetic capability data, fixture image sources/references, aspect ratio/resolution, parameters, separated promotional/paid funding and eligible paid output count.
- The quote, submission, status and cancellation requests use frozen v1.0.0 operation IDs. Quote expiry/change invalidation, idempotent submit/replay, one demo active job, class-isolated reservation, subscription-first paid mix, mock storage reservation/settlement, monotonic state and terminal settlement are enforced in the in-memory adapter, not calculated by the UI. Pre-inference cancel releases reservation; inference/finalization cancellation is blocked; synthetic system failure restores the demo balance. No production ledger or GPU metering.
- Existing illustrative sample assets depict completed mock outputs; the prompt does not change the pixels. Source images and output media IDs are synthetic, no upload/signed grants, real model result, or durable backend persistence. Completed jobs and media are available across routes within the current SPA session. Fixture dimensions, pricing and retention examples are not commercial commitments. Real video inference remains deferred.
- Browser: run `CHROMIUM_PATH=/path/to/chromium python tests/image_studio.py` against the built preview for quote invalidation, cancel, paid batch completion and three viewport widths. No real requests or sensitive persistence.

## Video Studio milestone

- `/studio/video` shares the existing typed quote/job/media/credit lifecycle. Synthetic text-to-video, image-to-video and video-to-video capabilities expose Simple/Advanced, source/reference, image-to-video first/last frames, camera movement, landscape/portrait, 3/5/8-second duration and 480p preview vs direct 720p/1080p resolution. These are fixture examples, not verified model limits or commercial prices.
- Low-resolution and full-quality quotes are separate; a completed preview can select the exact source ID for the gated upscale view, with known session-local source dimensions/duration and illustrative 1080p/4K targets. No new prompt, quote, job or debit is allowed in the upscale view: frozen v1.0.0 does not represent video upscale. Do not substitute VIDEO_TO_VIDEO. Real source eligibility, motion/composition fidelity and incremental metering require benchmarking and an approved contract successor.
- The result depicts an existing illustrative storyboard, never playable or actually inferred video. Single-output video fixtures, class-isolated mock credits, early cancellation, failure restoration and finalization guard reuse the image lifecycle. No real uploads or durable persistence; internal navigation keeps the shared demo state.
- Browser: `CHROMIUM_PATH=/path/to/chromium python tests/video_studio.py` against built preview tests separate quotes, invalidation, completion/source selection, gated upscale, frame/source controls and responsive theme reflow under strict test CSP.

## Project and media workspace milestone

- `/projects`, project detail, `/library`, `/favorites`, `/history` and `/presets` use one lazy in-memory authenticated demo client shared with both studios and overview. Reload or the explicit Clear demo session action resets demo data. No browser storage apart from theme preference.
- 38 fixture operations in total: add project CRUD, project asset list/link/unlink, save/unsave, favorite/unfavorite and preset CRUD to the 24 generation/foundation operations. Create/link use approved idempotency requirements. Optional project IDs are validated at quote/submit; completed generated media automatically joins the library and selected project. Project deletion/removal only removes associations; active project jobs block deletion. Existing asset retention is not lengthened by linking, saving or favoriting.
- Library source reuse uses exact active fixture IDs, including image variation, image-to-video, image upscale, video variation and gated video upscale. Search/filter by media ID/type/origin; sample previews are static, not actual results. Display demo storage, expiry, job status and charged units; history survives asset expiry within the demo. Presets support prompt text editing and reuse. Lists currently request the first 100 items; production pagination and live status streaming remain deferred.
- Browser regression: `CHROMIUM_PATH=/path/to/chromium python tests/workspace.py` against the built preview. Source uploads, signed transfer/download, actual media deletion/cleanup, server security and durable persistence require later implementation.

Next milestone: account and billing dashboard (mock contract-backed only); then admin/public screens, upload/signed transfer and performance/accessibility QA. SSE payload validation exists; actual streaming/reconnect and signed media integration remain deferred. Source video upscale is gated pending model capability and approved contract representation. Do not add unapproved operations or real services.
