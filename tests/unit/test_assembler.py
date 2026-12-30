from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from contextanvil import (
    Assembler,
    AssemblerConfig,
    AssemblyResult,
    Budget,
    BudgetInfeasibleError,
    ConfigError,
    InputError,
    Item,
    Report,
    Section,
    SectionLimit,
    VariantKind,
)
from contextanvil.scorers import CompositeScorer, ConstantScorer
from contextanvil.tokenizers import REPLY_PRIMING, HeuristicTokenizer, get_tokenizer

TOK = get_tokenizer("gpt-4o-mini")


def tool(name: str, description: str, param: str = "order_id") -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description + " More details that a minifier would remove.",
            "parameters": {
                "type": "object",
                "properties": {param: {"type": "string", "description": f"The {param}."}},
                "required": [param],
            },
        },
    }


DOCS = [
    {"id": "refunds", "text": "Refunds are issued within 5 business days. " * 20},
    {"id": "shipping", "text": "Shipping takes 3 to 7 days and is tracked. " * 20},
    {"id": "gifts", "text": "Gift cards never expire. " * 10},
]
TOOLS = [
    tool("issue_refund", "Refund an order."),
    tool("lookup_order", "Look up an order."),
    tool("play_music", "Play a song.", param="song"),
]
HISTORY: list[dict[str, Any]] = [
    {"role": "user", "content": "Hi, I ordered shoes last week."},
    {"role": "assistant", "content": "Thanks! How can I help?"},
    {"role": "user", "content": "Where is order 42?"},
    {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "c1",
                "type": "function",
                "function": {"name": "lookup_order", "arguments": '{"order_id": "42"}'},
            }
        ],
    },
    {"role": "tool", "tool_call_id": "c1", "content": '{"status": "lost"}'},
    {"role": "assistant", "content": "Order 42 seems lost."},
]
QUERY = "My order has not arrived. Can I get a refund?"
SYSTEM = "You are a helpful support agent."


def build(budget: Budget, **kwargs: Any) -> AssemblyResult:
    asm = Assembler(model="gpt-4o-mini", budget=budget, **kwargs)
    return asm.build(query=QUERY, system=SYSTEM, history=HISTORY, docs=DOCS, tools=TOOLS)


def recount(result: AssemblyResult) -> int:
    return (
        sum(TOK.count_message(m) for m in result.messages)
        + sum(TOK.count_tool(t) for t in result.tools)
        + REPLY_PRIMING
    )


def decision(result: AssemblyResult, item_id: str) -> VariantKind:
    return next(d.decision for d in result.report.decisions if d.item_id == item_id)


# --- construction ------------------------------------------------------------------------


def test_budget_resolution() -> None:
    assert Assembler(model="gpt-4o").budget.total == 128_000  # preset
    cfg = AssemblerConfig.from_dict({"model": "x", "budget": {"total": 500}})
    assert Assembler(config=cfg).budget.total == 500
    assert Assembler(model="x", budget=Budget(total=9), config=cfg).budget.total == 9
    with pytest.raises(ConfigError, match="model"):
        Assembler()
    with pytest.raises(ConfigError, match="budget"):
        Assembler(model="unknown-model")


def test_from_config_dict_and_yaml(tmp_path: Path) -> None:
    asm = Assembler.from_config({"model": "gpt-4o-mini", "budget": {"total": 1000}})
    assert asm.budget.available == 1000
    path = tmp_path / "cfg.yaml"
    path.write_text("model: gpt-4o-mini\nbudget:\n  total: 2000\n", encoding="utf-8")
    assert Assembler.from_config(path).budget.total == 2000
    assert Assembler.from_config(str(path)).model == "gpt-4o-mini"


def test_config_hash_reflects_resolved_model_and_budget() -> None:
    a = Assembler(model="gpt-4o-mini", budget=Budget(total=1000))
    b = Assembler(model="gpt-4o-mini", budget=Budget(total=1001))
    assert a.config.config_hash() != b.config.config_hash()


# --- end to end ----------------------------------------------------------------------------


