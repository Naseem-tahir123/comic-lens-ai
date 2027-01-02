# Plan 001: Core Pipeline Refactor

| Field | Value |
|---|---|
| Spec | [spec.md](spec.md) |
| Status | Approved |

## 1. Technical approach
Create a `backend/` Python project. The pipeline lives in `backend/app/pipeline/` as small modules of pure functions
operating on `numpy.ndarray` (RGB, uint8) and dataclasses. Heavy models sit behind `functools.cache`-style lazy
singletons guarded by a `threading.Lock`. Gemini access goes through a thin `OcrClient` protocol, so tests can inject a fake.

```
load_image ─▶ detect_regions ─▶ [TextRegion]
                                  ├─▶ ocr_bubbles(crops of region.box) ─▶ [OcrResult]
                                  ├─▶ clean_page(img, regions) ─▶ clean img (changes only mask pixels)
                                  └─▶ render_page(clean img, [(TextRegion, text, Style)]) ─▶ rendered img
```

`detect_bubbles` remains as a compatibility wrapper returning `[region.box for region in regions]`.
`typeset_page` remains as a compatibility wrapper around `render_page` for callers that have only a bbox.

The sample page supplied on 2027-01-01 has three caption boxes, one oval speech balloon with a tail and a logo.
Its geometry drives the region tests: text-safe boxes exclude outlines, tails and logos. The supplied image stays in a
gitignored `samples/local/`; CI uses a synthetic equivalent (`make_localization_page`) so no third-party comic art is
committed. The legacy files (`app.py` etc.) remain untouched until spec 006 removes them.

## 2. File layout
```
backend/
  pyproject.toml                 # project metadata, pinned deps, ruff + pytest config
  app/
    __init__.py
    core/
      config.py                  # Settings (pydantic-settings), get_settings()
      logging.py                 # logging setup, secret redaction filter
    pipeline/
      __init__.py                # public API re-exports
      types.py                   # BBox, TextRegion, OcrResult, TextStyle, FitResult, InvalidImageError, CanvasMismatchError
      image_io.py                # load_image(bytes|path) -> ndarray, save_image, crop
      models.py                  # get_detector(), get_word_detector(), get_embedder(): lazy singletons
      detect.py                  # detect_regions(img, ...) -> list[TextRegion]; detect_bubbles() compat wrapper
      ocr.py                     # OcrClient protocol, GeminiOcrClient, ocr_bubbles(), refine_ocr_text()
      clean.py                   # clean_page(img, regions, word_detector=None) -> ndarray (mask-limited)
      typeset.py                 # fit_text(), render_page() with clip, typeset_page() compat wrapper, assert_same_canvas()
      text.py                    # normalize_text() (single source, D-14)
      matching.py                # TranslationTable, load_legacy_csv(), find_best_match()
    cli.py                       # `python -m app.cli run --in DIR --csv FILE --out DIR`
  tests/
    conftest.py                  # fake detector, fake word detector, fake OCR client, fixture images
    fixtures/                    # 3 small sample pages (+ corrupt.jpg, sample.webp)
    pipeline/test_*.py
```

## 3. Data models
```python
@dataclass(frozen=True)
class BBox: x1: int; y1: int; x2: int; y2: int; confidence: float = 1.0
    # props: width, height, area; method: clamp(w, h)

@dataclass(frozen=True)
class TextRegion:
    box: BBox                         # outer region: selection + OCR context
    text_box: BBox                    # safe area for erasing + drawing (excludes outline, tail, border)
    kind: Literal["speech","caption","unknown"] = "unknown"
    polygon: tuple[tuple[int,int], ...] | None = None   # optional outline/mask when the detector provides it
    confidence: float = 1.0

@dataclass(frozen=True)
class OcrResult: text: str; error: str | None = None

class CanvasMismatchError(ValueError): ...   # raised when an operation would change page dimensions

@dataclass(frozen=True)
class TextStyle:                 # defaults == legacy behavior
    font_path: Path; color: str = "#000000"; stroke_color: str | None = None; stroke_width: int = 0
    align: Literal["left","center","right"] = "center"; max_size: int = 50; min_size: int = 8
    fixed_size: int | None = None; line_spacing: float = 1.0

@dataclass(frozen=True)
class FitResult: lines: list[str]; font_size: int; line_height: int; y: int

@dataclass(frozen=True)
class MatchResult: original: str; translated: str; score: float   # score in 0..1
```

