# Spec 001: Core Pipeline Refactor

| Field | Value |
|---|---|
| Status | Done |
| Created | 2026-12-13 |
| Depends on | 000 |
| Resolves defects | D-02, D-03, D-05, D-06, D-07, D-10, D-12, D-14, D-15 |

## 1. Summary
Extract the comic-processing logic (detection, OCR, text cleaning, typesetting, legacy matching) into a standalone,
UI-independent, testable Python package. This package is the foundation for the API (002) and every later feature.
It must produce output equivalent to the legacy pipeline while fixing that pipeline's correctness and performance defects,
and it must edit text non-destructively: the original page is never regenerated, its dimensions never change, and
pixels outside explicit text-safe regions stay untouched (Constitution XI).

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
| FR-001-07 | Text cleaning MUST accept a page image and a list of text regions and return a cleaned copy of the page. Only pixels belonging to original glyphs inside each region's text-safe area MAY change; all other pixels MUST be identical. Fill uses the local background, with the legacy padded/dilated masks and TELEA radius 15 as fallback, and the result is composited through the mask so borders, balloon tails and artwork are preserved. | P1 |
| FR-001-08 | Text fitting MUST never emit an empty line, MUST break words wider than the box at the character level, and its minimum-size fallback MUST still wrap. It returns the lines, the font size, the line height and the start position. All line widths and ink MUST stay inside the supplied text-safe area. | P1 |
| FR-001-09 | Legacy matching MUST use a single text-normalization function, a single configurable threshold (0–1), and MUST return a new result object without mutating the loaded translations. | P2 |
| FR-001-10 | All directly imported third-party packages (including scikit-learn, or a numpy replacement for it) MUST be declared with pinned versions. | P2 |
| FR-001-11 | Detection MUST return typed bounding boxes (x1, y1, x2, y2, confidence), clamped to the image, sorted in reading order (top-to-bottom, then right-to-left or left-to-right depending on configuration), with zero-area boxes removed. | P1 |
| FR-001-12 | A CLI entry point MUST run the full pipeline on a folder of images, using a translations CSV, so that its output can be compared with the legacy output. On the supplied sample the output MUST still have the original dimensions and MUST differ from the original only inside the detected text-safe regions. | P2 |
| FR-001-13 | Detection MUST return typed text regions. A region carries its outer bbox, an optional polygon/mask, a kind (`speech`, `caption`, `unknown`), confidence, and an inner text-safe bbox that excludes outlines, borders and balloon tails. The text-safe bbox MUST include every original glyph pixel of the region, including ink clipped by the detector box, while still excluding outlines, borders and balloon tails. Cleaning, fitting and rendering use the text-safe bbox; the outer bbox is used for selection and OCR context. Reading order is preserved. | P1 |
| FR-001-14 | The pipeline MUST NOT call any image-generation or image-editing model. Every rendered page MUST have exactly the input height and width (no page scaling, cropping, padding or perspective change); a mismatch raises a typed `CanvasMismatchError`. | P1 |
| FR-001-15 | Text removal MUST be mask-limited: build a glyph mask inside the text-safe area, reconstruct only those pixels, and composite that crop back through the mask. Pixels outside the mask, including caption borders, balloon outlines/tails, logos and artwork, MUST be bit-identical to the input. | P1 |
| FR-001-16 | Typesetting MUST clip drawn ink to the text-safe area so that no translation can paint over a border, balloon tail or surrounding page. A `render_page` path accepts text regions; the legacy `typeset_page` signature remains available as a compatibility wrapper. | P1 |

