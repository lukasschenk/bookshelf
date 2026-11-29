"""Split a bookshelf photo into individual book-spine crops.

Classical computer vision (no training data needed):

1. Shelf rows are found from long *horizontal* edges (the shelf boards).
2. Inside each row, spine boundaries are long *vertical* edges. A morphological opening
   with a tall vertical kernel removes the short vertical strokes of printed letters so
   only edges that run along most of the spine survive. A column projection of what's
   left gives one peak per boundary.

The `Segmenter` protocol lets you drop in a learned detector (e.g. a YOLO model trained on
spine bounding boxes) without touching the rest of the pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import cv2
import numpy as np

WORK_SIZE = 1600  # longest side used for analysis


@dataclass
class Spine:
    bbox: tuple[int, int, int, int]  # x, y, w, h in original image pixels
    crop: np.ndarray  # BGR crop from the original image


class Segmenter(Protocol):
    def segment(self, image: np.ndarray) -> list[Spine]: ...


def _smooth(signal: np.ndarray, k: int) -> np.ndarray:
    k = max(1, int(k)) | 1
    return np.convolve(signal, np.ones(k) / k, mode="same")


def _peaks(signal: np.ndarray, min_height: float, min_dist: int) -> list[int]:
    """Indices of local maxima above `min_height`, at least `min_dist` apart (greedy by height)."""
    cand = [i for i in range(1, len(signal) - 1)
            if signal[i] >= min_height and signal[i] >= signal[i - 1] and signal[i] >= signal[i + 1]]
    cand.sort(key=lambda i: signal[i], reverse=True)
    chosen: list[int] = []
    for i in cand:
        if all(abs(i - j) >= min_dist for j in chosen):
            chosen.append(i)
    return sorted(chosen)


class ProjectionSegmenter:
    def __init__(self, min_row_frac: float = 0.15, min_spine_frac: float = 0.025,
                 max_spine_frac: float = 0.9):
        self.min_row_frac = min_row_frac  # min shelf-row height relative to image height
        self.min_spine_frac = min_spine_frac  # min spine width relative to row height
        self.max_spine_frac = max_spine_frac  # wider segments are split / treated as covers

    # -- shelf rows ----------------------------------------------------------
    def find_rows(self, gray: np.ndarray) -> list[tuple[int, int]]:
        h, w = gray.shape
        edges = np.abs(cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3))
        _, binary = cv2.threshold(cv2.convertScaleAbs(edges), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(3, w // 4), 1))
        long_h = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
        profile = _smooth(long_h.mean(axis=1) / 255.0, h * 0.01)
        cuts = _peaks(profile, min_height=0.35, min_dist=int(h * self.min_row_frac))
        bounds = [0] + cuts + [h]
        rows = [(a, b) for a, b in zip(bounds, bounds[1:]) if b - a >= h * self.min_row_frac]
        return rows or [(0, h)]

    # -- spines within a row -------------------------------------------------
    def find_spines(self, band: np.ndarray) -> list[tuple[int, int]]:
        bh, bw = band.shape
        edges = np.abs(cv2.Sobel(band, cv2.CV_32F, 1, 0, ksize=3))
        _, binary = cv2.threshold(cv2.convertScaleAbs(edges), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        # Thicken slightly so slightly tilted boundaries survive the vertical opening.
        binary = cv2.dilate(binary, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 1)))
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(5, int(bh * 0.25))))
        long_v = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
        profile = _smooth(long_v.mean(axis=0) / 255.0, 3)

        min_w = max(6, int(bh * self.min_spine_frac))
        threshold = max(0.15, float(profile.mean() + 0.5 * profile.std()))
        cuts = _peaks(profile, min_height=threshold, min_dist=min_w)
        bounds = [0] + cuts + [bw]

        spans: list[tuple[int, int]] = []
        for a, b in zip(bounds, bounds[1:]):
            if b - a < min_w:
                if spans:  # merge slivers into the previous spine
                    spans[-1] = (spans[-1][0], b)
                continue
            spans.append((a, b))
        return spans

    def segment(self, image: np.ndarray) -> list[Spine]:
        h0, w0 = image.shape[:2]
        scale = min(1.0, WORK_SIZE / max(h0, w0))
        small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else image
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
        gray = cv2.GaussianBlur(gray, (3, 3), 0)

        spines: list[Spine] = []
        for top, bottom in self.find_rows(gray):
            for left, right in self.find_spines(gray[top:bottom]):
                x, y = int(left / scale), int(top / scale)
                w, h = int((right - left) / scale), int((bottom - top) / scale)
                w, h = min(w, w0 - x), min(h, h0 - y)
                if w > 0 and h > 0:
                    spines.append(Spine(bbox=(x, y, w, h), crop=image[y:y + h, x:x + w]))
        return spines
