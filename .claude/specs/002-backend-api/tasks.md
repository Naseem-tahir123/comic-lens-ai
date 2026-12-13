# Tasks 002: Backend API

Spec: [spec.md](spec.md) · Plan: [plan.md](plan.md)

## Phase 1: Setup
- [ ] **T-002-01**: App skeleton: `create_app`, lifespan, `/api/health/live`, the error envelope and handlers, settings extensions
  - FRs: FR-002-10, FR-002-11 · Files: `main.py`, `core/errors.py`, `core/config.py`, `api/routes/health.py`
  - Verify: `uvicorn app.main:app` responds; `tests/api/test_errors.py` passes
- [ ] **T-002-02**: DB layer: engine (WAL), `init_db`, ULID helper, SQLModel tables for Project, Page, Bubble and Job
  - FRs: FR-002-04 · Files: `core/db.py`, `core/ids.py`, `models/*`
  - Verify: `pytest tests/api/test_models.py` (cascade delete works)
- [ ] **T-002-03**: Storage helpers (ID-based paths, atomic write, thumbnails, tree delete)
  - FRs: FR-002-04, FR-002-08 · Files: `services/storage.py` · Verify: unit tests

## Phase 2: Tests first
- [ ] **T-002-04** [P]: Archive tests: zip-slip, absolute paths, non-image skipped, corrupt image skipped, size/count limits, natural order
  - FRs: FR-002-03 · Files: `tests/api/test_archive.py` · Verify: red
- [ ] **T-002-05** [P]: Project and bubble route tests (create, list, get, rename, delete, bubble CRUD, stale flag, 404 envelopes)
  - FRs: FR-002-01, FR-002-02, FR-002-05, FR-002-11 · Verify: red
- [ ] **T-002-06** [P]: Job tests with the fake pipeline: process flow, SSE event sequence, partial failure, cancel, interrupted-on-startup
  - FRs: FR-002-06, FR-002-07, FR-002-14, FR-002-15 · Verify: red

## Phase 3: Core implementation
- [ ] **T-002-07**: `services/archive.py`: safe extraction and validation
  - FRs: FR-002-03 · Verify: T-002-04 passes
- [ ] **T-002-08**: Project service and routes (multipart upload of ZIP/CBZ or images; skipped-member report)
  - FRs: FR-002-01, FR-002-02 · Verify: AC-002-01, AC-002-10
- [ ] **T-002-09**: Page routes: detail and image variants with ETag/304
  - FRs: FR-002-08 · Verify: AC-002-05
- [ ] **T-002-10**: Bubble service and routes (create, patch, delete; mark page `rendered_stale`)
  - FRs: FR-002-05 · Verify: AC-002-04
- [ ] **T-002-11**: `workers/progress.py` and `workers/runner.py` (FIFO queue, single consumer, to_thread, cancellation token, DB progress)
  - FRs: FR-002-06, FR-002-07, FR-002-14 · Verify: runner unit tests
- [ ] **T-002-12**: `services/processing.py`: per-page units detect/ocr/clean/render plus `process`, wired to the pipeline (001). Persist bubbles and per-item errors
  - FRs: FR-002-04, FR-002-06, FR-002-15 · Verify: AC-002-02, AC-002-03 (with fakes)
- [ ] **T-002-13**: Job routes: create, get, list, SSE events, cancel
  - FRs: FR-002-06, FR-002-07, FR-002-14 · Verify: T-002-06 passes; AC-002-09
- [ ] **T-002-14** [P]: Fonts route (temporary scan of `fonts/`; replaced by the 005 registry)
  - FRs: FR-002-09 · Verify: `GET /api/fonts` lists 6 fonts

## Phase 4: Integration & polish
- [ ] **T-002-15**: Lifespan: model warm-up thread, `/health/ready`, mark running jobs interrupted at startup
  - FRs: FR-002-10 · Verify: AC-002-07; restart test for NFR-002-03
- [ ] **T-002-16**: TTL cleanup loop (only when `DATA_DIR` is not persistent, or always, based on config)
  - FRs: FR-002-12 · Verify: AC-002-08
- [ ] **T-002-17**: OpenAPI export script plus a CI check that `frontend/openapi.json` is up to date
  - FRs: FR-002-13 · Verify: `python -m app.scripts.export_openapi` produces a valid schema
- [ ] **T-002-18**: `slow` end-to-end test with real models on a sample ZIP; manual run of the plan's Verification block
  - FRs: FR-002-01, FR-002-06, FR-002-07 · Verify: plan.md §10 passes

## Coverage check
| FR | Tasks |
|---|---|
| FR-002-01 | T-002-05, T-002-08, T-002-18 |
| FR-002-02 | T-002-05, T-002-08 |
| FR-002-03 | T-002-04, T-002-07 |
| FR-002-04 | T-002-02, T-002-03, T-002-12 |
| FR-002-05 | T-002-05, T-002-10 |
| FR-002-06 | T-002-06, T-002-11, T-002-12, T-002-13 |
| FR-002-07 | T-002-06, T-002-11, T-002-13 |
| FR-002-08 | T-002-03, T-002-09 |
| FR-002-09 | T-002-14 |
| FR-002-10 | T-002-01, T-002-15 |
| FR-002-11 | T-002-01, T-002-05 |
| FR-002-12 | T-002-16 |
| FR-002-13 | T-002-17 |
| FR-002-14 | T-002-06, T-002-11, T-002-13 |
| FR-002-15 | T-002-06, T-002-12 |
