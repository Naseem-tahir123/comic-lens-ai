"""Command-line entry point for the standalone core pipeline (FR-001-12, FR-001-14)."""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.pipeline import models
from app.pipeline.clean import clean_page
from app.pipeline.detect import Direction, detect_regions
from app.pipeline.image_io import crop, load_image, save_image
from app.pipeline.matching import find_best_match, load_legacy_csv
from app.pipeline.ocr import GeminiOcrClient, OcrClient, ocr_bubbles
from app.pipeline.types import InvalidImageError, TextStyle
from app.pipeline.typeset import assert_same_canvas, render_page

logger = logging.getLogger(__name__)

SUPPORTED_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".webp"})
DEFAULT_FONT_NAME = "Tahoma Regular font.ttf"


def run_directory(
    input_dir: Path,
    csv_path: Path,
    output_dir: Path,
    *,
    ocr_client: OcrClient,
    font_path: Path,
    detector: Any | None = None,
    model_path: Path | None = None,
    word_detector: Any | None = None,
    embedder: Any | None = None,
    conf: float = 0.25,
    direction: Direction = "ltr",
    match_threshold: float = 0.7,
    concurrency: int = 4,
    max_retries: int = 4,
    backoff_base: float = 1.0,
) -> list[Path]:
    """Run detect → OCR → legacy-CSV match → clean → render on every supported image in `input_dir`.

    Only matched regions with a non-empty translation are cleaned and rendered; all other regions keep their
    original pixels. Outputs are lossless PNG files with the same dimensions as the decoded inputs.
    """
    if direction not in ("ltr", "rtl"):
        raise ValueError(f"direction must be 'ltr' or 'rtl', got {direction!r}")
    if detector is None and model_path is None:
        raise ValueError("pass either detector or model_path")
    if not font_path.exists():
        raise FileNotFoundError(f"font not found: {font_path}")

    table = load_legacy_csv(csv_path, embedder=embedder if embedder is not None else models.get_embedder())
    style = TextStyle(font_path=font_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(
        (path for path in input_dir.iterdir() if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES),
        key=lambda path: path.name.lower(),
    )
    outputs: list[Path] = []
    for image_path in files:
        try:
            image = load_image(image_path)
        except InvalidImageError as exc:
            logger.warning("Skipping %s: %s", image_path.name, exc)
            continue

        regions = detect_regions(
            image,
            conf=conf,
            direction=direction,
            model=detector,
            model_path=model_path if detector is None else None,
        )
        if not regions:
            logger.info("%s: no text regions", image_path.name)
        crops = [crop(image, region.box) for region in regions]
        ocr_results = ocr_bubbles(
            crops,
            ocr_client,
            concurrency=concurrency,
            max_retries=max_retries,
            backoff_base=backoff_base,
        )

        applied = []
        for region, result in zip(regions, ocr_results, strict=True):
            if result.error or not result.text.strip():
                if result.error:
                    logger.warning("%s: OCR failed for a region: %s", image_path.name, result.error)
                continue
            match = find_best_match(result.text, table, match_threshold)
            if match is None or not match.translated.strip():
                continue
            applied.append((region, match.translated))

        cleaned = clean_page(image, [region for region, _ in applied], word_detector=word_detector)
        assert_same_canvas(image, cleaned)
        rendered = render_page(cleaned, [(region, text, style) for region, text in applied])
        assert_same_canvas(image, rendered)

        output_path = output_dir / f"{image_path.stem}.png"
        save_image(rendered, output_path)
        outputs.append(output_path)
        logger.info("%s: %d/%d regions translated -> %s", image_path.name, len(applied), len(regions), output_path.name)
    return outputs


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Comic Lens core pipeline")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="process a folder of comic pages")
    run_parser.add_argument("--in", dest="input_dir", type=Path, required=True, help="folder of input images")
    run_parser.add_argument("--csv", dest="csv_path", type=Path, required=True, help="legacy original,translated CSV")
    run_parser.add_argument("--out", dest="output_dir", type=Path, required=True, help="folder for lossless PNG output")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI using environment-backed settings."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command != "run":
        parser.error(f"unknown command: {args.command}")

    settings = get_settings()
    if settings.gemini_api_key is None or not settings.gemini_api_key.get_secret_value():
        parser.error("GEMINI_API_KEY is not set")
    api_key = settings.gemini_api_key.get_secret_value()
    configure_logging(secrets=[api_key])
    client = GeminiOcrClient(api_key=api_key, model=settings.gemini_model)
    run_directory(
        args.input_dir,
        args.csv_path,
        args.output_dir,
        ocr_client=client,
        font_path=settings.fonts_dir / DEFAULT_FONT_NAME,
        model_path=settings.detector_path,
        embedder=models.get_embedder(),
        conf=settings.detector_conf,
        direction=settings.reading_direction,
        match_threshold=settings.match_threshold,
        concurrency=settings.ocr_concurrency,
        max_retries=settings.ocr_max_retries,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
