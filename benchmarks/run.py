"""Run a benchmark.

    uv run --group bench python -m benchmarks.run --config benchmarks/configs/smoke.yaml \\
        [--smoke] [--fake-llm] [--yes] [--output-dir DIR]

* ``--fake-llm``: the offline stand-in model; free, no network, results go to ``_fake/``.
* ``--smoke``: at most 20 samples per suite and the first two budgets.
* ``--yes``: skip the cost confirmation (a real run otherwise asks before calling the model).

With a real model, API keys come from the environment (e.g. ``OPENAI_API_KEY`` in ``.env``).
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from benchmarks.config import BenchConfig
from benchmarks.llm import FAKE_MODEL, LLM, FakeLLM, LiteLLMBackend
from benchmarks.llm_cache import CachedLLM, LLMCache
from benchmarks.models import Summaries, fake_models, real_models
from benchmarks.results import timestamp, write_latest, write_parquet
from benchmarks.routing import make_encoder
from benchmarks.runner import estimate, load_samples, make_jobs, print_progress, run_jobs
from benchmarks.strategies import make_strategy
from contextanvil.routing.embedding import Encoder


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m benchmarks.run", description=__doc__)
    parser.add_argument("--config", required=True, help="path to a YAML config")
    parser.add_argument("--smoke", action="store_true", help="20 samples per suite, 2 budgets")
    parser.add_argument("--fake-llm", action="store_true", help="offline fake model, no cost")
    parser.add_argument("--yes", action="store_true", help="do not ask before paid calls")
    parser.add_argument("--output-dir", help="where results go (default from the config)")
    return parser.parse_args(argv)


def load_dotenv(path: Path = Path(".env")) -> None:
    """Read ``KEY=value`` lines into the environment, without overriding what is set."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def confirm(prompt: str) -> bool:
    try:
        return input(prompt).strip().lower() in {"y", "yes"}
    except EOFError:  # no terminal to ask: treat as "no"
        return False


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    config = BenchConfig.from_yaml(args.config)
    if args.smoke:
        config = config.smoked()
    fake = bool(args.fake_llm)
    if fake:  # a sentence-transformers model would need a download
        config = config.model_copy(update={"router_encoder": "hashing"})
    output_dir = Path(args.output_dir or config.output_dir)
    if fake and not args.output_dir:
        output_dir = output_dir / "_fake"
    model = FAKE_MODEL if fake else config.answer_model

    encoders: list[Encoder] = []

    def encoder_factory() -> Encoder:
        if not encoders:
            encoders.append(make_encoder(config.router_encoder, config.embedding_model))
        return encoders[0]

    cache: LLMCache | None = None
    llm: LLM = FakeLLM()
    summaries: Summaries | None = None
    if fake:
        models = fake_models()
    else:
        load_dotenv()
        cache = LLMCache(config.cache_dir)
        summaries = Summaries(config.answer_model, config.seed, cache.get)
        models = real_models(encoder_factory, summaries)

    strategies = [
        make_strategy(
            name,
            config.assembler_model,
            config.max_tokens,
            encoder_factory,
            config.router_min_confidence,
            models,
        )
        for name in config.strategies
    ]
    samples = load_samples(config, args.smoke)
    jobs = {suite: make_jobs(s, strategies, config.budgets) for suite, s in samples.items()}
    total = sum(len(j) for j in jobs.values())
    print(f"{total:,} jobs: {', '.join(f'{s} {len(j):,}' for s, j in jobs.items())}")

    if cache is not None and summaries is not None:
        planned = estimate(config, [job for j in jobs.values() for job in j], cache.__contains__)
        planned = replace(planned, summaries=summaries.planned)
        print(planned.describe(model))
        if planned.paid_calls and not args.yes and not confirm("Start the paid calls? [y/N] "):
            print("Cancelled; nothing was sent.")
            cache.close()
            return 1
        # The paid model exists only from here on, after the user has agreed.
        llm = summaries.llm = CachedLLM(LiteLLMBackend(), cache)

    created = timestamp()
    files: dict[str, Path] = {}
    all_rows: list[dict[str, object]] = []
    try:
        for suite, suite_jobs in jobs.items():
            print(f"{suite}:")
            rows = run_jobs(config, suite_jobs, llm, model, print_progress)
            files[suite] = output_dir / suite / f"{created}.parquet"
            write_parquet(rows, files[suite])
            all_rows.extend(rows)
    finally:
        if cache is not None:
            cache.close()
    summary_cost = summaries.cost_usd if summaries is not None else 0.0
    latest = write_latest(
        output_dir, config, model, fake, files, all_rows, created, summary_cost_usd=summary_cost
    )
    if summaries is not None and (summaries.calls or summaries.failed):
        print(f"Summaries: {summaries.calls:,} new calls, ${summary_cost:.4f}", end="")
        print(f", {summaries.failed:,} failed" if summaries.failed else "")
    errors = sum(r["error"] is not None for r in all_rows)
    failed = f" ({errors} failed calls, see the 'error' column)" if errors else ""
    print(f"Wrote {latest}{failed}")
    if fake:
        print("Fake-model results test the harness only; do not publish them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
