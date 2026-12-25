"""Ask the model once for every scenario, strategy and budget step, and store the answers.

    uv run --group demo --group bench python -m demo.api.precompute              # costs money
    uv run --group demo --group bench python -m demo.api.precompute --fake-llm   # free, offline

The first form shows what it will cost and asks before it sends anything. Replies are kept in
the benchmark's cache, so running it again is free. ``--fake-llm`` writes placeholders: a made-up
answer that is right exactly when the needed information is in the prompt.
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from benchmarks.config import BenchConfig, SuiteConfig
from benchmarks.llm import FAKE_MODEL, LLM, FakeLLM, LiteLLMBackend
from benchmarks.llm_cache import CachedLLM, LLMCache
from benchmarks.results import write_parquet
from benchmarks.run import confirm, load_dotenv
from benchmarks.runner import Job, estimate, make_request
from benchmarks.scoring import score
from benchmarks.strategies import Assembled, Strategy, make_strategy
from benchmarks.suites.base import Sample

from demo.api.answers import ANSWERS_FILE, BUDGET_STEPS, STRATEGIES
from demo.api.engine import Engine
from demo.api.scenarios import load_scenarios, scenario_sample
from demo.api.schemas import Scenario, Toggles
from demo.api.settings import MAX_ANSWER_TOKENS, Settings


class DemoStrategy:
    """``contextanvil`` exactly as ``/assemble`` runs it with the default switches."""

    name = "contextanvil"
    budgeted = True

    def __init__(self, engine: Engine, scenarios: dict[str, Scenario]) -> None:
        self._engine, self._scenarios = engine, scenarios

    def assemble(self, sample: Sample, budget: int | None) -> Assembled:
        assert budget is not None
        result = self._engine.assemble(self._scenarios[sample.id], budget, Toggles())
        return Assembled(result.messages, result.tools, result.total_tokens, 0.0, 0, 0, 0)


def make_plan(scenarios: dict[str, Scenario], model: str) -> list[tuple[Job, int]]:
    """Every job with its budget step. ``full`` is the same request at every step."""
    engine = Engine(model, None)

    def no_encoder() -> Any:
        raise RuntimeError("the baselines use no embedding model")

    strategies: list[Strategy] = [
        DemoStrategy(engine, scenarios)
        if name == "contextanvil"
        else make_strategy(name, model, MAX_ANSWER_TOKENS, no_encoder)
        for name in STRATEGIES
    ]
    return [
        (Job(scenario_sample(scenario), strategy, step if strategy.budgeted else None), step)
        for scenario in scenarios.values()
        for strategy in strategies
        for step in BUDGET_STEPS
    ]


def answer_text(response: Any) -> str:
    """The reply as shown to visitors; a tool call looks like ``name({"argument": 1})``."""
    calls = [f"{c.name}({c.raw_arguments or json.dumps(c.arguments)})" for c in response.tool_calls]
    return "\n".join([*([response.text] if response.text else []), *calls])


def compute_rows(
    config: BenchConfig, plan: Sequence[tuple[Job, int]], llm: LLM, model: str, fake: bool
) -> list[dict[str, Any]]:
    """Ask for each distinct request once. An error stops the run; what was paid is cached."""
    known: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    for job, step in plan:
        built = job.strategy.assemble(job.sample, job.budget)
        request = make_request(config, model, built)
        key = request.cache_key()
        if key not in known:
            known[key] = llm.complete(request, job.sample)
        response = known[key]
        rows.append(
            {
                "scenario_id": job.sample.id,
                "strategy": job.strategy.name,
                "budget_step": step,
                "answer": answer_text(response),
                "correct": score(job.sample, response).correct,
                "prompt_tokens": built.prompt_tokens,
                "cost_usd": None if fake else response.cost_usd,
                "latency_ms": None if fake else response.latency_ms,
                "model": model,
                "placeholder": fake,
            }
        )
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m demo.api.precompute", description=__doc__)
    parser.add_argument("--fake-llm", action="store_true", help="write free placeholders")
    parser.add_argument("--yes", action="store_true", help="do not ask before paid calls")
    parser.add_argument("--output", type=Path, default=ANSWERS_FILE)
    args = parser.parse_args(argv)
    fake = bool(args.fake_llm)

    settings = Settings.from_env({"DEMO_MODEL": os.environ.get("DEMO_MODEL", "")})
    config = BenchConfig(
        suites=(SuiteConfig(name="mixed_intent", questions=1),),  # required, but not used here
        budgets=BUDGET_STEPS,
        strategies=STRATEGIES,
        answer_model=settings.model,
        max_tokens=MAX_ANSWER_TOKENS,
    )
    plan = make_plan(load_scenarios(), settings.tokenizer_model)
    if fake:
        rows = compute_rows(config, plan, FakeLLM(), FAKE_MODEL, fake=True)
    else:
        load_dotenv()
        cache = LLMCache(config.cache_dir)
        try:
            planned = estimate(config, [job for job, _ in plan], cache.__contains__)
            print(planned.describe(settings.model))
            if planned.paid_calls and not args.yes and not confirm("Start the paid calls? [y/N] "):
                print("Cancelled; nothing was sent.")
                return 1
            llm = CachedLLM(LiteLLMBackend(), cache)
            rows = compute_rows(config, plan, llm, settings.model, fake=False)
        finally:
            cache.close()
    write_parquet(rows, args.output)
    right = sum(r["correct"] for r in rows)
    print(f"Wrote {args.output}: {len(rows)} answers, {right} correct")
    if fake:
        print("These are placeholders, not answers of a real model.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
