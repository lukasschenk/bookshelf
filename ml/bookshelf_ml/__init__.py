"""bookshelf_ml – extract book titles and authors from a photo of a bookshelf.

    from bookshelf_ml import BookshelfExtractor
    books = BookshelfExtractor().extract("shelf.jpg")
    for b in books:
        print(b.title, "-", b.author, b.confidence)
"""

from .extractor import BookshelfExtractor, draw_detections, load_image
from .segmentation import ProjectionSegmenter, Segmenter, Spine
from .types import Detection, TextFragment

__all__ = [
    "BookshelfExtractor", "Detection", "TextFragment", "ProjectionSegmenter", "Segmenter", "Spine",
    "draw_detections", "load_image",
]
