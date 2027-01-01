# Spec 004: Frontend App

| Field | Value |
|---|---|
| Status | Draft |
| Created | 2026-12-13 |
| Depends on | 002 (core screens); 003 and 005 (translation, style and export screens) |
| Resolves defects | D-13 |

## 1. Summary
A single-page web app that replaces the Streamlit UI with an interactive translation workspace. Users manage projects,
watch processing live, inspect and correct bubbles directly on the page image, translate in a side panel (by hand, with AI,
or through CSV), adjust typesetting, preview the result, and export it.

## 2. User stories
- **US-1**: As a translator, I want to drop a ZIP and see pages appear and get processed live, so that I know what is happening.
- **US-2**: As a translator, I want to click a bubble on the page and edit its text and translation beside it, so that I keep visual context.
- **US-3**: As a translator, I want to fix, add or delete bubble boxes by dragging on the canvas, so that detection mistakes are easy to correct.
- **US-4**: As a translator, I want to toggle between the original, cleaned and rendered page, so that I can check quality.
- **US-5**: As a power user, I want keyboard shortcuts for moving through bubbles and pages, so that I can work quickly.

## 3. Functional requirements
| ID | Requirement | Priority |
|---|---|---|
| FR-004-01 | **Projects screen**: list projects with a thumbnail, page count, translation progress and last update. Open, rename, or delete (with confirmation). | P1 |
| FR-004-02 | **New project**: drag-and-drop or pick a ZIP/CBZ or multiple images. Set the name, the source and target languages (source defaults to auto-detect, target defaults to English), and an "auto-process" toggle. Show upload progress, then the list of skipped files returned by the server. | P1 |
| FR-004-03 | **Workspace layout**: a page thumbnail strip (status badge per page), a central canvas, and a right-hand panel with tabs Translate / Style / Project. Every view is reachable by URL (`/projects/:pid/pages/:pageId?bubble=:bid`). | P1 |
| FR-004-04 | **Canvas**: zoom (wheel, fit-to-width, 100%) and pan. Draw bubble overlays numbered by reading order and colored by translation status. Click to select. Drag and resize to edit the bbox. A draw mode adds a bubble. Delete removes a bubble. Changes are persisted through the API. | P1 |
| FR-004-05 | **Variant toggle**: switch the canvas image between original, clean and rendered (disabled with a hint when a variant is not available). Holding a key temporarily shows the original. A stale rendered image shows a "re-render" prompt. | P1 |
| FR-004-06 | **Translate panel**: lists the current page's bubbles in order. Each shows editable OCR text, an editable translation, a status chip, approve, and re-OCR. Edits autosave (debounced) and show a saved/saving/error state. Selection stays in sync with the canvas in both directions. | P1 |
| FR-004-07 | **Job progress**: a global job tray shows active jobs with progress bars, the current page, and per-item errors, from SSE with a polling fallback. Page badges and data refresh as pages complete. Jobs can be cancelled. | P1 |
| FR-004-08 | **Actions**: run localize, process, OCR, translate or render for the current page, the selected pages, or the whole project. Localize is the primary one-click action (translate + clean + render into the target language). Translate offers an "overwrite edited" option. Actions are disabled with an explanation when a prerequisite is missing (for example, OCR is not configured). | P1 |
| FR-004-09 | **CSV**: export the project CSV. Import a CSV and show the result summary. For legacy CSVs, show a review dialog of matches (with score, and select/deselect) before applying. | P2 |
| FR-004-10 | **Export dialog**: choose the format (ZIP, CBZ, PDF) and options from spec 005, start the export, show progress, and download the result. | P2 |
| FR-004-11 | **Style panel**: edit the selected bubble's style (font, size auto/fixed, color, stroke, alignment, line spacing) or set project defaults. Show a live preview of the bubble after a debounced single-page render. | P2 |
| FR-004-12 | **Keyboard shortcuts**: next/previous bubble (Tab/Shift+Tab), next/previous page (PageDown/PageUp), approve (Ctrl+Enter), delete bubble (Del), draw mode (B), compare original (hold Space), zoom (+/−/0). A `?` key opens a shortcuts help sheet. | P2 |
| FR-004-13 | **Project tab**: edit the name, languages, untranslated policy and glossary (add, edit, remove rows). | P2 |
| FR-004-14 | **Errors and status**: API errors appear as toasts with readable messages from the error envelope. A banner appears when the backend reports OCR or MT as not configured or the models are still loading. | P1 |
| FR-004-15 | Users SHOULD be able to undo and redo bubble geometry and text edits within the current session (Ctrl+Z / Ctrl+Shift+Z). | P3 |
| FR-004-16 | **Localize and verify result**: the primary Localize action runs the `localize` job, switches the canvas to the rendered variant on completion, shows the page's original `width × height` next to the result dimensions, and offers a lossless PNG download of the current rendered page. Holding the compare key still reveals the untouched original. | P1 |

