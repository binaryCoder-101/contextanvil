"""ToolScorer: pick the tool schemas relevant to the query.

Milestone 2 scores tools lexically (BM25 over name, description and parameter names). The
embedding-based version arrives with the ``embed`` extra in Milestone 4.
"""

from __future__ import annotations

from collections.abc import Sequence

from contextanvil.normalize import tool_name
from contextanvil.scorers.base import item_text
from contextanvil.scorers.lexical import LexicalScorer
from contextanvil.types import Item


class ToolScorer:
    """Scores tools by keyword overlap with the query; ``always_include`` tools score 1.0.

    Example:
        >>> tools = [Item(id=n, section="tools", content={"name": n}) for n in
        ...          ["get_weather", "refund_order"]]
        >>> ToolScorer().score("I want a refund", tools)
        {'get_weather': 0.0, 'refund_order': 1.0}
    """

    def __init__(self, always_include: Sequence[str] = (), lexical: LexicalScorer | None = None):
        self.always_include = frozenset(always_include)
        self.lexical = lexical if lexical is not None else LexicalScorer()

    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        scores = self.lexical.score_texts(
            query, [item.id for item in items], [item_text(item) for item in items]
        )
        for item in items:
            name = tool_name(item.content) if isinstance(item.content, dict) else None
            if item.id in self.always_include or name in self.always_include:
                scores[item.id] = 1.0
        return scores
