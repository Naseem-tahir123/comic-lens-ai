# Tasks 006: Deployment

Spec: [spec.md](spec.md) · Plan: [plan.md](plan.md)

> T-006-01 … T-006-05 can start as soon as spec 002's skeleton exists (the "deployment skeleton"), which keeps the Space deployable early.
> T-006-09 and T-006-10 come last.

## Phase 1: Skeleton
- [ ] **T-006-01**: Data-dir resolution (`/data` vs ephemeral) and the TTL default; `.env.example`; `.gitignore` and `.dockerignore`
  - FRs: FR-006-05 · Verify: unit test of the resolution logic; AC-006-04 (logs)
- [ ] **T-006-02**: Multi-stage `Dockerfile` (CPU wheels, UID 1000, port 7860, HEALTHCHECK); placeholder frontend build if 004 has not started
  - FRs: FR-006-01, FR-006-02, FR-006-11 · Verify: `docker build` succeeds; AC-006-02
- [ ] **T-006-03**: `prefetch_models.py` (keras-ocr and sentence-transformers weights; LFS pointer guard), run during the image build
  - FRs: FR-006-04 · Verify: AC-006-03
- [ ] **T-006-04**: SPA mount and catch-all in `main.py` (with `/api` excluded)
  - FRs: FR-006-03 · Verify: AC-006-01; pytest for the catch-all behavior
- [ ] **T-006-05**: README front matter → `sdk: docker`, `app_port: 7860`, plus docs; set the `GEMINI_API_KEY` secret in Space settings; first push to `hf`
  - FRs: FR-006-06, FR-006-10 · Verify: AC-006-05 (the Space shows the health endpoint or SPA placeholder)

## Phase 2: Developer experience & CI
- [ ] **T-006-06** [P]: `Makefile` / `scripts/dev.{sh,ps1}` and `docker-compose.yml`
  - FRs: FR-006-07 · Verify: AC-006-07
- [ ] **T-006-07** [P]: `.github/workflows/ci.yml` (backend, frontend, docker jobs; OpenAPI drift check)
  - FRs: FR-006-08 · Verify: AC-006-06 (a deliberately failing test on a branch makes CI red)
- [ ] **T-006-08**: `docs/DEPLOY.md` (HF deploy, secrets, LFS, dual remotes `origin` and `hf`, persistent storage, rollback)
  - FRs: FR-006-09, FR-006-10 · Verify: a peer follows the doc from a fresh clone

## Phase 3: Cut-over
- [ ] **T-006-09**: Full deploy of the finished app (001–005) to the Space; walk through the 004 ACs on the live URL; run the sample Localize/fidelity walk (original dimensions, 4 English regions, untouched logo/borders/tail); measure cold start (NFR-006-02)
  - FRs: FR-006-01 … FR-006-06 · Verify: plan.md §8 passes on the live Space, including the fidelity walk
- [ ] **T-006-10**: Retire the legacy Streamlit files and root `requirements.txt` (after the parity sign-off in T-001-16 / T-005-11)
  - FRs: FR-006-09 · Verify: the repo has no `streamlit` references (`grep -r streamlit` returns only docs); CI is green; the Space is still healthy

## Coverage check
| FR | Tasks |
|---|---|
| FR-006-01 | T-006-02, T-006-09 |
| FR-006-02 | T-006-02 |
| FR-006-03 | T-006-04 |
| FR-006-04 | T-006-03 |
| FR-006-05 | T-006-01 |
| FR-006-06 | T-006-05 |
| FR-006-07 | T-006-06 |
| FR-006-08 | T-006-07 |
| FR-006-09 | T-006-08, T-006-10 |
| FR-006-10 | T-006-05, T-006-08 |
| FR-006-11 | T-006-02 |
