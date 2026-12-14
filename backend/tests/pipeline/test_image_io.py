"""T-001-04: types and image I/O (FR-001-04, AC-001-03)."""

from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image

from app.pipeline.image_io import crop, encode_jpeg, load_image, save_image
from app.pipeline.types import BBox, InvalidImageError

# ----------------------------------------------------------------------------- BBox


def test_bbox_dimensions():
    box = BBox(10, 20, 50, 80, 0.5)
    assert (box.width, box.height, box.area) == (40, 60, 2400)
    assert box.confidence == 0.5


def test_bbox_default_confidence_is_one():
    assert BBox(0, 0, 1, 1).confidence == 1.0


def test_bbox_clamp_to_image():
    box = BBox(-5, -10, 120, 90, 0.8).clamp(100, 80)
    assert box == BBox(0, 0, 100, 80, 0.8)


def test_bbox_clamp_keeps_inside_box_unchanged():
    box = BBox(5, 5, 20, 20)
    assert box.clamp(100, 100) == box


def test_bbox_fully_outside_has_zero_area_after_clamp():
    assert BBox(150, 150, 200, 200).clamp(100, 100).area == 0


def test_bbox_is_immutable():
    with pytest.raises(AttributeError):
        BBox(0, 0, 1, 1).x1 = 5  # type: ignore[misc]


# ----------------------------------------------------------------------------- load_image


@pytest.mark.parametrize("kind", ["jpg", "png", "webp"])
def test_load_image_from_path_returns_rgb_uint8(image_files, kind):
    img = load_image(image_files[kind])
    assert img.dtype == np.uint8
    assert img.ndim == 3 and img.shape[2] == 3
    assert img.shape[:2] == (900, 600)


def test_load_image_from_bytes(image_files):
    img = load_image(image_files["webp"].read_bytes())
    assert img.shape == (900, 600, 3)


def test_load_image_drops_alpha(image_files):
    assert load_image(image_files["rgba_png"]).shape == (900, 600, 3)


def test_corrupt_jpeg_raises_invalid_image_error(image_files):
    with pytest.raises(InvalidImageError):
        load_image(image_files["corrupt"])


def test_non_image_with_image_extension_raises(image_files):
    with pytest.raises(InvalidImageError):
        load_image(image_files["not_image"])


def test_unsupported_format_raises():
    buf = io.BytesIO()
    Image.new("RGB", (10, 10)).save(buf, format="GIF")
    with pytest.raises(InvalidImageError):
        load_image(buf.getvalue())


def test_missing_file_raises(tmp_path):
    with pytest.raises(InvalidImageError):
        load_image(tmp_path / "nope.jpg")


def test_invalid_image_error_is_a_value_error():
    assert issubclass(InvalidImageError, ValueError)


# ----------------------------------------------------------------------------- crop / save / encode


def test_crop_returns_box_region(page):
    region = crop(page.image, BBox(10, 20, 50, 80))
    assert region.shape == (60, 40, 3)
    assert np.array_equal(region, page.image[20:80, 10:50])


def test_crop_is_a_copy(page):
    region = crop(page.image, BBox(0, 0, 5, 5))
    region[:] = 0
    assert page.image[0:5, 0:5].any()


def test_save_and_reload_round_trip(tmp_path, page):
    out = tmp_path / "out.png"
    save_image(page.image, out)
    assert np.array_equal(load_image(out), page.image)


def test_encode_jpeg_produces_decodable_jpeg(page):
    data = encode_jpeg(page.image)
    assert data[:2] == b"\xff\xd8"
    assert Image.open(io.BytesIO(data)).format == "JPEG"
