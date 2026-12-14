"""T-001-05: detection and model singletons (FR-001-03, FR-001-11, AC-001-02, AC-001-09)."""

from __future__ import annotations

import threading

import numpy as np
import pytest

from app.pipeline import models
from app.pipeline.detect import detect_bubbles
from app.pipeline.types import BBox
from tests.conftest import FakeDetector

IMG = np.zeros((100, 200, 3), dtype=np.uint8)  # h=100, w=200


def test_returns_typed_boxes(fake_detector, page):
    boxes = detect_bubbles(page.image, conf=0.25, direction="ltr", model=fake_detector)
    assert all(isinstance(b, BBox) for b in boxes)
    assert sorted((b.x1, b.y1, b.x2, b.y2) for b in boxes) == sorted(page.bubbles)
    assert all(b.confidence == pytest.approx(0.9) for b in boxes)


def test_clamps_and_drops_zero_area_boxes():  # AC-001-09
    model = FakeDetector(
        [
            (-10.0, -5.0, 50.0, 40.0, 0.9),  # partly outside -> clamped
            (60.0, 10.0, 60.0, 30.0, 0.9),  # zero width -> dropped
            (250.0, 10.0, 300.0, 30.0, 0.9),  # fully outside -> zero area after clamp -> dropped
            (150.0, 60.0, 260.0, 130.0, 0.9),  # partly outside -> clamped
        ]
    )
    boxes = detect_bubbles(IMG, conf=0.25, direction="ltr", model=model)
    assert [(b.x1, b.y1, b.x2, b.y2) for b in boxes] == [(0, 0, 50, 40), (150, 60, 200, 100)]


def test_passes_confidence_threshold_to_model():
    model = FakeDetector([(0.0, 0.0, 10.0, 10.0, 0.3), (20.0, 0.0, 30.0, 10.0, 0.8)])
    boxes = detect_bubbles(IMG, conf=0.5, direction="ltr", model=model)
    assert model.last_conf == 0.5
    assert len(boxes) == 1


# Two rows of two bubbles. Row 1 is near the top; row 2 starts lower. Within a row the y's differ a little,
# as in real pages, so sorting purely by y1 would be wrong.
ROWS = [
    (120.0, 12.0, 190.0, 40.0, 0.9),  # row 1, right
    (10.0, 5.0, 80.0, 35.0, 0.9),  # row 1, left
    (130.0, 55.0, 195.0, 95.0, 0.9),  # row 2, right
    (5.0, 60.0, 70.0, 90.0, 0.9),  # row 2, left
]


def test_reading_order_ltr():
    boxes = detect_bubbles(IMG, conf=0.25, direction="ltr", model=FakeDetector(ROWS))
    assert [b.x1 for b in boxes] == [10, 120, 5, 130]


def test_reading_order_rtl():
    boxes = detect_bubbles(IMG, conf=0.25, direction="rtl", model=FakeDetector(ROWS))
    assert [b.x1 for b in boxes] == [120, 10, 130, 5]


def test_invalid_direction_rejected():
    with pytest.raises(ValueError):
        detect_bubbles(IMG, conf=0.25, direction="up", model=FakeDetector(ROWS))


def test_no_detections_returns_empty_list():
    assert detect_bubbles(IMG, conf=0.25, direction="ltr", model=FakeDetector([])) == []


# ----------------------------------------------------------------------------- singletons (AC-001-02)


@pytest.fixture
def counting_constructors(monkeypatch):
    """Replace the real model constructors with counting fakes and reset the singleton cache."""
    counts = {"detector": 0, "word_detector": 0, "embedder": 0}

    def make(kind, obj):
        def ctor(*_args, **_kwargs):
            counts[kind] += 1
            return obj

        return ctor

    monkeypatch.setattr(models, "_build_detector", make("detector", FakeDetector()))
    monkeypatch.setattr(models, "_build_word_detector", make("word_detector", object()))
    monkeypatch.setattr(models, "_build_embedder", make("embedder", object()))
    models.reset_models()
    yield counts
    models.reset_models()


def test_models_are_constructed_once_across_pages(counting_constructors, tmp_path):  # AC-001-02
    for _ in range(5):
        models.get_detector(tmp_path / "m.pt")
        models.get_word_detector()
        models.get_embedder("some-model")
    assert counting_constructors == {"detector": 1, "word_detector": 1, "embedder": 1}


def test_singletons_are_thread_safe(counting_constructors, tmp_path):
    barrier = threading.Barrier(8)

    def worker():
        barrier.wait()
        models.get_detector(tmp_path / "m.pt")
        models.get_word_detector()

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert counting_constructors["detector"] == 1
    assert counting_constructors["word_detector"] == 1


def test_detect_uses_singleton_when_no_model_given(counting_constructors, tmp_path, page):
    for _ in range(3):
        detect_bubbles(page.image, conf=0.25, direction="ltr", model_path=tmp_path / "m.pt")
    assert counting_constructors["detector"] == 1
