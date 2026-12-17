"""Routers, routing config and how a route changes a build (PLAN §5.15)."""

from __future__ import annotations

import importlib
import runpy
import threading
from collections.abc import Sequence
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
    Inventory,
    Item,
    MissingExtraError,
    Report,
    RouteDecision,
    Section,
    SectionLimit,
    VariantKind,
)
from contextanvil.config import ProfileConfig, RoutingConfig, RuleConfig
from contextanvil.routing import (
    EmbeddingRouter,
    NoopRouter,
    RuleRouter,
    ZeroShotRouter,
    build_router,
    run_router,
)
from contextanvil.routing import embedding as embedding_module
from contextanvil.routing import zeroshot as zeroshot_module
from tests.unit.test_assembler import DOCS, HISTORY, QUERY, SYSTEM, TOOLS
from tests.unit.test_golden import EXAMPLES

EMPTY = Inventory(sections={}, budget_available=1000)
PROFILES = {
    "chitchat": ProfileConfig(
        sections_enabled={Section.DOCS: False, Section.TOOLS: False},
        budget_scale=0.25,
        model_hint="small",
        description="greetings and small talk",
    ),
    "lookup": ProfileConfig(
        sections_enabled={Section.TOOLS: False}, description="questions about facts"
    ),
}


class FixedRouter:
    """Always returns the same value, whatever it is."""

    def __init__(self, decision: Any) -> None:
        self.decision = decision

    def route(self, query: str, inventory: Inventory) -> Any:
        return self.decision


def build(router: Any, total: int = 20_000, **kwargs: Any) -> AssemblyResult:
    budget = kwargs.pop("budget", Budget(total=total))
    config = AssemblerConfig.from_dict(kwargs.pop("config", {}))
    inputs: dict[str, Any] = {
        "query": QUERY,
        "system": SYSTEM,
        "history": HISTORY,
        "docs": DOCS,
        "tools": TOOLS,
        **kwargs,
    }
    return Assembler("gpt-4o-mini", budget, config, router=router).build(**inputs)


def routed(result: AssemblyResult) -> bool:
    return not any("Routing used the default profile" in w for w in result.report.warnings)


# --- rule router ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "profile"),
    [
        ("hello!", "chitchat"),
        ("Hello, where is my order?", "lookup"),
        ("What is the SHIPPING cost?", "lookup"),
        ("the ship sank", "default"),
        ("I know c++ well", "lookup"),
        ("", "default"),
    ],
)
def test_rule_router(query: str, profile: str) -> None:
    rules = [
        RuleConfig(profile="chitchat", patterns=(r"^(hi|hello)[!. ]*$",)),
        RuleConfig(profile="lookup", keywords=("shipping", "where is", "c++")),
    ]
    assert RuleRouter(rules, PROFILES).route(query, EMPTY).profile == profile


def test_first_matching_rule_wins_and_explains_itself() -> None:
    rules = [
        RuleConfig(profile="chitchat", keywords=("order",)),
        RuleConfig(profile="lookup", keywords=("order",)),
    ]
    decision = RuleRouter(rules, PROFILES).route("my order", EMPTY)
    assert (decision.profile, decision.confidence, decision.model_hint) == (
        "chitchat",
        1.0,
        "small",
    )
    assert decision.reason == "matched keyword 'order'"


# --- embedding router -----------------------------------------------------------------------

VECTORS = {
    "hi": (1.0, 0.0),
    "hello": (0.9, 0.1),
    "hey": (2.0, 0.1),  # length must not matter
    "price?": (0.0, 1.0),
    "cost?": (0.1, 0.9),
    "yo": (1.0, 0.05),
    "between": (1.0, 1.0),
    "zero": (0.0, 0.0),
}
QUERIES = {"chitchat": ["hi", "hello", "hey"], "lookup": ["price?", "cost?"]}


