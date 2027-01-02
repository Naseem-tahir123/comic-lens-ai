"""T-001-15: CLI pipeline, lossless output and fidelity on the reference sample (FR-001-12, FR-001-14)."""

from __future__ import annotations

import shutil
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image
from pydantic import SecretStr

from app import cli
from app.core.config import REPO_ROOT
from app.pipeline import detect_regions, load_image
from tests.conftest import FakeDetector, FakeWordDetector, make_localization_page


class BagOfLettersEmbedder:
    """Deterministic embedder so CLI tests never load sentence-transformers."""

    def encode(self, sentences, convert_to_numpy=True, **_):
        single = isinstance(sentences, str)
        items = [sentences] if single else list(sentences)
        vectors = np.zeros((len(items), 27), dtype=np.float32)
        for index, sentence in enumerate(items):
            for char in sentence:
                vectors[index, ord(char) - 97 if "a" <= char <= "z" else 26] += 1
        return vectors[0] if single else vectors


class SequenceOcrClient:
    """Return one scripted OCR text per bubble, in bubble order."""

    def __init__(self, texts: list[str]) -> None:
        self._texts = texts
        self.calls = 0

    def ocr(self, jpeg_bytes: bytes) -> str:
        self.calls += 1
        return self._texts[self.calls - 1]


def make_inputs(tmp_path: Path) -> tuple[Path, Path, Path, np.ndarray]:
    page = make_localization_page()
    input_dir = tmp_path / "in"
    input_dir.mkdir()
    Image.fromarray(page.image).save(input_dir / "page.png")
    csv_path = tmp_path / "translations.csv"
    csv_path.write_text("original,translated\nFIRST CAPTION TEXT,PRIMERA LEYENDA\n", encoding="utf-8")
    output_dir = tmp_path / "out"
    return input_dir, csv_path, output_dir, page.image


def test_run_directory_cleans_and_renders_only_matched_regions(tmp_path):
    input_dir, csv_path, output_dir, original = make_inputs(tmp_path)
    page = make_localization_page()
    detector = FakeDetector(
        [(*map(float, region.box), 0.9) for region in page.regions],
        masks=[region.mask.astype(np.float32) for region in page.regions],
    )
    ocr = SequenceOcrClient(["FIRST CAPTION TEXT", "UNMATCHED SPEECH", "UNMATCHED SECOND", "UNMATCHED THIRD"])
    word_detector = FakeWordDetector()

    outputs = cli.run_directory(
        input_dir,
        csv_path,
        output_dir,
        ocr_client=ocr,
        font_path=REPO_ROOT / "fonts" / "Tahoma Regular font.ttf",
        detector=detector,
        word_detector=word_detector,
        embedder=BagOfLettersEmbedder(),
        conf=0.25,
        direction="ltr",
        match_threshold=0.99,
        concurrency=1,
        max_retries=0,
        backoff_base=0,
    )

    expected_output = output_dir / "page.png"
    assert outputs == [expected_output]
    assert expected_output.exists()
    assert word_detector.calls == 1, "only the matched region may be cleaned"
    rendered = load_image(expected_output)
    assert rendered.shape == original.shape

    regions = detect_regions(original, conf=0.25, direction="ltr", model=detector)
    first_safe = regions[0].text_box
    allowed = np.zeros(original.shape[:2], dtype=bool)
    allowed[first_safe.y1 : first_safe.y2, first_safe.x1 : first_safe.x2] = True
    changed = np.any(rendered != original, axis=2)
    assert changed.any()
    assert not (changed & ~allowed).any(), "unmatched regions must keep their original pixels"


def test_main_passes_settings_to_run_directory(tmp_path, monkeypatch):
    captured: dict[str, object] = {}

    def fake_run(input_dir, csv_path, output_dir, **kwargs):
        captured.update(input_dir=input_dir, csv_path=csv_path, output_dir=output_dir, **kwargs)
        return []

    monkeypatch.setattr(cli, "run_directory", fake_run)
    monkeypatch.setattr(cli, "configure_logging", lambda **_: None)
    monkeypatch.setattr(cli.models, "get_embedder", lambda: "embedder")

    class DummyClient:
        def __init__(self, api_key, model):
            captured["api_key"] = api_key
            captured["model"] = model

    monkeypatch.setattr(cli, "GeminiOcrClient", DummyClient)
    monkeypatch.setattr(
        cli,
        "get_settings",
        lambda: SimpleNamespace(
            gemini_api_key=SecretStr("test-key"),
            gemini_model="gemini-test",
            detector_path=tmp_path / "model.pt",
            detector_conf=0.4,
            fonts_dir=tmp_path / "fonts",
            reading_direction="rtl",
            match_threshold=0.8,
            ocr_concurrency=2,
            ocr_max_retries=1,
        ),
    )
    input_dir, csv_path, output_dir = tmp_path / "in", tmp_path / "t.csv", tmp_path / "out"
    assert cli.main(["run", "--in", str(input_dir), "--csv", str(csv_path), "--out", str(output_dir)]) == 0
    assert captured["input_dir"] == input_dir
    assert captured["csv_path"] == csv_path
    assert captured["output_dir"] == output_dir
    assert captured["api_key"] == "test-key"
    assert captured["model"] == "gemini-test"
    assert captured["font_path"] == tmp_path / "fonts" / "Tahoma Regular font.ttf"
    assert captured["conf"] == 0.4
    assert captured["direction"] == "rtl"
    assert captured["concurrency"] == 2


def test_main_requires_api_key(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "get_settings", lambda: SimpleNamespace(gemini_api_key=None))
    with pytest.raises(SystemExit):
        cli.main(["run", "--in", str(tmp_path), "--csv", str(tmp_path / "t.csv"), "--out", str(tmp_path / "o")])


@pytest.mark.slow
def test_cli_runs_on_local_reference_sample(tmp_path):
    sample = REPO_ROOT / "samples" / "local" / "02-404.jpg"
    model_path = REPO_ROOT / "model" / "comic-text-segmenter.pt"
    if not sample.exists() or not model_path.exists():
        pytest.skip("local reference sample or detector model is not present")

    input_dir = tmp_path / "in"
    input_dir.mkdir()
    shutil.copy2(sample, input_dir / sample.name)
    csv_path = tmp_path / "translations.csv"
    csv_path.write_text("original,translated\nFIRST CAPTION TEXT,PRIMERA LEYENDA\n", encoding="utf-8")
    output_dir = tmp_path / "out"
    original = load_image(sample)
    regions = detect_regions(original, conf=0.25, direction="ltr", model_path=model_path)

    outputs = cli.run_directory(
        input_dir,
        csv_path,
        output_dir,
        ocr_client=SequenceOcrClient(["FIRST CAPTION TEXT"] * len(regions)),
        font_path=REPO_ROOT / "fonts" / "Tahoma Regular font.ttf",
        model_path=model_path,
        word_detector=FakeWordDetector(),
        embedder=BagOfLettersEmbedder(),
        conf=0.25,
        direction="ltr",
        match_threshold=0.99,
        concurrency=1,
        max_retries=0,
        backoff_base=0,
    )
    assert len(outputs) == 1 and outputs[0].suffix == ".png"
    rendered = load_image(outputs[0])
    assert rendered.shape == original.shape
    allowed = np.zeros(original.shape[:2], dtype=bool)
    for region in regions:
        box = region.text_box
        allowed[box.y1 : box.y2, box.x1 : box.x2] = True
    changed = np.any(rendered != original, axis=2)
    assert not (changed & ~allowed).any()
