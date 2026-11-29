from django.conf import settings
from django.db import models


class Scan(models.Model):
    """One uploaded bookshelf photo and the result of running the ML extractor on it."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"  # uploaded, waiting for the background worker
        PROCESSING = "processing", "Processing"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="scans")
    image = models.ImageField(upload_to="scans/%Y/%m/")
    original_name = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    error = models.TextField(blank=True)
    # Detected books that were skipped because the user already has them (same title + author).
    duplicates = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Scan #{self.pk} ({self.status})"

    @property
    def is_active(self) -> bool:
        return self.status in (self.Status.PENDING, self.Status.PROCESSING)


class Book(models.Model):
    """A book in a user's collection, either detected by a scan or entered manually.

    `status` distinguishes books the ML model *discovered* (not yet reviewed by the user)
    from books the user has *saved* (confirmed / edited).
    """

    class Source(models.TextChoices):
        SCAN = "scan", "Scan"
        MANUAL = "manual", "Manual"

    class Status(models.TextChoices):
        DISCOVERED = "discovered", "Discovered"
        SAVED = "saved", "Saved"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="books")
    scan = models.ForeignKey(Scan, on_delete=models.SET_NULL, null=True, blank=True, related_name="books")

    title = models.CharField(max_length=500)
    author = models.CharField(max_length=500, blank=True)
    isbn = models.CharField(max_length=20, blank=True)
    publisher = models.CharField(max_length=255, blank=True)
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    cover_url = models.URLField(max_length=1000, blank=True)
    notes = models.TextField(blank=True)

    source = models.CharField(max_length=16, choices=Source.choices, default=Source.MANUAL)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SAVED)
    # Raw OCR text and model confidence for scanned books (useful when editing).
    raw_text = models.TextField(blank=True)
    confidence = models.FloatField(null=True, blank=True)
    # Spine bounding box in the scan image: [x, y, w, h] in pixels.
    bbox = models.JSONField(null=True, blank=True)

    offers_checked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["owner", "status"])]

    def __str__(self):
        return f"{self.title} – {self.author}" if self.author else self.title


class Offer(models.Model):
    """A listing for a book found by the web scraper: someone selling it, or someone wanting to buy it."""

    class Kind(models.TextChoices):
        SALE = "sale", "For sale"
        WANTED = "wanted", "Wanted (buy request)"

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="offers")
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.SALE, db_index=True)
    site = models.CharField(max_length=64, db_index=True)  # source key, e.g. "abebooks"
    site_name = models.CharField(max_length=128)  # human readable, e.g. "AbeBooks"
    title = models.CharField(max_length=500)
    author = models.CharField(max_length=500, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=8, blank=True)
    shipping = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    condition = models.CharField(max_length=64, blank=True)
    seller = models.CharField(max_length=255, blank=True)
    url = models.URLField(max_length=2000)
    image_url = models.URLField(max_length=1000, blank=True)
    # Mostly used by classified ads (wanted listings): "VB", place, ad text, "Heute, 16:14".
    price_note = models.CharField(max_length=32, blank=True)
    location = models.CharField(max_length=128, blank=True)
    description = models.TextField(blank=True)
    posted = models.CharField(max_length=32, blank=True)
    fetched_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["price"]

    def __str__(self):
        return f"{self.site_name}: {self.title} {self.price} {self.currency}"
