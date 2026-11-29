"""Glue between the Django models and the ML extractor / web scraper packages."""

import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from scraper import search_offers

from .models import Book, Offer, Scan

logger = logging.getLogger(__name__)

_extractor = None


def get_extractor():
    """Lazily build (and cache) the ML extractor; model loading is expensive."""
    global _extractor
    if _extractor is None:
        from bookshelf_ml import BookshelfExtractor

        _extractor = BookshelfExtractor(
            ocr_backend=settings.ML_OCR_BACKEND,
            languages=settings.ML_OCR_LANGS,
            lookup=settings.ML_LOOKUP_OPENLIBRARY,
        )
    return _extractor


def run_scan(scan: Scan) -> Scan:
    """Run the extractor on the scan image and create a *discovered* Book per detected spine."""
    try:
        with scan.image.open("rb") as fh:
            detections = get_extractor().extract(fh.read())
    except Exception as exc:  # keep the scan, report what went wrong
        logger.exception("Scan %s failed", scan.pk)
        scan.status = Scan.Status.FAILED
        scan.error = f"{type(exc).__name__}: {exc}"
        scan.finished_at = timezone.now()
        scan.save(update_fields=["status", "error", "finished_at"])
        return scan

    # Re-scanning a shelf must not fill the library with copies of books the user already has.
    known = {
        (t.casefold().strip(), a.casefold().strip())
        for t, a in Book.objects.filter(owner=scan.owner).values_list("title", "author")
    }
    fresh = []
    for d in detections:
        key = ((d.title or d.raw_text).casefold().strip(), (d.author or "").casefold().strip())
        if key not in known:
            known.add(key)
            fresh.append(d)

    with transaction.atomic():
        Book.objects.bulk_create(
            Book(
                owner=scan.owner,
                scan=scan,
                title=(d.title or d.raw_text or "Unknown title")[:500],
                author=(d.author or "")[:500],
                isbn=d.isbn or "",
                publisher=(d.publisher or "")[:255],
                year=d.year,
                cover_url=d.cover_url or "",
                raw_text=d.raw_text,
                confidence=d.confidence,
                bbox=list(d.bbox),
                source=Book.Source.SCAN,
                status=Book.Status.DISCOVERED,
            )
            for d in fresh
        )
        scan.status = Scan.Status.DONE
        scan.error = ""
        scan.duplicates = len(detections) - len(fresh)
        scan.finished_at = timezone.now()
        scan.save(update_fields=["status", "error", "duplicates", "finished_at"])
    return scan


def refresh_offers(book: Book, sources: list[str] | None = None) -> tuple[list[Offer], dict[str, str]]:
    """Query all configured shops for `book`, replacing previously stored offers from those shops."""
    results = search_offers(
        title=book.title,
        author=book.author,
        isbn=book.isbn,
        sources=sources or settings.SCRAPER_SOURCES,
    )
    with transaction.atomic():
        queried = {r.site for r in results.offers} | set(results.succeeded)
        book.offers.filter(site__in=queried).delete()
        offers = Offer.objects.bulk_create(
            Offer(book=book, **o.as_model_kwargs()) for o in results.offers
        )
        book.offers_checked_at = timezone.now()
        book.save(update_fields=["offers_checked_at"])
    for site, err in results.errors.items():
        logger.warning("Offer source %s failed for book %s: %s", site, book.pk, err)
    return offers, results.errors
