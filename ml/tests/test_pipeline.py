"""Offline tests (no network, no OCR model needed). Run: python -m pytest ml/tests  (or unittest)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from bookshelf_ml import BookshelfExtractor, ProjectionSegmenter, TextFragment  # noqa: E402
from bookshelf_ml.lookup import score_candidate  # noqa: E402
from bookshelf_ml.parsing import is_publisher, name_score, parse_fragments  # noqa: E402
from synthetic import BOOKS, render_shelf  # noqa: E402


class SegmentationTest(unittest.TestCase):
    def test_finds_every_spine(self):
        img, spans = render_shelf()
        spines = ProjectionSegmenter().segment(img)
        found = [(s.bbox[0], s.bbox[0] + s.bbox[2]) for s in spines]
        for a, b in spans:
            center = (a + b) / 2
            hits = [f for f in found if f[0] <= center <= f[1]]
            self.assertEqual(len(hits), 1, f"spine {a}-{b} not isolated: {found}")
            f = hits[0]
            self.assertLess(abs(f[0] - a), 15)
            self.assertLess(abs(f[1] - b), 15)


class ParsingTest(unittest.TestCase):
    def test_name_score(self):
        self.assertGreater(name_score("Franz Kafka"), 0.6)
        self.assertGreater(name_score("J. R. R. Tolkien"), 0.6)
        self.assertGreater(name_score("Johann Wolfgang von Goethe"), 0.6)
        self.assertEqual(name_score("The Lord of the Rings"), 0.0)
        self.assertEqual(name_score("Dune"), 0.0)

    def test_publisher(self):
        self.assertTrue(is_publisher("Suhrkamp"))
        self.assertTrue(is_publisher("Penguin Books"))
        self.assertFalse(is_publisher("Der Process"))

    def test_split_title_author_publisher(self):
        frags = [
            TextFragment("Der Steppenwolf", 0.9, 40, 0.1),
            TextFragment("Hermann Hesse", 0.9, 24, 0.7),
            TextFragment("suhrkamp", 0.8, 15, 0.95),
        ]
        self.assertEqual(parse_fragments(frags), ("Der Steppenwolf", "Hermann Hesse", "suhrkamp"))

    def test_lone_fragment_is_title(self):
        title, author, _ = parse_fragments([TextFragment("Moby Dick", 0.9, 30, 0.5)])
        self.assertEqual((title, author), ("Moby Dick", ""))


class LookupScoringTest(unittest.TestCase):
    def test_noisy_ocr_still_matches(self):
        score, author = score_candidate("The Hobbit J-R. R. Tolkien", "The Hobbit", ["J.R.R. Tolkien"])
        self.assertGreater(score, 0.7)
        self.assertEqual(author, "J.R.R. Tolkien")

    def test_wrong_book_scores_low(self):
        score, _ = score_candidate("Der Process Franz Kafka", "Das Schloss", ["Franz Kafka"])
        self.assertLess(score, 0.55)

    def test_invisible_coauthors_dropped(self):
        _, author = score_candidate("Der Process Franz Kafka", "Der Process", ["Franz Kafka", "Jelko Peters"])
        self.assertEqual(author, "Franz Kafka")

    def test_author_spelling_variants_collapsed(self):
        _, author = score_candidate("Nineteen Eighty-Four George Orwell", "Nineteen Eighty-Four",
                                    ["George Orwell", "G Orwell", "George Orwel"])
        self.assertEqual(author, "George Orwell")


class ExtractorTest(unittest.TestCase):
    def test_pipeline_without_ocr_model(self):
        img, spans = render_shelf()
        segmenter = ProjectionSegmenter()
        spines = segmenter.segment(img)
        texts = {}
        for s in spines:
            cx = s.bbox[0] + s.bbox[2] / 2
            for (a, b), (title, author) in zip(spans, BOOKS):
                if a <= cx <= b:
                    texts[s.bbox] = [TextFragment(title, 0.9, 40, 0.2), TextFragment(author, 0.9, 25, 0.8)]

        class Ocr:
            def read(self, crop):
                for s in spines:
                    if s.crop is crop:
                        return texts.get(s.bbox, [])
                return []

        class FixedSegmenter:
            def segment(self, image):
                return spines

        result = BookshelfExtractor(Ocr(), lookup=False, segmenter=FixedSegmenter()).extract(img)
        self.assertEqual([(d.title, d.author) for d in result], BOOKS)


if __name__ == "__main__":
    unittest.main()