`Settings` fields: `gemini_api_key: SecretStr | None`, `gemini_model: str = "gemini-2.5-flash"`,
`ocr_concurrency: int = 4`, `ocr_max_retries: int = 4`, `detector_path: Path = "model/comic-text-segmenter.pt"`,
`detector_conf: float = 0.25`, `fonts_dir: Path = "fonts"`, `match_threshold: float = 0.7`,
`reading_direction: Literal["ltr","rtl"] = "ltr"`, `data_dir: Path = "./data"`. Later specs extend this.

## 4. Contracts
```python
def load_image(src: bytes | Path) -> np.ndarray                     # raises InvalidImageError
def crop(img, box: BBox) -> np.ndarray; def save_image(img, path) -> None; def encode_jpeg(img) -> bytes
def detect_regions(img, *, conf: float, direction: Literal["ltr","rtl"],
                   model=None, model_path: Path | None = None) -> list[TextRegion]
def detect_bubbles(img, ...) -> list[BBox]                         # compatibility wrapper
def ocr_bubbles(crops: Sequence[np.ndarray], client: OcrClient, *, concurrency: int,
                max_retries: int, backoff_base: float = 1.0) -> list[OcrResult]
def clean_page(img, regions: Sequence[TextRegion], *, word_detector=None) -> np.ndarray
def fit_text(text: str, box: BBox, style: TextStyle) -> FitResult
def render_page(clean_img, items: Sequence[tuple[TextRegion, str, TextStyle]]) -> np.ndarray
def typeset_page(clean_img, items: Sequence[tuple[BBox, str, TextStyle]]) -> np.ndarray   # compat
def assert_same_canvas(before: np.ndarray, after: np.ndarray) -> None   # CanvasMismatchError
def load_legacy_csv(src: bytes | Path, *, embedder) -> TranslationTable   # encoding fallback kept
def find_best_match(text: str, table: TranslationTable, threshold: float) -> MatchResult | None

class OcrClient(Protocol):
    def ocr(self, jpeg_bytes: bytes) -> str: ...   # raises TransientOcrError | PermanentOcrError

class GeminiOcrClient:                            # OcrClient over google-genai
    def __init__(self, api_key: str, model: str, client=None): ...  # client injectable for tests
```
- **Region derivation:** `detect_regions` maps each detector box to a `TextRegion`. If the detector exposes masks/polygons
  (T-001-02), use the mask to compute the outer polygon and an eroded inner safe box that excludes thin tail regions and
  borders. Otherwise classify rectangular vs rounded regions heuristically and inset the box. `text_box` is always
  clamped inside `box` and has positive area; an empty safe box falls back to an inset that does not touch the outer 1 px.
- **Mask-limited cleaning:** for each region, run the word detector on the crop, clip word polygons to `text_box`, build a
  binary glyph mask (contrast against local background inside the word boxes, padded 2–3 px, dilated), then fill masked
  pixels from the local background. If the background is not flat, use `cv2.inpaint` (TELEA 15) on the crop but composite
  **only** through the mask. Pixels outside the mask (and therefore outside `text_box`) are copied from the input
  unchanged. `clean_page` never replaces a whole crop.
- **Canvas lock:** `render_page` verifies `before.shape == after.shape` via `assert_same_canvas`. No pipeline function
  calls an image-generation model or resizes/crops the full page.
- **Clipped drawing:** fit text to `text_box`; draw each item on an RGBA overlay (or equivalent mask) and composite only
  where the overlay alpha is non-zero, restricted to `text_box`. The `overflow` flag is completed in 005; 001 guarantees
  that ink never escapes `text_box`.
- The pipeline never reads settings, so callers pass `model_path` (detector) and `embedder` (matching) explicitly.
  `TranslationTable` keeps a reference to the embedder that encoded its rows, so queries use the same model.
