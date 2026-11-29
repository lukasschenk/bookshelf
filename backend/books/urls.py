from rest_framework.routers import DefaultRouter

from .views import BookViewSet, OfferViewSet, ScanViewSet

router = DefaultRouter()
router.register("books", BookViewSet, basename="book")
router.register("scans", ScanViewSet, basename="scan")
router.register("offers", OfferViewSet, basename="offer")

urlpatterns = router.urls
