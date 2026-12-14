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
load_image ─▶ detect_bubbles ─▶ [BBox] ─┬─▶ ocr_bubbles(crops) ─▶ [OcrResult]
                                        └─▶ clean_page(img, bboxes) ─▶ clean img
clean img + [(BBox, text, Style)] ─▶ typeset_page ─▶ rendered img
```

The legacy files (`app.py` etc.) remain untouched until spec 006 removes them.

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
      types.py                   # BBox, OcrResult, TextStyle, FitResult, InvalidImageError
      image_io.py                # load_image(bytes|path) -> ndarray, save_image, crop
      models.py                  # get_detector(), get_word_detector(), get_embedder(): lazy singletons
      detect.py                  # detect_bubbles(img, model=None, conf=...) -> list[BBox]
      ocr.py                     # OcrClient protocol, GeminiOcrClient, ocr_bubbles(), refine_ocr_text()
      clean.py                   # clean_page(img, bboxes, word_detector=None) -> ndarray
      typeset.py                 # fit_text(), typeset_page()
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
class OcrResult: text: str; error: str | None = None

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
def detect_bubbles(img, *, conf: float, direction: Literal["ltr","rtl"],
                   model=None, model_path: Path | None = None) -> list[BBox]   # model_path -> singleton
def ocr_bubbles(crops: Sequence[np.ndarray], client: OcrClient, *, concurrency: int,
                max_retries: int, backoff_base: float = 1.0) -> list[OcrResult]
def clean_page(img, bboxes: Sequence[BBox], *, word_detector=None) -> np.ndarray
def fit_text(text: str, box: BBox, style: TextStyle) -> FitResult
def typeset_page(clean_img, items: Sequence[tuple[BBox, str, TextStyle]]) -> np.ndarray
def load_legacy_csv(src: bytes | Path, *, embedder) -> TranslationTable   # encoding fallback kept
def find_best_match(text: str, table: TranslationTable, threshold: float) -> MatchResult | None

class OcrClient(Protocol):
    def ocr(self, jpeg_bytes: bytes) -> str: ...   # raises TransientOcrError | PermanentOcrError

class GeminiOcrClient:                            # OcrClient over google-genai
    def __init__(self, api_key: str, model: str, client=None): ...  # client injectable for tests
```
- The pipeline never reads settings, so callers pass `model_path` (detector) and `embedder` (matching) explicitly.
  `TranslationTable` keeps a reference to the embedder that encoded its rows, so queries use the same model.
- `GeminiOcrClient` maps SDK errors to `TransientOcrError` (HTTP 429, 5xx, timeouts and dropped connections) or `PermanentOcrError` (other).
  SDK error text can echo request details, so the key is scrubbed from every message before it is raised or logged.
- OCR concurrency uses `concurrent.futures.ThreadPoolExecutor(max_workers=concurrency)`. Retries use `tenacity`
  (exponential backoff with jitter, only on `TransientOcrError`; `backoff_base=0` disables waiting in tests).
- Reading order groups boxes into rows by vertical overlap, then sorts each row by x (ascending for LTR,
  descending for RTL). Sorting by y1 alone mis-orders bubbles whose tops differ slightly within a row.

## 5. Reuse from existing code
| Existing | New location | Changes |
|---|---|---|
| `text_extraction.py:57-63` clamp loop | `detect.py` | Typed `BBox`, drop zero-area boxes, reading-order sort |
| `get_gemini_ocr` `text_extraction.py:20` | `ocr.py::GeminiOcrClient` | `google-genai` SDK, model from Settings, no `print`, retry |
| `refine_ocr_text` `text_extraction.py:41` | `ocr.py` | unchanged logic |
| `inpaint_text` `image_processing.py:16` | `clean.py::_clean_region` | Pipeline injected; logic kept |
| `fit_text_to_box` `image_processing.py:38` | `typeset.py::fit_text` | Fix the empty line and char-break; wrapping fallback; style-aware |
| Draw loop `image_processing.py:97-109` | `typeset.py::typeset_page` | Uses `TextStyle` (color/stroke/align) |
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

## 8. Complexity / deviations
None.

## 9. Risks & mitigations
| Risk | Mitigation |
|---|---|
| TensorFlow 2.15 + ultralytics + torch is a heavy image (~3 GB) | Use CPU wheels. Evaluate YOLO masks (open question) so TF can be dropped later |
| keras-ocr is not thread-safe | Guard calls with a lock. 002 uses a single worker |
| Gemini model naming changes | Model ID lives in config; the startup check logs the model in use |

## 10. Verification
```bash
cd backend
uv sync --locked
uv run ruff check . && uv run pytest -q       # unit tests, no network
uv run pytest -q -m slow                      # real models (local, optional)
uv run python -m app.cli run --in ../samples --csv ../samples/translated.csv --out /tmp/out
grep -rnE "streamlit|os\.environ|getenv" app/pipeline && echo FAIL || echo OK
```
