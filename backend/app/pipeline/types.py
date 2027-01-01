"""Value types shared by the pipeline modules."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal


class InvalidImageError(ValueError):
    """Raised when input bytes or a file cannot be decoded as a supported image (JPEG, PNG, WebP)."""


class CanvasMismatchError(ValueError):
    """Raised when an operation would change the page width or height."""


@dataclass(frozen=True)
class BBox:
    """An axis-aligned box in pixel coordinates; `x2`/`y2` are exclusive."""

    x1: int
    y1: int
    x2: int
    y2: int
    confidence: float = 1.0

    @property
    def width(self) -> int:
        """Box width in pixels (never negative)."""
        return max(0, self.x2 - self.x1)

    @property
    def height(self) -> int:
        """Box height in pixels (never negative)."""
        return max(0, self.y2 - self.y1)

    @property
    def area(self) -> int:
        """Box area in pixels."""
        return self.width * self.height

    def clamp(self, width: int, height: int) -> BBox:
        """Return this box clipped to an image of the given size."""
        return replace(
            self,
            x1=min(max(self.x1, 0), width),
            y1=min(max(self.y1, 0), height),
            x2=min(max(self.x2, 0), width),
            y2=min(max(self.y2, 0), height),
        )


RegionKind = Literal["speech", "caption", "unknown"]


@dataclass(frozen=True)
class TextRegion:
    """A detected text region with its outer selection box and inner editable text-safe box.

    `box` is used for selection and OCR context. `text_box` is the only area cleaning and rendering may change; it
    must be non-empty and contained in `box`.
    """

    box: BBox
    text_box: BBox
    kind: RegionKind = "unknown"
    polygon: tuple[tuple[int, int], ...] | None = None
    confidence: float = 1.0

    def __post_init__(self) -> None:
        if self.box.area <= 0:
            raise ValueError("region outer box must have positive area")
        if self.text_box.area <= 0:
            raise ValueError("region text-safe box must have positive area")
        if (
            self.text_box.x1 < self.box.x1
            or self.text_box.y1 < self.box.y1
            or self.text_box.x2 > self.box.x2
            or self.text_box.y2 > self.box.y2
        ):
            raise ValueError("region text-safe box must be contained in its outer box")


@dataclass(frozen=True)
class OcrResult:
    """The text read from one bubble, or an error description if OCR failed for it."""

    text: str
    error: str | None = None


@dataclass(frozen=True)
class TextStyle:
    """How to typeset text in a bubble. The defaults reproduce the legacy rendering."""

    font_path: Path
    color: str = "#000000"
    stroke_color: str | None = None
    stroke_width: int = 0
    align: Literal["left", "center", "right"] = "center"
    max_size: int = 50
    min_size: int = 8
    fixed_size: int | None = None
    line_spacing: float = 1.0


@dataclass(frozen=True)
class FitResult:
    """Lines of text fitted to a box, with the font size, line height and top y of the text block."""

    lines: list[str]
    font_size: int
    line_height: int
    y: int


@dataclass(frozen=True)
class MatchResult:
    """The best legacy-CSV match for a query; `score` is cosine similarity in 0..1."""

    original: str
    translated: str
    score: float
