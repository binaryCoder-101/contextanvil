"""EmbeddingRouter: k-nearest-neighbour search over example queries (extra: ``embed``).

Each profile has a few example queries. They are embedded once, when the router is created. A
new query is embedded too, and its ``k`` most similar examples vote for their profile.
"""

from __future__ import annotations

import importlib
from collections.abc import Mapping, Sequence
from typing import Any, Protocol, cast

import numpy as np
from numpy.typing import NDArray

from contextanvil.config import ProfileConfig
from contextanvil.errors import MissingExtraError
from contextanvil.routing.base import Inventory, RouteDecision


class Encoder(Protocol):
    """Turns texts into vectors, one row per text (``SentenceTransformer`` fits this)."""

    def encode(self, sentences: list[str]) -> Any: ...


def load_encoder(model_name: str) -> Encoder:
    """Load a sentence-transformers model (downloads on first use)."""
    try:
        module = importlib.import_module("sentence_transformers")
    except ImportError as exc:
        raise MissingExtraError("embed", "The embedding router") from exc
    return cast(Encoder, module.SentenceTransformer(model_name))


def _unit_rows(vectors: Any) -> NDArray[np.float64]:
    """Scale each row to length 1, so a dot product is the cosine similarity."""
    matrix = np.asarray(vectors, dtype=np.float64)
    lengths = np.sqrt(np.square(matrix).sum(axis=1, keepdims=True))
    lengths[lengths == 0.0] = 1.0  # an all-zero row stays zero instead of dividing by zero
    return matrix / lengths


class EmbeddingRouter:
    """Picks the profile whose example queries are most similar to the query.

    ``confidence`` is the winner's share of the vote times the mean similarity of its voting
    examples: it is high only if the neighbours agree *and* are close. Ties go to the closer
    example, then to the profile name, so the result is deterministic.
    """

    def __init__(
        self,
        examples: Mapping[str, Sequence[str]],
        profiles: Mapping[str, ProfileConfig],
        *,
        model_name: str = "BAAI/bge-small-en-v1.5",
        neighbors: int = 3,
        encoder: Encoder | None = None,
    ) -> None:
        pairs = sorted({(p, text) for p, texts in examples.items() for text in texts})
        if not pairs:
            raise ValueError("the embedding router needs at least one example query")
        self.profiles = dict(profiles)
        self.neighbors = neighbors
        self._encoder = encoder if encoder is not None else load_encoder(model_name)
        self._labels = [profile for profile, _ in pairs]
        self._texts = [text for _, text in pairs]
        self._matrix = _unit_rows(self._encoder.encode(self._texts))

    def route(self, query: str, inventory: Inventory) -> RouteDecision:
        similarities = self._matrix @ _unit_rows(self._encoder.encode([query]))[0]
        # Rounding keeps tiny floating-point differences from deciding a tie.
        scored = [round(max(float(s), 0.0), 6) for s in similarities]
        nearest = sorted(range(len(scored)), key=lambda i: (-scored[i], i))[: self.neighbors]

        votes: dict[str, list[float]] = {}
        for i in nearest:
            votes.setdefault(self._labels[i], []).append(scored[i])
        # Most votes first, then the closest example, then the profile name.
        winner = min(votes, key=lambda p: (-round(sum(votes[p]), 6), -max(votes[p]), p))

        total = sum(sum(v) for v in votes.values())
        share = sum(votes[winner]) / total if total else 0.0
        mean = sum(votes[winner]) / len(votes[winner])
        best = next(i for i in nearest if self._labels[i] == winner)
        return RouteDecision.from_profile(
            winner,
            self.profiles.get(winner),
            confidence=round(min(share * mean, 1.0), 6),
            reason=f"{len(votes[winner])} of {len(nearest)} nearest examples; "
            f"closest {self._texts[best]!r}",
        )
