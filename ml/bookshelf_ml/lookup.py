"""Confirm / correct noisy OCR results against the Open Library catalogue.

OCR on spines is noisy ("HARRY POTTFR", "Kafka Franz Der Prozes"); matching the recognised
tokens against real catalogue entries fixes typos and fills in author, ISBN, year and cover.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache

import requests

logger = logging.getLogger(__name__)

SEARCH_URL = "https://openlibrary.org/search.json"
FIELDS = "title,subtitle,author_name,isbn,first_publish_year,publisher,cover_i"
USER_AGENT = "bookshelf-ml/0.1 (+https://openlibrary.org/developers/api)"


@dataclass
class CatalogueMatch:
    title: str
    author: str
    isbn: str
    year: int | None
    publisher: str
    cover_url: str
    score: float  # 0..1 similarity between OCR text and this entry


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9ß ]+", " ", text)


def _tokens(text: str) -> list[str]:
    return [t for t in _norm(text).split() if len(t) >= 2]


def token_coverage(needle: str, haystack_tokens: list[str]) -> float:
    """Fraction of tokens in `needle` that fuzzily appear in `haystack_tokens`."""
    toks = _tokens(needle)
    if not toks or not haystack_tokens:
        return 0.0
    hit = 0.0
    for t in toks:
        best = max(SequenceMatcher(None, t, h).ratio() for h in haystack_tokens)
        hit += 1.0 if best >= 0.8 else (0.5 if best >= 0.65 else 0.0)
    return hit / len(toks)


def score_candidate(ocr_text: str, title: str, authors: list[str]) -> tuple[float, str]:
    """Return (score, author string) – only authors actually visible on the spine are kept."""
    ocr = _tokens(ocr_text)
    title_cov = token_coverage(title, ocr)
    covs = [(token_coverage(a, ocr), a) for a in authors[:5]]
    visible: list[str] = []
    for c, a in covs:  # skip spelling variants of an author we already kept ("G Orwell")
        if c >= 0.5 and not any(token_coverage(a, _tokens(k)) >= 0.5 for k in visible):
            visible.append(a)
    author_cov = max((c for c, _ in covs), default=0.0)
    author = ", ".join(visible) or (authors[0] if authors else "")
    if not authors:
        return title_cov * 0.85, ""
    # Reverse direction too: OCR words the candidate does not explain lower the score.
    cand_tokens = _tokens(f"{title} {author}")
    explained = token_coverage(" ".join(ocr), cand_tokens) if ocr else 0.0
    return 0.5 * title_cov + 0.25 * author_cov + 0.25 * explained, author


_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT


@lru_cache(maxsize=1024)
def _search(params: tuple, retries: int = 1) -> list[dict]:
    # Open Library is often slow (several seconds per query); be patient and retry once.
    for attempt in range(retries + 1):
        try:
            resp = _session.get(SEARCH_URL, params=dict(params), timeout=(6, 25))
            resp.raise_for_status()
            return resp.json().get("docs", [])
        except (requests.RequestException, ValueError) as exc:
            if attempt == retries:
                logger.warning("Open Library lookup failed for %s: %s", dict(params).get("q") or dict(params).get("title"), exc)
    return []


def lookup(raw_text: str, title: str = "", author: str = "", min_score: float = 0.55) -> CatalogueMatch | None:
    queries = []
    if title and author:
        queries.append((("title", title), ("author", author)))
    if raw_text:
        queries.append((("q", raw_text),))
        words = raw_text.split()
        if len(words) >= 3:  # OCR often garbles/merges the last word: retry without it
            queries.append((("q", " ".join(words[:-1])),))
    best: CatalogueMatch | None = None
    for q in queries:
        for doc in _search(q + (("fields", FIELDS), ("limit", "10"))):
            cand_title = doc.get("title", "")
            score, cand_author = score_candidate(raw_text, cand_title, doc.get("author_name") or [])
            if best is None or score > best.score:
                isbns = doc.get("isbn") or []
                isbn13 = next((i for i in isbns if len(i) == 13), isbns[0] if isbns else "")
                cover = doc.get("cover_i")
                best = CatalogueMatch(
                    title=cand_title + (f": {doc['subtitle']}" if doc.get("subtitle") else ""),
                    author=cand_author,
                    isbn=isbn13,
                    year=doc.get("first_publish_year"),
                    publisher=(doc.get("publisher") or [""])[0],
                    cover_url=f"https://covers.openlibrary.org/b/id/{cover}-M.jpg" if cover else "",
                    score=score,
                )
        if best and best.score >= 0.8:
            break
    return best if best and best.score >= min_score else None
