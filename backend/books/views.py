from django.conf import settings
from django.db import transaction
from django.db.models import Count, F, OuterRef, Prefetch, Q, Subquery
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from scraper import available_sources

from .models import Book, Offer, Scan
from .serializers import BookSerializer, OfferSerializer, ScanSerializer
from . import worker
from .services import refresh_offers


class BookViewSet(viewsets.ModelViewSet):
    """CRUD for the current user's books.

    Query params: ?status=saved|discovered  ?source=scan|manual  ?scan=<id>  ?search=<text>
    """

    serializer_class = BookSerializer

    def get_queryset(self):
        cheapest = Offer.objects.filter(book=OuterRef("pk"), kind=Offer.Kind.SALE, price__isnull=False).order_by("price")
        qs = Book.objects.filter(owner=self.request.user).annotate(
            offer_count=Count("offers", filter=Q(offers__kind=Offer.Kind.SALE)),
            wanted_count=Count("offers", filter=Q(offers__kind=Offer.Kind.WANTED)),
            best_price=Subquery(cheapest.values("price")[:1]),
            best_currency=Subquery(cheapest.values("currency")[:1]),
        ).prefetch_related(
            # Cheapest first; feeds BookSerializer.top_offers without extra queries per book.
            Prefetch("offers", queryset=Offer.objects.order_by(F("price").asc(nulls_last=True), "id"))
        )
        params = self.request.query_params
        if s := params.get("status"):
            qs = qs.filter(status=s)
        if s := params.get("source"):
            qs = qs.filter(source=s)
        if s := params.get("scan"):
            qs = qs.filter(scan_id=s)
        if s := params.get("search"):
            qs = qs.filter(Q(title__icontains=s) | Q(author__icontains=s) | Q(isbn__icontains=s))
        return qs

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user, source=Book.Source.MANUAL)
        self._reload_annotated(serializer)

    def perform_update(self, serializer):
        serializer.save()
        self._reload_annotated(serializer)

    def _reload_annotated(self, serializer):
        # Respond with offer_count / best_price included, like list responses.
        serializer.instance = self.get_queryset().get(pk=serializer.instance.pk)

    @action(detail=False, methods=["post"], url_path="bulk-save")
    def bulk_save(self, request):
        """Mark several discovered books as saved: {"ids": [1, 2, 3]}."""
        ids = request.data.get("ids", [])
        updated = self.get_queryset().filter(id__in=ids).update(status=Book.Status.SAVED)
        return Response({"updated": updated})

    @action(detail=True, methods=["get"])
    def offers(self, request, pk=None):
        book = self.get_object()
        return Response(OfferSerializer(book.offers.all(), many=True).data)

    @action(detail=True, methods=["post"], url_path="search-offers")
    def search_offers(self, request, pk=None):
        """Run the web scraper for this book now. Optional body: {"sources": ["abebooks"]}."""
        book = self.get_object()
        offers, errors = refresh_offers(book, request.data.get("sources"))
        book = self.get_queryset().get(pk=book.pk)  # fresh counts / top offers
        return Response({
            "book": BookSerializer(book, context=self.get_serializer_context()).data,
            "offers": OfferSerializer(book.offers.all(), many=True).data,
            "found": len(offers),
            "errors": errors,
        })


class ScanViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                  mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """Upload bookshelf photos (multipart field `image`); books are extracted in the background.

    POST returns immediately (202) with status "pending"; poll GET /api/scans/?ids=1,2 until the
    status is "done" or "failed". Query params for the list: ?ids=1,2,3  ?active=1  ?limit=20
    """

    serializer_class = ScanSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        return Scan.objects.filter(owner=self.request.user).prefetch_related("books")

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        params = request.query_params
        if ids := params.get("ids"):
            qs = qs.filter(pk__in=[int(i) for i in ids.split(",") if i.strip().isdigit()])
        if params.get("active"):
            qs = qs.filter(status__in=[Scan.Status.PENDING, Scan.Status.PROCESSING])
        limit = params.get("limit")
        if limit and limit.isdigit():
            qs = qs[: int(limit)]
        scans = list(qs)
        if any(s.is_active for s in scans):
            worker.notify()  # e.g. after a server restart: make sure queued scans get processed
        return Response(self.get_serializer(scans, many=True).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        upload = request.FILES.get("image")
        scan = serializer.save(owner=request.user, original_name=(upload.name if upload else "")[:255])
        self._dispatch(scan)
        return Response(self.get_serializer(self.get_queryset().get(pk=scan.pk)).data, status=status.HTTP_202_ACCEPTED)

    @staticmethod
    def _dispatch(scan):
        if settings.SCAN_WORKER == "sync":
            worker.notify()  # processes it right here
        else:
            # Start only after the upload transaction is committed, so the worker can see the row.
            transaction.on_commit(worker.notify)

    @action(detail=True, methods=["post"])
    def retry(self, request, pk=None):
        """Queue a failed scan again."""
        scan = self.get_object()
        if scan.status != Scan.Status.FAILED:
            return Response({"detail": "Only failed scans can be retried."}, status=status.HTTP_409_CONFLICT)
        scan.status, scan.error, scan.started_at, scan.finished_at = Scan.Status.PENDING, "", None, None
        scan.save(update_fields=["status", "error", "started_at", "finished_at"])
        self._dispatch(scan)
        return Response(self.get_serializer(self.get_queryset().get(pk=scan.pk)).data, status=status.HTTP_202_ACCEPTED)


class OfferViewSet(viewsets.ReadOnlyModelViewSet):
    """All offers for the current user's books. Query params: ?kind=sale|wanted  ?site=<key>  ?book=<id>."""

    serializer_class = OfferSerializer

    def get_queryset(self):
        qs = Offer.objects.filter(book__owner=self.request.user).select_related("book")
        if s := self.request.query_params.get("kind"):
            qs = qs.filter(kind=s)
        if s := self.request.query_params.get("site"):
            qs = qs.filter(site=s)
        if s := self.request.query_params.get("book"):
            qs = qs.filter(book_id=s)
        return qs

    @action(detail=False, methods=["get"])
    def sites(self, request):
        """Configured offer sources plus how many offers the user has from each."""
        counts = dict(
            self.get_queryset().values_list("site").annotate(n=Count("id")).values_list("site", "n")
        )
        return Response([
            {"key": key, "name": src.name, "kind": src.kind, "offer_count": counts.get(key, 0)}
            for key, src in available_sources().items()
        ])
