"""Legacy CSV import: fuzzy-match OCR text to `original,translated` rows (FR-001-09, Constitution II.2).

Only used to import legacy CSVs. The main path attaches translations to bubble IDs and never re-matches.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from app.pipeline.text import normalize_text
from app.pipeline.types import MatchResult

ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")
REQUIRED_COLUMNS = ("original", "translated")


class Embedder(Protocol):
    """The subset of `SentenceTransformer` used here."""

    def encode(self, sentences: Any, convert_to_numpy: bool = True) -> np.ndarray: ...


@dataclass(frozen=True)
class TranslationEntry:
    """One CSV row: the original text as written, its translation, and the normalized original."""

    original: str
    translated: str
    normalized: str


@dataclass(frozen=True)
class TranslationTable:
    """Immutable translation rows plus their unit-length embeddings (one row per entry)."""

    entries: tuple[TranslationEntry, ...]
    embeddings: np.ndarray = field(repr=False)
    embedder: Embedder = field(repr=False)

    def __len__(self) -> int:
        return len(self.entries)


def _decode(data: bytes) -> str:
    for encoding in ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")  # unreachable: latin-1 decodes any bytes


def _unit_rows(vectors: np.ndarray) -> np.ndarray:
    vectors = np.atleast_2d(np.asarray(vectors, dtype=np.float32))
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)


def load_legacy_csv(src: bytes | Path, *, embedder: Embedder) -> TranslationTable:
    """Read an `original,translated` CSV (UTF-8, UTF-8 with BOM, cp1252 or latin-1) and embed every row at once.

    Rows with a blank `original` are skipped. Raises `ValueError` if a required column is missing.
    """
    data = src if isinstance(src, bytes) else Path(src).read_bytes()
    reader = csv.DictReader(io.StringIO(_decode(data)))
    columns = {name.strip().lower(): name for name in reader.fieldnames or []}
    missing = [c for c in REQUIRED_COLUMNS if c not in columns]
    if missing:
        raise ValueError(f"CSV is missing required column(s): {', '.join(missing)}")

    entries: list[TranslationEntry] = []
    for row in reader:
        original = (row.get(columns["original"]) or "").strip()
        if not original:
            continue
        translated = (row.get(columns["translated"]) or "").strip()
        entries.append(TranslationEntry(original, translated, normalize_text(original)))

    if entries:
        embeddings = _unit_rows(embedder.encode([e.normalized for e in entries], convert_to_numpy=True))
    else:
        embeddings = np.zeros((0, 0), dtype=np.float32)
    return TranslationTable(tuple(entries), embeddings, embedder)


def find_best_match(text: str, table: TranslationTable, threshold: float) -> MatchResult | None:
    """Return the row most similar to `text` if its cosine similarity (0..1) is at least `threshold`."""
    if not 0.0 <= threshold <= 1.0:
        raise ValueError(f"threshold must be between 0 and 1, got {threshold}")
    if not table.entries:
        return None

    query = _unit_rows(table.embedder.encode(normalize_text(text), convert_to_numpy=True))[0]
    scores = table.embeddings @ query
    best = int(np.argmax(scores))
    score = float(np.clip(scores[best], 0.0, 1.0))
    if score < threshold:
        return None
    entry = table.entries[best]
    return MatchResult(original=entry.original, translated=entry.translated, score=score)
