from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class TextFragment:
    """One piece of text recognised by the OCR engine inside a spine crop."""

    text: str
    confidence: float
    height: float  # glyph height in px (proxy for font size: titles are usually the biggest)
    position: float = 0.0  # 0..1 position along the spine reading direction


@dataclass
class Detection:
    """A book found in the photo."""

    bbox: tuple[int, int, int, int]  # x, y, w, h in original image pixels
    raw_text: str
    title: str = ""
    author: str = ""
    publisher: str = ""
    isbn: str = ""
    year: int | None = None
    cover_url: str = ""
    confidence: float = 0.0  # 0..1 overall
    matched: bool = False  # True if confirmed by a catalogue lookup
    fragments: list[TextFragment] = field(default_factory=list, repr=False)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("fragments")
        return d
