"""ToolScorer: pick the tool schemas relevant to the query."""

from __future__ import annotations

from collections.abc import Sequence

from contextanvil.normalize import tool_name
from contextanvil.scorers.base import Scorer
from contextanvil.scorers.fallback import score_with_warnings
from contextanvil.scorers.lexical import LexicalScorer
from contextanvil.types import Item


class ToolScorer:
    """Scores tools with ``relevance``; ``always_include`` tools score 1.0.

    ``relevance`` sees each tool's name, description and parameter names. The default is keyword
    overlap (BM25); an :class:`~contextanvil.scorers.embedding.EmbeddingScorer` also finds tools
    that say the same thing in other words. It encodes a tool once and remembers the result.

    Example:
        >>> tools = [Item(id=n, section="tools", content={"name": n}) for n in
        ...          ["get_weather", "refund_order"]]
        >>> ToolScorer().score("I want a refund", tools)
        {'get_weather': 0.0, 'refund_order': 1.0}
    """

    def __init__(self, always_include: Sequence[str] = (), relevance: Scorer | None = None):
        self.always_include = frozenset(always_include)
        self.relevance = relevance if relevance is not None else LexicalScorer()

    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        """Scorer-protocol entry point; warnings are discarded."""
        return self.score_with_warnings(query, items)[0]

    def score_with_warnings(
        self, query: str, items: Sequence[Item]
    ) -> tuple[dict[str, float], list[str]]:
        scores, warnings = score_with_warnings(self.relevance, query, items)
        scores = dict(scores)
        for item in items:
            name = tool_name(item.content) if isinstance(item.content, dict) else None
            if item.id in self.always_include or name in self.always_include:
                scores[item.id] = 1.0
        return scores, warnings