- `GeminiOcrClient` maps SDK errors to `TransientOcrError` (HTTP 429, 5xx, timeouts and dropped connections) or `PermanentOcrError` (other).
  SDK error text can echo request details, so the key is scrubbed from every message before it is raised or logged.
- OCR concurrency uses `concurrent.futures.ThreadPoolExecutor(max_workers=concurrency)`. Retries use `tenacity`
  (exponential backoff with jitter, only on `TransientOcrError`; `backoff_base=0` disables waiting in tests).
- Reading order groups boxes into rows by vertical overlap, then sorts each row by x (ascending for LTR,
  descending for RTL). Sorting by y1 alone mis-orders bubbles whose tops differ slightly within a row.
- `clean.py` is not a port of legacy whole-crop inpainting: it keeps the word-mask + TELEA fallback but composites only
  masked pixels. The supplied sample's flat white caption/balloon interiors are filled with the estimated white; artwork
  outside the safe boxes is never touched.

## 5. Reuse from existing code
| Existing | New location | Changes |
|---|---|---|
| `text_extraction.py:57-63` clamp loop | `detect.py` | Typed `BBox`/`TextRegion`, safe-area derivation, drop zero-area boxes, reading-order sort |
| `get_gemini_ocr` `text_extraction.py:20` | `ocr.py::GeminiOcrClient` | `google-genai` SDK, model from Settings, no `print`, retry |
| `refine_ocr_text` `text_extraction.py:41` | `ocr.py` | unchanged logic |
| `inpaint_text` `image_processing.py:16` | `clean.py::_clean_region` | Pipeline injected; masks clipped to `text_box`; mask-only compositing replaces whole-crop replacement |
| `fit_text_to_box` `image_processing.py:38` | `typeset.py::fit_text` | Fix the empty line and char-break; wrapping fallback; style-aware; fits `text_box` |
| Draw loop `image_processing.py:97-109` | `typeset.py::render_page` | Uses `TextStyle` (color/stroke/align) and clips to `text_box`; legacy signature kept as wrapper |
| `preprocess_text` ×2 | `text.py::normalize_text` | Deduplicated |
| `load_translations` / `find_best_match` | `matching.py` | Batch-encode rows, numpy cosine, immutable `MatchResult` |
| `apply_median_filter` | dropped | Unused |

## 6. Dependencies (pinned in `pyproject.toml`)
| Package | Why |
|---|---|
| ultralytics | Existing detector |
| keras-ocr 0.9.3 + tensorflow-cpu 2.15.1 | Existing cleaning parity (CPU wheel is smaller) |
| opencv-python-headless | Inpainting; headless suits a server |
| pillow, numpy | Image I/O and typesetting |
| google-genai | Supported Gemini SDK (replaces the deprecated `google-generativeai`) |
| sentence-transformers | Legacy CSV matching |
| pydantic-settings | Settings (Constitution IV) |
| tenacity | Retry/backoff |
| httpx2 | google-genai's HTTP transport; its `TransportError` (timeouts, dropped connections) is caught to classify OCR failures as transient |
| dev group: pytest, ruff, pytest-cov | Tests and lint |

