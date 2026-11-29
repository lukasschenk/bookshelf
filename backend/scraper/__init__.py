"""Web scraper that searches book shops for offers of a given book.

Usage:
    from scraper import search_offers
    result = search_offers(title="Der Process", author="Kafka", isbn="", sources=["abebooks", "zvab"])
    result.offers   # list[ScrapedOffer]
    result.errors   # {source_key: "error message"}

Add a new shop by subclassing `scraper.sources.base.OfferSource` and registering it in
`scraper.sources.REGISTRY`.
"""

from .core import SearchResult, available_sources, search_offers
from .sources.base import ScrapedOffer

__all__ = ["search_offers", "available_sources", "SearchResult", "ScrapedOffer"]
