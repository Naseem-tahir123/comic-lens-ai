# Spec 002: Backend API

| Field | Value |
|---|---|
| Status | Draft |
| Created | 2026-12-13 |
| Depends on | 001 |
| Resolves defects | D-04 (partly), D-08, D-10 (partly), D-13 |

## 1. Summary
An HTTP API that turns the one-shot pipeline into a persistent, project-based workflow. Users upload a chapter once,
the original bytes are stored untouched, and the system detects and reads every bubble and stores each one with a
stable identity and text-safe region. Every later action (edit, translate, render, export) works on that stored state
without changing the page dimensions. Long-running work runs as background jobs that report live progress.

## 2. User stories
- **US-1**: As a translator, I want to upload a chapter once and come back to it, so that I never re-upload the same ZIP.
- **US-2**: As a translator, I want to watch detection and OCR progress page by page, so that I know the app is working.
- **US-3**: As a translator, I want to fix a wrong bubble box or add a missed bubble, so that the output is correct.
- **US-4**: As a frontend developer, I want a typed, documented API contract, so that the UI can be built against it with confidence.

## 3. Functional requirements
| ID | Requirement | Priority |
|---|---|---|
| FR-002-01 | Users MUST be able to create a project by uploading either one ZIP/CBZ archive or multiple image files, plus a project name and optional source and target languages. | P1 |
| FR-002-02 | Users MUST be able to list projects (with page count, bubble counts by status, and last update), fetch one project with its pages, rename it, and delete it (which removes its files). | P1 |
| FR-002-03 | Uploads MUST be validated: archive member paths are sanitized (no zip-slip), and the server enforces limits on archive size, member count, total uncompressed size and pixel count. Each image is decoded to verify it. Invalid members are skipped and reported in the response instead of failing the upload. Pages are ordered by natural sort of their original path. | P1 |
| FR-002-04 | Every page and every detected bubble MUST be persisted with a stable ID. A bubble stores its bbox, OCR text, OCR error, translation, translation status, style overrides and order index. | P1 |
| FR-002-05 | Users MUST be able to edit a bubble (bbox, OCR text, translation, style, order), create a bubble manually from a bbox, and delete a bubble. Edits mark the page's rendered image as stale. | P1 |
| FR-002-06 | Users MUST be able to start background jobs of kind `detect`, `ocr`, `clean` and `render`, plus a combined `process` (detect → ocr → clean). A job targets a whole project, a list of page IDs, or (for `ocr`) a list of bubble IDs. | P1 |
| FR-002-07 | Job progress (state, completed and total units, current page, per-item errors) MUST be available both by polling and as a server-sent event stream, which terminates when the job finishes. | P1 |
| FR-002-08 | The API MUST serve each page's image variants (`original`, `clean`, `rendered`, `thumb`) with cache validators, and return 404 for variants not yet generated. | P1 |
| FR-002-09 | The API MUST list the available fonts (ID, display name, family, style). | P2 |
| FR-002-10 | The API MUST expose liveness and readiness endpoints. Readiness reports whether the models are loaded and whether OCR is configured (without revealing the key). | P1 |
| FR-002-11 | All errors MUST use the constitution's error envelope, with stable machine-readable codes. | P1 |
| FR-002-12 | When storage is ephemeral, projects older than a configurable TTL MUST be removed automatically. | P2 |
| FR-002-13 | The OpenAPI schema MUST be exportable to a file for frontend type generation. | P1 |
| FR-002-14 | Users SHOULD be able to cancel a queued or running job. A running job stops after its current page. | P3 |
| FR-002-15 | A failure on one page or bubble MUST NOT fail the whole job. The job ends `completed_with_errors` and lists the failed items. | P1 |
| FR-002-16 | The uploaded page bytes MUST be stored and served unchanged as the `original` variant (original format). Page width and height are recorded from the decoded, EXIF-oriented image. `clean` and `rendered` variants MUST have exactly those width and height values; only `thumb` may be resized. | P1 |
| FR-002-17 | Each bubble MUST persist its fidelity metadata: region kind (`speech`, `caption`, `unknown`), outer bbox, text-safe bbox, optional polygon and inferred source style. Create/edit endpoints accept these fields; a text-safe bbox outside the outer bbox or with zero area is rejected. | P1 |
| FR-002-18 | Clean and render job units MUST enforce the canvas and region invariants. A dimension mismatch or an attempt to paint outside the text-safe area fails that page item with code `canvas_mismatch`; it is never silently scaled or cropped. | P1 |

