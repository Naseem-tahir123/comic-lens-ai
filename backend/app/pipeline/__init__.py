"""Framework-agnostic comic processing pipeline (Constitution III).

Modules here take numpy arrays, dataclasses and explicit arguments. They never import web/UI frameworks and
never read environment variables or secrets.
"""

from app.pipeline.image_io import crop, encode_jpeg, load_image, save_image
from app.pipeline.text import normalize_text
from app.pipeline.types import BBox, FitResult, InvalidImageError, MatchResult, OcrResult, TextStyle

__all__ = [
    "BBox",
    "FitResult",
    "InvalidImageError",
    "MatchResult",
    "OcrResult",
    "TextStyle",
    "crop",
    "encode_jpeg",
    "load_image",
    "normalize_text",
    "save_image",
]
