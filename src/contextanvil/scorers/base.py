"""Scorer protocol and helpers for turning items into scoreable text."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol, cast, runtime_checkable

from contextanvil.types import Item, Section, canonical_json


@runtime_checkable
class Scorer(Protocol):
    """Estimates how useful each item is for a query.

    ``score`` returns ``{item.id: value}`` with values in ``[0, 1]``. Items missing from the
    result are treated as 0.
    """

    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]: ...


class ConstantScorer:
    """Gives every item the same score. Used for pinned sections (system, query).

    Example:
        >>> ConstantScorer(1.0).score("q", [Item(id="a", section="system", content="x")])
        {'a': 1.0}
    """

    def __init__(self, value: float) -> None:
        if not 0.0 <= value <= 1.0:
            raise ValueError("value must be in [0, 1]")
        self.value = value

    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        return {item.id: self.value for item in items}


def _message_text(message: Mapping[str, Any]) -> str:
    content: object = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in cast(list[object], content):
            if isinstance(part, Mapping):
                text = cast(Mapping[str, Any], part).get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "\n".join(parts)
    calls: object = message.get("tool_calls")
    if calls is not None or message.get("function_call") is not None:
        return canonical_json({"tool_calls": calls, "function_call": message.get("function_call")})
    return ""


def tool_text(tool: Mapping[str, Any]) -> str:
    """Name, description and top-level parameter names of a tool schema, as one string.

    Example:
        >>> tool_text({"type": "function", "function": {"name": "get_weather",
        ...     "description": "Current weather.", "parameters": {"properties": {"city": {}}}}})
        'get_weather\\nCurrent weather.\\ncity'
    """
    function: object = tool.get("function")
    fn = cast(Mapping[str, Any], function) if isinstance(function, Mapping) else tool
    parts: list[str] = []
    name = fn.get("name")
    if isinstance(name, str):
        parts.append(name)
    description = fn.get("description")
    if isinstance(description, str):
        parts.append(description)
    params: object = fn.get("parameters")
    if isinstance(params, Mapping):
        props: object = cast(Mapping[str, Any], params).get("properties")
        if isinstance(props, Mapping):
            parts.append(" ".join(str(k) for k in cast(Mapping[str, Any], props)))
    return "\n".join(parts)


def item_text(item: Item) -> str:
    """The text a scorer should look at for ``item``."""
    content = item.content
    if isinstance(content, str):
        return content
    if item.section is Section.TOOLS:
        return tool_text(content)
    if "role" in content or "content" in content:
        return _message_text(content)
    return canonical_json(content)
