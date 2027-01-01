# Plan 002: Backend API

| Field | Value |
|---|---|
| Spec | [spec.md](spec.md) |
| Status | Draft |

## 1. Technical approach
- **FastAPI** app (`app.main:create_app`), served by uvicorn with one worker. All routes live under `/api`.
- **Persistence**: SQLite through SQLModel at `{DATA_DIR}/app.db`. WAL mode is enabled. The uploaded original is stored
  byte-for-byte at `{DATA_DIR}/projects/{project_id}/pages/{page_id}/original.<original-ext>` and served with its
  original media type. Derived PNGs live beside it at `clean.png`, `rendered.png` and `thumb.png`. Clean and rendered
  images MUST have the decoded original width and height; only `thumb.png` may be resized (FR-002-16).
- **IDs**: ULIDs (sortable, unguessable enough for single-tenant use).
- **Job runner**: an in-process `JobRunner` with an `asyncio.Queue` and one consumer task. Each unit of work runs in
  `asyncio.to_thread(...)` so the event loop stays responsive. Progress is written to the DB and published to
  in-memory subscribers (`asyncio.Queue` per SSE client). There is no Redis (Constitution VII).
- **Services layer** (`app/services/`): orchestrates the pipeline (001) plus persistence. Routes stay thin.
- **Startup (lifespan)**: create the DB, mark `running` jobs as `failed/interrupted` (NFR-002-03), warm up the models
  in a background thread (readiness reflects progress), and start the job consumer and the TTL cleanup loop.

```
Route ─▶ Service ─▶ Repository (SQLModel) ─▶ SQLite
                └─▶ JobRunner.enqueue ─▶ worker ─▶ pipeline.* (to_thread) ─▶ files + DB ─▶ ProgressBus ─▶ SSE
```

## 2. File layout
```
backend/app/
  main.py                    # create_app(), lifespan, router include, exception handlers, (006) static mount
  core/config.py             # + data_dir, limits, ttl_hours, cors_origins
  core/errors.py             # AppError(code, status, message, details) + handlers → envelope
  core/db.py                 # engine, session dependency, init_db()
  core/ids.py                # new_id() → ULID str
  models/                    # SQLModel tables: project.py, page.py, bubble.py, job.py
  schemas/                   # Pydantic I/O: project.py, page.py, bubble.py, job.py, common.py
  services/
    storage.py               # path helpers, safe write, delete tree, thumbnail
    archive.py               # safe ZIP/CBZ extraction (FR-002-03)
    projects.py              # create/list/get/rename/delete
    bubbles.py               # CRUD, mark page stale
    processing.py            # detect/ocr/clean/render units per page (call pipeline); canvas/region guards
    cleanup.py               # TTL sweeper
  workers/
    runner.py                # JobRunner, cancellation tokens
    progress.py              # ProgressBus pub/sub
  api/routes/
    health.py  projects.py  pages.py  bubbles.py  jobs.py  fonts.py
  scripts/export_openapi.py  # writes openapi.json (FR-002-13)
backend/tests/api/test_*.py  # httpx AsyncClient + fake pipeline
```

## 3. Data models
```
Project(id, name, source_lang?, target_lang?, created_at, updated_at, settings_json)
Page(id, project_id→, index, original_name, original_format, width, height,
     has_clean: bool, has_rendered: bool, rendered_stale: bool,
     status: pending|detected|ocr_done|cleaned|rendered|error, error?)
Bubble(id, page_id→, order, x1, y1, x2, y2, confidence, source: auto|manual,
       kind: speech|caption|unknown, text_box_json, polygon_json?, source_style_json?,
       ocr_text?, ocr_error?, translation?, translation_status: untranslated|machine|edited|approved,
       style_json?, updated_at)
Job(id, project_id→, kind: detect|ocr|clean|render|process|localize|translate|import|export, target_json,
    state: queued|running|completed|completed_with_errors|failed|cancelled,
    total, done, current?, errors_json, created_at, started_at?, finished_at?)
```
`translation_status`, `localize`, `translate`, `import` and `export` are defined here and implemented in 003/005;
the enum reserves them from 002. `style_json` is used by 005. `text_box_json` is the inner safe area in page pixels
(`{x1,y1,x2,y2}`); when absent it defaults to the outer bbox inset by 3 px, clamped to a positive area. Cascade deletes
go Project → Page → Bubble and Project → Job.

