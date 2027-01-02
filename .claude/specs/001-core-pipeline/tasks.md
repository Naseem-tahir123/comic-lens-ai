# Tasks 001: Core Pipeline Refactor

Spec: [spec.md](spec.md) · Plan: [plan.md](plan.md)

## Phase 1: Setup
- [x] **T-001-01**: Scaffold the `backend/` project
  - FRs: FR-001-10
  - Files: `backend/pyproject.toml`, `backend/.python-version`, `backend/uv.lock`, `backend/app/__init__.py`, `backend/app/core/config.py`, `backend/app/core/logging.py`, `.gitignore` (`.env`, `data/`)
  - Verify: `uv sync` succeeds; `uv run python -c "from app.core.config import get_settings; print(get_settings().gemini_model)"`
- [x] **T-001-02**: Spike: inspect the YOLO model output (boxes and masks, class names) on the supplied sample page. Record the result in the spec's Open questions and Changelog
  - FRs: FR-001-07, FR-001-11, FR-001-13
  - Files: `.claude/specs/001-core-pipeline/spec.md`
  - Verify: the open question is resolved with evidence (counts and a screenshot); record whether masks can produce the outer polygon and text-safe box
- [x] **T-001-03**: Add test fixtures and fakes (synthetic pages, `corrupt.jpg`, `sample.webp`, FakeDetector, FakeWordDetector, FakeOcrClient)
  - *Unit tests use synthetic fixtures. The supplied reference page is kept locally in the gitignored `samples/local/`; CI uses a synthetic four-region replica (three caption boxes, one oval balloon with a tail, a logo-like mark and textured background) added by T-001-20.*
  - FRs: none (test infrastructure)
  - Files: `backend/tests/conftest.py`, `backend/tests/fixtures/*`
  - Verify: `pytest --collect-only` lists the fixtures

## Phase 2: Tests first
- [x] **T-001-04** [P]: Tests for `types` and `image_io`: BBox clamp/area, webp load, corrupt file raises `InvalidImageError`
  - FRs: FR-001-04 · Files: `tests/pipeline/test_image_io.py` · Verify: the tests fail (red)
- [x] **T-001-05** [P]: Tests for `detect`: clamping, zero-area drop, LTR/RTL order, singleton constructor count
  - FRs: FR-001-03, FR-001-11 · Files: `tests/pipeline/test_detect.py` · Verify: red
- [x] **T-001-06** [P]: Tests for `ocr`: retry on 429, per-bubble error isolation, configured model ID, no key in logs
  - FRs: FR-001-05, FR-001-06 · Files: `tests/pipeline/test_ocr.py` · Verify: red
- [x] **T-001-07** [P]: Tests for `typeset.fit_text`: no empty lines, char-break, width bound, fallback wraps
  - FRs: FR-001-08 · Files: `tests/pipeline/test_typeset.py` · Verify: red
- [x] **T-001-08** [P]: Tests for `matching`: no mutation, threshold 0..1, encoding fallback, single normalizer
  - FRs: FR-001-09 · Files: `tests/pipeline/test_matching.py` · Verify: red
- [x] **T-001-18** [P]: Tests for `TextRegion`: synthetic four-region page and sample geometry (three captions + one tailed balloon + logo excluded), safe-box containment, `CanvasMismatchError`
  - FRs: FR-001-13, FR-001-14 · Files: `tests/pipeline/test_regions.py`, `tests/conftest.py` · Verify: red
- [x] **T-001-19** [P]: Fidelity tests: cleaning changes no pixel outside safe boxes and no border/tail pixel; long translations draw no ink outside the safe box; PNG/JPEG/WebP preserve dimensions
  - FRs: FR-001-07, FR-001-14, FR-001-15, FR-001-16 · Files: `tests/pipeline/test_fidelity.py` · Verify: red

## Phase 3: Core implementation
- [x] **T-001-09**: Implement `types.py`, `image_io.py`, `text.py`
  - FRs: FR-001-04, FR-001-09 · Verify: `pytest tests/pipeline/test_image_io.py`
- [x] **T-001-10**: Implement `models.py` (thread-safe lazy singletons) and `detect.py`
  - FRs: FR-001-02, FR-001-03, FR-001-11 · Verify: `pytest tests/pipeline/test_detect.py`
