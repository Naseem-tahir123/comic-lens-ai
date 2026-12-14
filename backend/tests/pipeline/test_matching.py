"""T-001-08: legacy CSV matching (FR-001-09, AC-001-07)."""

from __future__ import annotations

import copy

import numpy as np
import pytest

from app.pipeline import matching, text
from app.pipeline.matching import find_best_match, load_legacy_csv
from app.pipeline.text import normalize_text
from app.pipeline.types import MatchResult


class FakeEmbedder:
    """Deterministic stand-in for SentenceTransformer: bag-of-letters vectors, counts encode calls."""

    def __init__(self) -> None:
        self.encode_calls = 0

    def encode(self, sentences, convert_to_numpy=True, **_):
        self.encode_calls += 1
        single = isinstance(sentences, str)
        items = [sentences] if single else list(sentences)
        vecs = np.zeros((len(items), 27), dtype=np.float32)
        for i, s in enumerate(items):
            for ch in s:
                idx = ord(ch) - 97 if "a" <= ch <= "z" else 26
                vecs[i, idx] += 1
        return vecs[0] if single else vecs


CSV = "original,translated\nHello there!,Hola!\nWhere are we?,¿Dónde estamos?\nGood night,Buenas noches\n"


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def table(embedder):
    return load_legacy_csv(CSV.encode("utf-8"), embedder=embedder)


# ----------------------------------------------------------------------------- normalize_text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("Hello, World!!", "hello world"), ("  MANY   spaces\n", "many spaces"), ("¿Dónde?", "dónde"), ("", "")],
)
def test_normalize_text(raw, expected):
    assert normalize_text(raw) == expected


def test_matching_uses_the_single_normalizer():
    assert matching.normalize_text is text.normalize_text


# ----------------------------------------------------------------------------- load_legacy_csv


def test_load_from_bytes(table):
    assert len(table) == 3
    assert table.entries[0].original == "Hello there!"
    assert table.entries[1].translated == "¿Dónde estamos?"


def test_load_from_path(tmp_path, embedder):
    path = tmp_path / "t.csv"
    path.write_text(CSV, encoding="utf-8")
    assert len(load_legacy_csv(path, embedder=embedder)) == 3


def test_utf8_bom_is_handled(embedder):
    t = load_legacy_csv(b"\xef\xbb\xbf" + CSV.encode("utf-8"), embedder=embedder)
    assert t.entries[0].original == "Hello there!"


def test_cp1252_fallback(embedder):
    data = "original,translated\nCafé time,Hora del café – ya\n".encode("cp1252")
    t = load_legacy_csv(data, embedder=embedder)
    assert t.entries[0].translated == "Hora del café – ya"


def test_rows_are_embedded_in_one_batch(embedder):
    load_legacy_csv(CSV.encode(), embedder=embedder)
    assert embedder.encode_calls == 1


def test_missing_columns_rejected(embedder):
    with pytest.raises(ValueError):
        load_legacy_csv(b"source,target\na,b\n", embedder=embedder)


def test_blank_rows_are_skipped(embedder):
    t = load_legacy_csv(b"original,translated\nHi,Hola\n,\n  ,x\n", embedder=embedder)
    assert len(t) == 1


# ----------------------------------------------------------------------------- find_best_match


def test_exact_match_scores_one(table):
    result = find_best_match("Hello there!", table, threshold=0.7)
    assert isinstance(result, MatchResult)
    assert result.original == "Hello there!" and result.translated == "Hola!"
    assert result.score == pytest.approx(1.0, abs=1e-6)


def test_punctuation_and_case_are_ignored(table):
    result = find_best_match("WHERE ARE WE", table, threshold=0.7)
    assert result is not None and result.translated == "¿Dónde estamos?"


def test_score_is_between_zero_and_one(table):
    result = find_best_match("Good nite", table, threshold=0.0)
    assert result is not None and 0.0 <= result.score <= 1.0


def test_below_threshold_returns_none(table):
    assert find_best_match("zzzz qqqq", table, threshold=0.9) is None


@pytest.mark.parametrize("bad", [-0.1, 1.5, 55])
def test_threshold_must_be_in_unit_interval(table, bad):
    with pytest.raises(ValueError):
        find_best_match("Hello", table, threshold=bad)


def test_empty_table_returns_none(embedder):
    t = load_legacy_csv(b"original,translated\n", embedder=embedder)
    assert find_best_match("Hello", t, threshold=0.0) is None


def test_lookups_do_not_mutate_table(table):  # AC-001-07
    before = copy.deepcopy(table.entries)
    first = find_best_match("Hello there", table, threshold=0.5)
    second = find_best_match("Good night", table, threshold=0.5)
    assert first is not None and second is not None and first != second
    assert table.entries == before


def test_match_result_is_immutable(table):
    result = find_best_match("Hello there!", table, threshold=0.5)
    with pytest.raises(AttributeError):
        result.score = 0.0  # type: ignore[misc]
