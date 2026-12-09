from __future__ import annotations

from typing import Any

import pytest

from contextanvil import Item, Section, VariantKind
from contextanvil.compressors import (
    Compressor,
    PassthroughCompressor,
    ToolMinifyCompressor,
    TruncateCompressor,
    base_variants,
    content_tokens,
    head_and_tail,
    minify_tool,
)
from contextanvil.compressors.tool_minify import first_sentence
from contextanvil.tokenizers import HeuristicTokenizer, get_tokenizer

TOK = get_tokenizer("gpt-4o-mini")
LONG = " ".join(f"word{i}" for i in range(300))


def kinds(variants: list[Any]) -> list[str]:
    return [v.kind.value for v in variants]


def test_base_variants_pinned_and_not() -> None:
    item = Item(section=Section.DOCS, content="hello")
    assert kinds(base_variants(item, TOK)) == ["full", "dropped"]
    pinned = item.model_copy(update={"pinned": True})
    assert kinds(base_variants(pinned, TOK)) == ["full"]


def test_content_tokens_per_shape() -> None:
    assert content_tokens(Item(section=Section.DOCS, content="x"), "hello", TOK) == 1
    tool_item = Item(section=Section.TOOLS, content={"name": "f"})
    assert content_tokens(tool_item, {"name": "f"}, TOK) == TOK.count_tool({"name": "f"})
    msg = {"role": "user", "content": "hi"}
    assert content_tokens(Item(section=Section.HISTORY, content=msg), msg, TOK) == (
        TOK.count_message(msg)
    )


def test_compressors_satisfy_protocol() -> None:
    for compressor in (PassthroughCompressor(), TruncateCompressor(), ToolMinifyCompressor()):
        assert isinstance(compressor, Compressor)


# --- truncation --------------------------------------------------------------------------


def test_head_and_tail_keeps_both_ends() -> None:
    out = head_and_tail(LONG, 0.5)
    assert out.startswith("word0 word1")
    assert out.endswith("word299")
    assert "[...]" in out
    assert len(out) < len(LONG) * 0.6


def test_head_and_tail_tiny_ratio() -> None:
    assert head_and_tail("abc", 0.1) == "[...]"


def test_truncate_adds_cheaper_variants() -> None:
    item = Item(section=Section.DOCS, content=LONG)
    variants = TruncateCompressor().variants(item, TOK)
    assert kinds(variants) == ["full", "truncated", "truncated", "dropped"]
    full, half, quarter = variants[0], variants[1], variants[2]
    assert full.tokens > half.tokens > quarter.tokens > 0
    assert (half.utility_factor, quarter.utility_factor) == (0.6, 0.35)


def test_truncate_skips_short_and_non_text_items() -> None:
    compressor = TruncateCompressor(min_tokens=40)
    assert kinds(compressor.variants(Item(section=Section.DOCS, content="short"), TOK)) == [
        "full",
        "dropped",
    ]
    dict_item = Item(section=Section.DOCS, content={"text": LONG})
    assert kinds(compressor.variants(dict_item, TOK)) == ["full", "dropped"]


def test_truncate_pinned_item_has_no_dropped() -> None:
    item = Item(section=Section.DOCS, content=LONG, pinned=True)
    assert "dropped" not in kinds(TruncateCompressor().variants(item, TOK))


def test_truncate_validates_arguments() -> None:
    with pytest.raises(ValueError):
        TruncateCompressor(ratios=(0.5,), utility_factors=(0.6, 0.3))


# --- tool minification -------------------------------------------------------------------

BIG_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "search_products",
        "description": "Search the catalog. Supports filters and pagination. Slow on big queries.",
        "parameters": {
            "type": "object",
            "title": "SearchArgs",
            "properties": {
                "query": {"type": "string", "description": "Free-text query.", "examples": ["red"]},
                "category": {"type": "string", "enum": [f"c{i}" for i in range(30)]},
                "sort": {"type": "string", "enum": ["asc", "desc"]},
                "filters": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"description": {"type": "string", "description": "x"}},
                    },
                },
                "price": {"anyOf": [{"type": "number", "description": "USD"}, {"type": "null"}]},
            },
            "required": ["query"],
        },
    },
}


def test_minify_tool_removes_noise_and_keeps_structure() -> None:
    small = minify_tool(BIG_TOOL, max_enum=10)
    fn = small["function"]
    params = fn["parameters"]
    assert fn["name"] == "search_products"
    assert fn["description"] == "Search the catalog."
    assert "title" not in params
    assert params["required"] == ["query"]
    assert params["properties"]["query"] == {"type": "string"}
    assert params["properties"]["category"] == {"type": "string"}  # long enum removed
    assert params["properties"]["sort"]["enum"] == ["asc", "desc"]  # short enum kept
    # A *property named* "description" is kept; only the keyword is removed.
    assert params["properties"]["filters"]["items"]["properties"] == {
        "description": {"type": "string"}
    }
    assert params["properties"]["price"] == {"anyOf": [{"type": "number"}, {"type": "null"}]}
    assert BIG_TOOL["function"]["parameters"]["properties"]["query"]["description"]  # not mutated


def test_minify_bare_function_schema() -> None:
    small = minify_tool({"name": "f", "description": "A. B.", "parameters": {"description": "x"}})
    assert small == {"name": "f", "description": "A.", "parameters": {}}


def test_first_sentence() -> None:
    assert first_sentence("One. Two.") == "One."
    assert first_sentence("No full stop") == "No full stop"


def test_tool_minify_compressor_adds_cheaper_variant() -> None:
    item = Item(id="search_products", section=Section.TOOLS, content=BIG_TOOL)
    variants = ToolMinifyCompressor().variants(item, TOK)
    assert kinds(variants) == ["full", "minified", "dropped"]
    assert variants[1].tokens < variants[0].tokens
    assert variants[1].utility_factor == 0.85


def test_tool_minify_skips_when_nothing_to_remove() -> None:
    item = Item(id="f", section=Section.TOOLS, content={"name": "f"})
    assert kinds(ToolMinifyCompressor().variants(item, HeuristicTokenizer())) == [
        "full",
        "dropped",
    ]
    text_item = Item(section=Section.TOOLS, content="not a schema")
    assert kinds(ToolMinifyCompressor().variants(text_item, TOK)) == ["full", "dropped"]


def test_variant_kinds_are_valid() -> None:
    item = Item(section=Section.DOCS, content=LONG)
    for variant in TruncateCompressor().variants(item, TOK):
        assert variant.kind in VariantKind
