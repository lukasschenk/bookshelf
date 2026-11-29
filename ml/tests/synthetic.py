"""Render a synthetic bookshelf image with known titles – used by tests and for quick demos."""

from __future__ import annotations

import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

BOOKS = [
    ("Der Process", "Franz Kafka"),
    ("Pride and Prejudice", "Jane Austen"),
    ("Der Steppenwolf", "Hermann Hesse"),
    ("The Hobbit", "J. R. R. Tolkien"),
    ("Nineteen Eighty-Four", "George Orwell"),
    ("Faust", "Johann Wolfgang von Goethe"),
    ("Dune", "Frank Herbert"),
]

FONT_CANDIDATES = [
    "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf",
    "/usr/share/fonts/google-noto/NotoSans-Bold.ttf",
]


def _font(size: int):
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def render_shelf(books=BOOKS, height: int = 700, seed: int = 1) -> tuple[np.ndarray, list[tuple[int, int]]]:
    """Returns (BGR image, list of (x_start, x_end) spine spans)."""
    rng = random.Random(seed)
    widths = [rng.randint(80, 120) for _ in books]
    width = sum(widths) + 40
    img = Image.new("RGB", (width, height), (60, 40, 25))  # wooden back wall
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, height - 30, width, height], fill=(120, 80, 40))  # shelf board

    spans = []
    x = 20
    for (title, author), w in zip(books, widths):
        spine_h = rng.randint(int(height * 0.8), height - 40)
        top = height - 30 - spine_h
        bg = tuple(rng.randint(150, 255) for _ in range(3))
        draw.rectangle([x, top, x + w - 2, height - 31], fill=bg, outline=(20, 20, 20), width=2)

        # Text runs along the spine: draw horizontally on a strip, then rotate.
        strip = Image.new("RGB", (spine_h, w - 6), bg)
        sd = ImageDraw.Draw(strip)
        tf, af = _font(int(w * 0.42)), _font(int(w * 0.26))
        sd.text((20, (w - 6) * 0.5), title, font=tf, fill=(15, 15, 15), anchor="lm")
        sd.text((spine_h - 20, (w - 6) * 0.5), author, font=af, fill=(40, 40, 40), anchor="rm")
        strip = strip.rotate(-90, expand=True)  # top-to-bottom reading (English style)
        img.paste(strip, (x + 3, top))
        spans.append((x, x + w))
        x += w

    arr = np.array(img)[:, :, ::-1].copy()
    return arr, spans


if __name__ == "__main__":
    import sys

    import cv2

    out = sys.argv[1] if len(sys.argv) > 1 else "synthetic_shelf.jpg"
    image, _ = render_shelf()
    cv2.imwrite(out, image)
    print("wrote", out)
