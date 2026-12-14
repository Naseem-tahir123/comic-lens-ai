"""Sanity checks that the shared fixtures and fakes behave as the pipeline tests assume."""

from __future__ import annotations

import io

import numpy as np
from PIL import Image

from tests.conftest import FakeDetector, FakeOcrClient, FakeWordDetector, make_tagged_crop, tag_of


def test_synthetic_page_has_ink_inside_each_bubble(page):
    assert page.image.dtype == np.uint8 and page.image.ndim == 3
    for x1, y1, x2, y2 in page.bubbles:
        assert (page.image[y1:y2, x1:x2].mean(axis=2) < 100).any()


def test_image_files_exist(image_files):
    assert all(p.exists() for p in image_files.values())


def test_tags_survive_jpeg_round_trip():
    for tag in range(6):
        buf = io.BytesIO()
        Image.fromarray(make_tagged_crop(tag)).save(buf, format="JPEG")
        assert tag_of(buf.getvalue()) == tag


def test_fake_detector_mimics_yolo_result(fake_detector: FakeDetector, page):
    result = fake_detector.predict(page.image, conf=0.25, verbose=False)[0]
    assert result.boxes.xyxy.cpu().numpy().shape == (3, 4)
    assert len(result.boxes.conf.cpu().numpy()) == 3
    assert fake_detector.predict(page.image, conf=0.95)[0].boxes.xyxy.cpu().numpy().shape == (0, 4)


def test_fake_word_detector_finds_text(fake_word_detector: FakeWordDetector, page):
    x1, y1, x2, y2 = page.bubbles[0]
    words = fake_word_detector.recognize([page.image[y1:y2, x1:x2]])[0]
    assert len(words) == 1 and words[0][1].shape == (4, 2)


def test_fake_ocr_client_scripts_outcomes(tagged_crops):
    client = FakeOcrClient(script=lambda tag, attempt: RuntimeError("429") if attempt == 1 else f"t{tag}")
    buf = io.BytesIO()
    Image.fromarray(tagged_crops[2]).save(buf, format="JPEG")
    try:
        client.ocr(buf.getvalue())
        raise AssertionError("expected the first attempt to fail")
    except RuntimeError:
        pass
    assert client.ocr(buf.getvalue()) == "t2"
    assert client.calls == {2: 2}
