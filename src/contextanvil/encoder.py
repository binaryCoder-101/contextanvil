"""Sentence embeddings, shared by the embedding scorer and the embedding router.

An embedding model turns a text into a list of numbers (a vector) so that texts with similar
meaning point in similar directions. The cosine of the angle between two vectors is then a
measure of how related the texts are, even if they share no words.
"""

from __future__ import annotations

import importlib
from collections.abc import Sequence
from typing import Any, Protocol, cast

import numpy as np
from numpy.typing import NDArray

from contextanvil.cache import Cache, LRUCache
from contextanvil.errors import MissingExtraError
from contextanvil.types import content_hash


class Encoder(Protocol):
    """Turns texts into vectors, one row per text (``SentenceTransformer`` fits this)."""

    def encode(self, sentences: list[str]) -> Any: ...


def load_encoder(model_name: str, feature: str = "The embedding router") -> Encoder:
    """Load a sentence-transformers model (downloads on first use)."""
    try:
        module = importlib.import_module("sentence_transformers")
    except ImportError as exc:
        raise MissingExtraError("embed", feature) from exc
    return cast(Encoder, module.SentenceTransformer(model_name))


def unit_rows(vectors: Any) -> NDArray[np.float64]:
    """Scale each row to length 1, so a dot product is the cosine similarity."""
    matrix = np.asarray(vectors, dtype=np.float64)
    lengths = np.sqrt(np.square(matrix).sum(axis=1, keepdims=True))
    lengths[lengths == 0.0] = 1.0  # an all-zero row stays zero instead of dividing by zero
    return matrix / lengths


class CachedEncoder:
    """Wraps an encoder: each distinct text is encoded once, and new texts go in one batch.

    The cache key is a hash of the text, so an unchanged tool set or document costs nothing
    on the next build. Returned rows have length 1.
    """

    def __init__(self, inner: Encoder, cache: Cache | None = None) -> None:
        self.inner = inner
        # 20,000 vectors of 384 numbers take about 60 MB.
        self._cache = cache if cache is not None else LRUCache(maxsize=20_000)

    def encode(self, sentences: Sequence[str]) -> NDArray[np.float64]:
        if not sentences:
            return np.zeros((0, 0))
        keys = [content_hash(text) for text in sentences]
        rows: dict[str, NDArray[np.float64]] = {}
        missing: dict[str, str] = {}
        for key, text in zip(keys, sentences, strict=True):
            if key in rows or key in missing:
                continue
            hit = self._cache.get("embeddings", key)
            if hit is None:
                missing[key] = text
            else:
                rows[key] = hit
        if missing:
            fresh = unit_rows(self.inner.encode(list(missing.values())))
            for key, row in zip(missing, fresh, strict=True):
                rows[key] = row
                self._cache.set("embeddings", key, row)
        return np.array([rows[key] for key in keys], dtype=np.float64)
