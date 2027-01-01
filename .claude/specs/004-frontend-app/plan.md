# Plan 004: Frontend App

| Field | Value |
|---|---|
| Spec | [spec.md](spec.md) |
| Status | Draft |

## 1. Technical approach
- **Vite + React 18 + TypeScript (strict)** in `frontend/`. Its build output `frontend/dist` is served by FastAPI in production (006).
  In development, Vite proxies `/api` to `localhost:7860`.
- **Routing**: React Router (data router). Routes: `/` (projects), `/new`, `/projects/:pid`, `/projects/:pid/pages/:pageId`.
- **Server state**: TanStack Query. Query keys: `['projects']`, `['project',pid]`, `['page',pageId]`, `['job',jid]`, `['stats',pid]`.
  Mutations update the cache optimistically for bubble edits.
- **Client/editor state**: Zustand `useEditorStore` (selected bubble, tool mode, zoom/pan, variant, undo stack).
- **API client**: `openapi-typescript` generates `src/api/schema.d.ts` from `frontend/openapi.json` (exported by 002), and
  `openapi-fetch` provides typed calls. One `apiError()` helper parses the error envelope.
- **Canvas**: `react-konva`, with an image layer plus an overlay layer (`Rect` + `Transformer` per selected bubble, plus a label).
  Image coordinates are mapped to stage coordinates through the zoom/pan transform. BBox edits are committed on drag end.
- **Live jobs**: a `useJobStream(jobId)` hook uses `EventSource`. On error, or after 5 s without events, it falls back to polling
  `GET /jobs/{id}`. On page-complete events it invalidates `['page',id]` and `['project',pid]`.
- **UI kit**: Tailwind CSS + shadcn/ui (Radix primitives, so accessible by default), `sonner` toasts, `lucide-react` icons.
  Light and dark themes come from CSS variables.
- **Localize flow**: `ActionsMenu` makes Localize the primary action. It starts `POST /projects/{pid}/jobs` with
  `{kind:"localize", page_ids?}` (target defaults to `en` from the project), watches it with `useJobStream`, then
  invalidates the page query and switches the canvas to `rendered`. A small `ResultStatus` in the toolbar shows
  `original W×H → rendered W×H` (fetched from page metadata) and a “Download PNG” link to the `rendered` variant.
  The existing hold-Space compare behavior shows the original; no client-side image generation or canvas text editing
  for the exported result is added. New-project defaults are source `auto`, target `en`.

## 2. File layout
```
frontend/
  package.json  vite.config.ts  tsconfig.json  tailwind.config.ts  index.html  openapi.json
  src/
    main.tsx  App.tsx  routes.tsx
    api/        schema.d.ts (generated)  client.ts  errors.ts  queries/*.ts (projects, pages, bubbles, jobs, translation, export)
    stores/     editor.ts  (zustand, undo/redo)
    hooks/      useJobStream.ts  useHotkeys.ts  useDebouncedSave.ts  useReadiness.ts
    components/ ui/ (shadcn)  JobTray.tsx  ReadinessBanner.tsx  ConfirmDialog.tsx  FileDropzone.tsx
    features/
      projects/  ProjectsPage.tsx  ProjectCard.tsx  NewProjectPage.tsx
      workspace/ WorkspacePage.tsx  PageStrip.tsx  Toolbar.tsx  VariantToggle.tsx  ActionsMenu.tsx  ResultStatus.tsx
      canvas/    PageCanvas.tsx  BubbleOverlay.tsx  DrawTool.tsx  coords.ts
      translate/ TranslatePanel.tsx  BubbleCard.tsx  CsvImportDialog.tsx  LegacyMatchReview.tsx
      style/     StylePanel.tsx  FontSelect.tsx        (005)
      project/   ProjectSettingsPanel.tsx  GlossaryEditor.tsx
      export/    ExportDialog.tsx                     (005)
      help/      ShortcutsSheet.tsx
  tests/ (vitest + @testing-library/react + msw)
```