class FakeEncoder:
    def encode(self, sentences: list[str]) -> list[tuple[float, float]]:
        return [VECTORS[s] for s in sentences]


def embedding_router(**kwargs: Any) -> EmbeddingRouter:
    return EmbeddingRouter(QUERIES, PROFILES, encoder=FakeEncoder(), **kwargs)


def test_embedding_router_picks_the_nearest_profile() -> None:
    decision = embedding_router().route("yo", EMPTY)
    assert decision.profile == "chitchat"
    assert decision.confidence > 0.95
    assert "3 of 3 nearest" in decision.reason


def test_embedding_router_is_unsure_between_profiles() -> None:
    assert embedding_router().route("between", EMPTY).confidence < 0.6


def test_embedding_router_handles_a_zero_vector_and_large_k() -> None:
    assert embedding_router().route("zero", EMPTY).confidence == 0.0
    assert embedding_router(neighbors=50).route("yo", EMPTY).profile == "chitchat"


def test_embedding_router_ignores_example_order() -> None:
    backwards = {p: list(reversed(t)) for p, t in reversed(QUERIES.items())}
    other = EmbeddingRouter(backwards, PROFILES, encoder=FakeEncoder())
    for query in VECTORS:
        assert other.route(query, EMPTY) == embedding_router().route(query, EMPTY)


def test_embedding_router_needs_examples() -> None:
    with pytest.raises(ValueError, match="example"):
        EmbeddingRouter({"chitchat": []}, PROFILES, encoder=FakeEncoder())


# --- zero-shot router -------------------------------------------------------------------------


def test_zeroshot_router_picks_the_best_description_and_warms_up() -> None:
    calls: list[str] = []

    def classify(query: str, labels: Sequence[str]) -> dict[str, float]:
        calls.append(query)
        return {label: 0.9 if "facts" in label else 0.1 for label in labels}

    router = ZeroShotRouter(PROFILES, classifier=classify)
    assert calls == ["warm-up"]
    decision = router.route("What is the price?", EMPTY)
    assert (decision.profile, decision.confidence) == ("lookup", 0.9)


def test_zeroshot_router_rejects_unusable_profiles() -> None:
    with pytest.raises(ValueError, match="at least one"):
        ZeroShotRouter({}, classifier=lambda q, ls: {})
    same = {"a": ProfileConfig(description="x"), "b": ProfileConfig(description="x")}
    with pytest.raises(ValueError, match="different"):
        ZeroShotRouter(same, classifier=lambda q, ls: {})


# --- missing extras and the factory ---------------------------------------------------------


