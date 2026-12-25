"""ToolMinifyCompressor: shrink tool schemas while keeping them callable."""

from __future__ import annotations

import copy
import re
from collections.abc import Mapping
from typing import Any, cast

from contextanvil.cache import LRUCache
from contextanvil.compressors.base import base_variants
from contextanvil.tokenizers import Tokenizer
from contextanvil.types import Item, Variant, VariantKind

_DROP_KEYS = frozenset({"description", "examples", "example", "title"})
_SCHEMA_MAPS = frozenset({"properties", "$defs", "definitions", "patternProperties"})
_SCHEMA_ONE = frozenset({"items", "additionalProperties", "not", "if", "then", "else"})
_SCHEMA_LISTS = frozenset({"anyOf", "oneOf", "allOf", "prefixItems"})
_SENTENCE_END = re.compile(r"(?<=[.!?])\s")


def _minify_schema(schema: object, max_enum: int) -> object:
    if not isinstance(schema, Mapping):
        return copy.deepcopy(schema)
    result: dict[str, Any] = {}
    for key, raw in cast(Mapping[str, object], schema).items():
        value: object = raw
        if key in _DROP_KEYS:
            continue
        if key == "enum" and isinstance(value, list) and len(cast(list[object], value)) > max_enum:
            continue
        if key in _SCHEMA_MAPS and isinstance(value, Mapping):
            subs = cast(Mapping[str, object], value)
            result[key] = {name: _minify_schema(sub, max_enum) for name, sub in subs.items()}
        elif key in _SCHEMA_ONE:
            result[key] = _minify_schema(cast(object, value), max_enum)
        elif key in _SCHEMA_LISTS and isinstance(value, list):
            result[key] = [_minify_schema(sub, max_enum) for sub in cast(list[object], value)]
        else:
            result[key] = copy.deepcopy(cast(object, value))
    return result


def first_sentence(text: str) -> str:
    """The first sentence of ``text``.

    Example:
        >>> first_sentence("Look up an order. Returns status and ETA.")
        'Look up an order.'
    """
    return _SENTENCE_END.split(text.strip(), maxsplit=1)[0]


def minify_tool(tool: Mapping[str, Any], max_enum: int = 10) -> dict[str, Any]:
    """Return a smaller copy of an OpenAI tool (or bare function) schema.

    Keeps the name, the first sentence of the description, parameter names, types and
    ``required``. Removes parameter descriptions, titles, examples and enums with more than
    ``max_enum`` values (the parameter keeps its type, so the model can still pass a value).

    Example:
        >>> minify_tool({"type": "function", "function": {"name": "f",
        ...     "description": "Do f. Details here.",
        ...     "parameters": {"type": "object", "properties": {
        ...         "x": {"type": "string", "description": "The x."}}}}})
        {'type': 'function', 'function': {'name': 'f', 'description': 'Do f.', 'parameters': {'type': 'object', 'properties': {'x': {'type': 'string'}}}}}
    """  # noqa: E501
    result = copy.deepcopy(dict(tool))
    inner: object = result.get("function")
    fn = cast(dict[str, Any], inner) if isinstance(inner, dict) else result
    description = fn.get("description")
    if isinstance(description, str):
        fn["description"] = first_sentence(description)
    if "parameters" in fn:
        fn["parameters"] = _minify_schema(fn["parameters"], max_enum)
    return result


class ToolMinifyCompressor:
    """Adds a ``MINIFIED`` variant for tool schemas when it is strictly cheaper.

    Results are remembered, because an app sends the same tools with every request. Treat a
    variant's ``content`` as read-only: later builds get the same object.
    """

    def __init__(self, utility_factor: float = 0.85, max_enum: int = 10) -> None:
        self.utility_factor = utility_factor
        self.max_enum = max_enum
        self._minified = LRUCache(maxsize=2_000)

    def variants(self, item: Item, tokenizer: Tokenizer) -> list[Variant]:
        variants = base_variants(item, tokenizer)
        if not isinstance(item.content, dict):
            return variants
        # repr() keeps the order of the keys, which also shows in the result. A key without it
        # (such as content_hash) would make the output depend on which tool came first.
        key = repr(item.content)
        minified = self._minified.get("tools", key)
        if minified is None:
            minified = minify_tool(item.content, self.max_enum)
            self._minified.set("tools", key, minified)
        tokens = tokenizer.count_tool(minified)
        if minified == item.content or tokens >= variants[0].tokens:
            return variants
        variant = Variant(
            kind=VariantKind.MINIFIED,
            content=minified,
            tokens=tokens,
            utility_factor=self.utility_factor,
        )
        return [variants[0], variant, *variants[1:]]