## 4. Non-functional requirements
| ID | Requirement |
|---|---|
| NFR-002-01 | Non-job endpoints respond in < 200 ms (p95) for a 50-page project on the HF CPU tier. |
| NFR-002-02 | Only one heavy job runs at a time (CPU and memory limits). Other jobs queue in FIFO order. |
| NFR-002-03 | A server restart while a job is running leaves the job marked `failed` (`interrupted`), not stuck at `running`. |
| NFR-002-04 | Default limits: archive ≤ 200 MB, ≤ 300 pages, ≤ 40 MP per image (all configurable). |

## 5. Acceptance criteria
- **AC-002-01** (FR-002-01, FR-002-03): **Given** a ZIP with `ch1/10.png`, `ch1/2.png`, `../evil.png` and `notes.txt`, **When** it is uploaded,
  **Then** a project with 2 pages exists in the order `2.png, 10.png`, and the response lists 2 skipped members with reasons.
- **AC-002-02** (FR-002-06, FR-002-07, FR-002-04): **Given** a new project, **When** a `process` job is started and the SSE stream is read,
  **Then** progress events arrive for each page, the stream ends with `completed`, and every page has bubbles with IDs and OCR text.
- **AC-002-03** (FR-002-15): **Given** a project where one page's OCR fails for every bubble (mocked), **When** `process` runs,
  **Then** the job ends `completed_with_errors`, the other pages are complete, and the failed bubbles have `ocr_error` set.
- **AC-002-04** (FR-002-05): **Given** a rendered page, **When** a bubble's translation is PATCHed, **Then** the response contains
  the updated bubble and the page shows `rendered_stale: true`.
- **AC-002-05** (FR-002-08): **Given** a page that has not been cleaned, **When** `GET …/image?variant=clean` is called, **Then** the response is 404
  with the code `variant_not_ready`. A second GET of `original` with `If-None-Match` returns 304.
- **AC-002-06** (FR-002-11): **Given** any unknown project ID, **When** it is requested, **Then** the response is 404 with `{"error":{"code":"project_not_found",...}}`.
- **AC-002-07** (FR-002-10): **Given** `GEMINI_API_KEY` is unset, **When** `/api/health/ready` is called, **Then** `ocr_configured` is false and the key is never present in any response.
- **AC-002-08** (FR-002-12): **Given** TTL = 1 h and a project last updated 2 h ago, **When** the cleanup task runs, **Then** the project's DB rows and files are gone.
- **AC-002-09** (FR-002-14): **Given** a running job on a 10-page project, **When** it is cancelled, **Then** it stops after the current page with state `cancelled`.
- **AC-002-10** (FR-002-02): **Given** 2 projects, **When** one is deleted, **Then** the list returns 1 project and the deleted project's folder no longer exists.
- **AC-002-11** (FR-002-08, FR-002-16): **Given** an uploaded PNG page, **When** `original` is fetched, **Then** its bytes hash equals the upload, and the stored `clean`/`rendered` variants have the same width and height as the decoded page.
- **AC-002-12** (FR-002-17): **Given** a bubble, **When** its kind and text-safe bbox are PATCHed, **Then** they persist; a safe bbox outside the outer bbox or with zero area returns 422.
- **AC-002-13** (FR-002-18): **Given** a page whose render would change dimensions, **When** the render job runs, **Then** that page ends with a `canvas_mismatch` item error, the other pages continue, and the job ends `completed_with_errors`.

## 6. Out of scope
- Authentication and multi-user accounts. The Space is single-tenant. A project ID acts as an unguessable capability.
- Machine translation and CSV import/export (003). Export archives (005).
- Horizontal scaling.

## 7. Open questions
- [ ] Should projects be private per browser? *Default: no auth. All projects are visible in the list. Revisit if the Space becomes public-facing.*
- [ ] Enable HF persistent storage (paid)? *Default: design for ephemeral storage with TTL = 48 h. `/data` is used automatically when present.*

## 8. Changelog
| Date | Change |
|---|---|
| 2026-12-13 | Created |
| 2027-01-01 | Added FR-002-16…18 and AC-002-11…13 for immutable originals, fixed dimensions, bubble safe-area metadata and `canvas_mismatch` enforcement |