## 4. API contract (all under `/api`)
| Method | Path | Body / Query | Returns |
|---|---|---|---|
| GET | `/health/live` | n/a | `{status:"ok"}` |
| GET | `/health/ready` | n/a | `{models_loaded, ocr_configured, gemini_model}` |
| POST | `/projects` | multipart: `name`, `source_lang?`, `target_lang?`, `files[]` (zip/cbz/images), `auto_process?=true` | `ProjectCreated{project, skipped[], job?}` 201 |
| GET | `/projects` | n/a | `ProjectSummary[]` |
| GET | `/projects/{pid}` | n/a | `ProjectDetail{…, pages: PageOut[]}` |
| PATCH | `/projects/{pid}` | `{name?, source_lang?, target_lang?}` | `ProjectDetail` |
| DELETE | `/projects/{pid}` | n/a | 204 |
| GET | `/pages/{page_id}` | n/a | `PageDetail{…, bubbles: BubbleOut[]}` |
| GET | `/pages/{page_id}/image` | `variant=original\|clean\|rendered\|thumb` | original bytes + original media type, or derived image/png; ETag, `Cache-Control: no-cache` |
| POST | `/pages/{page_id}/bubbles` | `{bbox, kind?, text_box?, polygon?, ocr_text?, translation?}` | `BubbleOut` 201 |
| PATCH | `/bubbles/{bid}` | `{bbox?, kind?, text_box?, polygon?, ocr_text?, translation?, translation_status?, style?, order?}` | `BubbleOut` |
| DELETE | `/bubbles/{bid}` | n/a | 204 |
| POST | `/projects/{pid}/jobs` | `{kind, page_ids?, bubble_ids?, options?}` | `JobOut` 202 |
| GET | `/jobs/{jid}` | n/a | `JobOut` |
| GET | `/jobs/{jid}/events` | n/a | `text/event-stream`: `progress`, `item_error`, `done` events (JSON data) |
| POST | `/jobs/{jid}/cancel` | n/a | `JobOut` |
| GET | `/projects/{pid}/jobs` | `active?=bool` | `JobOut[]` |
| GET | `/fonts` | n/a | `FontOut[]` (registry from 005; initially scans `fonts/`) |

Error codes: `project_not_found`, `page_not_found`, `bubble_not_found`, `job_not_found`, `variant_not_ready`,
`upload_invalid`, `upload_too_large`, `no_valid_images`, `job_conflict`, `ocr_not_configured`, `canvas_mismatch`,
`validation_error`, `internal_error`.

## 5. Reuse
| Existing | New location |
|---|---|
| `app.py:39-49` temp-dir + ZIP extraction | `services/archive.py` (rewritten to be safe) |
| `app.py:57-62, 137-140` image walk | `services/archive.py` with natural sort and decode validation |
| uploaded bytes | `services/storage.py::save_original` | Kept untouched instead of re-encoding as PNG (FR-002-16) |
| `pipeline.*` (001) | called only from `services/processing.py` | Region safe boxes, canvas guard and clipped rendering enforced in units |

## 6. Dependencies
| Package | Why |
|---|---|
| fastapi, uvicorn[standard] | API server |
| sqlmodel | Typed ORM on SQLite with Pydantic integration |
| python-multipart | Multipart uploads |
| sse-starlette | Standards-compliant SSE with keep-alive pings |
| python-ulid | IDs |
| natsort | Natural page ordering |
| dev: httpx, pytest-asyncio | API tests |

## 7. Constitution gates
- [x] I: FR→task coverage table in tasks.md
- [x] II: Bubbles are persisted with ULIDs; render reads the stored translation, with no re-OCR
- [x] III: Routes → services → pipeline; the pipeline stays untouched by FastAPI
- [x] IV: Readiness exposes only a boolean for the key
- [x] V: Pydantic schemas; the error envelope; OpenAPI export
- [x] VI: API tests with a fake pipeline and mocked OCR
- [x] VII: Single worker, SQLite, `DATA_DIR`, TTL cleanup
- [x] VIII: `archive.py` limits and sanitization; storage paths built only from IDs
- [x] IX: `process` reproduces the legacy detect/OCR/clean steps; parity is bounded by the text-safe regions
- [x] X: Each dependency justified above
- [x] XI: Originals are stored unchanged; clean/rendered variants keep page dimensions; clean/render units reject dimension changes and never call image generation

## 8. Complexity / deviations
None.

## 9. Risks & mitigations
| Risk | Mitigation |
|---|---|
| A long CPU job starves the event loop | Run every unit with `asyncio.to_thread`; one job at a time |
| SSE is buffered by the HF proxy | Ping every 15 s from sse-starlette; the frontend falls back to polling `/jobs/{id}` |
| SQLite write contention between the worker thread and requests | WAL mode, short sessions, one session per unit of work |

## 10. Verification
```bash
cd backend && pytest -q tests/api
uvicorn app.main:app --port 7860 &
curl -s localhost:7860/api/health/ready
curl -s -F name=demo -F files=@../samples/chapter.zip localhost:7860/api/projects
curl -N localhost:7860/api/jobs/<jid>/events          # watch progress until "done"
python -m app.scripts.export_openapi > ../frontend/openapi.json
```
Open `/docs` and walk through AC-002-01 … AC-002-10.
