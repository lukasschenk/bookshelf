from .base import BookQuery, OfferSource, ScrapedOffer, to_decimal


class GoogleBooksSource(OfferSource):
    """Google Books API – e-book offers from the Google Play store (`saleInfo`).

    Works without a key but the anonymous quota is shared and often exhausted;
    set GOOGLE_BOOKS_API_KEY for reliable results.
    """

    key = "googlebooks"
    name = "Google Play Books"
    api_url = "https://www.googleapis.com/books/v1/volumes"

    def __init__(self, session, timeout=10.0, api_key: str = "", country: str = "DE"):
        super().__init__(session, timeout)
        self.api_key = api_key
        self.country = country

    def search(self, query: BookQuery) -> list[ScrapedOffer]:
        if query.isbn:
            q = f"isbn:{query.isbn}"
        else:
            q = f'intitle:"{query.title}"' + (f' inauthor:"{query.author}"' if query.author else "")
        params = {"q": q, "country": self.country, "maxResults": 20, "printType": "books"}
        if self.api_key:
            params["key"] = self.api_key
        data = self.get(self.api_url, params=params).json()

        offers = []
        for item in data.get("items", []):
            sale = item.get("saleInfo", {})
            if sale.get("saleability") != "FOR_SALE":
                continue
            info = item.get("volumeInfo", {})
            price = sale.get("retailPrice") or sale.get("listPrice") or {}
            offers.append(self.offer(
                title=info.get("title", "") + (f": {info['subtitle']}" if info.get("subtitle") else ""),
                author=", ".join(info.get("authors", [])),
                url=sale.get("buyLink") or info.get("infoLink", ""),
                price=to_decimal(price.get("amount")),
                currency=price.get("currencyCode", ""),
                condition="e-book" if sale.get("isEbook") else "new",
                seller="Google Play",
                image_url=info.get("imageLinks", {}).get("thumbnail", ""),
            ))
            if len(offers) >= self.max_results:
                break
        return offers
