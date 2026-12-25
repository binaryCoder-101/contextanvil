"""EmbeddingRouter: k-nearest-neighbour search over example queries (extra: ``embed``).

Each profile has a few example queries. They are embedded once, when the router is created. A
new query is embedded too, and its ``k`` most similar examples vote for their profile.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from contextanvil.config import ProfileConfig
from contextanvil.encoder import Encoder, load_encoder, unit_rows
from contextanvil.routing.base import Inventory, RouteDecision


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
        self._matrix = unit_rows(self._encoder.encode(self._texts))

    def route(self, query: str, inventory: Inventory) -> RouteDecision:
        similarities = self._matrix @ unit_rows(self._encoder.encode([query]))[0]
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
