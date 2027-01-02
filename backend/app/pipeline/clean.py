"""Mask-limited text removal inside text-safe regions (FR-001-07, FR-001-15)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import cv2
import numpy as np

from app.pipeline import models
from app.pipeline.types import BBox, TextRegion

TELEA_RADIUS = 15
WORD_DILATION_ITERATIONS = 3
GLYPH_DILATION_ITERATIONS = 1
UNIFORM_BACKGROUND_TOLERANCE = 18.0
GLYPH_CONTRAST_THRESHOLD = 18.0


def _local_box(box: BBox, outer: BBox) -> BBox:
    return BBox(box.x1 - outer.x1, box.y1 - outer.y1, box.x2 - outer.x1, box.y2 - outer.y1)


def _word_candidate_mask(
    crop_shape: tuple[int, int],
    polygon: Any,
    safe_local: BBox,
) -> np.ndarray:
    """Rasterise one crop-local word polygon and clip the padded, dilated result to the safe box."""
    height, width = crop_shape
    mask = np.zeros((height, width), dtype=np.uint8)
    points = np.asarray(polygon, dtype=np.float32).reshape(-1, 2)
    if len(points) >= 3:
        cv2.fillPoly(mask, [np.round(points).astype(np.int32)], 255)
    kernel = np.ones((3, 3), np.uint8)
    mask = cv2.dilate(mask, kernel, iterations=WORD_DILATION_ITERATIONS)
    clipped = np.zeros_like(mask)
    clipped[safe_local.y1 : safe_local.y2, safe_local.x1 : safe_local.x2] = mask[
        safe_local.y1 : safe_local.y2, safe_local.x1 : safe_local.x2
    ]
    return clipped


def _glyph_mask(
    crop: np.ndarray,
    candidate: np.ndarray,
    safe_local: BBox,
) -> tuple[np.ndarray, np.ndarray, bool]:
    """Return `(glyph_mask, fill_colour, is_uniform)` for one region crop."""
    safe_bool = np.zeros(candidate.shape, dtype=bool)
    safe_bool[safe_local.y1 : safe_local.y2, safe_local.x1 : safe_local.x2] = True
    candidate_bool = candidate > 0
    background_pixels = crop[safe_bool & ~candidate_bool]
    if len(background_pixels) == 0:
        background_pixels = crop[safe_bool]
    if len(background_pixels) == 0:
        return np.zeros_like(candidate), np.zeros(3, dtype=np.uint8), True

    samples = background_pixels.astype(np.float32)
    colour = np.median(samples, axis=0).astype(np.float32)
    noise = np.percentile(np.linalg.norm(samples - colour, axis=1), 95)
    is_uniform = bool(noise <= UNIFORM_BACKGROUND_TOLERANCE)

    if is_uniform:
        pixels = crop.astype(np.float32)
        contrast = np.linalg.norm(pixels - colour, axis=2)
        # The safe box is defined to contain only text ink and background, so remove every contrast pixel inside it.
        # Word polygons still gate whether cleaning runs at all and select the background sample, but a clipped glyph
        # sliver that the word detector misses must not survive inside a uniform-background safe box.
        safe_mask = np.zeros(candidate.shape, dtype=np.uint8)
        safe_mask[safe_local.y1 : safe_local.y2, safe_local.x1 : safe_local.x2] = 255
        glyph = ((contrast >= GLYPH_CONTRAST_THRESHOLD) & (safe_mask > 0)).astype(np.uint8) * 255
        glyph = cv2.dilate(glyph, np.ones((3, 3), np.uint8), iterations=GLYPH_DILATION_ITERATIONS)
        glyph = cv2.bitwise_and(glyph, safe_mask)
    else:
        # A textured background cannot be filled with one colour. Use the word boxes (padded/dilated) as the
        # inpainting mask and composite only those pixels; TELEA never leaks outside the mask.
        glyph = candidate.copy()

    clipped = np.zeros_like(glyph)
    clipped[safe_local.y1 : safe_local.y2, safe_local.x1 : safe_local.x2] = glyph[
        safe_local.y1 : safe_local.y2, safe_local.x1 : safe_local.x2
    ]
    return clipped, np.clip(np.round(colour), 0, 255).astype(np.uint8), is_uniform


def _clean_region(
    working: np.ndarray,
    region: TextRegion,
    word_detector: Any,
) -> None:
    """Clean one region in place, writing only through its clipped glyph mask."""
    outer = region.box
    safe = region.text_box
    crop = working[outer.y1 : outer.y2, outer.x1 : outer.x2].copy()
    with models.word_detector_lock:
        predictions = word_detector.recognize([crop])
    words = predictions[0] if predictions else []

    safe_local = _local_box(safe, outer)
    candidate = np.zeros(crop.shape[:2], dtype=np.uint8)
    for _word, polygon in words:
        word_mask = _word_candidate_mask(crop.shape[:2], polygon, safe_local)
        candidate = cv2.bitwise_or(candidate, word_mask)
    if not candidate.any():
        return

    glyph_mask, colour, is_uniform = _glyph_mask(crop, candidate, safe_local)
    if not glyph_mask.any():
        return

    mask_bool = glyph_mask > 0
    if is_uniform:
        cleaned = crop.copy()
        cleaned[mask_bool] = colour
    else:
        inpainted = cv2.inpaint(crop, glyph_mask, TELEA_RADIUS, cv2.INPAINT_TELEA)
        cleaned = crop.copy()
        cleaned[mask_bool] = inpainted[mask_bool]

    target = working[outer.y1 : outer.y2, outer.x1 : outer.x2]
    target[mask_bool] = cleaned[mask_bool]


def clean_page(
    img: np.ndarray,
    regions: Sequence[TextRegion],
    *,
    word_detector: Any | None = None,
) -> np.ndarray:
    """Return a cleaned copy of `img`; only masked glyph pixels inside each region's `text_box` may change.

    The original array is never modified. A region with no detected words, or no contrast-selected glyphs, is left
    untouched rather than erasing its whole crop.
    """
    working = img.copy()
    detector = word_detector if word_detector is not None else models.get_word_detector()
    for region in regions:
        _clean_region(working, region, detector)
    return working
