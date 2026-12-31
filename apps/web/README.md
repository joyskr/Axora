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
- `src/api/client.ts` uses operation IDs, not caller-defined URLs. `FixtureTransport` is in-memory only and implements the original 19 sample operations plus five image-workflow operations: login, verifyMfa, refresh, logout, getAccount, getPreferences, setPreferences, listOrganizations, getOrganization, listModels, getModel, getCreditBalance, getStorageUsage, listGenerations, listProjects, listLibrary, listMedia, listFavorites, listPresets, quoteGeneration, submitGeneration, getGeneration, cancelGeneration and getMedia. Other operations explicitly reject as not implemented; no real payment or inference.
- Session controller models synthetic login/MFA, refresh rotation, signout, scope and CSRF binding. Credentials are synthetic fixtures; do not enter real account credentials. No browser tokens/cookies are stored and no HTTP calls are made. Real HttpOnly cookie issuance, Origin/CSRF enforcement, RBAC, admin MFA and revocation remain Phase 5/6 backend work; no frontend security guarantees.
- `/app` includes a deliberately labeled demo-data load/clear action for organization, balances, storage, model catalog and empty workflow lists. It loads the mock client lazily. Image Studio and Image Upscale now have a contract-backed in-memory demo. Other feature surfaces remain foundation placeholders.
- Verification: `npm run check`; for Chromium browser smoke run the built `npm run preview` and `CHROMIUM_PATH=/path/to/chromium python tests/smoke.py` (Python Playwright installed). Browser test injects a strict local test CSP without unsafe-eval; this is not a deployment security audit. The generated validation chunk is large (~970 kB minified, ~68 kB gzip), lazy-loaded on demo action; partition validators by feature before production performance sign-off.

## Image Studio milestone

- `/studio/image` and `/upscale` offer Simple/Advanced text-to-image, image variation and source image upscale workflows with synthetic capability data, fixture image sources/references, aspect ratio/resolution, parameters, separated promotional/paid funding and eligible paid output count.
- The quote, submission, status and cancellation requests use frozen v1.0.0 operation IDs. Quote expiry/change invalidation, idempotent submit/replay, one demo active job, class-isolated reservation, subscription-first paid mix, mock storage reservation/settlement, monotonic state and terminal settlement are enforced in the in-memory adapter, not calculated by the UI. Pre-inference cancel releases reservation; inference/finalization cancellation is blocked; synthetic system failure restores the demo balance. No production ledger or GPU metering.
- Existing illustrative sample assets depict completed mock outputs; the prompt does not change the pixels. Source images and output media IDs are synthetic, no upload/signed grants, real model result, or persistent job/project/library relationship. State resets on leaving the studio. Fixture dimensions, pricing and retention examples are not commercial commitments. Video remains gated.
- Browser: run `CHROMIUM_PATH=/path/to/chromium python tests/image_studio.py` against the built preview for quote invalidation, cancel, paid batch completion and three viewport widths. No real requests or sensitive persistence.

Next milestone: Video Studio and remaining source upload/signed transfer, project and media workspace integration; then account/admin workflows. SSE payload validation exists; actual streaming/reconnect and signed media integration remain deferred. Source video upscale is gated pending model capability and approved contract representation. Do not add unapproved operations or real services.
