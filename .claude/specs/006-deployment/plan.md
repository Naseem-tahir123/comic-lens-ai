# Plan 006: Deployment

| Field | Value |
|---|---|
| Spec | [spec.md](spec.md) |
| Status | Draft |

## 1. Technical approach

### Dockerfile (repo root, multi-stage)
```dockerfile
# ---- stage 1: frontend ----
FROM node:20-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build                      # → /web/dist

# ---- stage 2: runtime ----
FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 curl \
    && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH \
    HF_HOME=/home/user/.cache/huggingface KERAS_HOME=/home/user/.keras \
    APP_ENV=production PORT=7860
WORKDIR /home/user/app
ENV UV_PROJECT_ENVIRONMENT=/home/user/venv UV_COMPILE_BYTECODE=1 UV_NO_CACHE=1 PATH=/home/user/venv/bin:$PATH
COPY --chown=user backend/pyproject.toml backend/uv.lock backend/.python-version backend/
RUN cd backend && uv sync --locked --no-dev --no-install-project   # CPU torch via uv index config
COPY --chown=user backend/ backend/
RUN cd backend && uv sync --locked --no-dev
COPY --chown=user model/ model/
COPY --chown=user fonts/ fonts/
COPY --chown=user --from=web /web/dist frontend/dist
RUN python -m app.scripts.prefetch_models     # keras-ocr + sentence-transformers weights (FR-006-04)
EXPOSE 7860
HEALTHCHECK CMD curl -fs localhost:7860/api/health/live || exit 1
CMD ["uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "7860", "--workers", "1"]
```
(The exact dependency-install split is tuned in T-006-02 for layer caching. CPU-only torch keeps NFR-006-01.)

### SPA serving (`app/main.py`)
Mount `frontend/dist/assets` at `/assets` with `Cache-Control: public, max-age=31536000, immutable`. A catch-all
`GET /{path:path}` returns `index.html` (`no-cache`) unless the path starts with `api/`, in which case it returns the 404 envelope.
This is enabled only when `frontend/dist` exists, so the backend still runs standalone in development.

### Data dir resolution (`core/config.py`)
`data_dir` defaults to `/data` if `os.access("/data", W_OK)`, else `/home/user/app/data`. `ttl_cleanup_enabled` defaults to `not persistent`.

### Space README front matter
```yaml
---
title: Comic Lens AI
emoji: 📉
colorFrom: red
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---
```
The body covers features, required secret `GEMINI_API_KEY`, optional variables (`GEMINI_MODEL`, `PROJECT_TTL_HOURS`, limits), local dev, and the architecture link to `.claude/specs`.

### Local development
- `Makefile` (or `scripts/dev.ps1` + `scripts/dev.sh` for Windows/Unix) runs `uvicorn --reload` on :7860 and `npm run dev` on :5173 (with the proxy) in parallel.
- `docker-compose.yml` builds the image and mounts a `data` volume at `/data`.
- A `.env.example` lists all settings. `.env` is git-ignored.

### CI (`.github/workflows/ci.yml`)
Jobs:
1. **backend**: `astral-sh/setup-uv` with cache, then `uv sync --locked` (CPU wheels), `uv run ruff check`, `uv run pytest -m "not slow"`, and an OpenAPI drift check (`export_openapi | diff - frontend/openapi.json`).
2. **frontend**: setup Node 20, then `npm ci`, `typecheck`, `lint`, `test`, `build`.
3. **docker** (needs 1 and 2): `docker build` with buildx cache (no push).

### Legacy retirement (FR-006-09)
After 001's parity sign-off and a successful Space deploy: delete the legacy files in one commit titled `T-006-10: retire streamlit app`.
Rollback: `git revert <sha>`, then restore `sdk: streamlit` in the README and push to `hf`. Document this in `docs/DEPLOY.md`.

## 2. File layout
```
Dockerfile  .dockerignore  docker-compose.yml  .env.example  Makefile  scripts/dev.{sh,ps1}
.github/workflows/ci.yml
backend/app/scripts/prefetch_models.py
backend/app/main.py            # (modify) SPA mount + catch-all
backend/app/core/config.py     # (modify) data_dir and ttl defaults
README.md                      # (modify) front matter + docs
docs/DEPLOY.md                 # HF deploy, secrets, LFS, dual remotes, rollback
```

## 3. Reuse
| Existing | Use |
|---|---|
| `.gitattributes` LFS rules (`*.pt`) | Unchanged; the model ships via LFS into the build context |
| README front matter (title, emoji, colors) | Kept; only the SDK fields change |

## 4. Dependencies
No new runtime dependencies. CI uses standard GitHub Actions (`actions/checkout`, `setup-python`, `setup-node`, `docker/setup-buildx-action`, `docker/build-push-action`).

## 5. Constitution gates
- [x] I: Coverage table
- [x] II–III: n/a
- [x] IV: The secret comes only from the HF Space secret or a local `.env`; `.env` is in `.gitignore` and `.dockerignore`
- [x] V: The `/api` 404 returns the envelope, never the SPA
- [x] VI: CI enforces tests
- [x] VII: **Core of this spec**: port 7860, UID 1000, single container, `/data` or ephemeral storage
- [x] VIII: `.dockerignore` excludes `.git`, `data/`, `.env`, `node_modules`
- [x] IX: Legacy is removed only after parity sign-off
- [x] X: No new runtime dependencies

## 6. Complexity / deviations
None.

## 7. Risks & mitigations
| Risk | Mitigation |
|---|---|
| The image exceeds the HF build time or size limits | CPU wheels, `--no-cache-dir`, `.dockerignore`. Long-term, drop TensorFlow if YOLO masks suffice (001 open question) |
| LFS model missing in the build context | The Docker build fails fast: `prefetch_models` asserts the model file exists and its size is > 1 MB (not an LFS pointer) |
| The free Space sleeps and loses ephemeral data | Documented; TTL messaging in the UI; optional `/data` |

## 8. Verification
```bash
docker build -t comic-lens .
docker run --rm -p 7860:7860 -e GEMINI_API_KEY=dummy comic-lens &
curl -s localhost:7860/api/health/live && curl -s localhost:7860/ | head -5 && curl -s localhost:7860/api/nope
docker run --rm comic-lens id -u                                  # 1000
docker run --rm --network none -e GEMINI_API_KEY=x comic-lens     # check /ready → models_loaded true
git push hf main                                                  # then open the Space URL
```

Live fidelity walk (T-006-09): upload the supplied sample → leave source auto/target English → Localize → download the
rendered PNG. Confirm it has the original width and height, the four text regions are English, and the logo, caption
borders, balloon tail and artwork outside the text-safe boxes are unchanged. Compare with the original in hold-to-compare
mode.
