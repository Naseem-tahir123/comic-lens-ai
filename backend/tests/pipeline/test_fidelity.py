"""T-001-19: mask-limited cleaning and clipped typesetting fidelity (FR-001-07, FR-001-14/15/16, NFR-001-05)."""

from __future__ import annotations

import numpy as np
import pytest

from app.pipeline.clean import clean_page
from app.pipeline.detect import detect_regions
from app.pipeline.image_io import load_image
from app.pipeline.types import BBox, TextRegion, TextStyle
from app.pipeline.typeset import render_page
from tests.conftest import FakeWordDetector


def changed_pixels(before: np.ndarray, after: np.ndarray) -> np.ndarray:
    """Return an (h, w) bool mask of pixels that differ in any RGB channel."""
    return np.any(before != after, axis=2)


def union_of_safe_boxes(shape: tuple[int, ...], regions: list[TextRegion]) -> np.ndarray:
    allowed = np.zeros(shape[:2], dtype=bool)
    for region in regions:
        box = region.text_box
        allowed[box.y1 : box.y2, box.x1 : box.x2] = True
    return allowed


def test_cleaning_changes_only_text_safe_boxes(localization_page, fake_region_detector):
    regions = detect_regions(localization_page.image, conf=0.25, direction="ltr", model=fake_region_detector)
    original = localization_page.image.copy()
    word_detector = FakeWordDetector()

    cleaned = clean_page(original, regions, word_detector=word_detector)

    assert cleaned.shape == original.shape
    assert cleaned.dtype == original.dtype
    assert np.array_equal(original, localization_page.image), "clean_page must not mutate its input"
    assert word_detector.calls == len(regions)

    changed = changed_pixels(original, cleaned)
    allowed = union_of_safe_boxes(original.shape, regions)
    assert changed.any(), "the synthetic page has text to erase"
    assert not (changed & ~allowed).any(), "pixels outside text-safe boxes must stay bit-identical"

    # Logo, tail and caption borders are outside every safe box.
    lx1, ly1, lx2, ly2 = localization_page.logo_box
    assert np.array_equal(cleaned[ly1:ly2, lx1:lx2], original[ly1:ly2, lx1:lx2])
    tail_x, tail_y = localization_page.tail_polygon[1]
    tail_before = original[tail_y - 2 : tail_y + 2, tail_x - 2 : tail_x + 2]
    tail_after = cleaned[tail_y - 2 : tail_y + 2, tail_x - 2 : tail_x + 2]
    assert np.array_equal(tail_before, tail_after)


def test_cleaning_without_detected_words_is_a_noop(localization_page, fake_region_detector):
    regions = detect_regions(localization_page.image, conf=0.25, direction="ltr", model=fake_region_detector)
    cleaned = clean_page(localization_page.image, regions, word_detector=FakeWordDetector(words=[]))
    assert np.array_equal(cleaned, localization_page.image)


def test_cleaning_does_not_replace_the_whole_safe_box(localization_page, fake_region_detector):
    regions = detect_regions(localization_page.image, conf=0.25, direction="ltr", model=fake_region_detector)
    cleaned = clean_page(localization_page.image, regions, word_detector=FakeWordDetector())
    for region in regions:
        box = region.text_box
        before = localization_page.image[box.y1 : box.y2, box.x1 : box.x2]
        after = cleaned[box.y1 : box.y2, box.x1 : box.x2]
        changed = changed_pixels(before, after)
        assert changed.any()
        assert not changed.all(), "only glyph pixels may change, not the whole text-safe box"


def test_render_page_clips_long_translation_to_safe_box(localization_page, fake_region_detector, font_path):
    regions = detect_regions(localization_page.image, conf=0.25, direction="ltr", model=fake_region_detector)
    speech = regions[1]
    original = localization_page.image.copy()
    style = TextStyle(
        font_path=font_path,
        stroke_color="#ffffff",
        stroke_width=3,
        fixed_size=22,
    )
    long_text = "THIS TRANSLATION IS FAR TOO LONG FOR THIS SMALL BALLOON AND MUST BE CLIPPED"
    rendered = render_page(original, [(speech, long_text, style)])

    assert rendered.shape == original.shape
    assert np.array_equal(original, localization_page.image), "render_page must not mutate its input"
    changed = changed_pixels(original, rendered)
    assert changed.any()
    allowed = np.zeros(original.shape[:2], dtype=bool)
    box = speech.text_box
    allowed[box.y1 : box.y2, box.x1 : box.x2] = True
    assert not (changed & ~allowed).any(), "no ink may escape the text-safe box"


