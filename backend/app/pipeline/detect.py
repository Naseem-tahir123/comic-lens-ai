"""Speech-bubble detection (FR-001-11)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import cv2
import numpy as np

from app.pipeline import models
from app.pipeline.types import BBox

Direction = Literal["ltr", "rtl"]


def detect_bubbles(
    img: np.ndarray,
    *,
    conf: float,
    direction: Direction,
    model: Any | None = None,
    model_path: Path | None = None,
) -> list[BBox]:
    """Detect text bubbles in an RGB page and return them clamped, non-empty and in reading order.

    Pass a loaded `model` (anything with a YOLO-style `predict`) or a `model_path` to use the shared singleton.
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
    xyxy = result.boxes.xyxy.cpu().numpy()
    confs = result.boxes.conf.cpu().numpy()

    height, width = img.shape[:2]
    boxes = [
        BBox(int(x1), int(y1), int(x2), int(y2), float(c)).clamp(width, height)
        for (x1, y1, x2, y2), c in zip(xyxy, confs, strict=True)
    ]
    return sort_reading_order([b for b in boxes if b.area > 0], direction)


def sort_reading_order(boxes: list[BBox], direction: Direction) -> list[BBox]:
    """Group boxes into rows (top to bottom), then order each row left-to-right or right-to-left.

    A box joins the current row when its vertical centre lies above the bottom of every box already in the row.
    """
    rows: list[list[BBox]] = []
    for box in sorted(boxes, key=lambda b: (b.y1, b.x1)):
        centre_y = (box.y1 + box.y2) / 2
        if rows and centre_y <= min(b.y2 for b in rows[-1]):
            rows[-1].append(box)
        else:
            rows.append([box])

    ordered: list[BBox] = []
    for row in rows:
        if direction == "ltr":
            ordered.extend(sorted(row, key=lambda b: b.x1))
        else:
            ordered.extend(sorted(row, key=lambda b: b.x2, reverse=True))
    return ordered
