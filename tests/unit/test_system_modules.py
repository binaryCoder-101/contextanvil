"""The modular system prompt (PLAN §5.14)."""

from __future__ import annotations

from typing import Any

import pytest

from contextanvil import (
    Assembler,
    AssemblerConfig,
    AssemblyResult,
    Budget,
    InputError,
    Item,
    Section,
    VariantKind,
)
from contextanvil.normalize import SystemModule, normalize_inputs
from contextanvil.scorers import CompositeScorer, ConstantScorer
from contextanvil.tokenizers import REPLY_PRIMING, get_tokenizer

TOK = get_tokenizer("gpt-4o-mini")
MODULES: list[Any] = [
    "You are a support agent for Acme.",
    {"id": "rules", "text": "Never promise a refund before checking the order."},
    {"id": "refund-examples", "text": "Example: a refund for a late order.", "required": False},
    {"id": "music", "text": "We also sell vinyl records and posters.", "required": False},
]


def build(
    system: Any,
    total: int = 1000,
    query: str = "Can I get a refund?",
    config: dict[str, Any] | None = None,
    **kwargs: Any,
) -> AssemblyResult:
    asm = Assembler(
        model="gpt-4o-mini",
        budget=Budget(total=total),
        config=AssemblerConfig.from_dict(config or {}),
        **kwargs,
    )
    return asm.build(query=query, system=system)


def kinds(result: AssemblyResult) -> dict[str, VariantKind]:
    return {d.item_id: d.decision for d in result.report.decisions}


def scores(result: AssemblyResult) -> dict[str, float]:
    return {d.item_id: d.score for d in result.report.decisions}


# --- normalization --------------------------------------------------------------------------


def test_entries_become_modules_with_defaults() -> None:
    n = normalize_inputs(
        query="q",
        system=[
            "Be kind.",
            {"id": "a", "text": "A"},
            {"id": "b", "text": "B", "required": False},
            {"id": "c", "text": "C", "required": False, "priority": 1, "stable": True},
            {"id": "d", "text": "D", "stable": False},
            Item(id="e", section="system", content="E", metadata={"priority": 0.2}),
            Item(id="f", section="system", content="F", pinned=True),
        ],
    )
    assert list(n.modules.values()) == [
        SystemModule(True, 0.5, True, False),
        SystemModule(True, 0.5, True, True),
        SystemModule(False, 0.5, False, True),
        SystemModule(False, 1.0, True, True),
        SystemModule(True, 0.5, False, True),
        SystemModule(False, 0.2, False, True),
        SystemModule(True, 0.5, True, True),
    ]
    assert [i.pinned for i in n.system] == [True, True, False, False, True, False, True]


def test_empty_modules_are_skipped() -> None:
    assert normalize_inputs(query="q", system=["", {"id": "x", "text": ""}]).system == ()
    assert len(normalize_inputs(query="q", system=["", "Be kind."]).modules) == 1


def test_item_only_list_is_not_modular() -> None:
    items = [
        Item(id="a", section="system", content="A"),
        Item(id="b", section="system", content="B"),
    ]
    assert normalize_inputs(query="q", system=items).modules == {}


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ({"id": "x", "text": "X", "requird": False}, "requird"),
        ({"id": "x"}, "text"),
        ({"id": "", "text": "X"}, "id"),
        ({"id": 3, "text": "X"}, "id"),
        ({"text": "X", "required": "no"}, "required"),
        ({"text": "X", "stable": 1}, "stable"),
        ({"text": "X", "priority": 1.5}, "priority"),
        ({"text": "X", "priority": "high"}, "priority"),
        ({"text": "X", "priority": float("nan")}, "priority"),
        ({"text": "X", "priority": True}, "priority"),
        (5, "int"),
        (Item(section="docs", content="X"), "docs"),
        (Item(section="system", content={"role": "system", "content": "X"}), "plain"),
        (Item(section="system", content="X", role="user"), "plain"),
    ],
)
def test_bad_modules(entry: Any, message: str) -> None:
    with pytest.raises(InputError, match=message):
        normalize_inputs(query="q", system=["ok", entry])


def test_duplicate_module_ids_are_rejected() -> None:
    with pytest.raises(InputError, match="duplicate"):
        normalize_inputs(query="q", system=[{"id": "a", "text": "1"}, {"id": "a", "text": "2"}])


# --- rendering ------------------------------------------------------------------------------


def test_str_equals_a_single_required_module() -> None:
    for total in (40, 1000):
        as_str = build("You are a support agent.", total)
        as_module = build(["You are a support agent."], total)
        assert as_module.messages == as_str.messages
        assert as_module.total_tokens == as_str.total_tokens
        assert as_module.report.decisions == as_str.report.decisions


def test_modules_share_one_message_and_items_do_not() -> None:
    result = build(["One.", {"id": "two", "text": "Two."}])
    assert result.messages[0] == {"role": "system", "content": "One.\n\nTwo."}
    assert len(result.messages) == 2

    items = [
        Item(id="a", section="system", content="One.", pinned=True),
        Item(id="b", section="system", content="Two.", pinned=True),
    ]
    assert [m["content"] for m in build(items).messages[:2]] == ["One.", "Two."]