def test_generous_budget_keeps_everything_relevant() -> None:
    result = build(Budget(total=20_000))
    report = result.report
    assert result.total_tokens == recount(result) == report.tokens_after
    assert decision(result, "refunds") is VariantKind.FULL
    assert decision(result, "play_music") is VariantKind.DROPPED  # irrelevant, score 0
    assert decision(result, "gifts") is VariantKind.DROPPED
    assert result.messages[0]["role"] == "system"
    assert result.messages[-1] == {"role": "user", "content": QUERY}


def test_tight_budget_compresses_and_drops() -> None:
    result = build(Budget(total=400, reserve_output=100))
    assert result.total_tokens <= 300
    assert result.total_tokens == recount(result)
    kinds = {d.decision for d in result.report.decisions}
    assert VariantKind.DROPPED in kinds
    counts = result.report.counts()
    assert counts["kept"] + counts["compressed"] + counts["dropped"] == len(result.report.decisions)


def test_tool_call_group_is_kept_or_dropped_together() -> None:
    for total in (150, 250, 400, 2000):
        result = build(Budget(total=total))
        group = [d for d in result.report.decisions if "group tool-call-3" in d.reason]
        assert len(group) == 2
        assert len({d.decision for d in group}) == 1
        roles = [m["role"] for m in result.messages]
        if group[0].decision is VariantKind.FULL:
            call = roles.index("tool") - 1
            assert result.messages[call].get("tool_calls")
        else:
            assert "tool" not in roles


def test_recent_history_has_priority_score() -> None:
    result = build(Budget(total=20_000))
    recent = [d for d in result.report.decisions if d.section is Section.HISTORY][-3:]
    assert all(d.score >= 0.9 for d in recent)


def test_section_limits_are_respected() -> None:
    budget = Budget(
        total=3000,
        sections={Section.TOOLS: SectionLimit(max=60), Section.DOCS: SectionLimit(min=50)},
    )
    result = build(budget)
    tools = result.report.per_section[Section.TOOLS]
    assert tools.after <= 60
    assert result.report.per_section[Section.DOCS].after >= 50
    assert tools.max == 60


def test_minified_tool_when_tools_section_is_tight() -> None:
    full_cost = TOK.count_tool(TOOLS[0])
    budget = Budget(total=3000, sections={Section.TOOLS: SectionLimit(max=full_cost - 1)})
    result = build(budget)
    assert decision(result, "issue_refund") is VariantKind.MINIFIED
    assert "description" not in json.dumps(result.tools[0]["function"]["parameters"])


def test_compression_disabled() -> None:
    config = AssemblerConfig.from_dict({"compression": {"enabled": False}})
    result = build(Budget(total=400, reserve_output=100), config=config)
    kinds = {d.decision for d in result.report.decisions}
    assert kinds <= {VariantKind.FULL, VariantKind.DROPPED}


def test_relevance_ordering_puts_docs_before_history() -> None:
    config = AssemblerConfig.from_dict({"ordering": "relevance", "docs_role": "system"})
    result = build(Budget(total=20_000), config=config)
    assert result.messages[1]["role"] == "system"
    assert "<document" in result.messages[1]["content"]


def test_pinned_items_alone_too_big() -> None:
    asm = Assembler(model="gpt-4o-mini", budget=Budget(total=50))
    with pytest.raises(BudgetInfeasibleError):
        asm.build(query="q", system="word " * 200)


def test_format_overhead_alone_too_big() -> None:
    asm = Assembler(model="gpt-4o-mini", budget=Budget(total=4))
    with pytest.raises(BudgetInfeasibleError):
        asm.build(query="q", docs=["a doc"])


def test_tool_items_need_dict_content() -> None:
    asm = Assembler(model="gpt-4o-mini", budget=Budget(total=1000))
    with pytest.raises(InputError):
        asm.build(query="q", tools=[Item(section=Section.TOOLS, content="not a schema")])


