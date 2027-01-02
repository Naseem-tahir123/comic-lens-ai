"""T-001-18: typed text regions, safe boxes and the canvas lock (FR-001-13, FR-001-14)."""

from __future__ import annotations

import numpy as np
import pytest

from app.pipeline.types import BBox, CanvasMismatchError, TextRegion


def test_text_region_rejects_invalid_safe_boxes():
    outer = BBox(10, 10, 110, 60)
    with pytest.raises(ValueError):
        TextRegion(box=outer, text_box=BBox(5, 10, 100, 60))  # left of outer box
    with pytest.raises(ValueError):
        TextRegion(box=outer, text_box=BBox(20, 20, 20, 40))  # zero width
    with pytest.raises(ValueError):
        TextRegion(box=outer, text_box=BBox(20, 20, 100, 70))  # below outer box


def test_detect_regions_returns_four_safe_regions_in_reading_order(localization_page):
    from app.pipeline.detect import detect_regions
    from tests.conftest import FakeDetector

    truths = list(localization_page.regions)
    order = [3, 2, 0, 1]  # deliberately scrambled detector output
    detector = FakeDetector(
        [(*map(float, truths[i].box), 0.9) for i in order],
        masks=[truths[i].mask.astype(np.float32) for i in order],
    )
    regions = detect_regions(localization_page.image, conf=0.25, direction="ltr", model=detector)

    assert len(regions) == 4
    assert [r.kind for r in regions] == ["caption", "speech", "caption", "caption"]
    assert [r.box.x1 for r in regions] == [40, 365, 40, 40]
    assert [r.box.y1 for r in regions] == [55, 145, 390, 675]

    for region, truth in zip(regions, truths, strict=True):
        assert region.text_box.area > 0
        assert region.text_box.x1 >= region.box.x1
        assert region.text_box.y1 >= region.box.y1
        assert region.text_box.x2 <= region.box.x2
        assert region.text_box.y2 <= region.box.y2
        safe = truth.mask[region.text_box.y1 : region.text_box.y2, region.text_box.x1 : region.text_box.x2]
        assert safe.all(), "every pixel of the safe box must be inside the region mask"

    # The speech box includes the tail, but its safe box must stay in the oval.
    speech = regions[1]
    assert speech.box.x2 == 670
    assert not (speech.text_box.x1 <= 650 <= speech.text_box.x2 and speech.text_box.y1 <= 350 <= speech.text_box.y2)

    # The logo is not a text region.
    lx1, ly1, lx2, ly2 = localization_page.logo_box
    logo_centre = ((lx1 + lx2) / 2, (ly1 + ly2) / 2)
    assert not any(r.box.x1 <= logo_centre[0] <= r.box.x2 and r.box.y1 <= logo_centre[1] <= r.box.y2 for r in regions)


def test_maskless_detector_gets_conservative_inset(localization_page):
    from app.pipeline.detect import detect_regions
    from tests.conftest import FakeDetector

    truths = localization_page.regions
    detector = FakeDetector([(*map(float, r.box), 0.8) for r in truths])
    regions = detect_regions(localization_page.image, conf=0.25, direction="ltr", model=detector)

    assert len(regions) == 4
    for region in regions:
        assert region.text_box.x1 > region.box.x1
        assert region.text_box.y1 > region.box.y1
        assert region.text_box.x2 < region.box.x2
        assert region.text_box.y2 < region.box.y2
        assert region.kind == "unknown"
        assert region.polygon is None


def test_detect_regions_respects_rtl():
    from app.pipeline.detect import detect_regions
    from tests.conftest import FakeDetector

    image = np.full((100, 220, 3), 255, dtype=np.uint8)
    boxes = [(10.0, 10.0, 80.0, 40.0, 0.9), (120.0, 12.0, 190.0, 42.0, 0.9)]
    masks = [np.zeros((100, 220), dtype=np.float32) for _ in boxes]
    masks[0][12:38, 12:78] = 1
    masks[1][14:40, 122:188] = 1
    detector = FakeDetector(boxes, masks=masks)
    regions = detect_regions(image, conf=0.25, direction="rtl", model=detector)
    assert [r.box.x1 for r in regions] == [120, 10]