@pytest.mark.parametrize(
    ("load", "extra"),
    [
        (embedding_module.load_encoder, "embed"),
        (zeroshot_module.load_classifier, "route"),
    ],
)
def test_missing_extra_names_the_install_command(
    load: Any, extra: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_module(name: str) -> Any:
        raise ImportError(name)

    monkeypatch.setattr(importlib, "import_module", no_module)
    with pytest.raises(MissingExtraError, match=rf"contextanvil\[{extra}\]"):
        load("some/model")


def test_build_router(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embedding_module, "load_encoder", lambda name: FakeEncoder())
    monkeypatch.setattr(
        zeroshot_module, "load_classifier", lambda name: lambda q, ls: dict.fromkeys(ls, 0.5)
    )
    assert isinstance(build_router(RoutingConfig()), NoopRouter)
    rules = (RuleConfig(profile="lookup", keywords=("x",)),)
    for name, cls in (
        ("rules", RuleRouter),
        ("embedding", EmbeddingRouter),
        ("zeroshot", ZeroShotRouter),
    ):
        config = RoutingConfig(
            router=name,  # type: ignore[arg-type]
            profiles=PROFILES,
            rules=rules,
            examples={p: tuple(t) for p, t in QUERIES.items()},
        )
        assert isinstance(build_router(config), cls)


# --- config ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("routing", "message"),
    [
        ({"router": "magic"}, "router"),
        ({"router": "rules"}, "rules"),
        ({"router": "embedding"}, "examples"),
        ({"router": "zeroshot"}, "profiles"),
        ({"profiles": {"default": {}}}, "default"),
        ({"profiles": {"a": {"budget_scale": 1.5}}}, "budget_scale"),
        ({"profiles": {"a": {"budget_scale": 0}}}, "budget_scale"),
        ({"profiles": {"a": {"sections_enabled": {"dogs": False}}}}, "dogs"),
        ({"rules": [{"profile": "nope", "keywords": ["x"]}]}, "nope"),
        ({"rules": [{"profile": "default"}]}, "keyword or pattern"),
        ({"rules": [{"profile": "default", "keywords": [" "]}]}, "blank"),
        ({"rules": [{"profile": "default", "patterns": ["("]}]}, "invalid pattern"),
        ({"examples": {"nope": ["x"]}}, "nope"),
        ({"examples_file": "/does/not/exist.yaml"}, "cannot read"),
        ({"min_confidence": 2}, "min_confidence"),
        ({"timeout_ms": 0}, "timeout_ms"),
    ],
)
def test_bad_routing_config(routing: dict[str, Any], message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        AssemblerConfig.from_dict({"routing": routing})


def test_examples_file_is_merged_into_the_config_and_its_hash(tmp_path: Path) -> None:
    path = tmp_path / "examples.yaml"
    path.write_text("chitchat: [hi, hello]\n", encoding="utf-8")
    routing = {
        "router": "embedding",
        "profiles": {"chitchat": {}},
        "examples": {"chitchat": ["hey"]},
        "examples_file": str(path),
    }
    config = AssemblerConfig.from_dict({"routing": routing})
    assert config.routing.examples == {"chitchat": ("hey", "hi", "hello")}
    assert config.routing.examples_file is None

    path.write_text("chitchat: [hi, goodbye]\n", encoding="utf-8")
    changed = AssemblerConfig.from_dict({"routing": routing})
    assert changed.config_hash() != config.config_hash()


@pytest.mark.parametrize("text", ["- a list\n", "chitchat: not a list\n", "a: [\n"])
def test_bad_examples_file(tmp_path: Path, text: str) -> None:
    path = tmp_path / "examples.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match="examples_file"):
        AssemblerConfig.from_dict({"routing": {"examples_file": str(path)}})


# --- applying a route -------------------------------------------------------------------------


def test_default_is_noop_and_leaves_no_trace_in_timings() -> None:
    result = build(None)
    assert result.route.profile == "default"
    assert result.report.route == result.route
    assert result.report.budget_effective == result.report.budget_available
    assert "route" not in [t.stage for t in result.report.timings]


def test_rules_from_config_end_to_end() -> None:
    routing = {
        "router": "rules",
        "profiles": {"lookup": {"sections_enabled": {"tools": False}, "model_hint": "small"}},
        "rules": [{"profile": "lookup", "keywords": ["refund"]}],
    }
    result = build(None, config={"routing": routing})
    assert result.route.profile == "lookup" and result.tools == []
    assert [t.stage for t in result.report.timings][:3] == ["normalize", "count", "route"]
    assert "Route: lookup" in result.report.summary()
    assert "model hint small" in result.report.summary()
    assert Report.model_validate_json(result.report.to_json()) == result.report


def test_disabled_sections_are_dropped_except_pinned_items() -> None:
    pinned = Item(id="must", section=Section.DOCS, content="Always include this.", pinned=True)
    decision = RouteDecision(
        profile="chitchat", sections_enabled={Section.DOCS: False, Section.SYSTEM: False}
    )
    result = build(FixedRouter(decision), docs=[pinned, *DOCS])
    by_id = {d.item_id: d for d in result.report.decisions}
    assert by_id["must"].decision is VariantKind.FULL
    assert by_id["refunds"].decision is VariantKind.DROPPED
    assert by_id["refunds"].reason == "disabled by route 'chitchat'"
    assert result.messages[0] == {"role": "system", "content": SYSTEM}


def test_disabled_history_drops_tool_call_groups_unless_one_is_pinned() -> None:
    decision = RouteDecision(profile="p", sections_enabled={Section.HISTORY: False})
    assert [m["role"] for m in build(FixedRouter(decision), docs=None).messages] == [
        "system",
        "user",
    ]
    call = Item(section=Section.HISTORY, content=HISTORY[3], role="assistant", pinned=True)
    history = [*HISTORY[:3], call, *HISTORY[4:]]
    roles = [m["role"] for m in build(FixedRouter(decision), docs=None, history=history).messages]
    assert roles == ["system", "assistant", "tool", "user"]


def test_disabled_section_is_never_scored() -> None:
    class Spy:
        seen: set[str] = set()  # noqa: RUF012

        def route(self, query: str, inventory: Inventory) -> RouteDecision:
            return RouteDecision(profile="p", sections_enabled={Section.TOOLS: False})

    asm = Assembler("gpt-4o-mini", Budget(total=5000), router=Spy())
    original = asm.scorer.score_as

    def spying(section: Section, query: str, items: Any) -> Any:
        Spy.seen.add(section.value)
        return original(section, query, items)

    asm.scorer.score_as = spying  # type: ignore[method-assign]
    asm.build(query=QUERY, docs=DOCS, tools=TOOLS)
    assert "docs" in Spy.seen and "tools" not in Spy.seen


def test_limits_only_get_tighter() -> None:
    budget = Budget(total=3000, sections={Section.TOOLS: SectionLimit(max=100)})
    wider = RouteDecision(
        profile="p",
        section_limits={
            Section.TOOLS: SectionLimit(max=4000),
            Section.DOCS: SectionLimit(min=50, max=60),
        },
    )
    result = build(FixedRouter(wider), budget=budget)
    sections = result.report.per_section
    assert sections[Section.TOOLS].max == 100
    assert sections[Section.DOCS].max == 60 and sections[Section.DOCS].after <= 60


def test_route_maximum_wins_over_configured_minimum() -> None:
    budget = Budget(total=3000, sections={Section.DOCS: SectionLimit(min=200)})
    decision = RouteDecision(profile="p", section_limits={Section.DOCS: SectionLimit(max=120)})
    result = build(FixedRouter(decision), budget=budget)
    stats = result.report.per_section[Section.DOCS]
    assert (stats.min, stats.max) == (120, 120)
    assert stats.after <= 120 and routed(result)


def test_disabling_a_section_cancels_its_minimum() -> None:
    budget = Budget(total=3000, sections={Section.DOCS: SectionLimit(min=200)})
    decision = RouteDecision(profile="p", sections_enabled={Section.DOCS: False}, budget_scale=0.2)
    result = build(FixedRouter(decision), budget=budget)
    assert result.report.per_section[Section.DOCS].after == 0 and routed(result)
    assert not result.report.warnings


def test_budget_scale_lowers_the_limit() -> None:
    result = build(FixedRouter(RouteDecision(profile="p", budget_scale=0.25)), total=1000)
    assert result.report.budget_available == 1000
    assert result.report.budget_effective == 250
    assert result.total_tokens <= 250 and routed(result)


# --- routing never breaks a build -----------------------------------------------------------


def assert_fell_back(result: AssemblyResult, reason: str, **kwargs: Any) -> None:
    """The output is what a build without routing gives, plus one warning."""
    plain = build(None, **kwargs)
    assert result.messages == plain.messages and result.tools == plain.tools
    assert result.route.profile == "default"
    warnings = [w for w in result.report.warnings if w not in plain.report.warnings]
    assert any("Routing used the default profile" in w and reason in w for w in warnings)


def test_low_confidence_falls_back() -> None:
    decision = RouteDecision(profile="p", confidence=0.59, budget_scale=0.1)
    assert_fell_back(build(FixedRouter(decision)), "0.59")
    assert routed(build(FixedRouter(RouteDecision(profile="p", confidence=0.6))))


def test_exception_falls_back() -> None:
    class Broken:
        def route(self, query: str, inventory: Inventory) -> RouteDecision:
            raise RuntimeError("model crashed")

    assert_fell_back(build(Broken()), "model crashed")


def test_wrong_return_type_falls_back() -> None:
    assert_fell_back(build(FixedRouter({"profile": "p"})), "expected a RouteDecision")


def test_timeout_falls_back() -> None:
    release = threading.Event()

    class Slow:
        def route(self, query: str, inventory: Inventory) -> RouteDecision:
            release.wait(30)
            return RouteDecision(profile="p")

    try:
        result = build(Slow(), config={"routing": {"timeout_ms": 20}})
    finally:
        release.set()
    assert_fell_back(result, "within 20 ms")


def test_a_failing_rule_router_is_caught_too() -> None:
    class BrokenRules(RuleRouter):
        def route(self, query: str, inventory: Inventory) -> RouteDecision:
            raise ValueError("bad rule")

    decision, warnings = run_router(BrokenRules([], {}), "q", EMPTY, RoutingConfig())
    assert decision.profile == "default" and "bad rule" in warnings[0]


def test_pinned_items_that_do_not_fit_the_scaled_budget_fall_back() -> None:
    tiny = RouteDecision(profile="tiny", budget_scale=0.001)
    assert_fell_back(build(FixedRouter(tiny)), "'tiny' does not fit")


def test_minimum_that_does_not_fit_the_scaled_budget_falls_back() -> None:
    budget = Budget(total=900, sections={Section.DOCS: SectionLimit(min=150)})
    decision = RouteDecision(profile="small", budget_scale=0.2)
    assert_fell_back(build(FixedRouter(decision), budget=budget), "docs minimum", budget=budget)


def test_route_maximum_below_a_pinned_item_falls_back() -> None:
    pinned = [Item(id="must", section=Section.DOCS, content="word " * 50, pinned=True)]
    decision = RouteDecision(profile="p", section_limits={Section.DOCS: SectionLimit(max=10)})
    assert_fell_back(build(FixedRouter(decision), docs=pinned), "does not fit", docs=pinned)


def test_still_infeasible_without_routing_raises() -> None:
    with pytest.raises(BudgetInfeasibleError):
        build(FixedRouter(RouteDecision(profile="p", budget_scale=0.5)), total=20)


def test_router_sees_counts_but_no_content() -> None:
    seen: list[Inventory] = []

    class Spy:
        def route(self, query: str, inventory: Inventory) -> RouteDecision:
            seen.append(inventory)
            return RouteDecision(profile="p")

    result = build(Spy())
    docs = seen[0].sections[Section.DOCS]
    assert docs.items == len(DOCS)
    assert docs.tokens == result.report.per_section[Section.DOCS].before
    assert seen[0].budget_available == 20_000


def test_core_does_not_import_model_libraries() -> None:
    # The routers import these lazily, so `import contextanvil` works without extras.
    source = Path(embedding_module.__file__).read_text(encoding="utf-8")
    source += Path(zeroshot_module.__file__).read_text(encoding="utf-8")
    assert all(
        f"import {name}" not in source and f"from {name}" not in source
        for name in ("torch", "transformers", "sentence_transformers")
    )


def test_routing_example_shows_four_profiles(capsys: pytest.CaptureFixture[str]) -> None:
    example = runpy.run_path(str(EXAMPLES / "05_routing.py"))
    example["main"]()
    lines = capsys.readouterr().out.splitlines()
    profiles = [line.split()[1] for line in lines if line.startswith("  profile ")]
    assert profiles == ["chitchat", "lookup", "action", "default"]
