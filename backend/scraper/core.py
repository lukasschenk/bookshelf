from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import requests
from django.conf import settings

from .relevance import is_relevant
from .sources import REGISTRY, BookQuery, OfferSource, ScrapedOffer

logger = logging.getLogger(__name__)

MAX_OFFERS_PER_SOURCE = 10


@dataclass
class SearchResult:
    offers: list[ScrapedOffer] = field(default_factory=list)
    succeeded: list[str] = field(default_factory=list)  # sources that answered (even with 0 hits)
    errors: dict[str, str] = field(default_factory=dict)


def _usable(key: str) -> bool:
    # Without a key the shared anonymous Google Books quota is practically always exhausted (HTTP 429).
    return key in REGISTRY and (key != "googlebooks" or bool(settings.GOOGLE_BOOKS_API_KEY))


def available_sources() -> dict[str, type[OfferSource]]:
    """Enabled (and usable) source keys -> source classes (with .name and .kind)."""
    return {k: REGISTRY[k] for k in settings.SCRAPER_SOURCES if _usable(k)}


def _build(key: str) -> OfferSource:
    session = requests.Session()
    session.headers.update({
        "User-Agent": settings.SCRAPER_USER_AGENT,
        "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    })
    cls = REGISTRY[key]
    kwargs = {}
    if key == "googlebooks":
        kwargs = {"api_key": settings.GOOGLE_BOOKS_API_KEY, "country": settings.GOOGLE_BOOKS_COUNTRY}
    return cls(session, timeout=settings.SCRAPER_TIMEOUT, **kwargs)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def search_offers(title: str, author: str = "", isbn: str = "", sources: list[str] | None = None) -> SearchResult:
    """Query all requested sources in parallel; failures of one shop never break the others."""
    query = BookQuery(title=_clean(title), author=_clean(author), isbn=_clean(isbn).replace("-", ""))
    keys = [k for k in (sources or settings.SCRAPER_SOURCES) if _usable(k)]
    result = SearchResult()
    if not keys or not (query.title or query.isbn):
        return result

    def run(key):
        source = _build(key)
        offers = source.search(query)
        if query.isbn and query.title and not offers:
            # The stored ISBN may belong to another edition; fall back to title/author.
            fallback = BookQuery(title=query.title, author=query.author)
            offers = [o for o in source.search(fallback) if is_relevant(fallback, o)]
        else:
            offers = [o for o in offers if is_relevant(query, o)]
        return key, offers[:MAX_OFFERS_PER_SOURCE]

    with ThreadPoolExecutor(max_workers=len(keys)) as pool:
        futures = {pool.submit(run, k): k for k in keys}
        for fut, key in futures.items():
            try:
                _, offers = fut.result()
                result.offers.extend(offers)
                result.succeeded.append(key)
            except requests.HTTPError as exc:
                code = exc.response.status_code if exc.response is not None else "?"
                result.errors[key] = f"HTTP {code}" + (" (rate limited)" if code == 429 else "")
            except Exception as exc:  # network, parsing, ...
                logger.exception("Source %s failed", key)
                result.errors[key] = f"{type(exc).__name__}: {exc}"
    result.offers.sort(key=lambda o: (o.price is None, o.price or 0))
    return result
