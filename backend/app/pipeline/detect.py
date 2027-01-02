"""Speech-bubble detection and text-safe region derivation (FR-001-11, FR-001-13)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Literal, TypeVar

import cv2
import numpy as np

from app.pipeline import models
from app.pipeline.types import BBox, RegionKind, TextRegion

Direction = Literal["ltr", "rtl"]
ItemT = TypeVar("ItemT")

# Pixels kept between the detected region mask and the editable text-safe box.
MASK_EROSION_ITERATIONS = 2
# Conservative inset used when a detector supplies boxes but no masks.
FALLBACK_INSET_RATIO = 0.08
FALLBACK_MIN_INSET = 2
# Padding around detected glyph pixels when the mask follows text lines rather than a filled bubble interior.
GLYPH_BOUNDS_PADDING = 2
# Extra search margin around the detector box, so glyphs clipped by a tight box are still included in the safe area.
CLIPPED_GLYPH_SEARCH_PADDING = 4
GLYPH_CONTRAST_THRESHOLD = 35.0
MIN_GLYPH_PIXELS = 2
MAX_GLYPH_HEIGHT_FACTOR = 2.0
BOUNDARY_GLYPH_MIN_FILL = 0.15


def _reading_order(
    items: Sequence[ItemT],
    box_of: Callable[[ItemT], BBox],
    direction: Direction,
) -> list[ItemT]:
    rows: list[list[ItemT]] = []
    for item in sorted(items, key=lambda value: (box_of(value).y1, box_of(value).x1)):
        box = box_of(item)
        centre_y = (box.y1 + box.y2) / 2
        if rows and centre_y <= min(box_of(existing).y2 for existing in rows[-1]):
            rows[-1].append(item)
        else:
            rows.append([item])

    ordered: list[ItemT] = []
    for row in rows:
        if direction == "ltr":
            ordered.extend(sorted(row, key=lambda value: box_of(value).x1))
        else:
            ordered.extend(sorted(row, key=lambda value: box_of(value).x2, reverse=True))
    return ordered


def sort_reading_order(boxes: list[BBox], direction: Direction) -> list[BBox]:
    """Group boxes into rows (top to bottom), then order each row left-to-right or right-to-left.

    A box joins the current row when its vertical centre lies above the bottom of every box already in the row.
    """
    return _reading_order(boxes, lambda box: box, direction)


def _inset_text_box(box: BBox) -> BBox:
    """Return a conservative inner box that never touches the outer edge when the box is large enough."""
    max_inset_x = max(0, (box.width - 1) // 2)
    max_inset_y = max(0, (box.height - 1) // 2)
    inset_x = min(max(FALLBACK_MIN_INSET, round(box.width * FALLBACK_INSET_RATIO)), max_inset_x)
    inset_y = min(max(FALLBACK_MIN_INSET, round(box.height * FALLBACK_INSET_RATIO)), max_inset_y)
    return BBox(box.x1 + inset_x, box.y1 + inset_y, box.x2 - inset_x, box.y2 - inset_y, box.confidence)


def _largest_inscribed_rect(mask: np.ndarray) -> tuple[int, int, int, int] | None:
    """Return `(x1, y1, x2, y2)` of the largest axis-aligned rectangle fully inside a boolean mask."""
    height, width = mask.shape
    heights = np.zeros(width, dtype=np.int32)
    best_area = 0
    best: tuple[int, int, int, int] | None = None

    for y in range(height):
        heights = np.where(mask[y], heights + 1, 0)
        stack: list[tuple[int, int]] = []
        for x in range(width + 1):
            current = int(heights[x]) if x < width else 0
            start = x
            while stack and stack[-1][1] > current:
                start, stack_height = stack.pop()
                area = stack_height * (x - start)
                if area > best_area:
                    best_area = area
                    best = (start, y - stack_height + 1, x, y + 1)
            if not stack or stack[-1][1] < current:
                stack.append((start, current))
    return best


def _classify_mask(component: np.ndarray) -> RegionKind:
    """Classify near-rectangular masks as captions and rounded masks as speech balloons."""
    ys, xs = np.nonzero(component)
    if len(xs) == 0:
        return "unknown"
    bbox_area = (int(xs.max()) - int(xs.min()) + 1) * (int(ys.max()) - int(ys.min()) + 1)
    coverage = float(component.sum()) / bbox_area
    if coverage >= 0.90:
        return "caption"
    if coverage <= 0.88:
        return "speech"
    return "unknown"


def _glyph_bounding_box(img: np.ndarray, box: BBox, component: np.ndarray) -> tuple[int, int, int, int] | None:
    """Return global `(x1, y1, x2, y2)` around high-contrast glyphs that belong to a region.

    Some detectors produce masks that follow text-line silhouettes rather than a filled balloon interior, and tight
    boxes can clip the outer edge of a glyph. The search therefore uses a small halo around the detector box but keeps
    only contrast components that overlap the detector mask. Nearby caption borders, balloon outlines, tail strokes
    and artwork do not overlap the mask and are ignored, as are elongated or unusually tall components and
    boundary-touching strokes with low fill. Returns ``None`` when no clear glyph contrast is found.
    """
    height, width = img.shape[:2]
    sx1 = max(0, box.x1 - CLIPPED_GLYPH_SEARCH_PADDING)
    sy1 = max(0, box.y1 - CLIPPED_GLYPH_SEARCH_PADDING)
    sx2 = min(width, box.x2 + CLIPPED_GLYPH_SEARCH_PADDING)
    sy2 = min(height, box.y2 + CLIPPED_GLYPH_SEARCH_PADDING)
    crop = img[sy1:sy2, sx1:sx2]
    seed = np.zeros(crop.shape[:2], dtype=bool)
    seed[box.y1 - sy1 : box.y2 - sy1, box.x1 - sx1 : box.x2 - sx1] = component.astype(bool)
    if crop.size == 0 or not seed.any():
        return None

    gray = crop.astype(np.float32).mean(axis=2)
    values = gray[seed]
    background = float(np.median(values))
    spread = float(np.median(np.abs(values - background)))
    glyph = (np.abs(gray - background) >= max(GLYPH_CONTRAST_THRESHOLD, 4.0 * spread)).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(glyph, connectivity=8)
    if count <= 1:
        return None

    seed_pixels = seed & (glyph > 0)
    seed_labels = {
        int(index)
        for index in np.unique(labels[seed_pixels])
        if int(stats[index, cv2.CC_STAT_AREA]) >= MIN_GLYPH_PIXELS
    }
    if not seed_labels:
        return None
    median_height = float(np.median([int(stats[index, cv2.CC_STAT_HEIGHT]) for index in seed_labels]))
    seed_boundary = seed & ~cv2.erode(seed.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=1).astype(bool)
    keep = np.zeros_like(glyph)
    for index in seed_labels:
        area = int(stats[index, cv2.CC_STAT_AREA])
        component_width = int(stats[index, cv2.CC_STAT_WIDTH])
        component_height = int(stats[index, cv2.CC_STAT_HEIGHT])
        if component_height > MAX_GLYPH_HEIGHT_FACTOR * median_height:
            continue
        part = labels == index
        if (part & seed_boundary).any() and area / float(component_width * component_height) < BOUNDARY_GLYPH_MIN_FILL:
            continue
        keep[part] = 1
    ys, xs = np.nonzero(keep)
    if len(xs) < MIN_GLYPH_PIXELS:
        return None

    return (
        int(xs.min()) + sx1,
        int(ys.min()) + sy1,
        int(xs.max()) + 1 + sx1,
        int(ys.max()) + 1 + sy1,
    )


def _glyph_box(img: np.ndarray, box: BBox, component: np.ndarray, confidence: float) -> BBox | None:
    """Pad the glyph bounds belonging to a component and return them as a safe box, or ``None``."""
    bounds = _glyph_bounding_box(img, box, component)
    if bounds is None:
        return None
    height, width = img.shape[:2]
    gx1, gy1, gx2, gy2 = bounds
    return BBox(
        max(0, gx1 - GLYPH_BOUNDS_PADDING),
        max(0, gy1 - GLYPH_BOUNDS_PADDING),
        min(width, gx2 + GLYPH_BOUNDS_PADDING),
        min(height, gy2 + GLYPH_BOUNDS_PADDING),
        confidence,
    )


def _region_from_mask(img: np.ndarray, box: BBox, confidence: float, full_mask: np.ndarray) -> TextRegion:
    """Derive polygon, kind and text-safe rectangle from a full-image boolean mask."""
    local = full_mask[box.y1 : box.y2, box.x1 : box.x2].astype(np.uint8)
    if local.size == 0 or not local.any():
        return _maskless_region(box, confidence)

    count, labels, stats, _ = cv2.connectedComponentsWithStats(local, connectivity=8)
    if count <= 1:
        return _maskless_region(box, confidence)
    component_index = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    component = (labels == component_index).astype(np.uint8)

    polygon = None
    contours, _ = cv2.findContours(component, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if contours:
        contour = max(contours, key=cv2.contourArea)
        epsilon = max(1.0, 0.01 * cv2.arcLength(contour, True))
        approx = cv2.approxPolyDP(contour, epsilon, True).reshape(-1, 2)
        if len(approx) >= 3:
            polygon = tuple((int(x) + box.x1, int(y) + box.y1) for x, y in approx)

    kernel = np.ones((3, 3), np.uint8)
    eroded = cv2.erode(component, kernel, iterations=MASK_EROSION_ITERATIONS)
    rect = _largest_inscribed_rect(eroded.astype(bool))
    rect_box = (
        BBox(box.x1 + rect[0], box.y1 + rect[1], box.x1 + rect[2], box.y1 + rect[3], confidence)
        if rect is not None
        else None
    )
    glyph_box = _glyph_box(img, box, component, confidence)
    if rect_box is None:
        text_box = glyph_box if glyph_box is not None else _inset_text_box(box)
    elif glyph_box is not None and (
        rect_box.x1 > glyph_box.x1
        or rect_box.y1 > glyph_box.y1
        or rect_box.x2 < glyph_box.x2
        or rect_box.y2 < glyph_box.y2
    ):
        text_box = glyph_box
    else:
        text_box = rect_box

    # A clipped glyph can pull the safe box past the detector box; widen the outer region to contain it.
    if (
        text_box.x1 < box.x1
        or text_box.y1 < box.y1
        or text_box.x2 > box.x2
        or text_box.y2 > box.y2
    ):
        box = BBox(
            min(box.x1, text_box.x1),
            min(box.y1, text_box.y1),
            max(box.x2, text_box.x2),
            max(box.y2, text_box.y2),
            confidence,
        )

    return TextRegion(
        box=box,
        text_box=text_box,
        kind=_classify_mask(component),
        polygon=polygon,
        confidence=confidence,
    )


def _maskless_region(box: BBox, confidence: float) -> TextRegion:
    return TextRegion(
        box=box,
        text_box=_inset_text_box(box),
        kind="unknown",
        polygon=None,
        confidence=confidence,
    )


def _extract_masks(result: Any, image_shape: tuple[int, ...]) -> np.ndarray | None:
    masks = getattr(result, "masks", None)
    if masks is None:
        return None
    data = getattr(masks, "data", None)
    if data is None:
        return None
    if hasattr(data, "cpu"):
        data = data.cpu()
    if hasattr(data, "numpy"):
        data = data.numpy()
    array = np.asarray(data, dtype=np.float32)
    if array.ndim != 3:
        return None
    height, width = image_shape[:2]
    if array.shape[1:] != (height, width):
        array = np.stack(
            [cv2.resize(mask, (width, height), interpolation=cv2.INTER_NEAREST) for mask in array]
        )
    return array


def detect_regions(
    img: np.ndarray,
    *,
    conf: float,
    direction: Direction,
    model: Any | None = None,
    model_path: Path | None = None,
) -> list[TextRegion]:
    """Detect text regions in an RGB page and return typed regions in reading order.

    Each region's outer `box` is clamped to the image. When detector masks are available they determine the polygon,
    kind and an inner text-safe rectangle that excludes outlines, borders and tails; otherwise a conservative inset
    is used. Zero-area boxes are dropped.
    """
    if direction not in ("ltr", "rtl"):
        raise ValueError(f"direction must be 'ltr' or 'rtl', got {direction!r}")
    if model is None:
        if model_path is None:
            raise ValueError("pass either model or model_path")
        model = models.get_detector(model_path)

    # Ultralytics treats numpy input as BGR (the cv2 convention).
    bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    result = model.predict(bgr, conf=conf, verbose=False)[0]
    xyxy = np.asarray(result.boxes.xyxy.cpu().numpy()).reshape(-1, 4)
    confs = np.asarray(result.boxes.conf.cpu().numpy()).reshape(-1)
    masks = _extract_masks(result, img.shape)

    height, width = img.shape[:2]
    regions: list[TextRegion] = []
    for index, ((x1, y1, x2, y2), value) in enumerate(zip(xyxy, confs, strict=True)):
        box = BBox(int(x1), int(y1), int(x2), int(y2), float(value)).clamp(width, height)
        if box.area <= 0:
            continue
        confidence = float(value)
        full_mask = masks[index] >= 0.5 if masks is not None and index < len(masks) else None
        if full_mask is not None:
            regions.append(_region_from_mask(img, box, confidence, full_mask))
        else:
            regions.append(_maskless_region(box, confidence))
    return _reading_order(regions, lambda region: region.box, direction)


def detect_bubbles(
    img: np.ndarray,
    *,
    conf: float,
    direction: Direction,
    model: Any | None = None,
    model_path: Path | None = None,
) -> list[BBox]:
    """Compatibility wrapper around `detect_regions` returning only each region's outer box."""
    regions = detect_regions(img, conf=conf, direction=direction, model=model, model_path=model_path)
    return [region.box for region in regions]
