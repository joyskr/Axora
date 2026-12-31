# Axora web — Phase 4 foundation

This React frontend is **not the Phase 3 static prototype**. It is a new modular application shell; Phase 3 remains the independently hosted design reference (see ../../design/phase-3/HANDOFF.md). The development preview contains no real accounts, API calls, uploaded media, pricing, jobs, payments or GPU provisioning. All planned routes resolve to a labeled foundation screen until their contract-backed mock features are implemented. Admin routes are not security boundaries; real authorization belongs to future server implementation.

## Local development

Node.js 24 LTS; independently locked npm dependencies.

```sh
npm ci
npm run dev
npm run check
```

React 19, TypeScript 5.9, Vite 8, Tailwind 4, React Router and Vitest. BrowserRouter is used for clean frontend routes; configure SPA rewrites on any future dedicated frontend preview deployment. No change to the existing Phase 3 Netlify config. Approved illustrative design images are imported from the prototype and bundled by Vite, not real generated results. Theme preference only is persisted locally; no server-authoritative data or secrets.

Next milestone: contract-generated browser types + schema-valid mock adapters and state patterns, then actual route feature components. Video upscale remains gated pending model capability and contract representation. Do not add unapproved API operations or real cloud services.
