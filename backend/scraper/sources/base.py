from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

import requests
from bs4 import BeautifulSoup


@dataclass
class BookQuery:
    title: str
    author: str = ""
    isbn: str = ""


@dataclass
class ScrapedOffer:
    site: str
    site_name: str
    title: str
    url: str
    author: str = ""
    price: Decimal | None = None
    currency: str = ""
    shipping: Decimal | None = None
    condition: str = ""
    seller: str = ""
    image_url: str = ""
    kind: str = "sale"  # "sale" = someone sells the book, "wanted" = someone wants to buy it
    price_note: str = ""
    location: str = ""
    description: str = ""
    posted: str = ""

    def as_model_kwargs(self) -> dict[str, Any]:
        d = asdict(self)
        d["title"] = d["title"][:500]
        d["author"] = d["author"][:500]
        d["seller"] = d["seller"][:255]
        d["condition"] = d["condition"][:64]
        d["price_note"] = d["price_note"][:32]
        d["location"] = d["location"][:128]
        d["description"] = d["description"][:2000]
        d["posted"] = d["posted"][:32]
        return d


def to_decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value)).quantize(Decimal("0.01"))
    text = re.sub(r"[^\d,.\-]", "", str(value))
    if "," in text and "." in text:  # 1.234,56 or 1,234.56
        text = text.replace(".", "").replace(",", ".") if text.rfind(",") > text.rfind(".") else text.replace(",", "")
    else:
        text = text.replace(",", ".")
    try:
        return Decimal(text).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


_CONDITION_MAP = {
    "NewCondition": "new",
    "UsedCondition": "used",
    "RefurbishedCondition": "refurbished",
    "DamagedCondition": "damaged",
}


class OfferSource:
    """Base class for a shop. Subclasses implement `search()`."""

    key: str = ""
    name: str = ""
    kind: str = "sale"
    max_results: int = 40  # raw results parsed per source (before the relevance filter)

    def __init__(self, session: requests.Session, timeout: float = 10.0):
        self.session = session
        self.timeout = timeout

    def search(self, query: BookQuery) -> list[ScrapedOffer]:  # pragma: no cover - interface
        raise NotImplementedError

    # -- helpers -------------------------------------------------------------
    def get(self, url: str, **kwargs) -> requests.Response:
        resp = self.session.get(url, timeout=self.timeout, **kwargs)
        resp.raise_for_status()
        return resp

    def offer(self, **kwargs) -> ScrapedOffer:
        kwargs.setdefault("kind", self.kind)
        return ScrapedOffer(site=self.key, site_name=self.name, **kwargs)


class JsonLdSource(OfferSource):
    """Generic source for shops that embed schema.org `Book`/`Product` + `Offer` JSON-LD.

    This is far more robust than CSS selectors because the structured data is what the shop
    publishes for search engines and rarely changes with redesigns.
    """

    def search_url(self, query: BookQuery) -> str:  # pragma: no cover - interface
        raise NotImplementedError

    def search(self, query: BookQuery) -> list[ScrapedOffer]:
        html = self.get(self.search_url(query)).text
        offers = []
        for item in self.iter_items(html):
            offer = self.parse_item(item)
            if offer:
                offers.append(offer)
            if len(offers) >= self.max_results:
                break
        return offers

    @staticmethod
    def iter_items(html: str) -> Iterable[dict]:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(tag.string or "")
            except (json.JSONDecodeError, TypeError):
                continue
            yield from JsonLdSource._walk(data)

    @staticmethod
    def _walk(data: Any) -> Iterable[dict]:
        if isinstance(data, list):
            for d in data:
                yield from JsonLdSource._walk(d)
        elif isinstance(data, dict):
            t = data.get("@type")
            types = t if isinstance(t, list) else [t]
            if any(x in ("Book", "Product") for x in types) and "offers" in data:
                yield data
            for key in ("@graph", "itemListElement", "item"):
                if key in data:
                    yield from JsonLdSource._walk(data[key])

    def parse_item(self, item: dict) -> ScrapedOffer | None:
        offer = item.get("offers") or {}
        if isinstance(offer, list):
            offer = offer[0] if offer else {}
        url = offer.get("url") or item.get("url")
        if not url:
            return None
        author = item.get("author") or ""
        if isinstance(author, list):
            author = ", ".join(a.get("name", "") if isinstance(a, dict) else str(a) for a in author)
        elif isinstance(author, dict):
            author = author.get("name", "")
        seller = offer.get("seller") or {}
        condition = str(offer.get("itemCondition") or "").rsplit("/", 1)[-1]
        image = item.get("image") or ""
        if isinstance(image, list):
            image = image[0] if image else ""
        shipping = None
        details = offer.get("shippingDetails")
        if isinstance(details, dict):
            rate = details.get("shippingRate") or {}
            shipping = to_decimal(rate.get("value") if isinstance(rate, dict) else None)
        return self.offer(
            title=str(item.get("name") or "").strip(),
            author=str(author).strip(),
            url=url,
            price=to_decimal(offer.get("price") or offer.get("lowPrice")),
            currency=str(offer.get("priceCurrency") or ""),
            shipping=shipping,
            condition=_CONDITION_MAP.get(condition, condition),
            seller=(seller.get("name", "") if isinstance(seller, dict) else str(seller)).strip(),
            image_url=str(image),
        )
