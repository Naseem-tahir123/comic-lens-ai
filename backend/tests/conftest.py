"""Shared fixtures and fakes for pipeline tests.

All fixture images are generated here (no binaries in git) so unit tests run without network access or model
weights (NFR-001-03). Real sample pages live in `tests/fixtures/samples/` and are used only by `slow` tests.
"""

from __future__ import annotations

import io
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from app.core.config import REPO_ROOT

FIXTURES_DIR = Path(__file__).parent / "fixtures"
SAMPLES_DIR = FIXTURES_DIR / "samples"
FONT_PATH = REPO_ROOT / "fonts" / "Tahoma Regular font.ttf"

Box = tuple[int, int, int, int]


# --------------------------------------------------------------------------- synthetic images


@dataclass(frozen=True)
class SyntheticPage:
    """A generated comic-like page and the ground-truth boxes of its speech bubbles."""

    image: np.ndarray  # RGB uint8
    bubbles: list[Box]
    texts: list[str]


def make_page(width: int = 600, height: int = 900) -> SyntheticPage:
    """Draw a white page with grey panel borders and three elliptical bubbles containing black text."""
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle((10, 10, width - 10, height // 2 - 5), outline=(80, 80, 80), width=3)
    draw.rectangle((10, height // 2 + 5, width - 10, height - 10), outline=(80, 80, 80), width=3)
    font = ImageFont.truetype(str(FONT_PATH), 18)
    bubbles: list[Box] = [(40, 40, 260, 160), (330, 120, 560, 250), (150, 520, 420, 660)]
    texts = ["HELLO THERE!", "WHERE ARE WE?", "THIS IS A TEST."]
    for (x1, y1, x2, y2), text in zip(bubbles, texts, strict=True):
        draw.ellipse((x1, y1, x2, y2), fill="white", outline="black", width=2)
        tw = draw.textlength(text, font=font)
        draw.text(((x1 + x2 - tw) / 2, (y1 + y2) / 2 - 10), text, font=font, fill="black")
    return SyntheticPage(np.asarray(img, dtype=np.uint8).copy(), bubbles, texts)


def make_tagged_crop(tag: int, size: tuple[int, int] = (64, 48)) -> np.ndarray:
    """A solid grey crop whose intensity encodes `tag` (0..5), so fakes can identify it after JPEG encoding."""
    if not 0 <= tag <= 5:
        raise ValueError("tag must be in 0..5")
    w, h = size
    return np.full((h, w, 3), 30 + tag * 40, dtype=np.uint8)


def tag_of(jpeg_bytes: bytes) -> int:
    """Recover the tag of a crop made by `make_tagged_crop` from its encoded bytes."""
    mean = float(np.asarray(Image.open(io.BytesIO(jpeg_bytes)).convert("L")).mean())
    return round((mean - 30) / 40)


@pytest.fixture(scope="session")
def page() -> SyntheticPage:
    return make_page()


@pytest.fixture(scope="session")
def image_files(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Files on disk: valid JPEG/PNG/WebP pages, a corrupt JPEG, and a non-image file with an image extension."""
    root = tmp_path_factory.mktemp("images")
    pil = Image.fromarray(make_page().image)
    files = {
        "jpg": root / "page.jpg",
        "png": root / "page.png",
        "webp": root / "sample.webp",
        "rgba_png": root / "rgba.png",
        "corrupt": root / "corrupt.jpg",
        "not_image": root / "notes.png",
    }
    pil.save(files["jpg"], quality=90)
    pil.save(files["png"])
    pil.save(files["webp"], quality=90)
    pil.convert("RGBA").save(files["rgba_png"])
    good = files["jpg"].read_bytes()
    files["corrupt"].write_bytes(good[: len(good) // 3])  # truncated JPEG
    files["not_image"].write_text("definitely not a picture", encoding="utf-8")
    return files


# --------------------------------------------------------------------------- fake detector (ultralytics YOLO)


class _Tensor:
    """Minimal stand-in for a torch tensor: supports `.cpu().numpy()`."""

    def __init__(self, data: np.ndarray) -> None:
        self._data = data

    def cpu(self) -> _Tensor:
        return self

    def numpy(self) -> np.ndarray:
        return self._data


@dataclass
class _Boxes:
    xyxy: _Tensor
    conf: _Tensor

    def __len__(self) -> int:
        return len(self.xyxy.numpy())


@dataclass
class _Result:
    boxes: _Boxes
    masks: None = None


@dataclass
class FakeDetector:
    """Mimics `ultralytics.YOLO`: `predict(img, conf=..., verbose=False)[0].boxes.{xyxy,conf}`.

    Boxes are returned as given (floats, possibly out of bounds or zero-area) so callers' clamping is exercised.
    Like YOLO, boxes below the requested `conf` are not returned.
    """

    boxes: Sequence[tuple[float, float, float, float, float]] = ()
    calls: int = 0
    last_conf: float | None = None

    def predict(self, source: np.ndarray, conf: float = 0.25, verbose: bool = False, **_: object) -> list[_Result]:
        self.calls += 1
        self.last_conf = conf
        kept = [b for b in self.boxes if b[4] >= conf]
        xyxy = np.array([b[:4] for b in kept], dtype=np.float32).reshape(-1, 4)
        confs = np.array([b[4] for b in kept], dtype=np.float32)
        return [_Result(_Boxes(_Tensor(xyxy), _Tensor(confs)))]

    __call__ = predict


@pytest.fixture
def fake_detector(page: SyntheticPage) -> FakeDetector:
    return FakeDetector([(*map(float, b), 0.9) for b in page.bubbles])


# --------------------------------------------------------------------------- fake word detector (keras-ocr)


@dataclass
class FakeWordDetector:
    """Mimics `keras_ocr.pipeline.Pipeline.recognize([img]) -> [[(word, 4x2 corner array), ...]]`.

    By default it reports every dark (text-ink) connected area of the image as one word box, so cleaning tests
    see realistic, image-dependent word boxes.
    """

    words: Sequence[tuple[str, Box]] | None = None
    calls: int = 0

    def recognize(self, images: Sequence[np.ndarray]) -> list[list[tuple[str, np.ndarray]]]:
        self.calls += 1
        out: list[list[tuple[str, np.ndarray]]] = []
        for img in images:
            words = self.words if self.words is not None else _dark_text_boxes(img)
            out.append([(w, _corners(b)) for w, b in words])
        return out


def _corners(box: Box) -> np.ndarray:
    x1, y1, x2, y2 = box
    return np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], dtype=np.float32)


def _dark_text_boxes(img: np.ndarray) -> list[tuple[str, Box]]:
    """One box around the dark pixels of each row band, ignoring thin outlines near the crop edges."""
    gray = img.mean(axis=2) if img.ndim == 3 else img
    ink = gray < 100
    h, w = ink.shape
    margin_y, margin_x = max(h // 6, 1), max(w // 6, 1)
    inner = np.zeros_like(ink)
    inner[margin_y : h - margin_y, margin_x : w - margin_x] = ink[margin_y : h - margin_y, margin_x : w - margin_x]
    ys, xs = np.nonzero(inner)
    if len(ys) == 0:
        return []
    return [("text", (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))]


@pytest.fixture
def fake_word_detector() -> FakeWordDetector:
    return FakeWordDetector()


# --------------------------------------------------------------------------- fake OCR client


Script = Callable[[int, int], "str | Exception"]


@dataclass
class FakeOcrClient:
    """Implements the `OcrClient` protocol (`ocr(jpeg_bytes) -> str`).

    `script(tag, attempt)` decides each call's outcome, where `tag` identifies the crop (see `make_tagged_crop`)
    and `attempt` counts calls for that tag starting at 1. Returning an exception instance raises it.
    Thread-safe, because `ocr_bubbles` calls it from a thread pool.
    """

    script: Script = field(default=lambda tag, attempt: f"text {tag}")
    calls: dict[int, int] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def ocr(self, jpeg_bytes: bytes) -> str:
        tag = tag_of(jpeg_bytes)
        with self._lock:
            self.calls[tag] = self.calls.get(tag, 0) + 1
            attempt = self.calls[tag]
        outcome = self.script(tag, attempt)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def fake_ocr_client() -> FakeOcrClient:
    return FakeOcrClient()


@pytest.fixture
def tagged_crops() -> list[np.ndarray]:
    return [make_tagged_crop(t) for t in range(3)]


@pytest.fixture
def font_path() -> Path:
    return FONT_PATH


def sample_pages() -> list[Path]:
    """Real sample pages, if the maintainer has added them (used by `slow` tests only)."""
    if not SAMPLES_DIR.exists():
        return []
    return sorted(p for p in SAMPLES_DIR.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
