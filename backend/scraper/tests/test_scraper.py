import json
from decimal import Decimal
from unittest import mock

from django.test import SimpleTestCase, override_settings

from scraper import search_offers
from scraper.relevance import is_relevant
from scraper.sources import AbeBooksSource, BookQuery, ScrapedOffer
from scraper.sources.base import to_decimal


def listing(*books):
    items = [{"@type": "ListItem", "position": i, "item": {
        "@type": "Book", "name": title, "author": {"@type": "Person", "name": "Kafka, Franz"},
        "url": f"https://shop.test/{i}",
        "offers": {"@type": "Offer", "price": price, "priceCurrency": "EUR", "url": f"https://shop.test/{i}",
                   "itemCondition": "https://schema.org/UsedCondition", "seller": {"name": "Antiquariat X"}},
    }} for i, (title, price) in enumerate(books, 1)]
    data = {"@context": "https://schema.org", "@type": "ItemList", "itemListElement": items}
    return f'<html><script type="application/ld+json">{json.dumps(data)}</script></html>'


def offer(title):
    return ScrapedOffer(site="x", site_name="X", title=title, url="https://shop.test")


class ParsingTest(SimpleTestCase):
    def test_jsonld_itemlist(self):
        src = AbeBooksSource(session=mock.Mock())
        with mock.patch.object(src, "get", return_value=mock.Mock(text=listing(("Der Proceß", 4.37)))):
            [o] = src.search(BookQuery("Der Proceß", "Franz Kafka"))
        self.assertEqual((o.title, o.price, o.currency, o.condition, o.seller),
                         ("Der Proceß", Decimal("4.37"), "EUR", "used", "Antiquariat X"))
        self.assertEqual(o.author, "Kafka, Franz")

    def test_to_decimal(self):
        self.assertEqual(to_decimal("EUR 1.234,50"), Decimal("1234.50"))
        self.assertEqual(to_decimal("$1,234.50"), Decimal("1234.50"))
        self.assertEqual(to_decimal(4.5), Decimal("4.50"))
        self.assertIsNone(to_decimal(""))


class RelevanceTest(SimpleTestCase):
    q = BookQuery("Der Process", "Franz Kafka")

    def test_keeps_editions(self):
        for t in ("Der Proceß", "Der Process: Roman", "Der Process. Taschenbuch"):
            self.assertTrue(is_relevant(self.q, offer(t)), t)

    def test_drops_study_guides_and_other_books(self):
        for t in ("Lektürehilfen Franz Kafka Der Proceß", "STARK Interpretationen Deutsch - Kafka: Der Proceß",
                  "Das Schloss", "Königs Erläuterungen: Textanalyse und Interpretation zu Kafka. Der Process"):
            self.assertFalse(is_relevant(self.q, offer(t)), t)


@override_settings(SCRAPER_SOURCES=["abebooks"])
class SearchTest(SimpleTestCase):
    def test_isbn_without_hits_falls_back_to_title(self):
        calls = []

        def fake_search(self, query):
            calls.append(query)
            return [] if query.isbn else [offer("Der Process"), offer("Lektürehilfe Der Process")]

        with mock.patch.object(AbeBooksSource, "search", fake_search):
            r = search_offers("Der Process", "Franz Kafka", isbn="9798699580330")
        self.assertEqual(len(calls), 2)
        self.assertEqual([o.title for o in r.offers], ["Der Process"])
        self.assertEqual(r.succeeded, ["abebooks"])

    def test_source_failure_is_reported_not_raised(self):
        with mock.patch.object(AbeBooksSource, "search", side_effect=ConnectionError("boom")):
            r = search_offers("Dune")
        self.assertEqual(r.offers, [])
        self.assertIn("abebooks", r.errors)


KLEINANZEIGEN_HTML = """
<ul>
<li><article class="aditem" data-adid="1" data-href="/s-anzeige/suche-harry-potter-kammer/1-76-5553">
  <div><img src="https://img.test/1.jpg"></div>
  <div><div><span>82449 Uffing</span><span>Heute, 16:14</span></div>
  <h2><a href="/s-anzeige/suche-harry-potter-kammer/1-76-5553">Suche Harry Potter Kammer des Schreckens</a></h2>
  <p>Hallo ich suche günstig die beiden Teile von Harry Potter.</p>
  <p>10 € VB</p><span>Gesuch</span><span>Versand möglich</span></div>
</article></li>
<li><article data-href="/s-anzeige/harry-potter-heiligtuemer/2-76-1">
  <span>24534 Neumünster</span><span>23.11.2026</span>
  <h2>Harry Potter und die Heiligtümer des Todes</h2><p>Ich suche den 7. Band.</p><p>VB</p><span>Gesuch</span>
</article></li>
</ul>
"""


class KleinanzeigenTest(SimpleTestCase):
    def test_parses_wanted_ads(self):
        from scraper.sources.kleinanzeigen import KleinanzeigenWantedSource

        first, second = KleinanzeigenWantedSource(session=mock.Mock()).parse(KLEINANZEIGEN_HTML)
        self.assertEqual(first.kind, "wanted")
        self.assertEqual(first.title, "Suche Harry Potter Kammer des Schreckens")
        self.assertEqual(first.url, "https://www.kleinanzeigen.de/s-anzeige/suche-harry-potter-kammer/1-76-5553")
        self.assertEqual((first.price, first.currency, first.price_note), (Decimal("10.00"), "EUR", "VB"))
        self.assertEqual((first.location, first.posted), ("82449 Uffing", "Heute, 16:14"))
        self.assertTrue(first.description.startswith("Hallo ich suche"))
        self.assertEqual(first.condition, "shipping ok")
        self.assertEqual((second.price, second.price_note, second.posted), (None, "VB", "23.11.2026"))

    def test_wanted_relevance_ignores_filler_but_not_other_volumes(self):
        q = BookQuery("Harry Potter und die Kammer des Schreckens", "J. K. Rowling")
        wanted = lambda t: ScrapedOffer(site="k", site_name="K", title=t, url="u", kind="wanted")  # noqa: E731
        self.assertTrue(is_relevant(q, wanted("Suche Harry Potter Kammer des Schreckens Hardcover")))
        self.assertFalse(is_relevant(q, wanted("Harry Potter und die Heiligtümer des Todes")))

    def test_short_titles_need_the_author_in_wanted_ads(self):
        def wanted(title, description=""):
            return ScrapedOffer(site="k", site_name="K", title=title, url="u", kind="wanted", description=description)

        emma = BookQuery("Emma", "Jane Austen")
        self.assertFalse(is_relevant(emma, wanted("Emma und das magische Buch (Band 1)")))
        self.assertFalse(is_relevant(emma, wanted("Suche Emma Flint", "Hallo, ich suche Emma Flint Bücher")))
        self.assertTrue(is_relevant(emma, wanted("Suche Emma", "Gerne von Jane Austen, Taschenbuch")))
        vorleser = BookQuery("Der Vorleser", "Bernhard Schlink")
        self.assertFalse(is_relevant(vorleser, wanted("Die Schule der magischen Tiere - Zum Vorlesen und Lesenlernen")))
        self.assertTrue(is_relevant(vorleser, wanted("Suche Der Vorleser von Schlink")))


class GoogleBooksKeyTest(SimpleTestCase):
    @override_settings(SCRAPER_SOURCES=["googlebooks", "abebooks"], GOOGLE_BOOKS_API_KEY="")
    def test_skipped_without_api_key(self):
        from scraper import available_sources

        self.assertEqual(list(available_sources()), ["abebooks"])
