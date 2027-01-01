"""Framework-agnostic comic processing pipeline (Constitution III).

Modules here take numpy arrays, dataclasses and explicit arguments. They never import web/UI frameworks and
never read environment variables or secrets. Heavy models load lazily through `app.pipeline.models`.
"""

from app.pipeline.clean import clean_page
from app.pipeline.detect import detect_bubbles, detect_regions
from app.pipeline.image_io import crop, encode_jpeg, load_image, save_image
from app.pipeline.matching import TranslationTable, find_best_match, load_legacy_csv
from app.pipeline.ocr import GeminiOcrClient, OcrClient, PermanentOcrError, TransientOcrError, ocr_bubbles
from app.pipeline.text import normalize_text
from app.pipeline.types import (
    BBox,
    CanvasMismatchError,
    FitResult,
    InvalidImageError,
    MatchResult,
    OcrResult,
    TextRegion,
    TextStyle,
)
from app.pipeline.typeset import assert_same_canvas, fit_text, render_page, typeset_page

__all__ = [
    "BBox",
    "CanvasMismatchError",
    "FitResult",
    "GeminiOcrClient",
    "InvalidImageError",
    "MatchResult",
    "OcrClient",
    "OcrResult",
    "PermanentOcrError",
    "TextRegion",
    "TextStyle",
    "TransientOcrError",
    "TranslationTable",
    "assert_same_canvas",
    "clean_page",
    "crop",
    "detect_bubbles",
    "detect_regions",
    "encode_jpeg",
    "find_best_match",
    "fit_text",
    "load_image",
    "load_legacy_csv",
    "normalize_text",
    "ocr_bubbles",
    "render_page",
    "save_image",
    "typeset_page",
]