## 3. Key contracts
- `coords.ts`: `toStage(bbox, view)` and `toImage(rect, view)` (pure, unit-tested).
- `useDebouncedSave(bubbleId, patch, 600ms)` returns `{state: 'idle'|'saving'|'saved'|'error'}`.
- `useJobStream(jobId)` returns `{job, events, error}`.
- `useEditorStore`: `select(bid)`, `setTool('select'|'draw')`, `setVariant(v)`, `pushUndo(op)`, `undo()`, `redo()`.
  An undo op is `{bubbleId, before: Partial<Bubble>, after: Partial<Bubble>}` and replays through the same PATCH mutation.
- `useLocalize(projectId, pageIds?)`: starts the `localize` job, follows `useJobStream`, invalidates the page/project
  queries, sets the variant to `rendered` on success, and exposes the job state for the primary button.
- `ResultStatus`: reads `page.width/height` (original) and the rendered image’s natural size; flags a mismatch instead of
  hiding it, and links to `/pages/{pageId}/image?variant=rendered` for PNG download.

## 4. Status colors (bubble overlays and chips)
`untranslated` grey · `machine` blue · `edited` amber · `approved` green · `ocr_error` red outline.

## 5. Reuse
The legacy Streamlit UI (`app.py`) has nothing reusable as code. Its two-step flow maps to the actions:
Step 1 becomes the `process` job plus CSV export, and Step 2 becomes CSV import plus `render` plus export.

## 6. Dependencies
| Package | Why |
|---|---|
| react, react-dom, react-router-dom | SPA and routing |
| @tanstack/react-query | Server-state caching and invalidation |
| zustand | Small editor state store |
| openapi-typescript, openapi-fetch | Generated, typed API client (Constitution V) |
| konva, react-konva | Performant canvas with a transformer for resize |
| tailwindcss, shadcn/ui (radix), lucide-react, sonner | Accessible UI kit, icons, toasts |
| dev: vitest, @testing-library/react, msw, eslint, typescript-eslint, prettier | Tests and lint |

## 7. Constitution gates
- [x] I: Coverage table in tasks.md
- [x] II: All edits address bubble IDs
- [x] III: n/a (frontend)
- [x] IV: No secrets in the frontend. Readiness flags only
- [x] V: Generated types; envelope parsing; strict TS
- [x] VI: Vitest + MSW tests per feature
- [x] VII: Static build served by the same container
- [x] VIII: The client checks file types before upload (the server remains authoritative)
- [x] IX: Every legacy capability is reachable (process → CSV → render → export)
- [x] X: Each dependency justified; no global state library beyond zustand
- [x] XI: The client never generates images; the Localize result is the server-rendered variant at original dimensions, and compare mode shows the untouched original

## 8. Complexity / deviations
None.

## 9. Risks & mitigations
| Risk | Mitigation |
|---|---|
| Large page images are slow to load | Use `thumb` in the strip; show the image with a loading skeleton; cache with ETag |
| SSE buffered by the HF proxy | Polling fallback (AC-004-05) |
| Canvas performance with many bubbles | Only the selected bubble has a Transformer; `listening=false` on the image layer; batch draws |
| User mistakes a scaled preview for a changed output | `ResultStatus` shows original and rendered pixel dimensions and flags mismatches; the download link is the lossless server PNG, not a canvas screenshot |

## 10. Verification
```bash
cd frontend
npm ci && npm run gen:api && npm run typecheck && npm run lint && npm run test
npm run build && ls dist/index.html
npm run dev   # with the backend on :7860, walk AC-004-01 … AC-004-11 manually
```

Sample walk: upload the supplied page → leave source auto/target English → Localize → English result appears at the
original dimensions → hold Space to see the untouched logo/borders/tail → download the rendered PNG and confirm its
dimensions.