def test_pinned_doc_is_always_included() -> None:
    pinned = Item(id="must", section=Section.DOCS, content="Irrelevant but required.", pinned=True)
    asm = Assembler(model="gpt-4o-mini", budget=Budget(total=1000))
    result = asm.build(query="refund", docs=[pinned, "refund info"])
    assert decision(result, "must") is VariantKind.FULL
    assert "pinned" in next(d.reason for d in result.report.decisions if d.item_id == "must")


def test_heuristic_tokenizer_warning_reaches_report() -> None:
    asm = Assembler(model="my-local-model", budget=Budget(total=1000))
    result = asm.build(query="hello")
    assert result.report.tokenizer == "heuristic"
    assert any("are estimates" in w for w in result.report.warnings)


class Boom:
    def score(self, query: str, items: Any) -> dict[str, float]:
        raise RuntimeError("down")


def test_scorer_failure_does_not_break_build() -> None:
    scorer = CompositeScorer({Section.DOCS: [(Boom(), 1.0)]})
    asm = Assembler(model="gpt-4o-mini", budget=Budget(total=2000), scorer=scorer)
    result = asm.build(query="q", docs=["a", "b"])
    assert any("down" in w for w in result.report.warnings)
    assert all(d.score == 0.5 for d in result.report.decisions if d.section is Section.DOCS)


class UnderCountingTokenizer(HeuristicTokenizer):
    """Claims each doc block is 1 token when costed alone (blocks end with the separator).

    The final docs message does not end with the separator, so it is counted honestly and
    only the exact recount can catch the overflow.
    """

    @property
    def name(self) -> str:
        return "undercounting"

    def count_text(self, text: str) -> int:
        if text.startswith("<document") and text.endswith("\n\n"):
            return 1
        return super().count_text(text)


def test_exact_recount_trims_when_estimates_were_wrong() -> None:
    asm = Assembler(
        model="x",
        budget=Budget(total=60),
        tokenizer=UnderCountingTokenizer(),
        scorer=CompositeScorer({Section.DOCS: [(ConstantScorer(1.0), 1.0)]}),
    )
    result = asm.build(query="q", docs=["word " * 30, "word " * 30])
    assert result.total_tokens <= 60
    assert any("recount" in w for w in result.report.warnings)
    assert any(d.reason == "dropped after exact recount" for d in result.report.decisions)


def test_abuild_matches_build() -> None:
    asm = Assembler(model="gpt-4o-mini", budget=Budget(total=800))
    sync = asm.build(query=QUERY, system=SYSTEM, history=HISTORY, docs=DOCS, tools=TOOLS)
    async_result = asyncio.run(
        asm.abuild(query=QUERY, system=SYSTEM, history=HISTORY, docs=DOCS, tools=TOOLS)
    )
    assert async_result.messages == sync.messages
    assert async_result.report.decisions == sync.report.decisions


def test_build_is_deterministic() -> None:
    first = build(Budget(total=600))
    second = build(Budget(total=600))
    assert first.messages == second.messages
    assert first.tools == second.tools
    assert first.report.decisions == second.report.decisions
    assert json.dumps(first.messages) == json.dumps(second.messages)


# --- report ---------------------------------------------------------------------------------


def test_report_round_trip_and_summary() -> None:
    report = build(Budget(total=600, reserve_output=100)).report
    assert Report.model_validate_json(report.to_json()) == report
    assert Report.model_validate(report.to_dict()) == report
    data = json.loads(report.to_json(indent=2))
    assert set(data["per_section"]) == {"system", "history", "docs", "tools", "query"}
    assert [t["stage"] for t in data["timings"]] == [
        "normalize",
        "count",
        "score",
        "variants",
        "allocate",
        "order",
    ]
    assert report.tokens_saved == report.tokens_before - report.tokens_after
    assert report.tokens_after == sum(s.after for s in report.per_section.values()) + (
        report.tokens_overhead
    )
    text = report.summary()
    assert "ContextAnvil report" in text and "refunds" in text
    short = report.summary(max_rows=2)
    assert "more" in short
    assert all(len(d.preview) <= 200 for d in report.decisions)
