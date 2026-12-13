"""T-001-07: text fitting (FR-001-08, AC-001-06)."""

from __future__ import annotations

import pytest
from PIL import ImageFont

from app.pipeline.types import BBox, FitResult, TextStyle
from app.pipeline.typeset import fit_text


@pytest.fixture
def style(font_path) -> TextStyle:
    return TextStyle(font_path=font_path)


def widths(result: FitResult, style: TextStyle) -> list[float]:
    font = ImageFont.truetype(str(style.font_path), result.font_size)
    return [font.getlength(line) for line in result.lines]


def test_style_defaults_match_legacy(font_path):
    s = TextStyle(font_path=font_path)
    assert (s.color, s.stroke_color, s.stroke_width, s.align) == ("#000000", None, 0, "center")
    assert (s.max_size, s.min_size, s.fixed_size, s.line_spacing) == (50, 8, None, 1.0)


def test_short_text_fits_on_one_line_at_large_size(style):
    result = fit_text("Hi!", BBox(0, 0, 300, 200), style)
    assert result.lines == ["Hi!"]
    assert result.font_size == style.max_size


def test_long_word_is_broken_by_character(style):  # AC-001-06
    box = BBox(0, 0, 40, 200)
    result = fit_text("Supercalifragilistic word", box, style)
    assert result.lines
    assert all(line.strip() for line in result.lines)
    assert all(w <= box.width for w in widths(result, style))
    assert "".join(result.lines).replace(" ", "") == "Supercalifragilisticword"


def test_never_emits_empty_line_when_first_word_is_too_wide(style):
    # Legacy bug: a first word wider than the box produced an empty first line.
    result = fit_text("Extraordinarily long", BBox(0, 0, 60, 30), style)
    assert all(line.strip() for line in result.lines)


def test_fallback_at_min_size_still_wraps(style):
    text = "This is a rather long sentence that cannot possibly fit in such a tiny bubble at all"
    box = BBox(0, 0, 80, 20)
    result = fit_text(text, box, style)
    assert result.font_size == style.min_size
    assert len(result.lines) > 1
    assert all(w <= box.width for w in widths(result, style))


@pytest.mark.parametrize("text", ["Hello there, how are you today?", "A B C D E F G H I J K", "short"])
@pytest.mark.parametrize("size", [(50, 40), (120, 80), (300, 60)])
def test_every_line_fits_box_width(style, text, size):
    box = BBox(10, 10, 10 + size[0], 10 + size[1])
    result = fit_text(text, box, style)
    assert all(line.strip() for line in result.lines)
    assert all(w <= box.width for w in widths(result, style))


def test_text_block_fits_box_height_when_possible(style):
    box = BBox(0, 100, 200, 260)
    result = fit_text("Where are we going tonight?", box, style)
    assert result.y >= box.y1
    assert result.y + len(result.lines) * result.line_height <= box.y2


def test_block_is_vertically_centered(style):
    box = BBox(0, 0, 400, 400)
    result = fit_text("Hi", box, style)
    top_gap = result.y - box.y1
    bottom_gap = box.y2 - (result.y + result.line_height)
    assert abs(top_gap - bottom_gap) <= 4


def test_fixed_size_is_respected(font_path):
    style = TextStyle(font_path=font_path, fixed_size=14)
    result = fit_text("Hello there friend", BBox(0, 0, 60, 300), style)
    assert result.font_size == 14
    assert all(w <= 60 for w in widths(result, style))


def test_line_spacing_scales_line_height(font_path):
    box = BBox(0, 0, 300, 300)
    normal = fit_text("Hello", box, TextStyle(font_path=font_path, fixed_size=20))
    spaced = fit_text("Hello", box, TextStyle(font_path=font_path, fixed_size=20, line_spacing=1.5))
    assert spaced.line_height == round(normal.line_height * 1.5)


@pytest.mark.parametrize("text", ["", "   ", "\n\t"])
def test_blank_text_produces_no_lines(style, text):
    assert fit_text(text, BBox(0, 0, 100, 100), style).lines == []


def test_whitespace_is_collapsed(style):
    result = fit_text("Hello    \n  world", BBox(0, 0, 400, 200), style)
    assert result.lines == ["Hello world"]


# ----------------------------------------------------------------------------- typeset_page


def test_typeset_page_draws_only_inside_boxes(style):
    import numpy as np

    from app.pipeline.typeset import typeset_page

    blank = np.full((200, 300, 3), 255, dtype=np.uint8)
    box = BBox(50, 50, 250, 150)
    out = typeset_page(blank, [(box, "Hello world", style)])
    ink = out.min(axis=2) < 128
    assert ink[box.y1 : box.y2, box.x1 : box.x2].any()
    outside = ink.copy()
    outside[box.y1 : box.y2, box.x1 : box.x2] = False
    assert not outside.any()
    assert (blank == 255).all()  # input untouched


def test_typeset_page_uses_style_color(font_path):
    import numpy as np

    from app.pipeline.typeset import typeset_page

    blank = np.full((100, 200, 3), 255, dtype=np.uint8)
    out = typeset_page(blank, [(BBox(0, 0, 200, 100), "RED", TextStyle(font_path=font_path, color="#ff0000"))])
    reds = (out[..., 0] > 200) & (out[..., 1] < 60) & (out[..., 2] < 60)
    assert reds.any()


def test_typeset_page_skips_blank_text(style):
    import numpy as np

    from app.pipeline.typeset import typeset_page

    blank = np.full((50, 50, 3), 255, dtype=np.uint8)
    assert (typeset_page(blank, [(BBox(0, 0, 50, 50), "  ", style)]) == 255).all()
