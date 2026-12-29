"""Store what the playground needs for the examples, so that the website works without a server.

    uv run --group demo python -m demo.api.export_examples           # writes demo/web/examples/
    uv run --group demo python -m demo.api.export_examples --check   # only compares

Each example gets one compressed file: the example itself, its stored answers, the reports for
every position of the budget slider with every combination of options, and the shortened texts.
Nothing here calls a model that costs money. The reranker is needed, a free download the first time.
"""

from __future__ import annotations

import argparse
import gzip
import itertools
import json
from collections.abc import Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from contextanvil import AssemblyResult, ItemDecision, Report, StageTiming, VariantKind
from demo.api.answers import ANSWERS_FILE, Answers
from demo.api.engine import Engine, load_demo_reranker
from demo.api.main import summarize_scenario
from demo.api.scenarios import load_scenarios
from demo.api.schemas import Scenario, Toggles, Tool
from demo.api.settings import Settings
from demo.api.sweep import sweep

EXAMPLES_DIR = Path(__file__).parents[1] / "web" / "examples"
SWITCHES = ("reranker", "tool_retrieval", "compression", "history_summary")
CHECKED_BUDGETS = (1000, 1500, 2000, 5000, 12_000)


def combinations() -> list[Toggles]:
    """Every combination of options that can make a difference: no shortening, no summary."""
    return [
        Toggles.model_validate({**dict(zip(SWITCHES, on, strict=True)), "ordering": ordering})
        for on in itertools.product((False, True), repeat=len(SWITCHES))
        for ordering in ("cache_friendly", "relevance")
        if on[2] or not on[3]
    ]


def name_of(toggles: Toggles) -> str:
    """The name of a combination. ``storedName`` in ``demo/web/lib/api.ts`` follows the same rule.

    Example:
        >>> name_of(Toggles())
        'tool_retrieval-compression-cache_friendly'
    """
    return "-".join([*(s for s in SWITCHES if getattr(toggles, s)), toggles.ordering])


def text_key(decision: ItemDecision) -> str:
    """The name of a shortened text. The size tells the versions of one item apart."""
    return f"{decision.section}/{decision.item_id}/{decision.tokens_final}"


def short_texts(result: AssemblyResult) -> Iterator[tuple[str, Any]]:
    """The shortened items of a prompt, as they stand in it. A tool is a dict, the rest is text."""
    texts = [str(m["content"]) for m in result.messages]
    for d in result.report.decisions:
        if d.decision in (VariantKind.FULL, VariantKind.DROPPED):
            continue
        if d.section == "tools":
            tool = next(t for t in result.tools if t["function"]["name"] == d.item_id)
            yield text_key(d), Tool.model_validate(tool).model_dump(mode="json")
        elif d.section == "docs":
            start = f'<document id="{d.item_id}">\n'
            message = next(t for t in texts if start in t)
            yield text_key(d), message.split(start, 1)[1].split("\n</document>", 1)[0]
        else:
            yield text_key(d), next(t for t in texts if t.startswith("Summary of "))


def export(engine: Engine, scenario: Scenario, answers: Answers) -> dict[str, Any]:
    """Everything the website shows about one example."""
    texts: dict[str, Any] = {}

    def build(budget: int, toggles: Toggles) -> Report:
        result = engine.assemble(scenario, budget, toggles)
        for key, text in short_texts(result):
            if texts.setdefault(key, text) != text:
                raise ValueError(f"two different texts for {key}")
        if result.report.warnings:
            raise ValueError(f"{scenario.id}: {result.report.warnings}")
        times = [StageTiming(stage=t.stage, ms=round(t.ms, 2)) for t in result.report.timings]
        return result.report.model_copy(update={"timings": times})

    sweeps: dict[str, Any] = {}
    for toggles in combinations():
        engine.assemble(scenario, 2000, toggles)  # the first build is slower than all others
        swept = sweep(lambda budget, toggles=toggles: build(budget, toggles))
        sweeps[name_of(toggles)] = swept.model_dump(mode="json")
    return {
        "summary": summarize_scenario(engine, scenario).model_dump(mode="json"),
        "scenario": scenario.model_dump(mode="json"),
        "answers": [a.model_dump(mode="json") for a in answers.all(scenario.id)],
        "texts": dict(sorted(texts.items())),
        "sweeps": sweeps,
    }


