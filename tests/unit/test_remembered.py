"""Word counts and shortened tools are worked out once and then remembered."""

from __future__ import annotations

from typing import Any

import pytest

from contextanvil import Item, Section
from contextanvil.compressors import ToolMinifyCompressor, tool_minify
from contextanvil.scorers import LexicalScorer, lexical
from contextanvil.tokenizers import HeuristicTokenizer


def test_words_of_a_text_are_split_once(monkeypatch: pytest.MonkeyPatch) -> None:
    split: list[str] = []
    real = lexical.tokenize_words
    monkeypatch.setattr(lexical, "tokenize_words", lambda text: split.append(text) or real(text))
    lexical._word_counts.cache_clear()
    docs = [Item(id="a", section=Section.DOCS, content="refund refund rules only here")]
    first = LexicalScorer().score("refund", docs)
    assert LexicalScorer().score("refund", docs) == first == {"a": 1.0}
    assert split.count(docs[0].content) == 1  # type: ignore[arg-type]


def _tool(properties: dict[str, Any]) -> Item:
    function = {
        "name": "f",
        "description": "Do it. More text here.",
        "parameters": {"type": "object", "properties": properties},
    }
    return Item(id="f", section=Section.TOOLS, content={"type": "function", "function": function})


def test_tools_are_shortened_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    real = tool_minify.minify_tool
    monkeypatch.setattr(
        tool_minify, "minify_tool", lambda tool, n: calls.append(1) or real(tool, n)
    )
    compressor = ToolMinifyCompressor()
    item = _tool({"x": {"type": "string", "description": "The x value to use."}})
    first = compressor.variants(item, HeuristicTokenizer())
    assert compressor.variants(item, HeuristicTokenizer()) == first
    assert len(calls) == 1


def test_reused_tools_keep_their_own_key_order() -> None:
    """Equal tools with another key order must not get each other's result: the output would
    then depend on which one was seen first."""
    x = {"type": "string", "description": "The x value to use."}
    y = {"type": "integer", "description": "The y value to use."}
    compressor = ToolMinifyCompressor()
    for order in ({"x": x, "y": y}, {"y": y, "x": x}):
        content = compressor.variants(_tool(order), HeuristicTokenizer())[1].content
        assert isinstance(content, dict)
        assert list(content["function"]["parameters"]["properties"]) == list(order)
