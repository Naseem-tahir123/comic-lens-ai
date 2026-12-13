"""Framework-agnostic comic processing pipeline (Constitution III).

Modules here take numpy arrays, dataclasses and explicit arguments. They never import web/UI frameworks and
never read environment variables or secrets. Heavy models load lazily through `app.pipeline.models`.
"""

from app.pipeline.detect import detect_bubbles
from app.pipeline.image_io import crop, encode_jpeg, load_image, save_image
from app.pipeline.matching import TranslationTable, find_best_match, load_legacy_csv
from app.pipeline.ocr import GeminiOcrClient, OcrClient, PermanentOcrError, TransientOcrError, ocr_bubbles
from app.pipeline.text import normalize_text
from app.pipeline.types import BBox, FitResult, InvalidImageError, MatchResult, OcrResult, TextStyle
from app.pipeline.typeset import fit_text, typeset_page

__all__ = [
    "BBox",
    "FitResult",
    "GeminiOcrClient",
    "InvalidImageError",
    "MatchResult",
    "OcrClient",
    "OcrResult",
    "PermanentOcrError",
    "TextStyle",
    "TransientOcrError",
    "TranslationTable",
    "crop",
    "detect_bubbles",
    "encode_jpeg",
    "find_best_match",
    "fit_text",
    "load_image",
    "load_legacy_csv",
    "normalize_text",
    "ocr_bubbles",
    "save_image",
    "typeset_page",
]
