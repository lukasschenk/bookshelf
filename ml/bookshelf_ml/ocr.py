"""OCR backends that read the text on a single spine crop.

Spine text normally runs vertically, either top-to-bottom (English/US convention) or
bottom-to-top (German/European convention). We therefore try both 90° rotations and keep
the one where the recogniser is most confident.
"""

from __future__ import annotations

import logging
from typing import Protocol

import cv2
import numpy as np

from .types import TextFragment

logger = logging.getLogger(__name__)

MIN_TEXT_HEIGHT = 48  # upscale crops whose text line would be thinner than this


class OcrEngine(Protocol):
    def read(self, crop: np.ndarray) -> list[TextFragment]: ...


def _orientations(crop: np.ndarray) -> list[np.ndarray]:
    h, w = crop.shape[:2]
    if h >= w * 1.2:  # tall spine -> text is vertical
        return [cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE), cv2.rotate(crop, cv2.ROTATE_90_COUNTERCLOCKWISE)]
    return [crop, cv2.rotate(crop, cv2.ROTATE_180)]  # lying book or front cover


def _prepare(img: np.ndarray) -> np.ndarray:
    h = img.shape[0]
    if h < MIN_TEXT_HEIGHT:
        f = MIN_TEXT_HEIGHT / max(1, h)
        img = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
    return img


def _score(frags: list[TextFragment]) -> float:
    return sum(f.confidence * len(f.text.strip()) for f in frags)


class EasyOcrEngine:
    """Deep-learning OCR: CRAFT text detection + CRNN recognition (via the easyocr package)."""

    def __init__(self, languages=("en", "de"), gpu: bool | None = None):
        import easyocr  # heavy import, keep lazy

        if gpu is None:
            try:
                import torch

                gpu = torch.cuda.is_available()
            except ImportError:
                gpu = False
        self.reader = easyocr.Reader(list(languages), gpu=gpu, verbose=False)

    def _read_one(self, img: np.ndarray) -> list[TextFragment]:
        img = _prepare(img)
        w = img.shape[1]
        frags = []
        for box, text, conf in self.reader.readtext(img, paragraph=False, min_size=8, text_threshold=0.6):
            pts = np.asarray(box, dtype=np.float32)
            height = float(np.linalg.norm(pts[3] - pts[0]))
            center_x = float(pts[:, 0].mean())
            if text.strip():
                frags.append(TextFragment(text=text.strip(), confidence=float(conf), height=height,
                                          position=center_x / max(1, w)))
        return sorted(frags, key=lambda f: f.position)

    def read(self, crop: np.ndarray) -> list[TextFragment]:
        candidates = [self._read_one(img) for img in _orientations(crop)]
        return max(candidates, key=_score)


class TesseractEngine:
    """Classic OCR via the `tesseract` binary (pytesseract). Faster, less accurate on spines."""

    LANG_MAP = {"en": "eng", "de": "deu", "fr": "fra", "es": "spa", "it": "ita"}

    def __init__(self, languages=("en", "de")):
        import pytesseract

        self.tess = pytesseract
        self.lang = "+".join(self.LANG_MAP.get(l, l) for l in languages)

    def _read_one(self, img: np.ndarray) -> list[TextFragment]:
        img = _prepare(img)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        data = self.tess.image_to_data(gray, lang=self.lang, config="--psm 6",
                                       output_type=self.tess.Output.DICT)
        lines: dict[tuple, list[int]] = {}
        for i, word in enumerate(data["text"]):
            if word.strip() and float(data["conf"][i]) > 0:
                lines.setdefault((data["block_num"][i], data["line_num"][i]), []).append(i)
        w = img.shape[1]
        frags = []
        for idx in lines.values():
            frags.append(TextFragment(
                text=" ".join(data["text"][i] for i in idx),
                confidence=float(np.mean([float(data["conf"][i]) for i in idx])) / 100.0,
                height=float(np.mean([data["height"][i] for i in idx])),
                position=float(np.mean([data["left"][i] + data["width"][i] / 2 for i in idx])) / max(1, w),
            ))
        return sorted(frags, key=lambda f: f.position)

    def read(self, crop: np.ndarray) -> list[TextFragment]:
        return max((self._read_one(img) for img in _orientations(crop)), key=_score)


def build_engine(name: str, languages=("en", "de")) -> OcrEngine:
    name = (name or "easyocr").lower()
    if name == "easyocr":
        return EasyOcrEngine(languages)
    if name == "tesseract":
        return TesseractEngine(languages)
    raise ValueError(f"Unknown OCR backend {name!r} (use 'easyocr' or 'tesseract')")
