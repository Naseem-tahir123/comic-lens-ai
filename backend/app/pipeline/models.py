"""Process-wide lazy singletons for the heavy models (FR-001-03, Constitution III.3).

Each model is built at most once per key (path or model name) and then reused. Construction is guarded by a lock,
so concurrent first calls still build only one instance. Heavy libraries are imported inside the builders, so
importing the pipeline stays cheap.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_EMBEDDER = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

_cache: dict[tuple[str, str], Any] = {}
_cache_lock = threading.Lock()

# keras-ocr (TensorFlow) is not thread-safe; callers must hold this lock while using the word detector.
word_detector_lock = threading.Lock()


def _build_detector(path: Path) -> Any:
    from ultralytics import YOLO

    return YOLO(str(path))


def _build_word_detector() -> Any:
    import keras_ocr

    return keras_ocr.pipeline.Pipeline()


def _build_embedder(name: str) -> Any:
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(name)


def _get(kind: str, key: str, build: Callable[[], Any]) -> Any:
    cache_key = (kind, key)
    model = _cache.get(cache_key)
    if model is not None:
        return model
    with _cache_lock:
        model = _cache.get(cache_key)
        if model is None:
            logger.info("Loading %s model (%s)", kind, key)
            model = build()
            _cache[cache_key] = model
    return model


def get_detector(path: Path) -> Any:
    """Return the YOLO bubble detector loaded from `path`, building it on first use."""
    return _get("detector", str(path), lambda: _build_detector(path))


def get_word_detector() -> Any:
    """Return the keras-ocr pipeline used to find words for cleaning. Use it under `word_detector_lock`."""
    return _get("word_detector", "keras-ocr", _build_word_detector)


def get_embedder(name: str = DEFAULT_EMBEDDER) -> Any:
    """Return the sentence-embedding model used for legacy CSV matching."""
    return _get("embedder", name, lambda: _build_embedder(name))


def reset_models() -> None:
    """Drop every cached model (for tests)."""
    with _cache_lock:
        _cache.clear()
