"""Kleinanzeigen.de "Gesuche": classified ads by people who *want to buy* a book."""

import re
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup

from .base import BookQuery, OfferSource, ScrapedOffer, to_decimal

BASE = "https://www.kleinanzeigen.de"
CATEGORY = "c76"  # Bücher & Zeitschriften
_DATE = re.compile(r"^(Heute|Gestern|\d{2}\.\d{2}\.\d{4})")
_PRICE = re.compile(r"(€|VB|Zu verschenken|Tausch)", re.I)


def slug(text: str) -> str:
    text = re.sub(r"[^\w\s-]", " ", text.lower())
    return quote(re.sub(r"[\s_]+", "-", text.strip()).strip("-"))


class KleinanzeigenWantedSource(OfferSource):
    key = "kleinanzeigen_wanted"
    name = "Kleinanzeigen (Gesuche)"
    kind = "wanted"

    def search_url(self, query: BookQuery) -> str:
        # Keyword search ANDs all words; ads usually name the title but rarely the full author,
        # so search by title only (the relevance filter checks the rest).
        return f"{BASE}/s-buecher-zeitschriften/anzeige:gesuche/{slug(query.title)}/k0{CATEGORY}"

    def search(self, query: BookQuery) -> list[ScrapedOffer]:
        if not query.title:
            return []
        return self.parse(self.get(self.search_url(query)).text)[: self.max_results]

    def parse(self, html: str) -> list[ScrapedOffer]:
        soup = BeautifulSoup(html, "html.parser")
        offers = []
        for art in soup.select('article[data-href^="/s-anzeige/"]'):
            for junk in art.find_all(["script", "svg", "style"]):
                junk.decompose()
            heading = art.find(["h2", "h3"])
            if not heading:
                continue
            title = heading.get_text(" ", strip=True)
            parts = list(art.stripped_strings)
            try:
                t_idx = parts.index(title)
            except ValueError:
                t_idx = next((i for i, p in enumerate(parts) if p.startswith(title[:20])), -1)
            head, tail = parts[:max(t_idx, 0)], parts[t_idx + 1:] if t_idx >= 0 else parts

            posted = next((p for p in head if _DATE.match(p)), "")
            location = next((p for p in head if p != posted), "")
            price_text = next((p for p in tail if _PRICE.search(p)), "")
            description = next((p for p in tail if p != price_text and p not in ("Gesuch", "Versand möglich")), "")
            note = "VB" if "VB" in price_text else ("Zu verschenken" if "verschenken" in price_text.lower() else "")

            img = art.find("img")
            offers.append(self.offer(
                title=title,
                url=urljoin(BASE, art["data-href"]),
                price=to_decimal(price_text.replace("VB", "")) if "€" in price_text else None,
                currency="EUR" if "€" in price_text else "",
                price_note=note,
                location=location,
                posted=posted,
                description=re.sub(r"\s+", " ", description),
                condition="shipping ok" if "Versand möglich" in tail else "",
                image_url=img.get("src", "") if img else "",
            ))
        return offers
