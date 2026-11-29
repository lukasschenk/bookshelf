from .abebooks import AbeBooksSource, ZvabSource
from .base import BookQuery, JsonLdSource, OfferSource, ScrapedOffer
from .googlebooks import GoogleBooksSource
from .kleinanzeigen import KleinanzeigenWantedSource

# key -> class. Enable/disable per deployment via the SCRAPER_SOURCES setting.
REGISTRY: dict[str, type[OfferSource]] = {
    cls.key: cls for cls in (GoogleBooksSource, AbeBooksSource, ZvabSource, KleinanzeigenWantedSource)
}

__all__ = ["REGISTRY", "BookQuery", "OfferSource", "JsonLdSource", "ScrapedOffer"]
