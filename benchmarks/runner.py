"""Run every (sample, strategy, budget) job and collect one result row per job.

A real run has two passes. The *plan* pass builds every prompt (cheap: no model calls),
counts its tokens and checks the cache, so the cost can be estimated and confirmed before any
money is spent. The *run* pass builds each prompt again (assembly is deterministic, so it is
the same prompt), asks the model, and scores the reply. Model calls run in a small thread
pool; prompts are built one at a time on the main thread.

``full`` ignores the budget, so it runs once per sample, with ``budget=None`` in its row.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from benchmarks.config import SMOKE_MAX_SAMPLES, BenchConfig
from benchmarks.cost import Estimate, lookup_prices
from benchmarks.llm import LLM, LLMRequest, LLMResponse
from benchmarks.scoring import evidence_included, score
from benchmarks.strategies import Assembled, Strategy
from benchmarks.suites import load_suite
from benchmarks.suites.base import Sample


@dataclass(frozen=True)
class Job:
    sample: Sample
    strategy: Strategy
    budget: int | None


def load_samples(config: BenchConfig, smoke: bool) -> dict[str, list[Sample]]:
    """Samples per suite; ``smoke`` keeps the first ``SMOKE_MAX_SAMPLES`` of each."""
    samples: dict[str, list[Sample]] = {}
    for suite in config.suites:
        loaded = load_suite(suite, config.seed)
        samples[suite.name] = loaded[:SMOKE_MAX_SAMPLES] if smoke else loaded
    return samples


def make_jobs(
    samples: Sequence[Sample], strategies: Sequence[Strategy], budgets: Sequence[int]
) -> list[Job]:
    """Every sample x strategy x budget, in that nesting order (``full`` once per sample)."""
    jobs: list[Job] = []
    for sample in samples:
        for strategy in strategies:
            for budget in budgets if strategy.budgeted else [None]:
                jobs.append(Job(sample, strategy, budget))
    return jobs


def make_request(config: BenchConfig, model: str, assembled: Assembled) -> LLMRequest:
    return LLMRequest(
        model=model,
        messages=assembled.messages,
        tools=assembled.tools,
        max_tokens=config.max_tokens,
        temperature=config.temperature,
        seed=config.seed,
    )


def estimate(
    config: BenchConfig, jobs: Sequence[Job], is_cached: Callable[[str], bool]
) -> Estimate:
    """The plan pass: build every prompt and count what the uncached calls would cost."""
    cached = prompt_tokens = 0
    for job in jobs:
        assembled = job.strategy.assemble(job.sample, job.budget)
        if is_cached(make_request(config, config.answer_model, assembled).cache_key()):
            cached += 1
        else:
            prompt_tokens += assembled.prompt_tokens
    return Estimate(
        calls=len(jobs),
        cached_calls=cached,
        prompt_tokens=prompt_tokens,
        max_tokens=config.max_tokens,
        prices=lookup_prices(config.answer_model),
    )


def result_row(
    config: BenchConfig, model: str, job: Job, assembled: Assembled, response: LLMResponse
) -> dict[str, Any]:
    """One row of results. Column meanings are listed in ``benchmarks/README.md``."""
    marks = score(job.sample, response)
    call = response.tool_calls[0] if response.tool_calls else None
    return {
        "suite": job.sample.suite,
        "sample_id": job.sample.id,
        "size": job.sample.size,
        "strategy": job.strategy.name,
        "budget": job.budget,
        "model": model,
        "correct": marks.correct,
        "f1": marks.f1,
        "function_correct": marks.function_correct,
        "evidence_included": evidence_included(job.sample, assembled.messages, assembled.tools),
        "prompt_tokens": assembled.prompt_tokens,
        "api_prompt_tokens": response.prompt_tokens,
        "completion_tokens": response.completion_tokens,
        "cost_usd": response.cost_usd,
        "llm_latency_ms": response.latency_ms,
        "assemble_ms": assembled.assemble_ms,
        "items_kept": assembled.items_kept,
        "items_compressed": assembled.items_compressed,
        "items_dropped": assembled.items_dropped,
        "warnings": len(assembled.warnings),
        "true_profile": job.sample.true_profile,
        "route_profile": assembled.route_profile,
        "repaired": assembled.repaired,
        "cached": response.cached,
        "reply": response.text[:500],
        "tool_called": call.name if call is not None else None,
        "error": None,
        "seed": config.seed,
    }


def error_row(
    config: BenchConfig, model: str, job: Job, assembled: Assembled, error: BaseException
) -> dict[str, Any]:
    """A row for a call that failed after retries; reports leave it out of accuracy."""
    row = result_row(config, model, job, assembled, LLMResponse(text=""))
    row.update(correct=False, f1=None, function_correct=None, error=repr(error)[:500])
    return row


def run_jobs(
    config: BenchConfig,
    jobs: Sequence[Job],
    llm: LLM,
    model: str,
    progress: Callable[[int, int], None] | None = None,
) -> list[dict[str, Any]]:
    """The run pass. Rows come back in job order, whatever order the calls finish in."""
    rows: list[dict[str, Any] | None] = [None] * len(jobs)
    window = config.concurrency * 4  # prompts waiting in memory at once
    done = 0

    def calls() -> Iterator[tuple[int, Job, Assembled, LLMRequest]]:
        for index, job in enumerate(jobs):
            assembled = job.strategy.assemble(job.sample, job.budget)
            yield index, job, assembled, make_request(config, model, assembled)

    def finish(index: int, job: Job, assembled: Assembled, future: Future[LLMResponse]) -> None:
        nonlocal done
        try:
            rows[index] = result_row(config, model, job, assembled, future.result())
        except Exception as exc:  # one failed call must not lose the whole run
            rows[index] = error_row(config, model, job, assembled, exc)
        done += 1
        if progress is not None:
            progress(done, len(jobs))

    with ThreadPoolExecutor(max_workers=config.concurrency) as pool:
        pending: list[tuple[int, Job, Assembled, Future[LLMResponse]]] = []
        for index, job, assembled, request in calls():
            pending.append((index, job, assembled, pool.submit(llm.complete, request, job.sample)))
            if len(pending) >= window:
                finish(*pending.pop(0))
        for item in pending:
            finish(*item)
    return [r for r in rows if r is not None]


def print_progress(done: int, total: int) -> None:
    """Rewrite one terminal line every 25 jobs and at the end."""
    if done % 25 == 0 or done == total:
        sys.stderr.write(f"\r  {done:,}/{total:,} calls")
        if done == total:
            sys.stderr.write("\n")
        sys.stderr.flush()
