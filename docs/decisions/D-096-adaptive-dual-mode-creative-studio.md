# D-096 — Adaptive Dual-Mode Creative Studio

**Status:** Owner-approved (2026-12-31)  
**Phase:** 3 — UI/UX Design  
**Decision:** Option C — Adaptive Dual-Mode Creative Studio; retain approved image/video-ready scope and adaptive workspace direction.

## Approved direction

- Simple: guided workflow, prompt, reference/source assets and essential settings (aspect ratio, supported resolution, and applicable video parameters). Prefer automatic model selection; explain cost and eligibility before submission.
- Advanced: progressively reveal supported model-specific controls, including negative prompts, seed, steps, guidance, sampler where applicable; video workflows include text-to-video, image-to-video, video-to-video, first/last frames, camera and duration where supported. Do not expose unsupported controls as functional or promise identical capability across models.
- Common: output preview, project/media integration, history, presets, credit quote and job state/progress/cancellation following the approved contract. Cancellation obeys finalization boundary; free/promotional generation remains single-output, no mixing promotional with paid credits, and bulk only for eligible paid access. All server authority remains in the approved services.
- Provide image upscale and three video workflows: lower-resolution/lower-cost preview, direct full-quality generation, and source-based upscale with a separate incremental quote. Source-based upscale selects an actual eligible source (preview result, media library or supported upload), not a second text-to-video prompt generation. Aim to preserve timing, motion, aspect/composition and source lineage; fidelity and temporal consistency are subject to benchmarks, not a guarantee of identical high-resolution detail.
- Label availability and feature-gated modes; reserve production API/DB changes, real resolution tiers, costs, model/workflow capabilities, and eligibility decisions for separately approved contract and implementation work.

## Existing review prototype

[Studio view source](../../design/phase-3/prototype/app.js) already includes Simple/Advanced generation controls, mock model selection, reference and first/last-frame selectors, ratio/resolution/camera/duration, supported mock advanced settings, funding and output count, project selector, illustrative quotes and simulated job progress/cancellation. Video source-upscale offers library/storyboard or local filename, mock higher resolution choices and source metadata without regeneration controls. Example 480p preview, 720p/1080p full generation, upscaling to higher eligible example targets including 4K are not approved production promises. Source video files are not uploaded/processed; mock records do not guarantee persistence or real generation.

See [video workflow evidence](../../design/phase-3/README.md) and [live Video Studio](https://axora-ui-preview.netlify.app/#/studio/video) (deployed UI snapshot `d7664ac`). Static source verification of existing behavior; previous browser smoke checks retained, no new browser QA or UI redeployment. End-to-end interaction, responsive/accessibility, actual video fidelity, model capability and credit correctness remain to be validated.

## Alternatives

A — Simple Studio; B — Professional Studio; C — Adaptive Dual-Mode Studio (approved).

Preserve approved PRD, architecture, DB and API v1.0.0. Feature branch only until consolidated owner approval.

[D-097 — Project & Media Workspace Design](D-097-hybrid-project-media-workspace.md) subsequently approved; next D-098 — Account & Billing Design.
