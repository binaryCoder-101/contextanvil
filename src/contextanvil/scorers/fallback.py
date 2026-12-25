"""FallbackScorer: try a model within a time limit, and use a simple scorer if it fails."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from contextanvil._timeout import TimeLimit
from contextanvil.scorers.base import Scorer
from contextanvil.types import Item


@runtime_checkable
class ReportingScorer(Protocol):
    """A scorer that can also say what went wrong while it was scoring."""

    def score_with_warnings(
        self, query: str, items: Sequence[Item]
    ) -> tuple[dict[str, float], list[str]]: ...


def score_with_warnings(
    scorer: Scorer, query: str, items: Sequence[Item]
) -> tuple[dict[str, float], list[str]]:
    """Score with any scorer; the warnings are empty if it cannot report any."""
    if isinstance(scorer, ReportingScorer):
        return scorer.score_with_warnings(query, items)
    return scorer.score(query, items), []


class UnavailableScorer:
    """Stands in for a model that could not be loaded: every call raises with the reason."""

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        raise RuntimeError(self.reason)


class FallbackScorer:
    """Uses ``primary``, or ``fallback`` when it raises or takes longer than ``timeout_s``.

    Example:
        >>> from contextanvil.scorers.lexical import LexicalScorer
        >>> scorer = FallbackScorer(UnavailableScorer("no model"), LexicalScorer(), 2.0)
        >>> scorer.score_with_warnings("refund", [Item(id="d", section="docs",
        ...                                            content="refund rules")])
        ({'d': 1.0}, ['UnavailableScorer failed on docs (RuntimeError: no model); used LexicalScorer instead.'])
    """  # noqa: E501

    def __init__(self, primary: Scorer, fallback: Scorer, timeout_s: float) -> None:
        self.primary = primary
        self.fallback = fallback
        self._limit = TimeLimit(timeout_s)

    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        """Scorer-protocol entry point; warnings are discarded."""
        return self.score_with_warnings(query, items)[0]

    def score_with_warnings(
        self, query: str, items: Sequence[Item]
    ) -> tuple[dict[str, float], list[str]]:
        if not items:
            return {}, []
        try:
            return self._limit.run(lambda: self.primary.score(query, items)), []
        except Exception as exc:
            scores, warnings = score_with_warnings(self.fallback, query, items)
            return scores, [
                f"{type(self.primary).__name__} failed on {items[0].section.value} "
                f"({type(exc).__name__}: {exc}); used {type(self.fallback).__name__} instead.",
                *warnings,
            ]
