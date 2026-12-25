"""Charts and Markdown tables from a results folder (PLAN §7.5).

    uv run --group bench python -m benchmarks.report [--results-dir benchmarks/results]

Reads ``latest.json`` and its parquet files, then writes ``REPORT.md`` and
``charts/<suite>.svg`` + ``.png`` into the same folder:

* accuracy vs budget per suite (``full`` as a dashed reference line, since it has no budget);
* accuracy, evidence and prompt-token tables per suite, and the calls that failed;
* tokens saved at equal accuracy (contextanvil vs full);
* the ablation table, routing quality (mixed-intent suite), and the final-recount repair rate.

Chart colours are the first four slots of a validated colour-blind-safe palette, in order,
plus a marker shape per line so colour is never the only cue.
"""

from __future__ import annotations

import argparse
import importlib
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import fmean
from typing import Any

from benchmarks.results import load_latest, summarize

LINE_STYLES: Mapping[str, tuple[str, str, float, str]] = {
    "contextanvil-routed": ("#f2a600", "D", 9.0, ":"),
    "truncate": ("#f47230", "s", 8.0, "-"),
    "topk": ("#00b894", "^", 6.5, "-"),
    "contextanvil": ("#257de0", "o", 6.0, "-"),
}
"""Charted strategies: (colour, marker, marker size, line style), fixed per strategy. Drawn in
this order, so contextanvil is on top and the routed line's larger dotted diamonds still show
where the two are equal; truncate's larger squares do the same under topk."""
_LEGEND_ORDER = {"contextanvil": -4, "contextanvil-routed": -3, "topk": -2, "truncate": -1}
REFERENCE_COLOR = "#666666"
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"
GRID_COLOR = "#e6e6e6"
TITLES = {
    "tool_selection": "Tool selection",
    "doc_qa": "Document QA",
    "long_conversation": "Long conversation",
    "mixed_intent": "Mixed intent",
}
ABLATIONS = (
    "contextanvil",
    "contextanvil-relevance-order",
    "contextanvil-all-modules",
    "contextanvil-no-compression",
    "contextanvil-no-tools-retrieval",
    "contextanvil-embedding",
    "contextanvil-reranker",
    "contextanvil-llmlingua",
    "contextanvil-summary",
)


def _fmt(value: float | None, percent: bool = True) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:.0f}%" if percent else f"{value:,.0f}"


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return lines


def _cells(
    summary: Sequence[Mapping[str, Any]], suite: str
) -> dict[tuple[str, int | None], Mapping[str, Any]]:
    return {(s["strategy"], s["budget"]): s for s in summary if s["suite"] == suite}


def _strategies(cells: Mapping[tuple[str, int | None], Any], order: Sequence[str]) -> list[str]:
    present = {strategy for strategy, _ in cells}
    return [s for s in order if s in present] + sorted(present - set(order))


def suite_tables(
    summary: Sequence[Mapping[str, Any]], suite: str, budgets: Sequence[int], order: Sequence[str]
) -> list[str]:
    """Accuracy, evidence-included and mean prompt tokens: strategy x budget."""
    cells = _cells(summary, suite)
    header = ["strategy", *(f"{b:,}" for b in budgets), "no budget"]
    lines: list[str] = []
    for title, key, percent in (
        ("Accuracy", "accuracy", True),
        ("Evidence in the prompt", "evidence_rate", True),
        ("Mean prompt tokens", "mean_prompt_tokens", False),
    ):
        rows = []
        for strategy in _strategies(cells, order):
            row = [strategy]
            for budget in [*budgets, None]:
                cell = cells.get((strategy, budget))
                row.append(_fmt(cell[key], percent) if cell else "")
            rows.append(row)
        lines += [f"**{title}**", "", *_table(header, rows), ""]
    return lines


