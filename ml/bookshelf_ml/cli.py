"""Command line: python -m bookshelf_ml shelf.jpg [--debug boxes.jpg] [--no-lookup] [--json]"""

import argparse
import json
import logging

import cv2

from .extractor import BookshelfExtractor, draw_detections, load_image


def main(argv=None):
    p = argparse.ArgumentParser(description="Extract titles/authors from a bookshelf photo.")
    p.add_argument("image")
    p.add_argument("--backend", default="easyocr", choices=["easyocr", "tesseract"])
    p.add_argument("--langs", default="en,de", help="OCR languages, comma separated")
    p.add_argument("--no-lookup", action="store_true", help="skip the Open Library catalogue match")
    p.add_argument("--debug", metavar="OUT.jpg", help="write an image with detected spines drawn")
    p.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    extractor = BookshelfExtractor(args.backend, args.langs.split(","), lookup=not args.no_lookup)
    img = load_image(args.image)
    detections = extractor.extract(img)

    if args.debug:
        cv2.imwrite(args.debug, draw_detections(img, detections))
    if args.json:
        print(json.dumps([d.to_dict() for d in detections], indent=2, ensure_ascii=False))
    else:
        for d in detections:
            mark = "✓" if d.matched else "?"
            print(f"{mark} {d.confidence:.2f}  {d.title}  —  {d.author or '(unknown author)'}")
            print(f"        ocr: {d.raw_text}")


if __name__ == "__main__":
    main()
