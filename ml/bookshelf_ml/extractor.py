from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from .lookup import lookup as catalogue_lookup
from .ocr import OcrEngine, build_engine
from .parsing import parse_fragments
from .segmentation import ProjectionSegmenter, Segmenter
from .types import Detection

logger = logging.getLogger(__name__)


def load_image(image: bytes | str | Path | np.ndarray) -> np.ndarray:
    if isinstance(image, np.ndarray):
        return image
    if isinstance(image, (str, Path)):
        image = Path(image).read_bytes()
    arr = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_COLOR)
    if arr is None:
        raise ValueError("Could not decode image (unsupported or corrupt file)")
    return arr


class BookshelfExtractor:
    """Photo of a bookshelf -> list of `Detection` (title, author, bbox, confidence...).

    Pipeline: spine segmentation -> OCR per spine -> title/author parsing -> catalogue match.
    """

    def __init__(self, ocr_backend: str | OcrEngine = "easyocr", languages=("en", "de"),
                 lookup: bool = True, segmenter: Segmenter | None = None, lookup_workers: int = 3):
        self.ocr = build_engine(ocr_backend, languages) if isinstance(ocr_backend, str) else ocr_backend
        self.segmenter = segmenter or ProjectionSegmenter()
        self.lookup = lookup
        self.lookup_workers = lookup_workers

    def extract(self, image: bytes | str | Path | np.ndarray) -> list[Detection]:
        img = load_image(image)
        spines = self.segmenter.segment(img)
        logger.info("Segmented %d spine candidates", len(spines))

        detections: list[Detection] = []
        for spine in spines:
            frags = self.ocr.read(spine.crop)
            if not frags:
                continue
            title, author, publisher = parse_fragments(frags)
            if not title and not author:
                continue
            raw = " ".join(f.text for f in frags)
            ocr_conf = float(np.average([f.confidence for f in frags], weights=[len(f.text) for f in frags]))
            detections.append(Detection(
                bbox=spine.bbox, raw_text=raw, title=title, author=author, publisher=publisher,
                confidence=round(ocr_conf * 0.6, 3), fragments=frags,
            ))

        if self.lookup and detections:
            with ThreadPoolExecutor(max_workers=self.lookup_workers) as pool:
                matches = list(pool.map(lambda d: catalogue_lookup(d.raw_text, d.title, d.author), detections))
            for d, m in zip(detections, matches):
                if m is None:
                    continue
                ocr_conf = d.confidence / 0.6
                d.title, d.author = m.title, m.author or d.author
                # ISBN/publisher of the match belong to *some* edition, not necessarily the one on the
                # shelf, so only work-level data (title, author, first publication year) is taken over.
                d.year, d.cover_url = m.year, m.cover_url
                d.confidence = round(min(1.0, 0.4 * ocr_conf + 0.6 * m.score), 3)
                d.matched = True

        return self._dedupe(detections)

    @staticmethod
    def _dedupe(detections: list[Detection]) -> list[Detection]:
        """A wide spine may be split in two; keep one detection per (title, author)."""
        seen: dict[tuple[str, str], Detection] = {}
        for d in detections:
            key = (d.title.lower(), d.author.lower())
            if key not in seen or d.confidence > seen[key].confidence:
                seen[key] = d
        return sorted(seen.values(), key=lambda d: (d.bbox[1], d.bbox[0]))


def draw_detections(image: np.ndarray, detections: list[Detection]) -> np.ndarray:
    """Debug helper: draw boxes and titles onto a copy of the image."""
    out = image.copy()
    for d in detections:
        x, y, w, h = d.bbox
        color = (40, 180, 40) if d.matched else (0, 140, 255)
        cv2.rectangle(out, (x, y), (x + w, y + h), color, 3)
        cv2.putText(out, d.title[:30], (x + 3, y + 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
    return out
