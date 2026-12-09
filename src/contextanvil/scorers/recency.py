"""RecencyScorer: exponential decay by turn distance."""

from __future__ import annotations

from collections.abc import Sequence

from contextanvil.types import Item


class RecencyScorer:
    """Scores history items by how many turns ago they happened.

    ``score = 0.5 ** (turns_ago / half_life_turns)``: the latest turn scores 1.0, a message
    ``half_life_turns`` turns older scores 0.5, and so on. The turn comes from
    ``item.metadata["turn"]`` (set by normalization); without it, list position is used.

    Example:
        >>> items = [Item(section="history", content=c, metadata={"turn": t})
        ...          for c, t in [("old", 0), ("new", 6)]]
        >>> sorted(RecencyScorer(half_life_turns=6).score("q", items).values())
        [0.5, 1.0]
    """

    def __init__(self, half_life_turns: float = 6.0) -> None:
        if half_life_turns <= 0:
            raise ValueError("half_life_turns must be positive")
        self.half_life_turns = half_life_turns

    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        if not items:
            return {}
        turns: list[int] = []
        for index, item in enumerate(items):
            turn = item.metadata.get("turn", index)
            turns.append(turn if isinstance(turn, int) else index)
        last = max(turns)
        return {
            item.id: round(0.5 ** ((last - turn) / self.half_life_turns), 6)
            for item, turn in zip(items, turns, strict=True)
        }
