"""Measure how much time each feature adds to a build (PLAN §10, Milestone 5). Free: no paid model.

    uv run --group bench python -m benchmarks.latency [--gpu] [--only NAME ...]

Prints the table in ``docs/benchmarks.md``. Every row is one build of the same request: 50
documents (HotpotQA), 80 tools (BFCL), 40 chat messages and an 8,000-token budget.

* **new texts**: nothing is cached yet, but the model is loaded.
* **known texts**: a new question about the same documents, tools and chat. With ``cache: disk``
  this is measured after a restart, when only the files on disk are left.

Runs on the CPU, like most servers, unless ``--gpu`` is given.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import contextanvil.tokenizers.base as tokenizer_base
from benchmarks.config import BenchConfig
from benchmarks.routing import EXAMPLES
from benchmarks.runner import load_samples
from contextanvil import Assembler, AssemblerConfig, AssemblyResult, Budget, cache
from contextanvil.scorers import lexical

SMOKE = Path(__file__).parent / "configs" / "smoke.yaml"
NO_LIMIT_S = 600.0
"""Time limits are switched off, to see how long the work really takes."""
ROUNDS = 3

EMBEDDING = {"docs": "embedding", "tools": "embedding", "history": "embedding"}
PROFILES = {
    "tools": {"description": "a request to do something with a tool"},
    "docs": {"description": "a question about a document"},
}
FEATURES: dict[str, dict[str, Any]] = {
    "default": {},
    "routing: rules": {
        "routing": {"router": "rules", "rules": [{"profile": "docs", "keywords": ["who"]}]}
    },
    "routing: embedding": {"routing": {"router": "embedding"}},
    "routing: zeroshot": {"routing": {"router": "zeroshot"}},
    "scoring: embedding": {"scoring": EMBEDDING},
    "scoring: embedding, cache: disk": {"scoring": EMBEDDING, "cache": {"backend": "disk"}},
    "scoring.docs: reranker": {"scoring": {"docs": "reranker"}},
    "compression.docs: llmlingua": {"compression": {"docs": "llmlingua"}},
}


def request() -> tuple[list[str], dict[str, Any]]:
    """Several questions, and the context they share."""
    samples = load_samples(BenchConfig.from_yaml(SMOKE), False)
    docs = {d["text"]: d for s in samples["doc_qa"] for d in s.docs}
    tools = {repr(t): t for s in samples["tool_selection"] for t in s.tools}
    names: set[str] = set()
    distinct: list[dict[str, Any]] = []
    for tool in tools.values():
        name = str(tool["function"]["name"])
        if name not in names:
            names.add(name)
            distinct.append(tool)
    history = max((s.history for s in samples["long_conversation"]), key=len)
    context = {
        "system": "You are a helpful assistant.",
        "docs": list(docs.values())[:50],
        "tools": distinct[:80],
        "history": list(history)[:40],
    }
    counts = [len(context[k]) for k in ("docs", "tools", "history")]
    if counts != [50, 80, 40]:
        raise ValueError(f"not enough data for the request: {counts}")
    return list(dict.fromkeys(s.query for s in samples["doc_qa"])), context


def feature_config(settings: dict[str, Any], folder: Path) -> AssemblerConfig:
    data: dict[str, Any] = {k: dict(v) for k, v in settings.items()}
    data["scorer_timeout_s"] = NO_LIMIT_S
    data["compression"] = {"lingua_timeout_s": NO_LIMIT_S, **data.get("compression", {})}
    if "routing" in data:
        data["routing"] |= {"profiles": PROFILES, "timeout_ms": NO_LIMIT_S * 1e3}
        if data["routing"]["router"] == "embedding":
            data["routing"]["examples"] = {
                "tools": EXAMPLES["tools"][:10],
                "docs": EXAMPLES["docs"][:10],
            }
    if "cache" in data:
        data["cache"]["dir"] = str(folder)
    return AssemblerConfig.from_dict(data)


def forget() -> None:
    """What a restart of the program would forget, except the loaded models."""
    cache.build_cache(AssemblerConfig().cache).clear()  # type: ignore[union-attr]
    tokenizer_base._DEFAULT_CACHE.clear()
    lexical._word_counts.cache_clear()


def timed(work: Callable[[], AssemblyResult]) -> float:
    start = time.perf_counter()
    result = work()
    elapsed = (time.perf_counter() - start) * 1e3
    problems = [w for w in result.report.warnings if "failed" in w or "could not" in w]
    if problems:  # a fallback is fast, and would look like a good result
        raise RuntimeError(f"the feature did not run: {problems}")
    return elapsed


def measure(settings: dict[str, Any]) -> tuple[float, float, float]:
    """Seconds to create the assembler, then milliseconds with new texts and with known ones."""
    questions, context = request()
    fresh: list[float] = []
    again: list[float] = []
    with tempfile.TemporaryDirectory() as name:

        def create(i: int) -> Assembler:
            config = feature_config(settings, Path(name) / str(i))
            return Assembler("gpt-4o-mini", Budget(total=8000), config)

        start = time.perf_counter()
        create(0)
        loading = time.perf_counter() - start
        for i in range(ROUNDS):
            forget()
            asm = create(i + 1)
            fresh.append(timed(lambda asm=asm: asm.build(questions[0], **context)))
            if "cache" in settings:  # "again" then means: after a restart
                forget()
                asm = create(i + 1)
                again.append(timed(lambda asm=asm: asm.build(questions[1], **context)))
                continue
            again += [timed(lambda q=q, asm=asm: asm.build(q, **context)) for q in questions[1:6]]
    return loading, statistics.median(fresh), statistics.median(again)


def measure_in_new_process(name: str, gpu: bool) -> tuple[float, float, float]:
    """A new process for every row, because models stay loaded for as long as a program runs."""
    command = [sys.executable, "-m", "benchmarks.latency", "--row", name] + ["--gpu"] * gpu
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    if done.returncode:
        raise RuntimeError(f"measuring {name!r} failed:\n{done.stderr[-2000:]}")
    loading, fresh, again = json.loads(done.stdout.splitlines()[-1])
    return loading, fresh, again


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m benchmarks.latency")
    parser.add_argument("--gpu", action="store_true", help="let models use the GPU")
    parser.add_argument("--only", nargs="*", choices=list(FEATURES), help="measure only these")
    parser.add_argument("--row", choices=list(FEATURES), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.row:
        if not args.gpu:
            os.environ["CUDA_VISIBLE_DEVICES"] = ""  # read when PyTorch is imported, later on
        print(json.dumps(measure(FEATURES[args.row])))
        return 0
    print(f"{platform.system()} {platform.machine()}, Python {platform.python_version()}, ", end="")
    print(f"{os.cpu_count()} threads, {'GPU allowed' if args.gpu else 'CPU only'}\n")
    print("| Setting | Load once (s) | New texts (ms) | Added | Known texts (ms) | Added |")
    print("|---|---|---|---|---|---|")
    base = measure_in_new_process("default", args.gpu)
    for name in dict.fromkeys(["default", *(args.only or FEATURES)]):
        row = base if name == "default" else measure_in_new_process(name, args.gpu)
        added = ["", ""] if row is base else [f"{round(row[i] - base[i]):+,}" for i in (1, 2)]
        cells = [f"{row[0]:.1f}", f"{row[1]:,.0f}", added[0], f"{row[2]:,.0f}", added[1]]
        print(f"| `{name}` | " + " | ".join(cells) + " |", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