## 4. Non-functional requirements
| ID | Requirement |
|---|---|
| NFR-001-01 | Model warm-up happens once. After warm-up, detection plus cleaning of one 1200×1800 page takes ≤ 10 s on 2 vCPUs (OCR excluded). |
| NFR-001-02 | Every public function has type hints and a docstring. `ruff` passes. |
| NFR-001-03 | Unit tests run in < 30 s without network access and without real model weights (using fakes). |
| NFR-001-04 | The API key never appears in logs or exception messages. |
| NFR-001-05 | Fidelity tests assert zero changed pixels outside the union of text-safe regions for cleaning and rendering, and exact shape equality for every output. |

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
- **AC-001-08** (FR-001-07, FR-001-12): **Given** the sample pages and their CSV, **When** the CLI runs, **Then** the output images have the original dimensions, differ from the originals only inside text-safe regions, and a visual diff against the legacy output shows equivalent or better bubble cleaning and placement (manual check, recorded in the PR).
- **AC-001-09** (FR-001-11): **Given** a detection that returns a box partly outside the image and one zero-area box, **When** `detect_bubbles` runs, **Then** the first box is clamped, the second is dropped, and the results are in reading order.
- **AC-001-10** (FR-001-13): **Given** a sample-like page with three caption boxes, one oval speech balloon with a tail and a logo, **When** regions are detected, **Then** four text regions are returned in reading order, the speech region's text-safe box excludes the outline and tail, and the logo is not a region.
- **AC-001-11** (FR-001-07, FR-001-15): **Given** a synthetic balloon with a black outline, tail and text on white, **When** the page is cleaned, **Then** every changed pixel lies inside the text-safe box, and the outline, tail and all pixels outside the box are bit-identical to the input.
- **AC-001-12** (FR-001-08, FR-001-14, FR-001-16): **Given** a long translation in a small balloon, **When** the page is rendered, **Then** the output shape equals the input shape and no ink pixel lies outside the text-safe box.
- **AC-001-13** (FR-001-14): **Given** JPEG, PNG and WebP pages of the same dimensions, **When** each is cleaned and rendered, **Then** every output has the same height and width as its input.
- **AC-001-14** (FR-001-07, FR-001-13, FR-001-15): **Given** a caption whose original glyph extends slightly beyond the detector box or mask, **When** regions are detected and the page is cleaned, **Then** the text-safe box covers the complete glyph, cleaning removes all of its ink, and the caption border, outline and artwork stay bit-identical.

## 6. Out of scope
- HTTP, persistence and jobs (spec 002).
- Machine translation (spec 003).
- Per-bubble styling options, style inference and the bundled comic font (spec 005). `typeset` accepts a style object whose defaults equal the legacy behavior. Fidelity (text-safe boxes, mask-limited cleaning and a locked canvas) is **in scope** for 001 under Constitution XI.

## 7. Open questions
- [x] Does `comic-text-segmenter.pt` produce `results.masks`? If it does, should cleaning use the segmentation masks instead of keras-ocr (which would let us drop TensorFlow)? *Resolved 2027-01-01 in T-001-02: yes. The model is a segmentation model (`task=segment`, one class `text_comic`) and returns full-resolution masks. On `samples/local/02-404.jpg` at `conf=0.25` it finds 4 boxes and 4 masks, all excluding the balloon outline, tail and logo. Masks are used for region polygons and safe boxes; keras-ocr stays for glyph-level cleaning because a region mask covers the whole text interior, not individual glyphs. Evidence: local overlay `samples/local/001-spike-masks.png` (not committed).*
- [ ] Default reading direction: right-to-left (manga) or left-to-right? *Default: configurable, LTR.*

## 8. Changelog
| Date | Change |
|---|---|
| 2026-12-13 | Created |
| 2026-12-13 | Approved by maintainer; implementation started on `spec/001-core-pipeline` |
| 2026-12-13 | Plan amended: uv is the Python package manager (lockfile committed, Python 3.11) instead of pip |
| 2026-12-13 | Plan contracts completed while writing the tests: `model_path`/`embedder` are passed in (pipeline reads no settings), OCR retry knobs and transient/permanent error types, row-based reading order |
| 2026-12-13 | Tasks reordered: sample pages are not yet available, so T-001-02 is deferred (it must precede T-001-12) and unit-test fixtures are synthetic |
| 2027-01-01 | Added Constitution XI fidelity requirements: text regions with safe areas (FR-001-13), canvas lock/no generation (FR-001-14), mask-limited cleaning (FR-001-15) and clipped rendering (FR-001-16) |
| 2027-01-01 | Resolved YOLO mask question in T-001-02: masks exist and drive region geometry; keras-ocr remains for glyph masks |
| 2027-01-02 | Clarified FR-001-13 and added AC-001-14: safe boxes must cover clipped source glyphs so cleaning leaves no source-text residue (T-001-22) |
