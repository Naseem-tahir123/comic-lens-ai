# Tasks 004: Frontend App

Spec: [spec.md](spec.md) · Plan: [plan.md](plan.md)

> Tasks T-004-01 … T-004-13 need only spec 002. Tasks marked *(needs 003)* or *(needs 005)* wait for those backends.

## Phase 1: Setup
- [ ] **T-004-01**: Scaffold Vite React TS (strict), Tailwind, shadcn/ui, ESLint/Prettier, Vitest + MSW, the dev proxy, and npm scripts (`dev`, `build`, `typecheck`, `lint`, `test`, `gen:api`)
  - FRs: all (infrastructure) · Verify: `npm run build && npm run test` pass on the empty app
- [ ] **T-004-02**: API layer: `gen:api` from `openapi.json`, the `openapi-fetch` client, the `apiError` envelope parser, query hooks for projects, pages, bubbles and jobs
  - FRs: FR-004-14 · Verify: `npm run typecheck`; unit test for `apiError`
- [ ] **T-004-03**: App shell: router, layout, theme toggle, `sonner` toaster, `ReadinessBanner` (`useReadiness` polls `/health/ready`)
  - FRs: FR-004-03, FR-004-14 · Verify: AC-004-07 (MSW test)

## Phase 2: Projects
- [ ] **T-004-04** [P]: Projects screen (cards, rename, delete with confirmation)
  - FRs: FR-004-01 · Verify: AC-004-09 (MSW test)
- [ ] **T-004-05** [P]: New project screen (dropzone, fields with source=auto and target=English defaults, upload progress via XHR, skipped-files report, redirect to the workspace)
  - FRs: FR-004-02 · Verify: component test plus manual upload

## Phase 3: Workspace core
- [ ] **T-004-06**: Workspace layout, `PageStrip` (thumbnails, status badges), URL-synced page and bubble selection
  - FRs: FR-004-03 · Verify: navigating by URL selects the right page and bubble
- [ ] **T-004-07**: `coords.ts` with tests; `PageCanvas` (image layer, zoom/pan, fit-to-width)
  - FRs: FR-004-04 · Verify: coords unit tests; smooth manual zoom and pan
- [ ] **T-004-08**: `BubbleOverlay`: numbered, status-colored rects, select, Transformer drag/resize → PATCH (optimistic)
  - FRs: FR-004-04 · Verify: AC-004-02 (canvas part)
- [ ] **T-004-09**: `DrawTool` (draw mode → POST bubble) and delete (Del → DELETE)
  - FRs: FR-004-04 · Verify: AC-004-03
- [ ] **T-004-10**: `VariantToggle` (availability, hold to compare, stale re-render prompt)
  - FRs: FR-004-05 · Verify: AC-004-04
- [ ] **T-004-11**: `TranslatePanel` and `BubbleCard` (OCR and translation fields, `useDebouncedSave`, status chip, re-OCR, two-way selection sync)
  - FRs: FR-004-06 · Verify: AC-004-02
- [ ] **T-004-12**: `useJobStream` (SSE plus polling fallback) and `JobTray` (progress, errors, cancel), invalidating page queries
  - FRs: FR-004-07 · Verify: AC-004-01, AC-004-05
- [ ] **T-004-13**: `ActionsMenu` (localize/process/OCR/translate/render × page/selection/project, overwrite option, disabled reasons)
  - FRs: FR-004-08, FR-004-16 · Verify: actions start jobs; disabled when not ready

## Phase 4: Feature screens (needs 003 / 005)
- [ ] **T-004-14** [P]: Approve page/bubble, stats in the page strip, CSV export/import, `LegacyMatchReview` dialog *(needs 003)*
  - FRs: FR-004-06, FR-004-09 · Verify: AC-004-06
- [ ] **T-004-15** [P]: Project tab: languages, untranslated policy, `GlossaryEditor` *(needs 003)*
  - FRs: FR-004-13 · Verify: settings persist across reloads
- [ ] **T-004-16** [P]: `StylePanel` and `FontSelect` with a debounced single-page preview render *(needs 005)*
  - FRs: FR-004-11 · Verify: changing the font updates the preview
- [ ] **T-004-17** [P]: `ExportDialog` (format, options, progress, download) *(needs 005)*
  - FRs: FR-004-10 · Verify: the ZIP, CBZ and PDF downloads open
- [ ] **T-004-21**: `useLocalize` + primary Localize button (job stream, auto-switch to rendered, invalidate queries, error toasts) *(needs 003)*
  - FRs: FR-004-08, FR-004-16 · Verify: AC-004-10 (job part), AC-004-05-style polling fallback still works
- [ ] **T-004-22**: `ResultStatus` with original/rendered dimension check, PNG download link and sample hold-to-compare QA *(needs 003 and 005 style clipping)*
  - FRs: FR-004-16 · Verify: AC-004-10, AC-004-11

## Phase 5: Polish
- [ ] **T-004-18**: Hotkeys and the `ShortcutsSheet`
  - FRs: FR-004-12 · Verify: AC-004-08
- [ ] **T-004-19**: Undo/redo stack for bubble edits
  - FRs: FR-004-15 · Verify: Ctrl+Z restores the bbox and text (persisted)
- [ ] **T-004-20**: Responsive and accessibility pass, dark theme, bundle budget (lazy workspace route), canvas performance check
  - FRs: FR-004-03 (NFR-004-02 … 05) · Verify: `vite build` size report ≤ 350 KB gzip initial; Lighthouse a11y ≥ 90

## Coverage check
| FR | Tasks |
|---|---|
| FR-004-01 | T-004-04 |
| FR-004-02 | T-004-05 |
| FR-004-03 | T-004-03, T-004-06, T-004-20 |
| FR-004-04 | T-004-07, T-004-08, T-004-09 |
| FR-004-05 | T-004-10 |
| FR-004-06 | T-004-11, T-004-14 |
| FR-004-07 | T-004-12 |
| FR-004-08 | T-004-13 |
| FR-004-09 | T-004-14 |
| FR-004-10 | T-004-17 |
| FR-004-11 | T-004-16 |
| FR-004-12 | T-004-18 |
| FR-004-13 | T-004-15 |
| FR-004-14 | T-004-02, T-004-03 |
| FR-004-15 | T-004-19 |
| FR-004-16 | T-004-13, T-004-21, T-004-22 |