- [x] **T-001-11**: Implement `ocr.py` (GeminiOcrClient on `google-genai`, tenacity retry, ThreadPool concurrency)
  - FRs: FR-001-01, FR-001-05, FR-001-06 · Verify: `pytest tests/pipeline/test_ocr.py`
- [x] **T-001-20**: Add `TextRegion`, `CanvasMismatchError`, `detect_regions()`; derive safe boxes from T-001-02 masks or conservative insets; keep `detect_bubbles()` as a compatibility wrapper; add the synthetic four-region fixture
  - FRs: FR-001-13, FR-001-14 · Verify: T-001-18 passes
- [x] **T-001-12**: Implement `clean.py`: mask-limited text removal inside `text_box` (local background fill, TELEA fallback only through the mask; keras-ocr behind a lock)
  - FRs: FR-001-07, FR-001-15 · Verify: T-001-19's cleaning tests pass; the `slow` test produces a cleaned page with unchanged borders, tails and artwork
- [x] **T-001-13**: Implement `typeset.py` (`fit_text` fixes, `typeset_page` with `TextStyle`)
  - FRs: FR-001-08 · Verify: `pytest tests/pipeline/test_typeset.py`
- [x] **T-001-14**: Implement `matching.py` (batch encode, numpy cosine, immutable result)
  - FRs: FR-001-09, FR-001-10 · Verify: `pytest tests/pipeline/test_matching.py`
- [x] **T-001-21**: Implement `render_page()` with clipping to `text_box`, `assert_same_canvas()`, and keep `typeset_page()` as a compatibility wrapper
  - FRs: FR-001-08, FR-001-14, FR-001-16 · Verify: T-001-19's rendering tests pass; existing typeset tests still pass

## Phase 4: Integration & polish
- [x] **T-001-15**: Add the CLI `app.cli run` (full pipeline, legacy CSV matching) and a `slow` end-to-end test using `samples/local/` when present
  - FRs: FR-001-12, FR-001-14 · Files: `backend/app/cli.py`, `tests/test_cli.py` · Verify: the CLI writes same-dimension output images for the samples
- [x] **T-001-16**: Parity/fidelity check on the supplied sample: four regions, unchanged logo/borders/tail/artwork outside safe boxes; record before/after images in the PR (local files only)
  - FRs: FR-001-07, FR-001-12, FR-001-13, FR-001-15 · Verify: AC-001-08 and AC-001-10…13 are signed off
- [x] **T-001-17**: Static checks: ruff clean, grep guards for framework/env imports and image-generation calls in `pipeline/`, coverage ≥ 80% for `pipeline/`
  - FRs: FR-001-02, FR-001-14 · Verify: the Verification block in plan.md passes

- [x] **T-001-22**: Cover source glyphs clipped by tight detector boxes in the safe box, with a regression test and reference-sample check
  - FRs: FR-001-07, FR-001-13, FR-001-15 · Files: `backend/app/pipeline/detect.py`, `backend/app/pipeline/clean.py`, `backend/tests/pipeline/test_regions.py`, `backend/tests/pipeline/test_fidelity.py`
  - Verify: synthetic clipped-glyph caption and AC-001-14 pass; the reference sample's caption 2 is clean after a full run

## Coverage check
| FR | Tasks |
|---|---|
| FR-001-01 | T-001-01, T-001-11 |
| FR-001-02 | T-001-10, T-001-17 |
| FR-001-03 | T-001-05, T-001-10 |
| FR-001-04 | T-001-04, T-001-09 |
| FR-001-05 | T-001-06, T-001-11 |
| FR-001-06 | T-001-06, T-001-11 |
| FR-001-07 | T-001-02, T-001-12, T-001-16, T-001-19, T-001-22 |
| FR-001-08 | T-001-07, T-001-13, T-001-21 |
| FR-001-09 | T-001-08, T-001-09, T-001-14 |
| FR-001-10 | T-001-01, T-001-14 |
| FR-001-11 | T-001-02, T-001-05, T-001-10 |
| FR-001-12 | T-001-15, T-001-16 |
| FR-001-13 | T-001-02, T-001-16, T-001-18, T-001-20, T-001-22 |
| FR-001-14 | T-001-18, T-001-20, T-001-21, T-001-15, T-001-17 |
| FR-001-15 | T-001-12, T-001-16, T-001-19, T-001-22 |
| FR-001-16 | T-001-19, T-001-21 |
