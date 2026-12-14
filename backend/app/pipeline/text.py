"""Text normalization shared by matching and any other comparison (single source, resolves D-14)."""

from __future__ import annotations

import re

_PUNCTUATION = re.compile(r"[^\w\s]")


def normalize_text(text: str) -> str:
    """Lower-case, strip punctuation and collapse whitespace, for fuzzy comparison only."""
    return " ".join(_PUNCTUATION.sub("", text.lower()).split())
