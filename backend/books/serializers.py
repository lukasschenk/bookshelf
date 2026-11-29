from django.db.models import F
from rest_framework import serializers

from .models import Book, Offer, Scan


class OfferSerializer(serializers.ModelSerializer):
    book_title = serializers.CharField(source="book.title", read_only=True)
    book_author = serializers.CharField(source="book.author", read_only=True)

    class Meta:
        model = Offer
        fields = (
            "id", "book", "book_title", "book_author", "kind", "site", "site_name", "title", "author",
            "price", "currency", "shipping", "condition", "seller", "url", "image_url",
            "price_note", "location", "description", "posted", "fetched_at",
        )
        read_only_fields = fields


class BookSerializer(serializers.ModelSerializer):
    offer_count = serializers.IntegerField(read_only=True, default=0)
    best_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True, default=None)
    best_currency = serializers.CharField(read_only=True, default=None)
    wanted_count = serializers.IntegerField(read_only=True, default=0)
    top_offers = serializers.SerializerMethodField()
    top_wanted = serializers.SerializerMethodField()

    class Meta:
        model = Book
        fields = (
            "id", "scan", "title", "author", "isbn", "publisher", "year", "cover_url", "notes",
            "source", "status", "raw_text", "confidence", "bbox",
            "offer_count", "best_price", "best_currency", "top_offers", "wanted_count", "top_wanted", "offers_checked_at", "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "scan", "source", "raw_text", "confidence", "bbox",
            "offer_count", "best_price", "best_currency", "top_offers", "wanted_count", "top_wanted", "offers_checked_at", "created_at", "updated_at",
        )

    TOP_OFFERS = 3
    TOP_WANTED = 2

    def _offers(self, book):
        cache = getattr(book, "_prefetched_objects_cache", {})
        if "offers" in cache:  # BookViewSet prefetches them, already sorted by price
            return list(cache["offers"])
        return list(book.offers.order_by(F("price").asc(nulls_last=True), "id"))

    @staticmethod
    def _summary(o):
        return {
            "id": o.id, "site": o.site, "site_name": o.site_name, "condition": o.condition, "url": o.url,
            "price": None if o.price is None else str(o.price), "currency": o.currency,
            "price_note": o.price_note, "title": o.title, "location": o.location,
        }

    def get_top_offers(self, book):
        """The cheapest few sale offers, shown directly in the book's grid cell."""
        return [self._summary(o) for o in self._offers(book) if o.kind == Offer.Kind.SALE][: self.TOP_OFFERS]

    def get_top_wanted(self, book):
        """A few buy requests (wanted ads) for the book's grid cell, newest first as listed by the site."""
        wanted = sorted((o for o in self._offers(book) if o.kind == Offer.Kind.WANTED), key=lambda o: o.id)
        return [self._summary(o) for o in wanted][: self.TOP_WANTED]

    def validate_isbn(self, value):
        cleaned = value.replace("-", "").replace(" ", "").upper()
        if cleaned and not (len(cleaned) in (10, 13) and cleaned[:-1].isdigit()):
            raise serializers.ValidationError("ISBN must have 10 or 13 digits.")
        return cleaned


class ScanSerializer(serializers.ModelSerializer):
    books = BookSerializer(many=True, read_only=True)
    book_count = serializers.SerializerMethodField()
    queue_position = serializers.SerializerMethodField()

    class Meta:
        model = Scan
        fields = (
            "id", "image", "original_name", "status", "error", "duplicates", "book_count", "queue_position",
            "created_at", "started_at", "finished_at", "books",
        )
        read_only_fields = tuple(f for f in fields if f != "image")

    def get_book_count(self, scan):
        return len(scan.books.all())

    def get_queue_position(self, scan):
        """1 = next in line. Counts pending scans of all users uploaded earlier."""
        if scan.status != Scan.Status.PENDING:
            return None
        return Scan.objects.filter(status=Scan.Status.PENDING, created_at__lte=scan.created_at).count()
