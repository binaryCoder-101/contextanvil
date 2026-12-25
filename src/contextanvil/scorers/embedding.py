"""EmbeddingScorer: relevance by meaning instead of shared words (extra: ``embed``)."""

from __future__ import annotations

from collections.abc import Sequence

from contextanvil.encoder import CachedEncoder, Encoder
from contextanvil.scorers.base import item_text
from contextanvil.types import Item

SCORE_DIGITS = 4
"""Model scores are rounded to this many digits. The same text can get a very slightly
different vector when it is encoded together with other texts; rounding hides that."""


class EmbeddingScorer:
    """Scores items by the cosine similarity of their embedding to the query's.

    Embedding models give even unrelated texts a fairly high similarity (around 0.4 for the
    default model), which would make every item look useful. So similarities up to ``floor``
    become 0, and the range from ``floor`` to 1 is stretched to 0..1.

    Example:
        >>> class Toy:  # counts two words; a real model has hundreds of learned dimensions
        ...     def encode(self, sentences):
        ...         return [[t.count("refund"), t.count("ship")] for t in sentences]
        >>> docs = [Item(id="a", section="docs", content="refund rules"),
        ...         Item(id="b", section="docs", content="we ship today")]
        >>> EmbeddingScorer(Toy()).score("get a refund", docs)
        {'a': 1.0, 'b': 0.0}
    """

    def __init__(self, encoder: Encoder | CachedEncoder, floor: float = 0.0) -> None:
        if not 0.0 <= floor < 1.0:
            raise ValueError("floor must be in [0, 1)")
        self.encoder = encoder if isinstance(encoder, CachedEncoder) else CachedEncoder(encoder)
        self.floor = floor

    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        if not items:
            return {}
        vectors = self.encoder.encode([query, *(item_text(item) for item in items)])
        similarities = vectors[1:] @ vectors[0]
        scores: dict[str, float] = {}
        for item, similarity in zip(items, similarities, strict=True):
            stretched = (float(similarity) - self.floor) / (1.0 - self.floor)
            scores[item.id] = round(min(max(stretched, 0.0), 1.0), SCORE_DIGITS)
        return scores
