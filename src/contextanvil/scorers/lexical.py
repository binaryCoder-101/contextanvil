"""LexicalScorer: BM25 keyword overlap, implemented with numpy only.

BM25 is the classic search-engine ranking formula. For each query word it rewards items that
contain the word (more occurrences help, with diminishing returns), gives rare words more
weight than common ones (IDF), and slightly penalizes long items. The corpus for IDF is the
set of items being scored in one call.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from functools import lru_cache

import numpy as np

from contextanvil.scorers.base import item_text
from contextanvil.types import Item

_WORD = re.compile(r"[^\W_]+")
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_STOPWORDS = frozenset(
    """a an and are as at be been but by can could did do does for from had has have how i
    if in into is it its me my no not of on or our please should so than that the their
    them then there these they this to us was we were what when where which who why
    will with would you your get got make use""".split()  # noqa: SIM905
)


def _stem(word: str) -> str:
    """A tiny plural stemmer: ``refunds`` -> ``refund``, ``policies`` -> ``policy``."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokenize_words(text: str) -> list[str]:
    """Split text into lowercase, stemmed words without stopwords.

    Splits on punctuation, underscores and camelCase, so tool names match natural language.

    Example:
        >>> tokenize_words("lookupOrder: get_refund_status for my Orders")
        ['lookup', 'order', 'refund', 'status', 'order']
    """
    words = _WORD.findall(_CAMEL.sub(" ", text).lower())
    return [_stem(w) for w in words if w not in _STOPWORDS]


@lru_cache(maxsize=5_000)
def _word_counts(text: str) -> tuple[int, Mapping[str, int]]:
    """How many words ``text`` has, and how often each occurs. Remembered: an app sends the same
    tools and old messages again with every request."""
    words = tokenize_words(text)
    return len(words), Counter(words)


class LexicalScorer:
    """Scores items by BM25 keyword overlap with the query, normalized so the best is 1.0.

    Items with no query words score 0.0.

    Example:
        >>> docs = [Item(id="a", section="docs", content="Refunds take 5 days."),
        ...         Item(id="b", section="docs", content="We ship worldwide.")]
        >>> LexicalScorer().score("How do refunds work?", docs)
        {'a': 1.0, 'b': 0.0}
    """

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b

    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        return self.score_texts(query, [item.id for item in items], [item_text(i) for i in items])

    def score_texts(self, query: str, ids: Sequence[str], texts: Sequence[str]) -> dict[str, float]:
        """Score raw texts. ``ids`` and ``texts`` must have the same length."""
        if len(ids) != len(texts):
            raise ValueError("ids and texts must have the same length")
        if not ids:
            return {}
        terms = sorted(set(tokenize_words(query)))
        if not terms:
            return dict.fromkeys(ids, 0.0)

        docs = [_word_counts(text) for text in texts]
        tf = np.array([[found[t] for t in terms] for _, found in docs], dtype=np.float64)

        n = float(len(docs))
        lengths = np.array([length for length, _ in docs], dtype=np.float64)
        avg_len = float(lengths.mean()) or 1.0
        df = (tf > 0).sum(axis=0).astype(np.float64)
        idf = np.log1p((n - df + 0.5) / (df + 0.5))
        norm = self.k1 * (1.0 - self.b + self.b * lengths / avg_len)
        raw = (idf * tf * (self.k1 + 1.0) / (tf + norm[:, None])).sum(axis=1)

        best = float(raw.max())
        scaled = raw / best if best > 0 else np.zeros_like(raw)
        return {i: round(float(v), 6) for i, v in zip(ids, scaled, strict=True)}