def tokens_saved(summary: Sequence[Mapping[str, Any]], suite: str, budgets: Sequence[int]) -> str:
    """The smallest budget where contextanvil matches ``full``'s accuracy, and the savings."""
    cells = _cells(summary, suite)
    full = cells.get(("full", None))
    if full is None or full["accuracy"] is None:
        return "No `full` results."
    best: tuple[float, int] | None = None
    for budget in sorted(budgets):
        cell = cells.get(("contextanvil", budget))
        if cell is None or cell["accuracy"] is None:
            continue
        if cell["accuracy"] >= full["accuracy"]:
            saved = 1 - cell["mean_prompt_tokens"] / full["mean_prompt_tokens"]
            return (
                f"contextanvil matches `full` ({_fmt(full['accuracy'])}) at a budget of "
                f"{budget:,}, with {_fmt(cell['mean_prompt_tokens'], False)} prompt tokens "
                f"instead of {_fmt(full['mean_prompt_tokens'], False)} ({saved * 100:.0f}% fewer)."
            )
        if best is None or cell["accuracy"] > best[0]:
            best = (cell["accuracy"], budget)
    if best is None:
        return "No contextanvil results."
    return (
        f"contextanvil does not reach `full` ({_fmt(full['accuracy'])}) at these budgets; "
        f"its best is {_fmt(best[0])} at {best[1]:,}."
    )


def headline(rows: Sequence[Mapping[str, Any]], suite: str, budgets: Sequence[int]) -> str:
    """:func:`tokens_saved` on the questions where ``full`` worked, so both sides match.

    Averages leave failed calls out. If ``full`` failed on some questions (e.g. a provider's
    tool limit), comparing its average with contextanvil's over all questions would compare
    different question sets, so those questions are left out of both.
    """
    failed = {r["sample_id"] for r in rows if r["strategy"] == "full" and r["error"] is not None}
    if not failed:
        return tokens_saved(summarize(rows), suite, budgets)
    kept = [r for r in rows if r["sample_id"] not in failed]
    ran = len({r["sample_id"] for r in kept})
    return (
        f"{tokens_saved(summarize(kept), suite, budgets)} Compared on the {ran:,} questions "
        f"where `full` ran; it failed on the other {len(failed):,} (see the failed calls "
        "below), so the tables' averages for `full` cover fewer questions."
    )


def routing_section(rows: Sequence[Mapping[str, Any]], budgets: Sequence[int]) -> list[str]:
    """Routing accuracy per true profile, tokens saved, and accuracy lost to misroutes."""
    routed = [r for r in rows if r["strategy"] == "contextanvil-routed" and r["error"] is None]
    plain = {
        (r["sample_id"], r["budget"]): r
        for r in rows
        if r["strategy"] == "contextanvil" and r["error"] is None
    }
    if not routed:
        return ["No `contextanvil-routed` results."]
    first_budget = min(r["budget"] for r in routed)
    decisions = [r for r in routed if r["budget"] == first_budget]  # one decision per sample
    lines = [f"**Routing decisions** at the smallest budget ({first_budget:,}), one per sample", ""]
    profiles = sorted({r["true_profile"] for r in decisions})
    table = []
    for profile in profiles:
        group = [r for r in decisions if r["true_profile"] == profile]
        right = sum(r["route_profile"] == profile for r in group)
        fallback = sum(r["route_profile"] == "default" for r in group)
        table.append(
            [
                profile,
                str(len(group)),
                _fmt(right / len(group)),
                _fmt(fallback / len(group)),
                _fmt((len(group) - right - fallback) / len(group)),
            ]
        )
    lines += _table(["true profile", "n", "right", "fell back to default", "misrouted"], table)

    lines += ["", "**What routing changed** (routed vs plain contextanvil, same samples)", ""]
    table = []
    for budget in budgets:
        pairs = [
            (r, plain[(r["sample_id"], budget)])
            for r in routed
            if r["budget"] == budget and (r["sample_id"], budget) in plain
        ]
        if not pairs:
            continue
        saved = 1 - fmean(r["prompt_tokens"] for r, _ in pairs) / fmean(
            p["prompt_tokens"] for _, p in pairs
        )
        wrong = [
            (r, p) for r, p in pairs if r["route_profile"] not in {r["true_profile"], "default"}
        ]
        lost = fmean(float(p["correct"]) - float(r["correct"]) for r, p in wrong) if wrong else None
        table.append(
            [
                f"{budget:,}",
                f"{saved * 100:.0f}%",
                _fmt(fmean(float(r["correct"]) for r, _ in pairs)),
                _fmt(fmean(float(p["correct"]) for _, p in pairs)),
                str(len(wrong)),
                "n/a" if lost is None else f"{lost * 100:+.0f} pts",
            ]
        )
    lines += _table(
        [
            "budget",
            "tokens saved",
            "routed accuracy",
            "plain accuracy",
            "misrouted",
            "accuracy lost on misrouted",
        ],
        table,
    )
    return lines


