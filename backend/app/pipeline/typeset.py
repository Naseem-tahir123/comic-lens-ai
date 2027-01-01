"""Fit translated text into bubbles and draw it onto the cleaned page (FR-001-08).

Fixes the legacy `fit_text_to_box`: no empty lines, words wider than the box are broken by character, and the
minimum-size fallback still wraps.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.pipeline.types import BBox, CanvasMismatchError, FitResult, TextStyle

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


def _line_height(font: ImageFont.FreeTypeFont, spacing: float) -> int:
    _, top, _, bottom = font.getbbox("Mg")
    return max(1, round((bottom - top) * spacing))


def _split_word(word: str, font: ImageFont.FreeTypeFont, max_width: float) -> list[str] | None:
    """Break a too-wide word into character chunks that fit, or return None if one character alone is too wide."""
    chunks: list[str] = []
    current = ""
    for char in word:
        if font.getlength(current + char) <= max_width:
            current += char
        elif not current:
            return None
        else:
            chunks.append(current)
            current = char
            if font.getlength(current) > max_width:
                return None
    if current:
        chunks.append(current)
    return chunks


def _wrap(words: Sequence[str], font: ImageFont.FreeTypeFont, max_width: float) -> list[str] | None:
    """Greedy word wrap. Returns None when the text cannot fit the width at this font size."""
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}" if current else word
        if font.getlength(candidate) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
            current = ""
        if font.getlength(word) <= max_width:
            current = word
            continue
        chunks = _split_word(word, font, max_width)
        if chunks is None:
            return None
        lines.extend(chunks[:-1])
        current = chunks[-1]
    if current:
        lines.append(current)
    return lines


def fit_text(text: str, box: BBox, style: TextStyle) -> FitResult:
    """Choose the largest font size (or `style.fixed_size`) at which `text` wraps inside `box`.

    Returns the lines, font size, line height and the y of the first line, vertically centred in the box.
    If nothing fits, the minimum size is used, still wrapped to the box width, starting at the top.
    """
    words = text.split()
    sizes = [style.fixed_size] if style.fixed_size else list(range(style.max_size, style.min_size - 1, -1))
    max_width = box.width * WIDTH_RATIO

    if not words:
        font = _font(style.font_path, sizes[0])
        return FitResult([], sizes[0], _line_height(font, style.line_spacing), box.y1)

    for size in sizes:
        font = _font(style.font_path, size)
        lines = _wrap(words, font, max_width)
        if lines is None:
            continue
        line_height = _line_height(font, style.line_spacing)
        total = len(lines) * line_height
        if total <= box.height * HEIGHT_RATIO:
            return FitResult(lines, size, line_height, box.y1 + PADDING_TOP + (box.height - total) // 2)

    # Fallback: smallest size, wrapped (characters too wide for the box are placed one per line).
    size = sizes[-1]
    font = _font(style.font_path, size)
    lines = _wrap(words, font, max_width) or [c for w in words for c in w]
    return FitResult(lines, size, _line_height(font, style.line_spacing), box.y1 + PADDING_TOP)


def typeset_page(clean_img: np.ndarray, items: Sequence[tuple[BBox, str, TextStyle]]) -> np.ndarray:
    """Draw each item's text into its box on a copy of `clean_img` and return the rendered RGB page."""
    page = Image.fromarray(clean_img).convert("RGB")
    draw = ImageDraw.Draw(page)
    for box, text, style in items:
        fit = fit_text(text, box, style)
        if not fit.lines:
            continue
        font = _font(style.font_path, fit.font_size)
        margin = box.width * (1 - WIDTH_RATIO) / 2
        # PIL draws glyphs `top` pixels below the given y; shift up so ink starts at fit.y, as fit_text assumes.
        # (The legacy renderer skipped this, so its text sat low in every bubble.)
        top = font.getbbox("Mg")[1]
        y = fit.y - top
        for line in fit.lines:
            width = font.getlength(line)
            if style.align == "left":
                x = box.x1 + margin
            elif style.align == "right":
                x = box.x2 - margin - width
            else:
                x = box.x1 + (box.width - width) / 2
            draw.text(
                (round(x), y),
                line,
                font=font,
                fill=style.color,
                stroke_width=style.stroke_width,
                stroke_fill=style.stroke_color,
            )
            y += fit.line_height
    return np.asarray(page, dtype=np.uint8).copy()