## 4. Non-functional requirements
| ID | Requirement |
|---|---|
| NFR-004-01 | TypeScript strict mode; API types generated from OpenAPI; no `any` in application code (lint rule). |
| NFR-004-02 | Initial JS bundle ≤ 350 KB gzip. The workspace route is lazy-loaded. |
| NFR-004-03 | Fully usable at ≥ 1280 px. Usable at 768 px (collapsible panels). The projects screen works at 375 px. |
| NFR-004-04 | Accessibility: keyboard-operable controls, visible focus, labels on inputs, WCAG AA contrast, light and dark themes. |
| NFR-004-05 | The canvas stays above 50 fps while dragging, with up to 60 bubbles on a 2000 × 3000 px page. |

## 5. Acceptance criteria
- **AC-004-01** (FR-004-02, FR-004-07): **Given** the backend is running, **When** a 5-page ZIP is dropped with auto-process on, **Then** the workspace opens, the job tray shows progress reaching 5/5, and page badges change from pending to OCR done without a manual refresh.
- **AC-004-02** (FR-004-04, FR-004-06): **Given** a processed page, **When** bubble #3 is clicked on the canvas, **Then** its card is focused in the Translate panel. Typing a translation shows "Saved" within 2 s, and a reload keeps the text.
- **AC-004-03** (FR-004-04): **Given** draw mode, **When** a rectangle is dragged, **Then** a new bubble appears with the next order number and is persisted (it survives a reload). Pressing Del on it removes it.
- **AC-004-04** (FR-004-05): **Given** a page without a render, **When** the variant toggle is viewed, **Then** "Rendered" is disabled with a tooltip. After a render job it is enabled. Editing a translation shows the re-render prompt.
- **AC-004-05** (FR-004-07): **Given** SSE is blocked (simulated), **When** a job runs, **Then** progress still updates by polling at an interval of 2 s or less.
- **AC-004-06** (FR-004-09): **Given** a legacy CSV, **When** it is imported, **Then** a review dialog lists the matches with scores, and only the checked rows are applied.
- **AC-004-07** (FR-004-14): **Given** the backend returns `ocr_configured:false`, **When** the workspace loads, **Then** a banner explains this, and the Process/OCR/Translate actions are disabled.
- **AC-004-08** (FR-004-12): **Given** focus in the workspace (not in a text field), **When** Tab is pressed 3 times, **Then** bubble #3 is selected. PageDown moves to the next page.
- **AC-004-09** (FR-004-01): **Given** 3 projects, **When** one is deleted with confirmation, **Then** the list shows 2 without a page reload.
- **AC-004-10** (FR-004-16, FR-004-02): **Given** the supplied sample uploaded with source auto and target default, **When** Localize is clicked, **Then** the job completes, the canvas shows four English text regions, the dimensions shown equal the original page, hold-to-compare shows the original logo/borders/tail, and the PNG download opens with the same dimensions.
- **AC-004-11** (FR-004-11, FR-004-16): **Given** a bubble flagged `overflow: true`, **When** the rendered page is shown, **Then** the bubble is visibly warned in Style/Translate and no text ink crosses its border or tail.

## 6. Out of scope
- User accounts and sharing.
- Offline mode and a PWA.
- Mobile editing of bubble geometry.

## 7. Open questions
- [ ] Should design follow a specific brand or look? *Default: a clean neutral shadcn/ui theme, with accents chosen in implementation.*
- [ ] Should the client draw a live text preview on the canvas (Konva text) instead of waiting for a server render? *Default: server render for accuracy (it uses the same fonts as the export).*

## 8. Changelog
| Date | Change |
|---|---|
| 2026-12-13 | Created |
| 2027-01-01 | Added FR-004-16 (Localize primary action, dimension check, PNG download and original compare), English target default and AC-004-10/11 |
