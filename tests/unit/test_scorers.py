from __future__ import annotations

from collections.abc import Sequence

import pytest

from contextanvil import AssemblerConfig, Item, Section
from contextanvil.scorers import (
    CompositeScorer,
    ConstantScorer,
    LexicalScorer,
    RecencyScorer,
    Scorer,
    ToolScorer,
    default_scorer,
    item_text,
    tokenize_words,
    tool_text,
)


def doc(item_id: str, text: str) -> Item:
    return Item(id=item_id, section=Section.DOCS, content=text)


def tool(name: str, description: str = "", params: Sequence[str] = ()) -> Item:
    schema = {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": {p: {"type": "string"} for p in params}},
        },
    }
    return Item(id=name, section=Section.TOOLS, content=schema)


# --- text helpers ------------------------------------------------------------------------


def test_tokenize_words_splits_and_stems() -> None:
    assert tokenize_words("Refunds & policies: lookupOrder get_status") == [
        "refund",
        "policy",
        "lookup",
        "order",
        "status",
    ]
    assert tokenize_words("the of and") == []
    assert tokenize_words("class bus glass") == ["class", "bus", "glass"]


def test_item_text_for_each_content_shape() -> None:
    assert item_text(doc("d", "plain")) == "plain"
    assert "lookup_order" in item_text(tool("lookup_order", "Find an order.", ["order_id"]))
    parts = {"role": "user", "content": [{"type": "text", "text": "a"}, {"type": "image"}]}
    assert item_text(Item(section=Section.HISTORY, content=parts)) == "a"
    call = {"role": "assistant", "content": None, "tool_calls": [{"id": "1"}]}
    assert "tool_calls" in item_text(Item(section=Section.HISTORY, content=call))
    assert item_text(Item(section=Section.DOCS, content={"k": "v"})) == '{"k":"v"}'
    assert item_text(Item(section=Section.HISTORY, content={"role": "user"})) == ""


def test_tool_text_bare_function() -> None:
    assert tool_text({"name": "f", "description": "d"}) == "f\nd"


# --- individual scorers ------------------------------------------------------------------


def test_constant_scorer() -> None:
    assert ConstantScorer(0.3).score("q", [doc("a", "x")]) == {"a": 0.3}
    with pytest.raises(ValueError):
        ConstantScorer(2.0)


def test_recency_scorer_decays_by_half_life() -> None:
    items = [
        Item(id=f"m{t}", section=Section.HISTORY, content="x", metadata={"turn": t})
        for t in (0, 3, 6)
    ]
    scores = RecencyScorer(half_life_turns=3).score("q", items)
    assert scores == {"m0": 0.25, "m3": 0.5, "m6": 1.0}


def test_recency_scorer_without_turn_metadata_uses_position() -> None:
    items = [Item(id=f"m{i}", section=Section.HISTORY, content="x") for i in range(3)]
    scores = RecencyScorer(half_life_turns=1).score("q", items)
    assert scores == {"m0": 0.25, "m1": 0.5, "m2": 1.0}
    assert RecencyScorer().score("q", []) == {}
    with pytest.raises(ValueError):
        RecencyScorer(half_life_turns=0)


def test_lexical_scorer_ranks_matching_docs() -> None:
    docs = [
        doc("refund", "Refunds are issued within 5 days of a refund request."),
        doc("ship", "Shipping takes a week. Refunds are rare."),
        doc("other", "Gift cards never expire."),
    ]
    scores = LexicalScorer().score("How do I get a refund?", docs)
    assert scores["refund"] == 1.0
    assert 0 < scores["ship"] < 1.0
    assert scores["other"] == 0.0


def test_lexical_scorer_edge_cases() -> None:
    scorer = LexicalScorer()
    assert scorer.score("anything", []) == {}
    assert scorer.score("the of", [doc("a", "the cat")]) == {"a": 0.0}
    assert scorer.score("dog", [doc("a", "cat")]) == {"a": 0.0}
    with pytest.raises(ValueError):
        scorer.score_texts("q", ["a"], [])


