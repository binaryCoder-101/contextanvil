"""CompositeScorer: route each section to its scorers and combine them with weights."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from contextanvil.config import AssemblerConfig
from contextanvil.scorers.base import ConstantScorer, Scorer
from contextanvil.scorers.lexical import LexicalScorer
from contextanvil.scorers.recency import RecencyScorer
from contextanvil.scorers.tools import ToolScorer
from contextanvil.types import Item, Section

Route = Sequence[tuple[Scorer, float]]

FALLBACK_SCORE = 0.5
"""Score given to items whose scorer failed, so a failure neither keeps nor drops everything."""


class CompositeScorer:
    """Scores every item with the scorers configured for its section.

    Each section maps to a list of ``(scorer, weight)`` pairs; the item's score is the
    weighted average. Sections without a route get ``default``. A scorer that raises never
    breaks the build: its items get :data:`FALLBACK_SCORE` and a warning is recorded.

    Example:
        >>> scorer = CompositeScorer({Section.DOCS: [(LexicalScorer(), 1.0)]})
        >>> scores, warnings = scorer.score_all("refund", [
        ...     Item(id="d", section="docs", content="refund policy"),
        ...     Item(id="s", section="system", content="be nice")])
        >>> scores
        {'s': 1.0, 'd': 1.0}
    """

    def __init__(self, routes: Mapping[Section, Route], default: float = 1.0) -> None:
        for section, route in routes.items():
            if not route or sum(weight for _, weight in route) <= 0:
                raise ValueError(f"route for {section.value!r} needs a positive total weight")
        self.routes = dict(routes)
        self.default = default

    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        """Scorer-protocol entry point; warnings are discarded. Prefer :meth:`score_all`."""
        return self.score_all(query, items)[0]

    def score_all(self, query: str, items: Sequence[Item]) -> tuple[dict[str, float], list[str]]:
        """Return ``(scores, warnings)``. Scores are in ``[0, 1]`` for every item."""
        scores: dict[str, float] = {}
        warnings: list[str] = []
        for section in Section:
            members = [item for item in items if item.section is section]
            if members:
                section_scores, section_warnings = self.score_as(section, query, members)
                scores.update(section_scores)
                warnings += section_warnings
        return scores, warnings

    def score_as(
        self, section: Section, query: str, items: Sequence[Item]
    ) -> tuple[dict[str, float], list[str]]:
        """Score ``items`` with the route of ``section``, whatever section they belong to.

        Optional system modules use this to be ranked by the same scorers as documents.
        """
        route = self.routes.get(section)
        if route is None:
            return dict.fromkeys((item.id for item in items), self.default), []
        warnings: list[str] = []
        total_weight = sum(weight for _, weight in route)
        combined = dict.fromkeys((item.id for item in items), 0.0)
        for scorer, weight in route:
            if weight <= 0:
                continue
            try:
                result = scorer.score(query, items)
            except Exception as exc:
                warnings.append(
                    f"{type(scorer).__name__} failed on {items[0].section.value} "
                    f"({type(exc).__name__}: {exc}); using fallback score {FALLBACK_SCORE}."
                )
                result = dict.fromkeys(combined, FALLBACK_SCORE)
            for item_id in combined:
                value = min(max(float(result.get(item_id, 0.0)), 0.0), 1.0)
                combined[item_id] += weight * value
        return {i: round(value / total_weight, 6) for i, value in combined.items()}, warnings


def default_scorer(config: AssemblerConfig) -> CompositeScorer:
    """The default routing (PLAN §5.3) using only heuristic scorers.

    system, query: 1.0 · history: recency + lexical · docs: lexical · tools: ToolScorer.
    """
    scoring = config.scoring
    lexical = LexicalScorer()
    return CompositeScorer(
        {
            Section.SYSTEM: [(ConstantScorer(1.0), 1.0)],
            Section.QUERY: [(ConstantScorer(1.0), 1.0)],
            Section.HISTORY: [
                (RecencyScorer(scoring.half_life_turns), scoring.history_recency_weight),
                (lexical, scoring.history_similarity_weight),
            ],
            Section.DOCS: [(lexical, 1.0)],
            Section.TOOLS: [(ToolScorer(scoring.tools_always_include, lexical), 1.0)],
        }
    )