**Tooling:** [uv](https://docs.astral.sh/uv/) is the package manager. `backend/pyproject.toml` declares the deps
(dev tools in `[dependency-groups] dev`), `backend/.python-version` pins Python 3.11 (TensorFlow 2.15 supports ≤ 3.11),
and `backend/uv.lock` is committed. Use `uv sync`, `uv add`, `uv run`; never `pip install`.

scikit-learn is removed. Cosine similarity becomes a single numpy expression (resolves D-15).

## 7. Constitution gates
- [x] I: Every FR maps to a task (see the tasks coverage table)
- [x] II: Not applicable at this layer. Matching is isolated in `matching.py` for legacy import only
- [x] III: No framework imports in `pipeline/`; singletons in `models.py`
- [x] IV: `Settings` holds the `SecretStr` key; a log redaction filter is added
- [x] V: Type hints and dataclasses; HTTP schemas arrive in 002
- [x] VI: Fakes for the detector, word detector and OCR; `slow` marker for the real-model test
- [x] VII: CPU-only TensorFlow; no GPU assumptions
- [x] VIII: Content-based decode in `load_image`
- [x] IX: Parity check via the CLI (AC-001-08)
- [x] X: Only tenacity, google-genai and pydantic-settings are new, each justified
- [x] XI: Text edits are mask-limited to safe boxes; canvas dimensions are asserted; no image-generation model is used

### Clarifications approved during implementation
- **Safe box from a mask:** use the largest axis-aligned rectangle wholly inside the eroded region mask, not the
  bounding box of the eroded mask (an oval's bbox includes corners outside the balloon). A maskless detector falls back
  to a conservative inset; only boxes too small to inset positively use their own bounds.
- **Text-shaped detection masks:** when the mask follows text-line silhouettes instead of filling the bubble interior,
  the largest inscribed rectangle can cut off outer text lines (observed on the reference page's oval balloon). If the
  inscribed rectangle does not contain the contrast-selected glyph bounds, fit `text_box` to the glyph bounds padded by
  2 px and clamped to the component bounds, ignoring elongated boundary-touching strokes and height outliers. Cleaning
  still composites only inside `text_box` through the safe-box glyph mask and rendering stays inside `text_box`, so
  outlines, borders, tails and artwork remain bit-identical.
- **Clipped-glyph coverage:** a tight detector box can clip a source glyph (observed on the reference page's second
  caption, whose left-edge "Y" begins outside the box). Glyph extraction searches a 4 px halo around the detector
  box and keeps only contrast components that overlap the detector mask, so clipped glyph ink joins `text_box` and
  `box` while nearby borders, outlines and artwork stay excluded. Cleaning then removes the complete glyph through
  the normal mask-limited path. Because a word detector can miss a tiny clipped sliver, on a uniform-background safe
  box cleaning removes every contrast glyph pixel inside the safe box (word polygons still gate cleaning and supply
  the background sample); on textured backgrounds it continues to composite only word-polygon masks.
- **Ink-aware fitting:** `fit_text` measures each line's actual ink bbox including stroke width, so fitting and
  rendering agree about how much space text occupies.
- **Lossless CLI output:** the CLI writes `out/<stem>.png` regardless of input format. Re-encoding JPEG/WebP would
  change pixels outside text-safe regions. It cleans only regions that received a non-empty matched translation;
  unmatched, errored or blank OCR results keep their original pixels.
- **Region validity:** `TextRegion` rejects non-positive boxes and a `text_box` that is not contained in `box`.

## 8. Complexity / deviations
None.

## 9. Risks & mitigations
| Risk | Mitigation |
|---|---|
| TensorFlow 2.15 + ultralytics + torch is a heavy image (~3 GB) | Use CPU wheels. Evaluate YOLO masks (open question) so TF can be dropped later |
| keras-ocr is not thread-safe | Guard calls with a lock. 002 uses a single worker |
| Gemini model naming changes | Model ID lives in config; the startup check logs the model in use |
| A word box includes a border, tail or tail tip | Clip the mask to `text_box`; safe-box derivation and AC-001-11 catch leaks |
| A detector box is the whole bubble with no mask | Start with conservative inset; refine with the T-001-02 mask spike and user-editable safe boxes in 002 |
| Inpainting smears flat white at caption edges | Estimate the flat interior background first; use TELEA only where the background is not uniform |

## 10. Verification
```bash
cd backend
uv sync --locked
uv run ruff check . && uv run pytest -q       # unit tests, no network
uv run pytest -q -m slow                      # real models (local, optional)
uv run pytest -q tests/pipeline/test_fidelity.py
uv run python -m app.cli run --in ../samples --csv ../samples/translated.csv --out /tmp/out
grep -rnE "streamlit|os\.environ|getenv" app/pipeline && echo FAIL || echo OK
grep -rnE "diffusers|image_gen|generate_content.*image|images\.generate" app/pipeline && echo FAIL || echo OK
```

Manual: run the fidelity test on the supplied page and record the four text-safe boxes, the unchanged logo, outline,
tail and artwork, and the identical decoded dimensions.