def failures(rows: Sequence[Mapping[str, Any]], budgets: Sequence[int]) -> list[str]:
    """Failed calls in one suite, per strategy and budget, with the first error message.

    The tables leave failed calls out of every average, so this says what is missing.

    Example:
        >>> rows = [{"strategy": "full", "budget": None, "size": 200, "error": "too many tools"}]
        >>> failures(rows, [2000])[2]
        '| full | no budget | 200 | 1 | too many tools |'
    """
    groups: dict[tuple[str, int | None], list[Mapping[str, Any]]] = {}
    for row in rows:
        if row["error"] is not None:
            groups.setdefault((row["strategy"], row["budget"]), []).append(row)
    if not groups:
        return []
    order = {b: i for i, b in enumerate(budgets)}
    table = []
    for strategy, budget in sorted(groups, key=lambda k: (k[0], order.get(k[1], len(order)))):
        group = groups[(strategy, budget)]
        sizes = ", ".join(str(s) for s in sorted({int(r["size"]) for r in group}))
        message = str(group[0]["error"]).splitlines()[0]
        if len(message) > 160:
            message = message[:157] + "..."
        table.append(
            [
                strategy,
                "no budget" if budget is None else f"{budget:,}",
                sizes,
                str(len(group)),
                message.replace("|", "\\|"),
            ]
        )
    return _table(["strategy", "budget", "sizes", "failed", "first error"], table)


def repair_rates(all_rows: Sequence[Mapping[str, Any]]) -> list[str]:
    """How often the final exact recount had to drop something, per strategy."""
    table = []
    for strategy in sorted(
        {r["strategy"] for r in all_rows if r["strategy"].startswith("contextanvil")}
    ):
        group = [r for r in all_rows if r["strategy"] == strategy and r["error"] is None]
        repaired = sum(bool(r["repaired"]) for r in group)
        table.append([strategy, f"{len(group):,}", f"{repaired:,}", _fmt(repaired / len(group))])
    return _table(["strategy", "builds", "repaired", "rate"], table)


def chart(
    summary: Sequence[Mapping[str, Any]], suite: str, budgets: Sequence[int], out: Path
) -> list[Path]:
    """Accuracy vs budget, one line per charted strategy, saved as SVG and PNG."""
    matplotlib: Any = importlib.import_module("matplotlib")
    matplotlib.use("Agg")
    plt: Any = importlib.import_module("matplotlib.pyplot")
    matplotlib.rcParams["svg.hashsalt"] = "contextanvil"  # stable SVG ids between runs

    cells = _cells(summary, suite)
    fig, ax = plt.subplots(figsize=(8.4, 4.2), dpi=150)
    xs = sorted(budgets)
    for z, (strategy, (color, marker, size, style)) in enumerate(LINE_STYLES.items()):
        points = [(b, cells[(strategy, b)]["accuracy"]) for b in xs if (strategy, b) in cells]
        points = [(b, a) for b, a in points if a is not None]
        if points:
            ax.plot(
                [b for b, _ in points],
                [a * 100 for _, a in points],
                color=color,
                marker=marker,
                markersize=size,
                markeredgecolor="white",  # a ring that keeps overlapping markers apart
                markeredgewidth=1.2,
                linestyle=style,
                linewidth=1.5,
                label=strategy,
                zorder=3 + z,
            )
    full = cells.get(("full", None))
    if full is not None and full["accuracy"] is not None:
        ax.axhline(
            full["accuracy"] * 100,
            color=REFERENCE_COLOR,
            linestyle="--",
            linewidth=1.2,
            label=f"full (no budget, {_fmt(full['mean_prompt_tokens'], False)} tokens)",
        )
    ax.set_xscale("log", base=2)
    ax.set_xticks(xs, [f"{b:,}" for b in xs])
    ax.minorticks_off()
    ax.set_ylim(0, 105)
    ax.set_xlabel("Prompt budget (tokens)", color=TEXT_SECONDARY)
    ax.set_ylabel("Accuracy (%)", color=TEXT_SECONDARY)
    ax.set_title(TITLES.get(suite, suite), color=TEXT_PRIMARY, loc="left")
    ax.grid(axis="y", color=GRID_COLOR, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID_COLOR)
    ax.tick_params(colors=TEXT_SECONDARY)
    handles, labels = ax.get_legend_handles_labels()
    order = sorted(range(len(labels)), key=lambda i: _LEGEND_ORDER.get(labels[i], 0))
    ax.legend(
        [handles[i] for i in order],
        [labels[i] for i in order],
        frameon=False,
        fontsize=8,
        labelcolor=TEXT_PRIMARY,
        loc="upper left",
        bbox_to_anchor=(1.01, 1.0),
    )
    fig.tight_layout()

    out.mkdir(parents=True, exist_ok=True)
    paths = [out / f"{suite}.svg", out / f"{suite}.png"]
    fig.savefig(paths[0], metadata={"Date": None})
    fig.savefig(paths[1], metadata={"Software": None})
    plt.close(fig)
    return paths


