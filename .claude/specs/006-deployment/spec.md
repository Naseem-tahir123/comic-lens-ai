# Spec 006: Deployment

| Field | Value |
|---|---|
| Status | Draft |
| Created | 2026-12-13 |
| Depends on | 002, 004 |
| Resolves defects | none directly (operational) |

## 1. Summary
Package the backend and frontend into one container image that runs on the existing Hugging Face Space (switched from
the Streamlit SDK to the Docker SDK) and the same way locally. Add CI so every change is linted, tested and built
before it reaches the Space, and retire the legacy Streamlit app once parity is confirmed.

## 2. User stories
- **US-1**: As the maintainer, I want `git push hf main` to deploy the new app at the same Space URL.
- **US-2**: As a developer, I want one command to run the backend and frontend locally with hot reload.
- **US-3**: As the maintainer, I want CI to block broken builds, so that the public Space never breaks.

## 3. Functional requirements
| ID | Requirement | Priority |
|---|---|---|
| FR-006-01 | A multi-stage container build MUST produce one image: stage 1 builds the frontend, and stage 2 is the Python runtime with the backend, the built SPA, the detector model and the fonts. | P1 |
| FR-006-02 | The container MUST listen on port 7860, run as a non-root user with UID 1000, and write only to `DATA_DIR` and the model caches. | P1 |
| FR-006-03 | The backend MUST serve the SPA: static assets with long-lived caching, `index.html` for any non-`/api` path (client-side routing), and `/api/*` never falling through to the SPA. | P1 |
| FR-006-04 | Third-party model weights (keras-ocr detector, sentence-transformers) MUST be downloaded at image build time into the image, so that cold starts don't download them. | P1 |
| FR-006-05 | `DATA_DIR` MUST default to `/data` when that path exists and is writable (HF persistent storage), and to an in-container directory otherwise. TTL cleanup (FR-002-12) MUST be enabled automatically when storage is ephemeral. | P1 |
| FR-006-06 | The Space's README front matter MUST declare `sdk: docker` and `app_port: 7860`, and document the required secret `GEMINI_API_KEY` and the optional variables. | P1 |
| FR-006-07 | Local development MUST be possible with one command that runs uvicorn (reload) and Vite (HMR) together, and with `docker compose up` for a production-like run. | P2 |
| FR-006-08 | CI (GitHub Actions on push and PR) MUST run: backend ruff + pytest (excluding `slow`), frontend typecheck + lint + test + build, an OpenAPI drift check, and a container build. | P1 |
| FR-006-09 | Once parity is accepted, the legacy Streamlit files (`app.py`, `image_processing.py`, `text_extraction.py`, `translation_matching.py`) and the root `requirements.txt` MUST be removed, and a rollback procedure documented. | P2 |
| FR-006-10 | Deployment to the Space MUST be documented (push to the `hf` remote, LFS for binaries, setting secrets), along with keeping `origin` (GitHub) in sync. | P2 |
| FR-006-11 | The container MUST define a health check that uses `/api/health/live`. | P2 |

## 4. Non-functional requirements
| ID | Requirement |
|---|---|
| NFR-006-01 | Image size ≤ 6 GB (CPU-only torch and tensorflow wheels). |
| NFR-006-02 | Cold start to `/api/health/live` OK in ≤ 30 s, and to `ready` (models loaded) in ≤ 120 s on the HF CPU basic tier. |
| NFR-006-03 | CI runs in ≤ 15 min. |

## 5. Acceptance criteria
- **AC-006-01** (FR-006-01, FR-006-02, FR-006-03): **Given** the built image, **When** it runs with `-p 7860:7860`, **Then** `/` serves the SPA, `/projects/abc` also serves `index.html`, `/api/health/live` returns JSON, and `/api/nope` returns a 404 envelope (not HTML).
- **AC-006-02** (FR-006-02): **Given** the running container, **When** `id -u` is run inside it, **Then** the output is `1000`.
- **AC-006-03** (FR-006-04): **Given** the container runs with networking disabled (`--network none`) and a fake Gemini key, **When** readiness is checked, **Then** `models_loaded` becomes true.
- **AC-006-04** (FR-006-05): **Given** a container with no `/data`, **When** it starts, **Then** the logs show the ephemeral data dir and TTL cleanup enabled. With `-v vol:/data`, data persists across restarts.
- **AC-006-05** (FR-006-06, FR-006-10): **Given** a push to `hf main`, **When** the Space builds, **Then** the app is live at the existing Space URL and `ready` reports `ocr_configured: true`.
- **AC-006-06** (FR-006-08): **Given** a PR that breaks a backend test, **When** CI runs, **Then** the workflow fails on the pytest job.
- **AC-006-07** (FR-006-07): **Given** a fresh clone, **When** the documented dev command is run, **Then** the UI on Vite's port talks to the API with hot reload on both sides.

## 6. Out of scope
- GPU Spaces, autoscaling, and custom domains.
- Automated deploy from GitHub to HF (possible later through a GitHub Action with an `HF_TOKEN` secret).

## 7. Open questions
- [ ] Should CI deploy to the Space automatically on merges to `main`? *Default: no. Push to `hf` manually until the app is stable.*
- [ ] Enable HF persistent storage? *(Shared with 002.)*

## 8. Changelog
| Date | Change |
|---|---|
| 2026-12-13 | Created |
| 2026-12-13 | Plan amended: Docker image and CI use uv (`uv sync --locked`) and Python 3.11, matching 001 |
| 2027-01-01 | Verification extended with the sample page localization/fidelity walk (AC-001-10…13, AC-005-11) |
