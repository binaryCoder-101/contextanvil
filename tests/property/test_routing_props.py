"""Property tests for Milestone 2.5: modules, routing and the recount loop together."""

from __future__ import annotations

from typing import Any

from hypothesis import assume, given
from hypothesis import strategies as st

from contextanvil import (
    Assembler,
    AssemblerConfig,
    AssemblyResult,
    Budget,
    BudgetInfeasibleError,
    Inventory,
    RouteDecision,
    Router,
    Section,
    SectionLimit,
    VariantKind,
)
from contextanvil.tokenizers import REPLY_PRIMING, HeuristicTokenizer, Tokenizer
from tests.property.test_assembler_props import TOK, Scenario, scenarios, words

ROUTABLE = [Section.SYSTEM, Section.HISTORY, Section.DOCS, Section.TOOLS]


class FixedRouter:
    def __init__(self, decision: RouteDecision) -> None:
        self.decision = decision

    def route(self, query: str, inventory: Inventory) -> RouteDecision:
        return self.decision


@st.composite
def limits(draw: st.DrawFn) -> SectionLimit:
    maximum = draw(st.none() | st.integers(0, 600))
    return SectionLimit(min=draw(st.integers(0, 200 if maximum is None else maximum)), max=maximum)


@st.composite
def routes(draw: st.DrawFn) -> RouteDecision:
    return RouteDecision(
        profile="random",
        confidence=draw(st.sampled_from([0.3, 0.6, 1.0])),
        sections_enabled=draw(st.dictionaries(st.sampled_from(ROUTABLE), st.booleans())),
        section_limits=draw(st.dictionaries(st.sampled_from(ROUTABLE), limits(), max_size=2)),
        budget_scale=draw(st.sampled_from([1.0, 0.75, 0.5, 0.2, 0.01])),
    )


@st.composite
def module_lists(draw: st.DrawFn) -> list[Any]:
    modules: list[Any] = [draw(words)]
    for i in range(draw(st.integers(0, 5))):
        module: dict[str, Any] = {"id": f"m{i}", "text": draw(words)}
        if draw(st.booleans()):
            module["required"] = draw(st.booleans())
        if draw(st.booleans()):
            module["stable"] = draw(st.booleans())
        if draw(st.booleans()):
            module["priority"] = draw(st.sampled_from([0, 0.3, 1]))
        modules.append(module)
    return modules


class DriftingTokenizer(HeuristicTokenizer):
    """Costs blocks too low when counted alone, so only the final recount sees the truth."""

    @property
    def name(self) -> str:
        return "drifting"

    def count_text(self, text: str) -> int:
        tokens = super().count_text(text)
        return max(tokens // 2, 1) if text.endswith("\n\n") else tokens


def assemble(
    s: Scenario, system: Any, router: Router | None, tokenizer: Tokenizer = TOK
) -> AssemblyResult | None:
    """The result, or None if the request is infeasible."""
    config = AssemblerConfig.from_dict(
        {
            "ordering": s.ordering,
            "compression": {"enabled": s.compression, "truncate_min_tokens": 5},
            "routing": {"timeout_ms": 60_000},  # a busy machine must not change the result
        }
    )
    asm = Assembler("gpt-4o-mini", s.budget, config, tokenizer=tokenizer, router=router)
    try:
        return asm.build(
            query=s.query, system=system, history=s.history, docs=s.docs, tools=s.tools
        )
    except BudgetInfeasibleError:
        return None


def recount(result: AssemblyResult, tokenizer: Tokenizer) -> int:
    return (
        sum(tokenizer.count_message(m) for m in result.messages)
        + sum(tokenizer.count_tool(t) for t in result.tools)
        + REPLY_PRIMING
    )


def required_ids(result: AssemblyResult, system: list[Any], pinned_docs: set[str]) -> set[str]:
    optional = {m["id"] for m in system if isinstance(m, dict) and not m.get("required", True)}
    return {
        d.item_id
        for d in result.report.decisions
        if d.section is Section.QUERY
        or (d.section is Section.SYSTEM and d.item_id not in optional)
        or d.item_id in pinned_docs
    }


@given(scenarios(), module_lists(), routes())
def test_routing_only_narrows(s: Scenario, system: list[Any], route: RouteDecision) -> None:
    result = assemble(s, system, FixedRouter(route))
    plain = assemble(s, system, None)
    # Routing never makes a feasible request fail, and never rescues an infeasible one by
    # dropping something pinned.
    if result is None or plain is None:
        assert plain is None
        assume(result is not None)
    assert result is not None

    # Never over the configured budget, the route's budget or a configured section maximum.
    assert recount(result, TOK) == result.total_tokens == result.report.tokens_after
    assert result.total_tokens <= result.report.budget_effective <= s.budget.available
    for section, limit in s.budget.sections.items():
        if limit.max is not None:
            assert result.report.per_section[section].after <= limit.max

    # Pinned items are never removed, and required modules are never shortened.
    pinned = required_ids(result, system, s.pinned_doc_ids)
    for d in result.report.decisions:
        if d.item_id in pinned:
            assert d.decision is not VariantKind.DROPPED
            if d.section is Section.SYSTEM:
                assert d.decision is VariantKind.FULL

    # Either the route was applied in full, or the output is the one without routing.
    if result.route.profile == "random":
        for d in result.report.decisions:
            if not route.is_enabled(d.section) and d.item_id not in pinned:
                assert d.decision is VariantKind.DROPPED
        for section, limit in route.section_limits.items():
            if limit.max is not None:
                assert result.report.per_section[section].after <= limit.max
    else:
        assert plain is not None
        assert result.messages == plain.messages and result.tools == plain.tools
        assert any("Routing used the default profile" in w for w in result.report.warnings)

    again = assemble(s, system, FixedRouter(route))
    assert again is not None
    assert again.messages == result.messages and again.tools == result.tools
    assert again.report.decisions == result.report.decisions


@given(scenarios(), module_lists(), routes())
def test_recount_holds_the_budget_when_estimates_drift(
    s: Scenario, system: list[Any], route: RouteDecision
) -> None:
    tokenizer = DriftingTokenizer()
    result = assemble(s, system, FixedRouter(route), tokenizer)
    if result is None:
        # Only allowed if the request is infeasible without routing too.
        assert assemble(s, system, None, tokenizer) is None
        return
    assert recount(result, tokenizer) == result.total_tokens == result.report.tokens_after
    assert result.total_tokens <= result.report.budget_effective <= s.budget.available
    repaired = [d for d in result.report.decisions if "exact recount" in d.reason]
    assert bool(repaired) == any("Exact recount" in w for w in result.report.warnings)


@given(module_lists(), words, words, st.integers(60, 1500))
def test_required_stable_prefix_does_not_depend_on_the_query(
    system: list[Any], first: str, second: str, total: int
) -> None:
    def system_text(query: str) -> str | None:
        asm = Assembler("gpt-4o-mini", Budget(total=total), tokenizer=TOK)
        try:
            return asm.build(query=query, system=system).messages[0]["content"]
        except BudgetInfeasibleError:
            return None

    stable = [
        m if isinstance(m, str) else m["text"]
        for m in system
        if isinstance(m, str) or (m.get("required", True) and m.get("stable", True))
    ]
    for text in (system_text(first), system_text(second)):
        assert text is None or text.startswith("\n\n".join(stable))
