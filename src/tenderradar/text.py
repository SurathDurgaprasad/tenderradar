"""Tiny, dependency-free text utilities: tokenizer, phrase finder, TF-IDF cosine."""
from __future__ import annotations

import math
import re
from collections import Counter

STOPWORDS = frozenset(
    """a an and are as at be by for from in into is it of on or the to with without
    this that these those its their our we you your will shall all any per via etc
    supply providing provision work works""".split()
)
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _stem(token: str) -> str:
    # Very light plural stripping; keeps 'ss' endings like 'class'.
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _raw_tokens(text: str) -> list[str]:
    return [_stem(t) for t in _TOKEN_RE.findall(text.lower())]


def tokenize(text: str) -> list[str]:
    return [t for t in _raw_tokens(text) if t not in STOPWORDS]


def find_phrases(phrases: list[str], text: str) -> list[str]:
    """Return phrases (in input order) that occur in text on token boundaries."""
    hay = " " + " ".join(_raw_tokens(text)) + " "
    found = []
    for phrase in phrases:
        needle = " ".join(_raw_tokens(phrase))
        if needle and f" {needle} " in hay:
            found.append(phrase)
    return found


class TfidfModel:
    """Smoothed TF-IDF fitted on a corpus; cosine similarity between two texts."""

    def __init__(self, corpus: list[str]):
        self.n_docs = len(corpus)
        df: Counter[str] = Counter()
        for doc in corpus:
            df.update(set(tokenize(doc)))
        self.df = df

    def idf(self, term: str) -> float:
        return math.log((1 + self.n_docs) / (1 + self.df.get(term, 0))) + 1.0

    def vector(self, text: str) -> dict[str, float]:
        counts = Counter(tokenize(text))
        return {t: c * self.idf(t) for t, c in counts.items()}

    def cosine(self, a: str, b: str) -> float:
        va, vb = self.vector(a), self.vector(b)
        if not va or not vb:
            return 0.0
        dot = sum(w * vb.get(t, 0.0) for t, w in va.items())
        if dot == 0:
            return 0.0
        na = math.sqrt(sum(w * w for w in va.values()))
        nb = math.sqrt(sum(w * w for w in vb.values()))
        return dot / (na * nb)
