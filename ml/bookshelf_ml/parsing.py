"""Turn the OCR fragments of a spine into (title, author, publisher).

Heuristics, based on how spines are typeset:
* the publisher is usually a short, well-known name or logo at one end of the spine,
* the author is a short personal name (2–4 capitalised words, maybe initials),
* the title is what's left and usually printed in the largest font.
"""

from __future__ import annotations

import re

from .types import TextFragment

KNOWN_PUBLISHERS = {
    # German
    "suhrkamp", "dtv", "fischer", "rowohlt", "reclam", "diogenes", "heyne", "goldmann", "knaur",
    "ullstein", "hanser", "kiepenheuer", "btb", "insel", "piper", "aufbau", "kein & aber",
    "carlsen", "kosmos", "beck", "c.h.beck", "klett", "cornelsen", "duden", "droemer", "lübbe",
    "bastei", "blanvalet", "penguin verlag", "manesse", "anaconda", "nikol", "taschen", "wagenbach",
    # English
    "penguin", "vintage", "picador", "faber", "harper", "harpercollins", "random house", "bantam",
    "tor", "orbit", "gollancz", "oxford", "cambridge", "wiley", "o'reilly", "pearson", "springer",
    "scribner", "knopf", "anchor", "pan", "macmillan", "simon & schuster", "puffin", "mit press",
    "no starch press", "manning", "apress", "addison-wesley", "prentice hall", "bloomsbury",
    "hodder", "corgi", "sphere", "abacus", "virago", "everyman", "wordsworth", "signet",
}

NAME_PARTICLES = {"von", "van", "de", "der", "da", "di", "du", "le", "la", "del", "zu", "bin", "ibn"}
STOPWORDS = {
    "the", "of", "and", "a", "an", "in", "on", "to", "for", "with", "how", "why", "what",
    "der", "die", "das", "und", "ein", "eine", "im", "vom", "zum", "über", "für", "mit", "roman",
    "novel", "edition", "band", "teil", "volume", "vol", "book",
}

_WORD = re.compile(r"^[A-ZÄÖÜÀ-Þ][\w'’\-.]*$|^[A-ZÄÖÜ]\.$", re.UNICODE)


def clean(text: str) -> str:
    text = re.sub(r"[|_~^`«»<>{}\[\]]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" .,;:-")


def is_publisher(text: str) -> bool:
    t = text.lower().strip()
    t = re.sub(r"\s*(verlag|books|press|publishing|taschenbuch|classics)$", "", t).strip()
    return t in KNOWN_PUBLISHERS


def name_score(text: str) -> float:
    """0..1 how much `text` looks like a personal name."""
    tokens = text.replace(".", ". ").split()
    if not 2 <= len(tokens) <= 5:
        return 0.0
    if any(ch.isdigit() for ch in text):
        return 0.0
    if any(t.lower() in STOPWORDS and t.lower() not in NAME_PARTICLES for t in tokens):
        return 0.0
    good = sum(1 for t in tokens if _WORD.match(t) or t.lower() in NAME_PARTICLES)
    score = good / len(tokens)
    if text.isupper():  # ALL CAPS is common for both – weak signal
        score *= 0.8
    if 2 <= len(tokens) <= 3:
        score += 0.1
    return min(1.0, score)


def parse_fragments(fragments: list[TextFragment], min_conf: float = 0.15) -> tuple[str, str, str]:
    frags = [TextFragment(clean(f.text), f.confidence, f.height, f.position) for f in fragments]
    frags = [f for f in frags if f.confidence >= min_conf and sum(c.isalpha() for c in f.text) >= 2]
    if not frags:
        return "", "", ""

    publisher = ""
    rest = []
    for f in frags:
        if not publisher and is_publisher(f.text):
            publisher = f.text
        else:
            rest.append(f)
    if not rest:
        return "", "", publisher

    max_h = max(f.height for f in rest)
    author_frag = None
    best = 0.0
    for f in rest:
        # A name in the biggest font is more likely part of the title only if it's the only text.
        s = name_score(f.text) - (0.2 if f.height >= max_h * 0.95 and len(rest) > 1 else 0.0)
        if s > best and s >= 0.6:
            best, author_frag = s, f
    if author_frag is not None and len(rest) == 1:
        author_frag = None  # a lone name-like fragment is more probably the title

    title_frags = [f for f in rest if f is not author_frag]
    if title_frags:
        top_h = max(f.height for f in title_frags)
        title_frags = [f for f in title_frags if f.height >= top_h * 0.6] or title_frags
    title = " ".join(f.text for f in sorted(title_frags, key=lambda f: f.position))
    author = author_frag.text if author_frag else ""
    return title, author, publisher
