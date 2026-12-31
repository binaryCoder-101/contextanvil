"""The figures of the documentation website. MkDocs calls ``on_page_content`` for each page.

A page marks the place with ``<!-- figure: name -->``. On GitHub a picture is shown there instead.
The numbers come from files in this repository, so nobody types them in.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parents[1]
SECTIONS = {
    "system": "System prompt",
    "history": "Chat",
    "docs": "Documents",
    "tools": "Tools",
    "query": "Question",
}


def on_page_content(html: str, **_: Any) -> str:
    return re.sub(r"<!-- figure: (\w+) -->", lambda m: FIGURES[m[1]](), html)


def budget() -> str:
    """One real request at 56 budgets, with a slider. site.js moves it; without it, 2,000 stays."""
    data = json.loads((ROOT / "demo/web/lib/hero.json").read_text(encoding="utf-8"))
    items = data["items"]
    before = {s: [i["tokens"] for i in items if i["section"] == s] for s in SECTIONS}
    runs: list[list[int]] = []
    for run in data["runs"]:
        sizes = dict.fromkeys(SECTIONS, 0)
        kept = dict.fromkeys(SECTIONS, 0)
        for place, (item, stays) in enumerate(zip(items, run["kept"], strict=True)):
            if stays == "1":
                sizes[item["section"]] += run["short"].get(str(place), item["tokens"])
                kept[item["section"]] += 1
        runs.append([run["budget"], run["after"], *sizes.values(), *kept.values()])
    total = data["before"]
    start = next(run for run in runs if run[0] == data["budget"])
    sizes, kept = start[2:7], start[7:]

    def strip(values: list[int]) -> str:
        return "".join(
            f'<i class="{name}" style="width:{value / total:.3%}"></i>'
            for name, value in zip(SECTIONS, values, strict=True)
        )

    legend = "".join(
        f'<li class="{name}"><span>{label}</span><b>{sizes[i]:,}</b>'
        f"<small>of {sum(before[name]):,} tokens</small>"
        f"<small><em>{kept[i]}</em> of {len(before[name])} kept</small></li>"
        for i, (name, label) in enumerate(SECTIONS.items())
        if len(before[name]) > 1
    )
    return f"""<figure class="figure budget" data-total="{total}" data-runs="{json.dumps(runs)}">