def test_separator_and_headers() -> None:
    config = {"system": {"separator": "\n---\n", "module_headers": True}}
    result = build(["No id, no header.", {"id": "rules", "text": "Be kind."}], config=config)
    assert result.messages[0]["content"] == "No id, no header.\n---\n## rules\nBe kind."


def test_cache_friendly_puts_stable_modules_first() -> None:
    system = [
        {"id": "today", "text": "TODAY", "stable": False},
        {"id": "opt-stable", "text": "OPT", "required": False, "stable": True, "priority": 1.0},
        {"id": "persona", "text": "PERSONA"},
        {"id": "opt", "text": "EXTRA", "required": False, "priority": 1.0},
        {"id": "rules", "text": "RULES"},
    ]
    text = build(system).messages[0]["content"]
    assert text.split("\n\n") == ["PERSONA", "RULES", "OPT", "TODAY", "EXTRA"]
    text = build(system, config={"ordering": "relevance"}).messages[0]["content"]
    assert text.split("\n\n") == ["TODAY", "OPT", "PERSONA", "EXTRA", "RULES"]


def test_required_stable_prefix_survives_different_queries() -> None:
    system = [
        {"id": "opt-stable", "text": "Refund example.", "required": False, "stable": True},
        {"id": "persona", "text": "You are a support agent."},
        {"id": "vinyl", "text": "Vinyl records care guide.", "required": False},
        {"id": "rules", "text": "Never guess."},
    ]
    prefix = "You are a support agent.\n\nNever guess."
    config = {"system": {"priority_weight": 0.0}}  # relevance alone decides what is kept
    texts = {
        query: build(system, query=query, config=config).messages[0]["content"]
        for query in ("refund example", "vinyl records", "hello")
    }
    assert all(text.startswith(prefix) for text in texts.values())
    assert len(set(texts.values())) == 3  # the part after the prefix did change


def test_no_message_when_every_module_is_dropped() -> None:
    system = [
        {"id": "a", "text": "Vinyl.", "required": False, "priority": 0},
        {"id": "b", "text": "Posters.", "required": False, "priority": 0},
    ]
    assert [m["role"] for m in build(system).messages] == ["user"]


# --- scoring and selection ------------------------------------------------------------------


def test_score_mixes_priority_and_relevance() -> None:
    result = build(MODULES)
    assert scores(result)["refund-examples"] == pytest.approx(0.5 * 0.5 + 1.0 * 0.5)
    assert scores(result)["music"] == pytest.approx(0.5 * 0.5)
    only_priority = build(MODULES, config={"system": {"priority_weight": 1.0}})
    assert scores(only_priority)["refund-examples"] == 0.5


def test_required_modules_stay_and_irrelevant_optional_ones_go_first() -> None:
    full = build(MODULES)
    assert set(kinds(full).values()) == {VariantKind.FULL}
    tight = build(MODULES, total=full.total_tokens - 1)
    assert kinds(tight)["rules"] is VariantKind.FULL
    assert kinds(tight)["refund-examples"] is VariantKind.FULL
    assert kinds(tight)["music"] is VariantKind.DROPPED


def test_only_optional_modules_are_truncated() -> None:
    long = "Check the order status and the refund window first. " * 12
    required = build([{"id": "long", "text": long}, "x"], total=500)
    cost = required.total_tokens
    optional = [{"id": "long", "text": long, "required": False}, "x"]
    assert kinds(build(optional, total=cost - 20))["long"] is VariantKind.TRUNCATED
    off = build(optional, total=cost - 20, config={"compression": {"enabled": False}})
    assert kinds(off)["long"] is VariantKind.DROPPED


class Boom:
    def score(self, query: str, items: Any) -> dict[str, float]:
        raise RuntimeError("down")


def test_scorer_failure_uses_fallback_relevance() -> None:
    scorer = CompositeScorer({Section.DOCS: [(Boom(), 1.0)]})
    result = build(MODULES, scorer=scorer)
    assert scores(result)["music"] == pytest.approx(0.5)
    assert any("failed on system" in w for w in result.report.warnings)


def test_scorer_without_docs_route_uses_its_default() -> None:
    scorer = CompositeScorer({Section.HISTORY: [(ConstantScorer(1.0), 1.0)]}, default=0.0)
    assert scores(build(MODULES, scorer=scorer))["music"] == pytest.approx(0.25)


# --- report ---------------------------------------------------------------------------------


def test_report_splits_required_and_optional_tokens() -> None:
    result = build(MODULES)
    stats = result.report.per_section[Section.SYSTEM]
    by_id = {d.item_id: d.tokens_final for d in result.report.decisions}
    assert stats.optional == by_id["refund-examples"] + by_id["music"]
    assert stats.required is not None and stats.required + (stats.optional or 0) == stats.after
    assert result.report.per_section[Section.DOCS].required is None


def test_total_is_an_exact_recount() -> None:
    result = build(MODULES)
    expected = sum(TOK.count_message(m) for m in result.messages) + REPLY_PRIMING
    assert result.total_tokens == result.report.tokens_after == expected