def test_clean_then_render_preserves_everything_outside_safe_boxes(localization_page, fake_region_detector, font_path):
    regions = detect_regions(localization_page.image, conf=0.25, direction="ltr", model=fake_region_detector)
    original = localization_page.image
    cleaned = clean_page(original, regions, word_detector=FakeWordDetector())
    style = TextStyle(font_path=font_path, fixed_size=12, stroke_width=1, stroke_color="#ffffff")
    rendered = render_page(cleaned, [(region, "Translated text that is quite long " * 2, style) for region in regions])

    changed = changed_pixels(original, rendered)
    allowed = union_of_safe_boxes(original.shape, regions)
    assert changed.any()
    assert not (changed & ~allowed).any()
    assert rendered.shape == original.shape


@pytest.mark.slow
def test_reference_sample_cleaning_and_rendering_preserve_artwork(font_path):
    from app.core.config import REPO_ROOT

    sample = REPO_ROOT / "samples" / "local" / "02-404.jpg"
    model_path = REPO_ROOT / "model" / "comic-text-segmenter.pt"
    if not sample.exists() or not model_path.exists():
        pytest.skip("local reference sample or detector model is not present")

    original = load_image(sample)
    regions = detect_regions(original, conf=0.25, direction="ltr", model_path=model_path)
    assert len(regions) == 4
    assert sorted(region.kind for region in regions) == ["caption", "caption", "caption", "speech"]
    logo = (15, 10, 100, 85)
    for region in regions:
        box = region.text_box
        assert box.x1 >= region.box.x1 and box.y1 >= region.box.y1
        assert box.x2 <= region.box.x2 and box.y2 <= region.box.y2
        assert not (box.x1 < logo[2] and box.x2 > logo[0] and box.y1 < logo[3] and box.y2 > logo[1])

    allowed = np.zeros(original.shape[:2], dtype=bool)
    for region in regions:
        box = region.text_box
        allowed[box.y1 : box.y2, box.x1 : box.x2] = True

    cleaned = clean_page(original, regions)  # real keras-ocr word detector
    assert cleaned.shape == original.shape
    assert np.array_equal(original, load_image(sample)), "clean_page must not mutate its input"
    changed_clean = changed_pixels(original, cleaned)
    assert changed_clean.any()
    assert not (changed_clean & ~allowed).any()
    for region in regions:
        if region.kind == "caption":
            box = region.text_box
            assert not (cleaned[box.y1 : box.y2, box.x1 : box.x2].mean(axis=2) < 120).any()

    style = TextStyle(font_path=font_path)
    rendered = render_page(
        cleaned,
        [
            (region, "A LONG TRANSLATION THAT MUST STAY INSIDE THE TEXT-SAFE AREA " * 2, style)
            for region in regions
        ],
    )
    assert rendered.shape == original.shape
    changed_render = changed_pixels(original, rendered)
    assert changed_render.any()
    assert not (changed_render & ~allowed).any()


@pytest.mark.parametrize("kind", ["jpg", "png", "webp"])
def test_image_formats_keep_dimensions_through_clean_and_render(image_files, font_path, kind):
    image = load_image(image_files[kind])
    region = TextRegion(box=BBox(40, 40, 260, 170), text_box=BBox(52, 52, 248, 158), kind="speech")
    cleaned = clean_page(image, [region], word_detector=FakeWordDetector())
    rendered = render_page(
        cleaned,
        [(region, "Long translation " * 8, TextStyle(font_path=font_path, fixed_size=14, stroke_width=2))],
    )
    assert cleaned.shape == image.shape
    assert rendered.shape == image.shape
    assert rendered.shape[:2] == (900, 600)
