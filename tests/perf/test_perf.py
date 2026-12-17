"""Performance targets (PLAN §6.3), measured with pytest-benchmark.

Targets are for a laptop CPU. Shared CI machines are slower and noisier, so the limits are
multiplied by ``CONTEXTANVIL_PERF_FACTOR`` (default 1; CI sets 3).
"""

from __future__ import annotations

import os
import random
from typing import Any

from pytest_benchmark.fixture import BenchmarkFixture

from contextanvil import Assembler, Budget, Inventory, Section
from contextanvil.allocator import AllocOption, AllocUnit, allocate_greedy
from contextanvil.config import ProfileConfig, RoutingConfig, RuleConfig
from contextanvil.routing import RuleRouter, run_router
from contextanvil.types import VariantKind

FACTOR = float(os.environ.get("CONTEXTANVIL_PERF_FACTOR", "1"))
WORDS = [
    "order",
    "refund",
    "shipping",
    "account",
    "password",
    "invoice",
    "delivery",
    "address",
    "payment",
    "card",
    "tracking",
    "return",
    "exchange",
    "warranty",
    "discount",
    "coupon",
    "subscription",
    "cancel",
    "upgrade",
]


def _median_seconds(benchmark: BenchmarkFixture) -> float:
    stats: Any = benchmark.stats
    return float(stats.stats.median)


def _units(count: int) -> list[AllocUnit]:
    rng = random.Random(7)
    units: list[AllocUnit] = []
    for i in range(count):
        score = rng.random()
        full = rng.randint(20, 600)
        options = (
            AllocOption(VariantKind.FULL, full, score),
            AllocOption(VariantKind.TRUNCATED, full // 2, score * 0.6),
            AllocOption(VariantKind.TRUNCATED, full // 4, score * 0.35),
            AllocOption(VariantKind.DROPPED, 0, 0.0),
        )
        section = rng.choice([Section.DOCS, Section.TOOLS, Section.HISTORY])
        units.append(AllocUnit(f"u{i:03d}", section, score, False, options))
    return units


def test_allocate_200_units_under_5ms(benchmark: BenchmarkFixture) -> None:
    units = _units(200)
    result = benchmark(allocate_greedy, units, 8000)
    assert result.tokens <= 8000
    assert _median_seconds(benchmark) < 0.005 * FACTOR


def _text(rng: random.Random, words: int) -> str:
    return " ".join(rng.choice(WORDS) for _ in range(words))


def test_build_50_docs_80_tools_40_messages_under_30ms(benchmark: BenchmarkFixture) -> None:
    rng = random.Random(11)
    docs = [{"id": f"doc{i}", "text": _text(rng, 150)} for i in range(50)]
    tools = [
        {
            "type": "function",
            "function": {
                "name": f"tool_{i}_{rng.choice(WORDS)}",
                "description": _text(rng, 25),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "description": _text(rng, 10)},
                        "mode": {"type": "string", "enum": WORDS},
                    },
                    "required": ["id"],
                },
            },
        }
        for i in range(80)
    ]
    history: list[dict[str, Any]] = [
        {"role": "user" if i % 2 == 0 else "assistant", "content": _text(rng, 30)}
        for i in range(40)
    ]
    asm = Assembler(model="gpt-4o-mini", budget=Budget(total=8000, reserve_output=1000))

    def run() -> Any:
        return asm.build(
            query="Where is my refund for the cancelled order?",
            system="You are a support agent.",
            history=history,
            docs=docs,
            tools=tools,
        )

    result = benchmark(run)
    assert result.total_tokens <= 7000
    assert _median_seconds(benchmark) < 0.030 * FACTOR


def test_rule_routing_under_5ms(benchmark: BenchmarkFixture) -> None:
    profiles = {f"p{i}": ProfileConfig() for i in range(20)}
    rules = [
        RuleConfig(profile=name, keywords=tuple(f"{word}{name}" for word in WORDS))
        for name in profiles
    ]
    router = RuleRouter(rules, profiles)  # 380 keywords, none of which match: the worst case
    query = _text(random.Random(3), 200)
    inventory = Inventory(sections={}, budget_available=8000)
    decision, warnings = benchmark(run_router, router, query, inventory, RoutingConfig())
    assert decision.profile == "default" and not warnings
    assert _median_seconds(benchmark) < 0.005 * FACTOR
