# Spec 001: Core Pipeline Refactor

| Field | Value |
|---|---|
| Status | In Progress |
| Created | 2026-12-13 |
| Depends on | 000 |
| Resolves defects | D-02, D-03, D-05, D-06, D-07, D-10, D-12, D-14, D-15 |

## 1. Summary
Extract the comic-processing logic (detection, OCR, text cleaning, typesetting, legacy matching) into a standalone,
UI-independent, testable Python package. This package is the foundation for the API (002) and every later feature.
It must produce output equivalent to the legacy pipeline while fixing that pipeline's correctness and performance defects.

## 2. User stories
- **US-1**: As a developer, I want to call `detect → ocr → clean → typeset` from plain Python, so that I can use the
  pipeline from an API, a CLI, or tests.
- **US-2**: As an operator, I want models to load once, so that processing a 30-page chapter does not reload them 30 times.
- **US-3**: As a developer, I want OCR to use a supported Gemini model chosen by configuration, so that OCR does not break when a model is retired.

## 3. Functional requirements
| ID | Requirement | Priority |
|---|---|---|
| FR-001-01 | All runtime configuration (API key, Gemini model ID, paths, thresholds, limits) MUST be read through one typed settings object sourced from environment variables or `.env`. | P1 |
| FR-001-02 | Pipeline modules MUST NOT import Streamlit or FastAPI, and MUST NOT read secrets or env vars directly. They receive configuration as arguments. | P1 |
| FR-001-03 | The detection model, the word-detector used for clean-up, and the sentence-embedding model MUST each be loaded at most once per process (lazy, thread-safe) and reused. | P1 |
| FR-001-04 | Image loading MUST accept JPEG, PNG and WebP, MUST validate decodability, and MUST raise a typed `InvalidImageError` instead of crashing on unreadable input. | P1 |
| FR-001-05 | OCR MUST use the current Google GenAI SDK with a configurable model ID (default: a currently supported Gemini Flash model) and the legacy "extract exactly" prompt. | P1 |
| FR-001-06 | OCR of a page's bubbles MUST support bounded concurrency, and MUST retry transient failures (HTTP 429 and 5xx) with exponential backoff. A bubble whose OCR fails returns an error marker, not an exception that aborts the page. | P1 |
| FR-001-07 | Text cleaning MUST accept a page image and a list of bounding boxes and return a cleaned copy of the page, preserving the legacy inpainting behavior (padded word masks, dilation, TELEA radius 15). | P1 |
| FR-001-08 | Text fitting MUST never emit an empty line, MUST break words wider than the box at the character level, and its minimum-size fallback MUST still wrap. It returns the lines, the font size, the line height and the start position. | P1 |
| FR-001-09 | Legacy matching MUST use a single text-normalization function, a single configurable threshold (0–1), and MUST return a new result object without mutating the loaded translations. | P2 |
| FR-001-10 | All directly imported third-party packages (including scikit-learn, or a numpy replacement for it) MUST be declared with pinned versions. | P2 |
| FR-001-11 | Detection MUST return typed bounding boxes (x1, y1, x2, y2, confidence), clamped to the image, sorted in reading order (top-to-bottom, then right-to-left or left-to-right depending on configuration), with zero-area boxes removed. | P1 |
| FR-001-12 | A CLI entry point MUST run the full pipeline on a folder of images, using a translations CSV, so that its output can be compared with the legacy output. | P2 |

## 4. Non-functional requirements
| ID | Requirement |
|---|---|
| NFR-001-01 | Model warm-up happens once. After warm-up, detection plus cleaning of one 1200×1800 page takes ≤ 10 s on 2 vCPUs (OCR excluded). |
| NFR-001-02 | Every public function has type hints and a docstring. `ruff` passes. |
| NFR-001-03 | Unit tests run in < 30 s without network access and without real model weights (using fakes). |
| NFR-001-04 | The API key never appears in logs or exception messages. |

## 5. Acceptance criteria
- **AC-001-01** (FR-001-01, FR-001-02): **Given** no Streamlit installed and `GEMINI_API_KEY` set in the env, **When** the
  pipeline package is imported and `detect_bubbles` is called, **Then** it succeeds, and `grep -r "streamlit\|os.environ" backend/app/pipeline` finds nothing.
- **AC-001-02** (FR-001-03): **Given** a warm process, **When** 5 pages are processed, **Then** the YOLO and keras-ocr constructors are each called exactly once.
- **AC-001-03** (FR-001-04): **Given** a corrupt `.jpg` and a valid `.webp`, **When** they are loaded, **Then** the corrupt file raises `InvalidImageError` and the webp loads as an RGB array.
- **AC-001-04** (FR-001-05, FR-001-06): **Given** a mocked Gemini client that returns 429 twice and then text, **When** a page with 3 bubbles is OCR'd,
  **Then** all 3 texts are returned, the retries are visible in the logs, and the configured model ID was used.
- **AC-001-05** (FR-001-06): **Given** a mocked client that always fails for bubble #2, **When** the page is OCR'd, **Then** bubbles #1 and #3 have text and #2 has `error` set.
- **AC-001-06** (FR-001-08): **Given** the text `"Supercalifragilistic word"` and a 40 px wide box, **When** it is fitted, **Then** no line is empty and every line's width ≤ the box width.
- **AC-001-07** (FR-001-09): **Given** loaded translations, **When** `find_best_match` is called twice with different queries, **Then** the translation entries are unchanged.
- **AC-001-08** (FR-001-07, FR-001-12): **Given** the 3 sample pages and their CSV, **When** the CLI runs, **Then** the output images are produced and a visual diff against the legacy output shows equivalent bubble cleaning and placement (manual check, recorded in the PR).
- **AC-001-09** (FR-001-11): **Given** a detection that returns a box partly outside the image and one zero-area box, **When** `detect_bubbles` runs, **Then** the first box is clamped, the second is dropped, and the results are in reading order.

## 6. Out of scope
- HTTP, persistence and jobs (spec 002).
- Machine translation (spec 003).
- Per-bubble styling options beyond the legacy black text (spec 005). `typeset` accepts a style object whose defaults equal the legacy behavior.

## 7. Open questions
- [ ] Does `comic-text-segmenter.pt` produce `results.masks`? If it does, should cleaning use the segmentation masks instead of keras-ocr (which would let us drop TensorFlow)? *Evaluate in T-001-02. Default: keep keras-ocr for parity.*
- [ ] Default reading direction: right-to-left (manga) or left-to-right? *Default: configurable, LTR.*

## 8. Changelog
| Date | Change |
|---|---|
| 2026-12-13 | Created |
| 2026-12-13 | Approved by maintainer; implementation started on `spec/001-core-pipeline` |
| 2026-12-13 | Plan amended: uv is the Python package manager (lockfile committed, Python 3.11) instead of pip |
| 2026-12-13 | Plan contracts completed while writing the tests: `model_path`/`embedder` are passed in (pipeline reads no settings), OCR retry knobs and transient/permanent error types, row-based reading order |
| 2026-12-13 | Tasks reordered: sample pages are not yet available, so T-001-02 is deferred (it must precede T-001-12) and unit-test fixtures are synthetic |