def test_lexical_scorer_rare_words_weigh_more() -> None:
    docs = [doc("a", "order refund"), doc("b", "order shipping"), doc("c", "order status")]
    scores = LexicalScorer().score("order refund", docs)
    assert scores["a"] == 1.0
    assert scores["b"] == scores["c"] < 0.5


def test_tool_scorer_matches_names_and_descriptions() -> None:
    tools = [
        tool("lookup_order", "Look up an order by id.", ["order_id"]),
        tool("issue_refund", "Refund a payment.", ["order_id", "amount"]),
        tool("get_weather", "Get the weather for a city.", ["city"]),
    ]
    scores = ToolScorer().score("My order hasn't arrived, can I get a refund?", tools)
    assert scores["issue_refund"] == 1.0
    assert scores["lookup_order"] > 0
    assert scores["get_weather"] == 0.0


def test_tool_scorer_always_include() -> None:
    tools = [tool("escalate_to_human"), tool("search")]
    scores = ToolScorer(always_include=["escalate_to_human"]).score("search docs", tools)
    assert scores == {"escalate_to_human": 1.0, "search": 1.0}


# --- composite ---------------------------------------------------------------------------


class Boom:
    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        raise RuntimeError("model unavailable")


class OutOfRange:
    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        return {items[0].id: 7.0}


def test_scorers_satisfy_protocol() -> None:
    for scorer in (ConstantScorer(1), RecencyScorer(), LexicalScorer(), ToolScorer(), Boom()):
        assert isinstance(scorer, Scorer)


def test_composite_weights_and_defaults() -> None:
    composite = CompositeScorer(
        {Section.DOCS: [(ConstantScorer(1.0), 3.0), (ConstantScorer(0.0), 1.0)]}, default=0.4
    )
    scores, warnings = composite.score_all(
        "q", [doc("d", "x"), Item(id="s", section=Section.SYSTEM, content="s")]
    )
    assert scores == {"s": 0.4, "d": 0.75}
    assert warnings == []


def test_composite_scorer_failure_becomes_warning() -> None:
    composite = CompositeScorer({Section.DOCS: [(Boom(), 1.0)]})
    scores, warnings = composite.score_all("q", [doc("d", "x")])
    assert scores == {"d": 0.5}
    assert len(warnings) == 1 and "model unavailable" in warnings[0]


def test_composite_clamps_and_fills_missing() -> None:
    composite = CompositeScorer({Section.DOCS: [(OutOfRange(), 1.0)]})
    scores = composite.score("q", [doc("a", "x"), doc("b", "y")])
    assert scores == {"a": 1.0, "b": 0.0}


def test_composite_rejects_empty_or_zero_weight_routes() -> None:
    with pytest.raises(ValueError):
        CompositeScorer({Section.DOCS: []})
    with pytest.raises(ValueError):
        CompositeScorer({Section.DOCS: [(ConstantScorer(1), 0.0)]})


def test_default_scorer_routes_every_section() -> None:
    config = AssemblerConfig.from_dict({"scoring": {"tools_always_include": ["help"]}})
    scorer = default_scorer(config)
    items = [
        Item(id="s", section=Section.SYSTEM, content="Be nice."),
        Item(id="h0", section=Section.HISTORY, content="refund?", metadata={"turn": 0}),
        Item(id="h1", section=Section.HISTORY, content="hello", metadata={"turn": 1}),
        doc("d", "refund policy"),
        tool("help"),
        Item(id="q", section=Section.QUERY, content="refund"),
    ]
    scores, warnings = scorer.score_all("refund", items)
    assert scores["s"] == scores["q"] == scores["help"] == scores["d"] == 1.0
    assert 0 < scores["h1"] < 1 and 0 < scores["h0"] < 1
    assert warnings == []