def test_detect_bubbles_is_a_region_wrapper(localization_page, fake_region_detector):
    from app.pipeline.detect import detect_bubbles, detect_regions

    regions = detect_regions(localization_page.image, conf=0.25, direction="ltr", model=fake_region_detector)
    boxes = detect_bubbles(localization_page.image, conf=0.25, direction="ltr", model=fake_region_detector)
    assert boxes == [r.box for r in regions]


def test_text_shaped_mask_safe_box_covers_glyphs_outside_largest_rectangle():
    from app.pipeline.detect import detect_regions
    from tests.conftest import FakeDetector

    image = np.full((160, 220, 3), 255, dtype=np.uint8)
    mask = np.zeros((160, 220), dtype=bool)
    mask[20:38, 30:190] = True  # wide top text band
    mask[38:140, 75:145] = True  # narrower lower stem (largest inscribed rectangle)
    image[24:30, 40:180] = 0  # glyphs extend outside the stem rectangle into the top band
    image[60:68, 85:135] = 0
    image[90:98, 85:135] = 0
    detector = FakeDetector([(20.0, 15.0, 200.0, 145.0, 0.9)], masks=[mask.astype(np.float32)])

    region = detect_regions(image, conf=0.25, direction="ltr", model=detector)[0]
    assert region.text_box.x1 <= 40
    assert region.text_box.x2 >= 180
    assert region.text_box.y1 <= 24
    assert region.text_box.y2 >= 98
    assert region.text_box.x1 >= region.box.x1
    assert region.text_box.x2 <= region.box.x2
    assert region.text_box.y1 >= region.box.y1
    assert region.text_box.y2 <= region.box.y2


def test_detector_box_clipped_glyph_is_included_in_safe_box_without_border():
    from app.pipeline.detect import detect_regions
    from tests.conftest import FakeDetector

    image = np.full((80, 160, 3), 255, dtype=np.uint8)
    # Caption border: interior spans x=22..139, y=10..69.
    image[8:10, 20:142] = 0
    image[70:72, 20:142] = 0
    image[8:72, 20:22] = 0
    image[8:72, 140:142] = 0
    # Left glyph begins at x=24, but the detector box starts at x=27 and its mask at x=28.
    image[30:45, 24:33] = 0
    image[32:44, 100:109] = 0
    mask = np.zeros((80, 160), dtype=bool)
    mask[13:67, 28:134] = True
    detector = FakeDetector([(27.0, 12.0, 134.0, 68.0, 0.95)], masks=[mask.astype(np.float32)])

    region = detect_regions(image, conf=0.25, direction="ltr", model=detector)[0]

    assert region.kind == "caption"
    assert region.box.x1 <= region.text_box.x1 <= 24
    assert region.text_box.x1 > 21, "safe box must not include the caption border"
    assert region.text_box.x2 >= 109
    assert region.text_box.y1 <= 30 and region.text_box.y2 >= 45
    assert region.text_box.x1 >= region.box.x1 and region.text_box.x2 <= region.box.x2


def test_assert_same_canvas_rejects_dimension_changes():
    from app.pipeline.typeset import assert_same_canvas

    before = np.zeros((100, 200, 3), dtype=np.uint8)
    assert_same_canvas(before, before.copy())
    with pytest.raises(CanvasMismatchError):
        assert_same_canvas(before, np.zeros((101, 200, 3), dtype=np.uint8))
    with pytest.raises(CanvasMismatchError):
        assert_same_canvas(before, np.zeros((100, 199, 3), dtype=np.uint8))


@pytest.mark.slow
def test_reference_sample_has_three_captions_and_one_speech_region():
    from app.core.config import REPO_ROOT
    from app.pipeline.detect import detect_regions
    from app.pipeline.image_io import load_image

    sample = REPO_ROOT / "samples" / "local" / "02-404.jpg"
    model_path = REPO_ROOT / "model" / "comic-text-segmenter.pt"
    if not sample.exists() or not model_path.exists():
        pytest.skip("local reference sample or detector model is not present")

    regions = detect_regions(load_image(sample), conf=0.25, direction="ltr", model_path=model_path)
    assert len(regions) == 4
    assert sorted(r.kind for r in regions) == ["caption", "caption", "caption", "speech"]
    logo = BBox(15, 10, 100, 85)
    for region in regions:
        assert region.text_box.area > 0
        assert region.box.x2 < logo.x2 or region.box.x1 > logo.x1 or region.box.y2 < logo.y2 or region.box.y1 > logo.y1
