import io
import shutil
import tempfile
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from bookshelf_ml import Detection
from scraper import ScrapedOffer, SearchResult

from .models import Book, Offer

User = get_user_model()
MEDIA = tempfile.mkdtemp()


def png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (40, 60), "white").save(buf, "PNG")
    return buf.getvalue()


@override_settings(MEDIA_ROOT=MEDIA, SCAN_WORKER="sync")
class BookApiTest(APITestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(MEDIA, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.user = User.objects.create_user("alice", "a@example.com", "s3cret-pass!")
        self.other = User.objects.create_user("bob", "b@example.com", "s3cret-pass!")
        self.client.force_authenticate(self.user)

    def test_requires_auth(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/books/").status_code, 401)

    def test_manual_create_edit_and_isolation(self):
        r = self.client.post("/api/books/", {"title": "Dune", "author": "Frank Herbert", "isbn": "978-0-441-17271-9"})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["source"], "manual")
        self.assertEqual(r.data["status"], "saved")
        self.assertEqual(r.data["isbn"], "9780441172719")
        book_id = r.data["id"]

        r = self.client.patch(f"/api/books/{book_id}/", {"title": "Dune Messiah"})
        self.assertEqual(r.data["title"], "Dune Messiah")

        Book.objects.create(owner=self.other, title="Not yours")
        titles = [b["title"] for b in self.client.get("/api/books/").data]
        self.assertEqual(titles, ["Dune Messiah"])

    def test_invalid_isbn(self):
        r = self.client.post("/api/books/", {"title": "X", "isbn": "12345"})
        self.assertEqual(r.status_code, 400)

    def test_scan_creates_discovered_books(self):
        fake = mock.Mock()
        fake.extract.return_value = [
            Detection(bbox=(0, 0, 10, 50), raw_text="Dune Frank Herbert", title="Dune",
                      author="Frank Herbert", confidence=0.9, matched=True),
            Detection(bbox=(10, 0, 10, 50), raw_text="Faust Goethe", title="Faust", author="Goethe", confidence=0.7),
        ]
        with mock.patch("books.services.get_extractor", return_value=fake):
            r = self.client.post("/api/scans/", {"image": SimpleUploadedFile("s.png", png_bytes(), "image/png")},
                                 format="multipart")
        self.assertEqual(r.status_code, 202, r.data)
        self.assertEqual(r.data["status"], "done")
        self.assertEqual((r.data["original_name"], r.data["book_count"]), ("s.png", 2))
        self.assertEqual({b["title"] for b in r.data["books"]}, {"Dune", "Faust"})
        self.assertTrue(all(b["status"] == "discovered" and b["source"] == "scan" for b in r.data["books"]))

        # Scanning the same shelf again doesn't duplicate books.
        with mock.patch("books.services.get_extractor", return_value=fake):
            r2 = self.client.post("/api/scans/", {"image": SimpleUploadedFile("s.png", png_bytes(), "image/png")},
                                  format="multipart")
        self.assertEqual((len(r2.data["books"]), r2.data["duplicates"]), (0, 2))

        ids = [b["id"] for b in r.data["books"]]
        self.client.post("/api/books/bulk-save/", {"ids": ids}, format="json")
        self.assertEqual(Book.objects.filter(status="saved").count(), 2)

    def test_failed_scan_reports_error(self):
        fake = mock.Mock()
        fake.extract.side_effect = ValueError("Could not decode image")
        with mock.patch("books.services.get_extractor", return_value=fake):
            r = self.client.post("/api/scans/", {"image": SimpleUploadedFile("s.png", png_bytes(), "image/png")},
                                 format="multipart")
        self.assertEqual(r.status_code, 202)
        self.assertEqual(r.data["status"], "failed")
        self.assertIn("Could not decode", r.data["error"])

        # A failed scan can be retried.
        fake.extract.side_effect = None
        fake.extract.return_value = []
        with mock.patch("books.services.get_extractor", return_value=fake):
            r = self.client.post(f"/api/scans/{r.data['id']}/retry/")
        self.assertEqual((r.status_code, r.data["status"], r.data["error"]), (202, "done", ""))

    def test_search_offers_replaces_old_offers(self):
        book = Book.objects.create(owner=self.user, title="Dune", author="Frank Herbert")
        Offer.objects.create(book=book, site="zvab", site_name="ZVAB", title="old", url="https://x.test/old")
        result = SearchResult(
            offers=[ScrapedOffer(site="zvab", site_name="ZVAB", title="Dune", url="https://x.test/1",
                                 price=Decimal("4.50"), currency="EUR", condition="used")],
            succeeded=["zvab", "abebooks"],
            errors={"googlebooks": "HTTP 429 (rate limited)"},
        )
        with mock.patch("books.services.search_offers", return_value=result):
            r = self.client.post(f"/api/books/{book.id}/search-offers/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([o["title"] for o in r.data["offers"]], ["Dune"])
        self.assertEqual(r.data["book"]["offer_count"], 1)
        self.assertEqual(r.data["book"]["top_offers"][0]["price"], "4.50")
        self.assertIn("googlebooks", r.data["errors"])

        listed = self.client.get("/api/books/").data[0]
        self.assertEqual(listed["offer_count"], 1)
        self.assertEqual(Decimal(listed["best_price"]), Decimal("4.50"))
        self.assertEqual(listed["best_currency"], "EUR")

        sites = {s["key"]: s["offer_count"] for s in self.client.get("/api/offers/sites/").data}
        self.assertEqual(sites["zvab"], 1)


@override_settings(MEDIA_ROOT=MEDIA, SCAN_WORKER="external")
class BackgroundScanTest(APITestCase):
    """Uploads are queued; a worker (here: called directly) processes them later."""

    def setUp(self):
        self.user = User.objects.create_user("carol", "c@example.com", "s3cret-pass!")
        self.client.force_authenticate(self.user)

    def upload(self, name):
        return self.client.post("/api/scans/", {"image": SimpleUploadedFile(name, png_bytes(), "image/png")},
                                format="multipart")

    def test_several_uploads_are_queued_then_processed(self):
        from books import worker

        ids = []
        for i in range(3):
            r = self.upload(f"shelf{i}.png")
            self.assertEqual((r.status_code, r.data["status"]), (202, "pending"))
            self.assertEqual(r.data["queue_position"], i + 1)
            ids.append(r.data["id"])

        active = self.client.get("/api/scans/?active=1").data
        self.assertEqual(len(active), 3)

        fake = mock.Mock()
        fake.extract.side_effect = lambda _bytes: [
            Detection(bbox=(0, 0, 5, 5), raw_text=f"Book {fake.extract.call_count}", title=f"Book {fake.extract.call_count}")
        ]
        with mock.patch("books.services.get_extractor", return_value=fake):
            self.assertEqual(worker.process_pending(), 3)

        polled = self.client.get(f"/api/scans/?ids={','.join(map(str, ids))}").data
        self.assertEqual({s["status"] for s in polled}, {"done"})
        self.assertEqual(sum(s["book_count"] for s in polled), 3)
        self.assertEqual(self.client.get("/api/scans/?active=1").data, [])

    def test_claim_is_exclusive_and_stale_scans_are_requeued(self):
        from datetime import timedelta

        from django.utils import timezone

        from books import worker
        from books.models import Scan

        scan_id = self.upload("a.png").data["id"]
        self.assertEqual(worker.claim_next().pk, scan_id)
        self.assertIsNone(worker.claim_next())  # already taken

        Scan.objects.filter(pk=scan_id).update(started_at=timezone.now() - timedelta(hours=1))
        self.assertEqual(worker.requeue_stale(), 1)
        self.assertEqual(Scan.objects.get(pk=scan_id).status, "pending")
