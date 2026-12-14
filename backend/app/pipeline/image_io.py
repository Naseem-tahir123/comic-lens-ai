"""Image loading, saving, cropping and encoding (FR-001-04)."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.pipeline.types import BBox, InvalidImageError

SUPPORTED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})


def load_image(src: bytes | Path) -> np.ndarray:
    """Decode a JPEG, PNG or WebP image into an RGB uint8 array of shape (h, w, 3).

    The format is checked by content, not by file extension. EXIF orientation is applied.
    Raises `InvalidImageError` for missing files, unsupported formats and undecodable data.
    """
    try:
        data = src if isinstance(src, bytes) else Path(src).read_bytes()
    except OSError as exc:
        raise InvalidImageError(f"cannot read image file: {exc.strerror or exc}") from exc

    try:
        with Image.open(io.BytesIO(data)) as img:
            if img.format not in SUPPORTED_FORMATS:
                raise InvalidImageError(f"unsupported image format: {img.format}")
            img.load()  # force a full decode so truncated files fail here
            rgb = ImageOps.exif_transpose(img).convert("RGB")
    except InvalidImageError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise InvalidImageError(f"cannot decode image: {exc}") from exc

    return np.asarray(rgb, dtype=np.uint8).copy()


def save_image(img: np.ndarray, path: Path) -> None:
    """Write an RGB array to `path`; the format follows the file extension."""
    Image.fromarray(img).save(path)


def crop(img: np.ndarray, box: BBox) -> np.ndarray:
    """Return a copy of the region of `img` covered by `box` (assumed already clamped)."""
    return img[box.y1 : box.y2, box.x1 : box.x2].copy()


def encode_jpeg(img: np.ndarray, quality: int = 95) -> bytes:
    """Encode an RGB array as JPEG bytes (used to send bubble crops to OCR)."""
    buf = io.BytesIO()
    Image.fromarray(img).convert("RGB").save(buf, format="JPEG", quality=quality)
    return buf.getvalue()
