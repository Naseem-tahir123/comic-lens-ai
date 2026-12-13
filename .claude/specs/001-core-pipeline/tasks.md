# Tasks 001: Core Pipeline Refactor

Spec: [spec.md](spec.md) · Plan: [plan.md](plan.md)

## Phase 1: Setup
- [x] **T-001-01**: Scaffold the `backend/` project
  - FRs: FR-001-10
  - Files: `backend/pyproject.toml`, `backend/.python-version`, `backend/uv.lock`, `backend/app/__init__.py`, `backend/app/core/config.py`, `backend/app/core/logging.py`, `.gitignore` (`.env`, `data/`)
  - Verify: `uv sync` succeeds; `uv run python -c "from app.core.config import get_settings; print(get_settings().gemini_model)"`
- [ ] **T-001-02**: Spike: inspect the YOLO model output (boxes and masks, class names) on the sample pages. Record the result in the spec's Open questions and Changelog
  - *Deferred until the maintainer supplies the sample pages. Must be done before T-001-12 (its result decides the cleaning approach).*
  - FRs: FR-001-07, FR-001-11
  - Files: `.claude/specs/001-core-pipeline/spec.md`
  - Verify: the open question is resolved with evidence (counts and a screenshot)
- [ ] **T-001-03**: Add test fixtures and fakes (synthetic pages, `corrupt.jpg`, `sample.webp`, FakeDetector, FakeWordDetector, FakeOcrClient)
  - *Unit tests use synthetic fixtures. Downscaled copies of the real sample pages are added to `tests/fixtures/samples/` when supplied (T-001-02) and used by the `slow` tests and T-001-16.*
  - FRs: none (test infrastructure)
  - Files: `backend/tests/conftest.py`, `backend/tests/fixtures/*`
  - Verify: `pytest --collect-only` lists the fixtures

## Phase 2: Tests first
- [ ] **T-001-04** [P]: Tests for `types` and `image_io`: BBox clamp/area, webp load, corrupt file raises `InvalidImageError`
  - FRs: FR-001-04 · Files: `tests/pipeline/test_image_io.py` · Verify: the tests fail (red)
- [ ] **T-001-05** [P]: Tests for `detect`: clamping, zero-area drop, LTR/RTL order, singleton constructor count
  - FRs: FR-001-03, FR-001-11 · Files: `tests/pipeline/test_detect.py` · Verify: red
- [ ] **T-001-06** [P]: Tests for `ocr`: retry on 429, per-bubble error isolation, configured model ID, no key in logs
  - FRs: FR-001-05, FR-001-06 · Files: `tests/pipeline/test_ocr.py` · Verify: red
- [ ] **T-001-07** [P]: Tests for `typeset.fit_text`: no empty lines, char-break, width bound, fallback wraps
  - FRs: FR-001-08 · Files: `tests/pipeline/test_typeset.py` · Verify: red
- [ ] **T-001-08** [P]: Tests for `matching`: no mutation, threshold 0..1, encoding fallback, single normalizer
  - FRs: FR-001-09 · Files: `tests/pipeline/test_matching.py` · Verify: red

## Phase 3: Core implementation
- [ ] **T-001-09**: Implement `types.py`, `image_io.py`, `text.py`
  - FRs: FR-001-04, FR-001-09 · Verify: `pytest tests/pipeline/test_image_io.py`
- [ ] **T-001-10**: Implement `models.py` (thread-safe lazy singletons) and `detect.py`
  - FRs: FR-001-02, FR-001-03, FR-001-11 · Verify: `pytest tests/pipeline/test_detect.py`
- [ ] **T-001-11**: Implement `ocr.py` (GeminiOcrClient on `google-genai`, tenacity retry, ThreadPool concurrency)
  - FRs: FR-001-01, FR-001-05, FR-001-06 · Verify: `pytest tests/pipeline/test_ocr.py`
- [ ] **T-001-12**: Implement `clean.py` (port of `inpaint_text`; keras-ocr behind a lock)
  - FRs: FR-001-07 · Verify: the `slow` test produces a cleaned page; manual visual check
- [ ] **T-001-13**: Implement `typeset.py` (`fit_text` fixes, `typeset_page` with `TextStyle`)
  - FRs: FR-001-08 · Verify: `pytest tests/pipeline/test_typeset.py`
- [ ] **T-001-14**: Implement `matching.py` (batch encode, numpy cosine, immutable result)
  - FRs: FR-001-09, FR-001-10 · Verify: `pytest tests/pipeline/test_matching.py`

## Phase 4: Integration & polish
- [ ] **T-001-15**: Add the CLI `app.cli run` (full pipeline, legacy CSV matching) and a `slow` end-to-end test
  - FRs: FR-001-12 · Files: `backend/app/cli.py`, `tests/test_cli.py` · Verify: the CLI writes output images for the samples
- [ ] **T-001-16**: Parity check against legacy output on the 3 samples; record before/after images in the PR
  - FRs: FR-001-07, FR-001-12 · Verify: AC-001-08 is signed off
- [ ] **T-001-17**: Static checks: ruff clean, grep guard for framework/env imports in `pipeline/`, coverage ≥ 80% for `pipeline/`
  - FRs: FR-001-02 · Verify: the Verification block in plan.md passes

## Coverage check
| FR | Tasks |
|---|---|
| FR-001-01 | T-001-01, T-001-11 |
| FR-001-02 | T-001-10, T-001-17 |
| FR-001-03 | T-001-05, T-001-10 |
| FR-001-04 | T-001-04, T-001-09 |
| FR-001-05 | T-001-06, T-001-11 |
| FR-001-06 | T-001-06, T-001-11 |
| FR-001-07 | T-001-02, T-001-12, T-001-16 |
| FR-001-08 | T-001-07, T-001-13 |
| FR-001-09 | T-001-08, T-001-09, T-001-14 |
| FR-001-10 | T-001-01, T-001-14 |
| FR-001-11 | T-001-02, T-001-05, T-001-10 |
| FR-001-12 | T-001-15, T-001-16 |
