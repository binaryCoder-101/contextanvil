"""The stored answers: one row per scenario, strategy and budget step.

``precompute.py`` writes the file, the server only reads it. Visitors who compare strategies on
a scenario therefore cost nothing, and everybody sees the same answers.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from benchmarks.results import read_parquet

from demo.api.schemas import Answer, StoredAnswer, StrategyName

ANSWERS_FILE = Path(__file__).parent / "answers.parquet"
BUDGET_STEPS = (1000, 2000, 4000, 8000, 16000, 32000)
STRATEGIES: tuple[StrategyName, ...] = ("full", "truncate", "topk", "contextanvil")


def nearest_step(budget: int, steps: Iterable[int] = BUDGET_STEPS) -> int:
    """The closest step by ratio, because the steps double. The smaller one wins a tie.

    Example:
        >>> nearest_step(6000), nearest_step(5500), nearest_step(100), nearest_step(90_000)
        (8000, 4000, 1000, 32000)
    """
    return min(sorted(steps), key=lambda step: abs(math.log(budget / step)))


class Answers:
    """Looks up stored answers."""

    def __init__(self, rows: Iterable[Mapping[str, Any]]) -> None:
        self._rows = {
            (
                str(r["scenario_id"]),
                str(r["strategy"]),
                int(r["budget_step"]),
            ): Answer.model_validate({name: r[name] for name in Answer.model_fields})
            for r in rows
        }

    @classmethod
    def load(cls, path: Path, scenario_ids: Iterable[str]) -> Answers:
        """Read the file and check that no combination is missing."""
        answers = cls(read_parquet(path))
        missing = [
            (scenario, strategy, step)
            for scenario in scenario_ids
            for strategy in STRATEGIES
            for step in BUDGET_STEPS
            if (scenario, strategy, step) not in answers._rows
        ]
        if missing:
            raise ValueError(
                f"{path.name} has no answer for {missing[0]} and {len(missing) - 1} others; "
                "run python -m demo.api.precompute"
            )
        return answers

    def get(self, scenario_id: str, strategy: str, budget: int) -> Answer:
        return self._rows[scenario_id, strategy, nearest_step(budget)]

    def all(self, scenario_id: str) -> list[StoredAnswer]:
        """Every answer for one scenario: each strategy at each budget step."""
        return [
            StoredAnswer(strategy=strategy, **self._rows[scenario_id, strategy, step].model_dump())
            for strategy in STRATEGIES
            for step in BUDGET_STEPS
        ]
