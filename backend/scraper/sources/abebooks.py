from urllib.parse import urlencode

from .base import BookQuery, JsonLdSource


class AbeBooksSource(JsonLdSource):
    """AbeBooks search results (schema.org ItemList of Books with Offers, prices in USD)."""

    key = "abebooks"
    name = "AbeBooks"
    base_url = "https://www.abebooks.com/servlet/SearchResults"

    def search_url(self, query: BookQuery) -> str:
        params = {"sortby": "17"}  # 17 = lowest total price first
        if query.isbn:
            params["isbn"] = query.isbn
        else:
            params["tn"] = query.title
            if query.author:
                params["an"] = query.author
        return f"{self.base_url}?{urlencode(params)}"


class ZvabSource(AbeBooksSource):
    """ZVAB – German antiquarian marketplace on the AbeBooks platform (prices in EUR)."""

    key = "zvab"
    name = "ZVAB"
    base_url = "https://www.zvab.com/servlet/SearchResults"
