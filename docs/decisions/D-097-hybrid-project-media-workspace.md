# D-097 — Hybrid Project & Media Workspace

**Status:** Owner-approved (2026-12-31)  
**Phase:** 3 — UI/UX Design  
**Decision:** Option C — Hybrid Workspace, following approved D-016, D-057, D-066, D-067 and D-090.

## Approved direction

- Project creation is optional. Users can generate directly to their personal library or select a project and generate in context. Provide project listing/detail, edit and assign/remove association according to authorized operations.
- Central private media library is the unified asset view; associate assets with projects through existing relational references rather than copying binary media merely for organization. Respect authorized workspace ownership, quotas, retention, RBAC, and the existing media registry contract; do not imply arbitrary multi-project sharing, public access or cross-tenant reuse.
- Provide preview/asset detail, favorites, search and type filtering, generation history with job states, prompt presets, eligible downloads, and source actions for reuse/reference or image/video upscale.
- Show actual storage usage/quota, applicable retention/expiry, and accessible warnings before eligible cleanup. Preserve temporary-upload/saved-library and downgrade rules; removing an association must not silently delete underlying media.
- Retention follows approved PRD D-029/D-038: free promotional output expires 24 hours from completion; eligible Free account paid-credit output initially has configurable seven-day retention; paid plans follow configured policy. Earlier generic wording about free retention must not replace this distinction. No change to billing, PRD, architecture, database or API v1.0.0.

## Existing prototype and gaps

The [prototype](../../design/phase-3/prototype/app.js) contains project list/detail, local project creation/edit/assignment, library thumbnails/details, favorites, search/type filter, job history/status, editable/reusable presets, studio reuse, sample image download, video-source upscale, and illustrative storage settings. Current video assets are still storyboards; browser-local data is synthetic. Real storage, ownership, persistence, downloads and reference/upload enforcement are unimplemented.

D-098 follow-up: implemented mock per-asset expiry on completed image/video samples, accurate promotional vs eligible paid-credit retention copy and direct image upscale from asset detail. Bundled design assets show no real expiry; actual expiry enforcement, source eligibility and full interaction/responsive/accessibility checks remain pending.

## Alternatives

A — Project First; B — Media Library First; C — Hybrid Workspace (approved).

[Live review](https://axora-ui-preview.netlify.app/#/library) already demonstrates the main navigation and local mock flows. This is a documentation lock, static source verification only; no UI changes, new browser test or redeployment. All actual commercial and backend behaviors require later validation. Feature branch only pending consolidated owner approval.

[D-098 — Account & Billing Design](D-098-modular-account-billing-dashboard.md) subsequently approved; next D-099 — Admin Dashboard Design.