<figcaption><span>One real support request</span>
<span>60 messages, 12 documents, 60 tools</span></figcaption>
<div class="budget__head">
<p><small>Everything</small>{total:,}</p>
<p class="budget__after"><small>With ContextAnvil</small>
<output>{start[1]:,}</output> <span>tokens</span></p>
<p class="budget__less">&minus;<b>{1 - start[1] / total:.0%}</b></p>
</div>
<div class="strip strip--all">{strip([sum(sizes) for sizes in before.values()])}</div>
<div class="strip strip--sent">{strip(sizes)}</div>
<label class="budget__slider"><span>Budget <b>{start[0]:,}</b></span>
<input type="range" min="0" max="{len(runs) - 1}" value="{runs.index(start)}"
aria-valuetext="{start[0]:,} tokens"></label>
<ul class="budget__parts">{legend}</ul>
</figure>"""


# One small prompt on its way through the steps: section, size, score, and size once shortened.
STICKS = [
    ("system", 26, 1.0, 0),
    ("history", 20, 0.2, 0),
    ("history", 32, 0.9, 0),
    ("history", 18, 0.1, 0),
    ("docs", 48, 1.0, 30),
    ("docs", 40, 0.15, 0),
    ("docs", 34, 0.75, 0),
    ("tools", 52, 0.9, 32),
    ("tools", 46, 0.05, 0),
    ("tools", 50, 0.1, 0),
    ("tools", 40, 0.05, 0),
    ("query", 22, 1.0, 0),
]


def steps() -> str:
    """The six steps of the picture how-it-works.png, but with links and in both color schemes."""

    def stick(place: int, name: str, size: int, opacity: float = 1) -> str:
        shape = f'x="{place * 13 + 1}" y="{60 - size}" width="8" height="{size}" rx="3"'
        return f'<rect class="{name}" {shape} opacity="{opacity:.2f}"/>'

    def gap(place: int, size: int) -> str:
        shape = f'x="{place * 13 + 1.5}" y="{60.5 - size}" width="7" height="{size - 1}" rx="2.5"'
        return f'<rect class="gap" {shape}/>'

    faded = [stick(i, s, size, 0.2 + 0.8 * score) for i, (s, size, score, _) in enumerate(STICKS)]
    kept = [(s, small or size) for s, size, score, small in STICKS if score > 0.5]
    # The system prompt and the tools rarely change, so they go first.
    order = ("system", "tools", "docs", "history", "query")
    ordered = sorted(kept, key=lambda stick: order.index(stick[0]))
    pictures = {
        "Count": [stick(i, s, size) for i, (s, size, _, _) in enumerate(STICKS)],
        "Score": faded,
        "Shorten": [
            gap(i, size) + stick(i, s, small) if small else faded[i]
            for i, (s, size, _, small) in enumerate(STICKS)
        ],
        "Choose": [
            stick(i, s, small or size) if score > 0.5 else gap(i, size)
            for i, (s, size, score, small) in enumerate(STICKS)
        ],
        "Order": [
            *(stick(i, s, size) for i, (s, size) in enumerate(ordered)),
            f'<rect class="edge" x="{len(ordered) * 13 + 3}" y="2" width="2.5" height="60"/>',
        ],
        "Report": [
            f'<circle class="{name}" cx="5" cy="{i * 15 + 9}" r="4"/>'
            f'<rect class="line" x="18" y="{i * 15 + 6}" width="{width}" height="6" rx="3"/>'
            for i, (name, width) in enumerate(
                [("good", 84), ("edge", 62), ("off", 96), ("good", 70)]
            )
        ],
    }
    notes = {
        "Count": "Tokens of every item, exactly as it will be sent",
        "Score": "0 to 1: how much it helps with this question",
        "Shorten": "Smaller versions of long documents and tools",
        "Choose": "The most useful mix that fits the budget",
        "Order": "Parts that rarely change first, for caching",
        "Report": "Every decision, with its score and reason",
    }
    return (
        '<ol class="figure pipeline">'
        + "".join(
            f'<li><svg viewBox="0 0 160 64" aria-hidden="true">{"".join(picture)}</svg>'
            f"<strong>{name}</strong><p>{notes[name]}</p></li>"
            for name, picture in pictures.items()
        )
        + "</ol>"
    )


SUITES = {
    "tool_selection": ("Tool selection", "10 to 200 tools"),
    "doc_qa": ("Document questions", "20 to 100 paragraphs"),
    "long_conversation": ("Long conversation", "20 to 60 turns"),
    "mixed_intent": ("Mixed questions", "tools, documents, chat"),
}
STRATEGIES = {
    "contextanvil": "ContextAnvil",
    "full": "Send everything",
    "topk": "Top-k search",
    "truncate": "Cut off",
}
LIMIT = 2000


def accuracy() -> str:
    """Right answers with at most 2,000 tokens, from the committed benchmark results."""
    results = json.loads((ROOT / "benchmarks/results/latest.json").read_text(encoding="utf-8"))
    cells = {
        (row["suite"], row["strategy"]): row
        for row in results["summary"]
        if row["budget"] == (None if row["strategy"] == "full" else LIMIT)
    }
    parts: list[str] = []
    for suite, (title, note) in SUITES.items():
        rows = ""
        for strategy, label in STRATEGIES.items():
            cell = cells[suite, strategy]
            ours = ' class="ours"' if strategy == "contextanvil" else ""
            star = "*" if cell["errors"] else ""
            rows += (
                f'<tr{ours}><th scope="row">{label}{star}</th>'
                f'<td><i style="--share:{cell["accuracy"]:.1%}"></i></td>'
                f"<td>{cell['accuracy']:.0%}</td><td>{cell['mean_prompt_tokens']:,.0f}</td></tr>"
            )
        count = cells[suite, "contextanvil"]["n"]
        parts.append(
            '<table class="bars">'
            f"<caption>{title}<small>{note}, {count} questions</small></caption>"
            '<colgroup><col class="bars__name"><col><col class="bars__share">'
            '<col class="bars__tokens"></colgroup>'
            '<thead><tr><td></td><th scope="col" colspan="2">Right answers</th>'
            '<th scope="col">Tokens</th></tr></thead>'
            f"<tbody>{rows}</tbody></table>"
        )
    return (
        '<figure class="figure accuracy"><figcaption>'
        f"<span>At most {LIMIT:,} tokens per prompt</span><span>{results['model']}, one run</span>"
        f'</figcaption><div class="accuracy__suites">{"".join(parts)}</div></figure>'
    )


def curves(suite: str) -> str:
    """Right answers at each budget, one line per strategy. The page has the same numbers below."""
    results = json.loads((ROOT / "benchmarks/results/latest.json").read_text(encoding="utf-8"))
    cells = {
        (row["strategy"], row["budget"]): row["accuracy"]
        for row in results["summary"]
        if row["suite"] == suite
    }
    budgets = results["config"]["budgets"]
    places = [100 * i / (len(budgets) - 1) for i in range(len(budgets))]  # each is twice the last
    lines = {name: label for name, label in STRATEGIES.items() if name != "full"}
    drawn = "".join(  # ours last, so that it lies on top
        f'<polyline class="{name}" points="'
        + " ".join(
            f"{x:g},{100 - 100 * cells[name, budget]:.1f}"
            for x, budget in zip(places, budgets, strict=True)
        )
        + '"/>'
        for name in reversed(lines)
    )
    full = 100 * cells["full", None]
    columns = ""
    for x, budget in zip(places, budgets, strict=True):
        dots = "".join(
            f'<i class="{name}" style="bottom:{cells[name, budget]:.1%}"></i>'
            for name in reversed(lines)
        )
        rows = "".join(
            f'<span class="{name}">{label}<b>{cells[name, budget]:.0%}</b></span>'
            for name, label in lines.items()
        )
        columns += (
            f'<div class="curve__at" style="left:{x:g}%">{dots}<small>{budget:,}</small>'
            f"<div><strong>{budget:,} tokens</strong>{rows}</div></div>"
        )
    legend = "".join(f'<li class="{name}">{label}</li>' for name, label in lines.items())
    return (
        '<figure class="figure curve" aria-hidden="true"><ul>'
        f'{legend}<li class="full">{STRATEGIES["full"]}, no budget</li></ul>'
        '<div class="curve__plot">'
        + "".join(f'<small style="bottom:{y}%">{y}%</small>' for y in (0, 50, 100))
        + '<svg viewBox="0 0 100 100" preserveAspectRatio="none">'
        f'<line class="full" x1="0" x2="100" y1="{100 - full:.1f}" y2="{100 - full:.1f}"/>'
        f"{drawn}</svg>{columns}</div></figure>"
    )


FIGURES: dict[str, Callable[[], str]] = {
    "budget": budget,
    "steps": steps,
    "accuracy": accuracy,
    **{suite: partial(curves, suite) for suite in SUITES},
}
