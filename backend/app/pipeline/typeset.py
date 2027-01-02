"""Fit translated text into text-safe boxes and render it without escaping them (FR-001-08, FR-001-16)."""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.pipeline.types import BBox, CanvasMismatchError, FitResult, TextRegion, TextStyle

WIDTH_RATIO = 0.95  # usable fraction of the box width (legacy)
HEIGHT_RATIO = 0.95  # usable fraction of the box height (legacy)
PADDING_TOP = 2  # legacy vertical nudge, in pixels


def assert_same_canvas(before: np.ndarray, after: np.ndarray) -> None:
    """Raise `CanvasMismatchError` unless both pages have exactly the same height and width."""
    if before.shape[:2] != after.shape[:2]:
        raise CanvasMismatchError(
            f"page dimensions changed: before={before.shape[1]}x{before.shape[0]}, "
            f"after={after.shape[1]}x{after.shape[0]}"
        )


@lru_cache(maxsize=256)
def _font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def _ink_width(text: str, font: ImageFont.FreeTypeFont, stroke_width: int) -> float:
    left, _, right, _ = font.getbbox(text, stroke_width=stroke_width)
    return float(right - left)


def _line_height(font: ImageFont.FreeTypeFont, spacing: float, stroke_width: int = 0) -> int:
    _, top, _, bottom = font.getbbox("Mg", stroke_width=stroke_width)
    return max(1, round((bottom - top) * spacing))


def _split_word(word: str, font: ImageFont.FreeTypeFont, max_width: float, stroke_width: int) -> list[str] | None:
    """Break a too-wide word into character chunks that fit, or return None if one character is too wide."""
    chunks: list[str] = []
    current = ""
    for char in word:
        if _ink_width(current + char, font, stroke_width) <= max_width:
            current += char
        elif not current:
            return None
        else:
            chunks.append(current)
            current = char
            if _ink_width(current, font, stroke_width) > max_width:
                return None
    if current:
        chunks.append(current)
    return chunks


def _wrap(
    words: Sequence[str],
    font: ImageFont.FreeTypeFont,
    max_width: float,
    stroke_width: int,
) -> list[str] | None:
    """Greedy word wrap. Returns None when the text cannot fit the width at this font size."""
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}" if current else word
        if _ink_width(candidate, font, stroke_width) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
            current = ""
        if _ink_width(word, font, stroke_width) <= max_width:
            current = word
            continue
        chunks = _split_word(word, font, max_width, stroke_width)
        if chunks is None:
            return None
        lines.extend(chunks[:-1])
        current = chunks[-1]
    if current:
        lines.append(current)
    return lines


def fit_text(text: str, box: BBox, style: TextStyle) -> FitResult:
    """Choose the largest font size (or `style.fixed_size`) whose ink-wrapped text fits `box`.

    Measurement includes stroke width and glyph bearings. Returns the lines, font size, line height and the absolute
    y of the first line. If nothing fits, the minimum/fixed size is used, still wrapped to the box width, starting at
    the top; rendering clips any overflow to the box.
    """
    words = text.split()
    sizes = [style.fixed_size] if style.fixed_size else list(range(style.max_size, style.min_size - 1, -1))
    max_width = box.width * WIDTH_RATIO
    stroke_width = max(0, style.stroke_width)

    if not words:
        size = sizes[0] if sizes[0] is not None else style.max_size
        font = _font(style.font_path, size)
        return FitResult([], size, _line_height(font, style.line_spacing, stroke_width), box.y1)

    for size in sizes:
        if size is None:
            continue
        font = _font(style.font_path, size)
        lines = _wrap(words, font, max_width, stroke_width)
        if lines is None:
            continue
        line_height = _line_height(font, style.line_spacing, stroke_width)
        total = len(lines) * line_height
        if total <= box.height * HEIGHT_RATIO:
            return FitResult(lines, size, line_height, box.y1 + PADDING_TOP + (box.height - total) // 2)

    # Fallback: smallest/fixed size, wrapped (characters too wide for the box are placed one per line).
    size = sizes[-1]
    if size is None:
        size = style.min_size
    font = _font(style.font_path, size)
    lines = _wrap(words, font, max_width, stroke_width) or [char for word in words for char in word]
    return FitResult(lines, size, _line_height(font, style.line_spacing, stroke_width), box.y1 + PADDING_TOP)


def _draw_item(page: np.ndarray, region: TextRegion, text: str, style: TextStyle) -> None:
    """Draw one item onto a transparent crop-sized overlay and composite only that safe box."""
    height, width = page.shape[:2]
    box = region.text_box.clamp(width, height)
    if box.area <= 0 or not text.strip():
        return

    fit = fit_text(text, box, style)
    if not fit.lines:
        return

    font = _font(style.font_path, fit.font_size)
    stroke_width = max(0, style.stroke_width)
    margin = box.width * (1 - WIDTH_RATIO) / 2
    content_x1 = box.x1 + margin
    content_x2 = box.x2 - margin
    metrics_top = font.getbbox("Mg", stroke_width=stroke_width)[1]

    overlay = Image.new("RGBA", (box.width, box.height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    line_top = fit.y
    for line in fit.lines:
        left, _, right, _ = font.getbbox(line, stroke_width=stroke_width)
        if style.align == "left":
            anchor_x = content_x1 - left
        elif style.align == "right":
            anchor_x = content_x2 - right
        else:
            anchor_x = box.x1 + (box.width - (right - left)) / 2 - left
        draw.text(
            (round(anchor_x - box.x1), round(line_top - metrics_top - box.y1)),
            line,
            font=font,
            fill=style.color,
            stroke_width=stroke_width,
            stroke_fill=style.stroke_color,
        )
        line_top += fit.line_height

    base = Image.fromarray(page[box.y1 : box.y2, box.x1 : box.x2]).convert("RGBA")
    composited = Image.alpha_composite(base, overlay).convert("RGB")
    page[box.y1 : box.y2, box.x1 : box.x2] = np.asarray(composited, dtype=np.uint8)


def render_page(
    clean_img: np.ndarray,
    items: Sequence[tuple[TextRegion, str, TextStyle]],
) -> np.ndarray:
    """Render `(region, text, style)` items onto a copy of `clean_img`, clipped to each region's `text_box`.

    Pixels outside the supplied text-safe boxes are never touched. The returned page is asserted to have exactly the
    same dimensions as `clean_img`; otherwise `CanvasMismatchError` is raised.
    """
    page = clean_img.copy()
    for region, text, style in items:
        _draw_item(page, region, text, style)
    assert_same_canvas(clean_img, page)
    return page


def typeset_page(clean_img: np.ndarray, items: Sequence[tuple[BBox, str, TextStyle]]) -> np.ndarray:
    """Legacy compatibility wrapper: draw in the full box when no text-safe region is available."""
    render_items: list[tuple[TextRegion, str, TextStyle]] = []
    for box, text, style in items:
        if box.area <= 0:
            continue
        render_items.append((TextRegion(box=box, text_box=box, kind="unknown", confidence=box.confidence), text, style))
    return render_page(clean_img, render_items)
