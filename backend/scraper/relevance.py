"""Filter out shop results that are not really the requested book (study guides, other works...)."""

import re
import unicodedata
from difflib import SequenceMatcher

from .sources.base import BookQuery, ScrapedOffer

MAX_EXTRA_WORDS = 4  # offer title may add a few words ("Roman", "Taschenbuch", subtitle)

# Secondary literature that shops list under the same title/author.
STUDY_AID_STEMS = (
    "lekturehilfe", "interpretation", "interprtation", "erlauterung", "textanalyse", "lernhilfe",
    "lektureschlussel", "arbeitsheft", "unterrichtsmaterial", "sparknotes", "cliffsnotes",
    "studyguide", "yorknotes", "coles notes",
)


def _tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.lower().replace("ß", "ss"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return [t for t in re.split(r"[^a-z0-9ß]+", text) if len(t) >= 2]


def _has(token: str, pool: list[str]) -> bool:
    return any(SequenceMatcher(None, token, p).ratio() >= 0.8 for p in pool)


STOPWORDS = {
    "der", "die", "das", "des", "dem", "den", "und", "ein", "eine", "im", "in", "am", "zum", "zur", "von", "mit",
    "the", "of", "and", "a", "an", "to", "on", "at", "for", "le", "la", "les", "et", "du",
}

# Words that wanted ads add around the title ("Suche ... gesucht", "Kaufe ...").
WANTED_FILLER = ["suche", "gesucht", "kaufe", "ankauf", "biete", "buch", "bucher", "buecher", "band", "teil"]


def is_relevant(query: BookQuery, offer: ScrapedOffer) -> bool:
    if query.isbn and offer.kind == "sale":  # ISBN searches in shops are exact already
        return True
    want = _tokens(query.title)
    have = _tokens(offer.title)
    if not want or not have:
        return False
    # Coverage is measured on content words only: "und/die/des" match almost any German title.
    content = [t for t in want if t not in STOPWORDS] or want
    coverage = sum(_has(t, have) for t in content) / len(content)
    known = want + _tokens(query.author)
    max_extra = MAX_EXTRA_WORDS
    if offer.kind == "wanted":
        known += WANTED_FILLER
        max_extra += 3  # ads are free text ("für meinen Sohn", "Hardcover", "Erstausgabe" ...)
    extra = sum(not _has(t, known) for t in have)
    if coverage < 0.7 or extra > max_extra:
        return False
    if offer.kind == "wanted" and not _strong_wanted_match(query, content, have, extra, coverage, offer):
        return False
    joined = "".join(have)
    wanted = "".join(want)
    return not any(stem.replace(" ", "") in joined and stem.replace(" ", "") not in wanted
                   for stem in STUDY_AID_STEMS)


def _strong_wanted_match(query, content, have, extra, coverage, offer) -> bool:
    """Wanted ads are free text, and a short title ("Emma", "Momo") turns up in many unrelated ads.

    Accept only if the author's surname appears in the ad, or the title has several distinctive
    words that all match with little else around them.
    """
    surname = next((t for t in reversed(_tokens(query.author)) if len(t) >= 3), "")
    if surname and _has(surname, have + _tokens(offer.description)):
        return True
    return len(content) >= 2 and coverage == 1.0 and extra <= 3