def build_report(results_dir: Path) -> Path:
    """Write ``REPORT.md`` and the charts; return the report's path."""
    latest, rows = load_latest(results_dir)
    summary: list[Mapping[str, Any]] = latest["summary"]
    config = latest["config"]
    budgets: list[int] = list(config["budgets"])
    order = ["full", "truncate", "topk", *ABLATIONS, "contextanvil-routed"]
    all_rows = [r for suite_rows in rows.values() for r in suite_rows]

    lines = ["# Benchmark report", ""]
    if latest["fake_llm"]:
        lines += [
            "> **Fake model.** These numbers come from the offline stand-in model, which answers "
            "correctly exactly when the evidence is in the prompt. They test the harness and show "
            "evidence coverage only. Do not publish them as results.",
            "",
        ]
    errors = sum(r["error"] is not None for r in all_rows)
    costs = [r["cost_usd"] for r in all_rows if r["cost_usd"] is not None and not r["cached"]]
    summary_cost: float = latest.get("summary_cost_usd", 0.0)  # not in results before M4
    lines += [
        f"- Model: `{latest['model']}`",
        f"- Run: {latest['created']}, seed {config['seed']}, budgets "
        f"{', '.join(f'{b:,}' for b in budgets)}",
        f"- Calls: {len(all_rows):,} ({errors} failed)"
        + (f", new spend ${sum(costs) + summary_cost:.4f}" if costs or summary_cost else ""),
        "",
    ]
    for suite in rows:
        chart(summary, suite, budgets, results_dir / "charts")
        lines += [
            f"## {TITLES.get(suite, suite)}",
            "",
            f"![Accuracy vs budget for {suite}](charts/{suite}.svg)",
            "",
            headline(rows[suite], suite, budgets),
            "",
            *suite_tables(summary, suite, budgets, order),
        ]
        failed = failures(rows[suite], budgets)
        if failed:
            lines += [
                "**Failed calls.** The tables above leave these out, so the strategies "
                "named here are measured on fewer questions.",
                "",
                *failed,
                "",
            ]
    lines += ["## Ablations", ""]
    for suite in rows:
        cells = _cells(summary, suite)
        table = []
        for strategy in ABLATIONS:
            if not any(name == strategy for name, _ in cells):
                continue
            row = [strategy]
            for budget in budgets:
                cell = cells.get((strategy, budget))
                row.append(
                    f"{_fmt(cell['accuracy'])} / {_fmt(cell['mean_prompt_tokens'], False)}"
                    if cell
                    else ""
                )
            table.append(row)
        lines += [f"**{suite}** (accuracy / mean prompt tokens)", ""]
        lines += [*_table(["strategy", *(f"{b:,}" for b in budgets)], table), ""]
    if "mixed_intent" in rows:
        lines += [
            "## Routing (mixed-intent suite)",
            "",
            *routing_section(rows["mixed_intent"], budgets),
            "",
        ]
    lines += ["## Final-recount repairs", "", *repair_rates(all_rows), ""]

    path = results_dir / "REPORT.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m benchmarks.report", description=__doc__)
    parser.add_argument("--results-dir", default="benchmarks/results")
    args = parser.parse_args(argv)
    print(f"Wrote {build_report(Path(args.results_dir))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
