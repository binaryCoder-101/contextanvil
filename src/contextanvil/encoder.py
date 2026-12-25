"""Sentence embeddings, shared by the embedding scorer and the embedding router.

An embedding model turns a text into a list of numbers (a vector) so that texts with similar
meaning point in similar directions. The cosine of the angle between two vectors is then a
measure of how related the texts are, even if they share no words.
"""

from __future__ import annotations

import base64
import importlib
from collections.abc import Sequence
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray

from contextanvil._shared import shared
from contextanvil.cache import MEMORY_ENTRIES, Cache, LRUCache, get_many, set_many
from contextanvil.errors import MissingExtraError
from contextanvil.types import content_hash


class Encoder(Protocol):
    """Turns texts into vectors, one row per text (``SentenceTransformer`` fits this)."""

    def encode(self, sentences: list[str]) -> Any: ...


class _OneByOne:
    """Encodes each text on its own instead of in batches.

    In a batch, short texts are padded to the longest one, which changes the last digits of
    their vectors: a text's score would depend on which other texts it was encoded with. On a
    CPU this costs no speed, because the padding is work too; on a GPU batches are faster.
    """

    def __init__(self, model: Any) -> None:
        self._model = model

    def encode(self, sentences: list[str]) -> Any:
        return self._model.encode(sentences, batch_size=1, show_progress_bar=False)


def load_encoder(model_name: str, feature: str = "The embedding router") -> Encoder:
    """Load a sentence-transformers model (downloads on first use), or reuse a loaded one.

    It runs on the GPU if PyTorch finds one, and on the CPU otherwise.
    """
    try:
        module = importlib.import_module("sentence_transformers")
    except ImportError as exc:
        raise MissingExtraError("embed", feature) from exc
    return shared("encoder", model_name, lambda: _OneByOne(module.SentenceTransformer(model_name)))


def unit_rows(vectors: Any) -> NDArray[np.float64]:
    """Scale each row to length 1, so a dot product is the cosine similarity."""
    matrix = np.asarray(vectors, dtype=np.float64)
    lengths = np.sqrt(np.square(matrix).sum(axis=1, keepdims=True))
    lengths[lengths == 0.0] = 1.0  # an all-zero row stays zero instead of dividing by zero
    return matrix / lengths


def _pack(row: NDArray[np.float64]) -> str:
    """A vector as text that any cache can store. Exact: no digit is lost."""
    return base64.b64encode(row.astype("<f8").tobytes()).decode("ascii")


def _unpack(value: Any) -> NDArray[np.float64] | None:
    """The vector behind ``value``, or ``None`` if a stored entry is damaged."""
    try:
        raw: bytes = base64.b64decode(value, validate=True)
        row: NDArray[np.float64] = np.frombuffer(raw, dtype="<f8")  # pyright: ignore[reportUnknownMemberType]
    except (TypeError, ValueError):
        return None
    return row if row.size and np.isfinite(row).all() else None


class CachedEncoder:
    """Wraps an encoder: each distinct text is encoded once, and new texts go in one call.

    The cache key is a hash of the text, so an unchanged tool set or document costs almost
    nothing on the next build. Returned rows have length 1.

    A ``cache`` that is shared or kept between runs may hold vectors of several models, which
    must never be mixed up. So give ``model``, the model's name, together with ``cache``.
    """

    def __init__(self, inner: Encoder, cache: Cache | None = None, model: str = "") -> None:
        self.inner = inner
        self._cache = cache if cache is not None else LRUCache(maxsize=MEMORY_ENTRIES)
        self._namespace = f"embeddings:{model}"

    def encode(self, sentences: Sequence[str]) -> NDArray[np.float64]:
        if not sentences:
            return np.zeros((0, 0))
        keys = [content_hash(text) for text in sentences]
        texts = dict(zip(keys, sentences, strict=True))  # each distinct text once, in order
        stored = get_many(self._cache, self._namespace, texts)
        unpacked = {key: _unpack(value) for key, value in stored.items()}
        rows = {key: row for key, row in unpacked.items() if row is not None}
        missing = [key for key in texts if key not in rows]
        if missing:
            fresh = unit_rows(self.inner.encode([texts[key] for key in missing]))
            rows.update(zip(missing, fresh, strict=True))
            set_many(self._cache, self._namespace, {key: _pack(rows[key]) for key in missing})
        return np.array([rows[key] for key in keys], dtype=np.float64)