def without_times(data: dict[str, Any]) -> dict[str, Any]:
    """A copy without the measured milliseconds, which differ every time."""
    copy = json.loads(json.dumps(data))
    for swept in copy["sweeps"].values():
        for build in swept["builds"]:
            del build["report"]["timings"]
    return copy


def read(path: Path) -> dict[str, Any]:
    return json.loads(gzip.decompress(path.read_bytes()))


def write(path: Path, data: dict[str, Any]) -> bool:
    """Write the file, unless only the measured times are different. Returns whether it did."""
    if path.exists() and without_times(read(path)) == without_times(data):
        return False
    path.parent.mkdir(exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    path.write_bytes(gzip.compress(text.encode(), 9, mtime=0))
    return True


def differences(
    stored: dict[str, Any], engine: Engine, scenario: Scenario, options: Iterable[Toggles]
) -> list[str]:
    """Where a stored file no longer says what the library does, tried at a few budgets.

    Scores are not compared: the reranker's last digits depend on the processor.
    """
    found: list[str] = []
    for toggles in options:
        swept = stored["sweeps"].get(name_of(toggles), {"decisions": [], "builds": []})
        builds = {b["report"]["budget_available"]: b for b in swept["builds"]}
        for budget in CHECKED_BUDGETS:
            result = engine.assemble(scenario, budget, toggles)
            places = builds.get(budget, {}).get("decisions", [])
            old = [swept["decisions"][place] for place in places]
            before = [(d["item_id"], d["decision"], d["tokens_final"]) for d in old]
            after = [(d.item_id, d.decision, d.tokens_final) for d in result.report.decisions]
            texts = dict(short_texts(result))
            if before != after or any(stored["texts"].get(k) != t for k, t in texts.items()):
                found.append(f"{scenario.id}, {name_of(toggles)}, {budget} tokens")
    return found


def run(job: tuple[str, Path, bool]) -> tuple[str, list[str]]:
    """Export or check one example. Returns what to print, and the differences."""
    scenario_id, folder, check = job
    scenarios = load_scenarios()
    scenario, path = scenarios[scenario_id], folder / f"{scenario_id}.json.gz"
    reranker = load_demo_reranker()
    if reranker is None:
        raise SystemExit("The reranker could not be loaded, and its results are part of the files.")
    engine = Engine(Settings().tokenizer_model, reranker)
    if check:
        found = differences(read(path), engine, scenario, combinations())
        return f"{path.name}: {len(found)} differences", found
    changed = write(path, export(engine, scenario, Answers.load(ANSWERS_FILE, scenarios)))
    kilobytes = path.stat().st_size // 1024
    return f"{path.name}: {'written' if changed else 'unchanged'}, {kilobytes} KB", []


def main() -> None:
    parser = argparse.ArgumentParser(description="Store the examples for the website.")
    parser.add_argument("folder", nargs="?", type=Path, default=EXAMPLES_DIR)
    parser.add_argument("--check", action="store_true", help="compare, and write nothing")
    args = parser.parse_args()
    jobs = [(scenario_id, args.folder, args.check) for scenario_id in load_scenarios()]
    with ProcessPoolExecutor(len(jobs)) as pool:
        results = list(pool.map(run, jobs))
    for message, _ in results:
        print(message)
    found = [line for _, lines in results for line in lines]
    if found:
        raise SystemExit("Out of date, run demo.api.export_examples again:\n" + "\n".join(found))


if __name__ == "__main__":
    main()
