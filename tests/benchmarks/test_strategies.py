"""The strategies: budgets hold, and each one does what its name says."""

from __future__ import annotations

from functools import cache

import pytest
from benchmarks.config import SuiteConfig
from benchmarks.models import fake_models
from benchmarks.routing import HashingEncoder
from benchmarks.scoring import prompt_text, tool_name
from benchmarks.strategies import (
    STRATEGY_NAMES,
    ContextAnvilStrategy,
    Strategy,
    bm25_order,
    make_strategy,
)
from benchmarks.suites import load_suite
from benchmarks.suites.base import SYSTEM_MODULES, Sample

MODEL = "gpt-4o-mini"


def strategy(name: str, min_confidence: float = 0.6) -> Strategy:
    return make_strategy(name, MODEL, 256, HashingEncoder, min_confidence, fake_models())


@cache
def samples() -> tuple[Sample, ...]:
    configs = [
        SuiteConfig(name="tool_selection", questions=2, sizes=(10, 200)),
        SuiteConfig(name="doc_qa", questions=2, sizes=(20, 100)),
        SuiteConfig(name="long_conversation", questions=2, sizes=(20, 60)),
        SuiteConfig(name="mixed_intent", questions=1),
    ]
    return tuple(s for c in configs for s in load_suite(c, 0))


@pytest.mark.parametrize("name", [n for n in STRATEGY_NAMES if n != "full"])
@pytest.mark.parametrize("budget", [1000, 2000, 8000])
def test_budgeted_strategies_never_exceed_the_budget(name: str, budget: int) -> None:
    built = strategy(name)
    for sample in samples():
        assert built.assemble(sample, budget).prompt_tokens <= budget, sample.id


def test_full_sends_everything_and_ignores_the_budget() -> None:
    full = strategy("full")
    assert not full.budgeted
    for sample in samples():
        result = full.assemble(sample, None)
        assert len(result.tools) == len(sample.tools)
        assert result.items_dropped == 0
        assert result.prompt_tokens >= strategy("truncate").assemble(sample, 1000).prompt_tokens


def test_truncate_keeps_the_newest_history_in_order() -> None:
    sample = next(s for s in samples() if s.suite == "long_conversation" and s.size == 60)
    result = strategy("truncate").assemble(sample, 1500)
    history = result.messages[1:-1]
    assert history == list(sample.history[len(sample.history) - len(history) :])
    assert result.messages[-1] == {"role": "user", "content": sample.query}


def test_truncate_keeps_tools_in_the_given_order() -> None:
    sample = next(s for s in samples() if s.suite == "tool_selection" and s.size == 200)
    result = strategy("truncate").assemble(sample, 2000)
    assert [tool_name(t) for t in result.tools] == [
        tool_name(t) for t in sample.tools[: len(result.tools)]
    ]


def test_topk_takes_docs_in_bm25_order() -> None:
    sample = next(s for s in samples() if s.suite == "doc_qa" and s.size == 100)
    result = strategy("topk").assemble(sample, 2000)
    ranked = [d["id"] for d in bm25_order(sample)]
    kept = [d for d in ranked if f'<document id="{d}">' in prompt_text(result.messages)]
    assert kept and kept == ranked[: len(kept)]


def test_contextanvil_reports_its_decisions() -> None:
    sample = next(s for s in samples() if s.suite == "doc_qa" and s.size == 100)
    result = strategy("contextanvil").assemble(sample, 2000)
    total = len(SYSTEM_MODULES) + 1 + len(sample.docs)
    assert result.items_kept + result.items_compressed + result.items_dropped == total
    assert result.items_dropped > 0 and result.route_profile is None


def test_routed_strategy_routes_and_drops_unneeded_sections() -> None:
    routed = strategy("contextanvil-routed", min_confidence=0.0)
    chitchat = next(s for s in samples() if s.true_profile == "chitchat")
    result = routed.assemble(chitchat, 8000)
    assert result.route_profile == "chitchat"  # the hashing encoder matches "Hi there!"
    assert result.tools == [] and '<document id="' not in prompt_text(result.messages)


def test_routed_strategy_falls_back_below_min_confidence() -> None:
    chitchat = next(s for s in samples() if s.true_profile == "chitchat")
    assert strategy("contextanvil-routed").assemble(chitchat, 8000).route_profile == "default"


def test_all_modules_ablation_keeps_every_module() -> None:
    sample = next(s for s in samples() if s.suite == "doc_qa" and s.size == 100)
    scored = strategy("contextanvil").assemble(sample, 400)
    kept_all = strategy("contextanvil-all-modules").assemble(sample, 400)
    system = kept_all.messages[0]["content"]
    assert all(str(m["text"]) in system for m in SYSTEM_MODULES)
    assert not all(str(m["text"]) in scored.messages[0]["content"] for m in SYSTEM_MODULES)


def test_one_assembler_per_budget_is_reused() -> None:
    anvil = ContextAnvilStrategy("contextanvil", MODEL, 256)
    assert anvil.assembler(2000) is anvil.assembler(2000)
    assert anvil.assembler(2000).budget.available == 2000


def test_unknown_strategy_is_an_error() -> None:
    with pytest.raises(ValueError, match="unknown strategy"):
        make_strategy("magic", MODEL, 256, HashingEncoder)
