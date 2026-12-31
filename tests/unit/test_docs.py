"""The pages in docs/: their code runs, their tables match the code, and their links work."""

from __future__ import annotations

import inspect
import json
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel
from pydantic_core import PydanticUndefined

import contextanvil
from contextanvil import Assembler, AssemblerConfig, AssemblyResult, Budget, Item, Report
from contextanvil.config import (
    CacheConfig,
    CompressionConfig,
    HistoryConfig,
    ProfileConfig,
    RoutingConfig,
    RuleConfig,
    ScoringConfig,
    SummaryConfig,
    SystemConfig,
)

DOCS = Path(__file__).parents[2] / "docs"
PAGES = sorted(path.relative_to(DOCS).as_posix() for path in DOCS.rglob("*.md"))
WITH_CODE = ("index.md", "quickstart.md", "concepts.md", "api.md")

# Heading in configuration.md -> the model whose fields its table lists.
TABLES: dict[str, type[BaseModel]] = {
    "Top level": AssemblerConfig,
    "`budget`": Budget,
    "`history`": HistoryConfig,
    "`scoring`": ScoringConfig,
    "`compression`": CompressionConfig,
    "`compression.summary`": SummaryConfig,
    "`system`": SystemConfig,
    "`routing`": RoutingConfig,
    "`routing.profiles.<name>`": ProfileConfig,
    "`routing.rules[]`": RuleConfig,
    "`cache`": CacheConfig,
}


def read(page: str) -> str:
    return (DOCS / page).read_text(encoding="utf-8")


def sections(text: str) -> dict[str, str]:
    """The text below each heading, up to the next heading of any level."""
    parts = re.split(r"^#{1,6} (.+)$", without_code(text), flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def without_code(text: str) -> str:
    return re.sub(r"^```.*?^```$", "", text, flags=re.DOTALL | re.MULTILINE)


def rows(table: str) -> dict[str, str]:
    """First column -> second column, for the rows whose first cell is one `name`."""
    return dict(re.findall(r"^\| `(\w+)` \| (.+?) \|", table, re.MULTILINE))


@pytest.mark.parametrize("page", WITH_CODE)
def test_code_prints_the_output_shown(page: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Blocks of a page run in order. ``text`` blocks show what the block before them prints."""
    namespace: dict[str, Any] = {}
    printed: list[str] = []
    compared = 0
    blocks = re.findall(r"^```(.+?)\n(.*?)^```$", read(page), re.DOTALL | re.MULTILINE)
    for language, code in blocks:
        if language == "python":
            exec(compile(code, page, "exec"), namespace)
            printed = capsys.readouterr().out.splitlines()
        elif language == "text":
            assert [line for line in code.splitlines() if line not in printed] == []
            compared += 1
    assert compared > 0


def test_configuration_example_is_valid(tmp_path: Path) -> None:
    found = re.search(r"^```yaml\n(.*?)^```$", read("configuration.md"), re.DOTALL | re.MULTILINE)
    assert found is not None
    path = tmp_path / "contextanvil.yaml"
    path.write_text(found[1], encoding="utf-8")
    assert Assembler.from_config(path).budget.available == 7000


@pytest.mark.parametrize("heading", TABLES)
def test_configuration_lists_every_setting_with_its_default(heading: str) -> None:
    documented = rows(sections(read("configuration.md"))[heading])
    expected: dict[str, str] = {}
    for name, field in TABLES[heading].model_fields.items():
        default = field.get_default(call_default_factory=True)
        if isinstance(default, BaseModel):
            continue  # a group of settings with a table of its own
        if default is PydanticUndefined:
            expected[name] = "required"
        elif isinstance(default, str) and default:
            expected[name] = "`" + default.replace("\n", "\\n") + "`"
        else:
            expected[name] = f"`{json.dumps(default)}`"
    assert documented == expected


def test_every_config_model_has_a_table() -> None:
    def nested(model: type[BaseModel]) -> set[type[BaseModel]]:
        found = {model}
        for field in model.model_fields.values():
            default = field.get_default(call_default_factory=True)
            if isinstance(default, BaseModel):
                found |= nested(type(default))
        return found

    assert nested(AssemblerConfig) <= set(TABLES.values())


def test_api_page_covers_every_public_name() -> None:
    page = read("api.md")
    assert [name for name in contextanvil.__all__ if f"`{name}`" not in page] == []
    parts = sections(page)
    for model in (AssemblyResult, Report, Item):
        text = parts[f"`{model.__name__}`"]
        assert [name for name in model.model_fields if f"`{name}`" not in text] == []
    own_parts = rows(parts["Your own parts"])
    keyword_only = {
        name
        for name, parameter in inspect.signature(Assembler).parameters.items()
        if parameter.kind is inspect.Parameter.KEYWORD_ONLY
    }
    assert set(own_parts) == keyword_only


def anchors(path: Path) -> set[str]:
    """The anchors that GitHub makes from the headings of a page."""
    return {
        re.sub(r"[^\w\s-]", "", title).strip().lower().replace(" ", "-")
        for title in sections(path.read_text(encoding="utf-8"))
    }


@pytest.mark.parametrize("page", PAGES)
def test_links_lead_to_files_and_headings(page: str) -> None:
    broken: list[str] = []
    for link in re.findall(r"\]\(([^)\s]+)\)", without_code(read(page))):
        if link.startswith(("http://", "https://")):
            continue
        name, _, anchor = link.partition("#")
        target = (DOCS / page).parent / name if name else DOCS / page
        if not target.exists() or (anchor and anchor not in anchors(target)):
            broken.append(link)
    assert broken == []
    assert "TODO" not in without_code(read(page))


# Label in the tables of benchmarks.md -> the name in the results.
METHODS = {"ContextAnvil": "contextanvil", "Top-k search": "topk", "Cut off": "truncate"}
TASKS = {
    "Tool selection": "tool_selection",
    "Document questions": "doc_qa",
    "Long conversation": "long_conversation",
    "Mixed questions": "mixed_intent",
}
CHANGES = {
    "**Default**": "contextanvil",
    "Nothing is shortened, only kept or dropped": "contextanvil-no-compression",
    "Tools are not scored": "contextanvil-no-tools-retrieval",
    "Scores from embeddings": "contextanvil-embedding",
    "Embeddings, and a reranker for documents": "contextanvil-reranker",
    "LLMLingua-2 shortens documents": "contextanvil-llmlingua",
    "Old messages can become a summary": "contextanvil-summary",
    "For comparison: Top-k search": "topk",
}


def results(name: str) -> dict[tuple[str, str, int | None], dict[str, Any]]:
    path = DOCS.parent / "benchmarks/results" / name
    summary = json.loads(path.read_text(encoding="utf-8"))["summary"]
    return {(row["suite"], row["strategy"], row["budget"]): row for row in summary}


def cells(table: str) -> list[list[str]]:
    """The rows of a table, without its heading."""
    lines = [line for line in table.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[2:]]


@pytest.mark.parametrize("task", TASKS)
def test_benchmark_tables_show_the_committed_results(task: str) -> None:
    found, budgets = results("latest.json"), (2000, 4000, 8000, 16000, 32000)
    parts = sections(read("benchmarks.md"))
    expected = [
        [label]
        + [
            f"{row['accuracy']:.0%}{'*' if row['errors'] else ''}"
            f" ({row['mean_prompt_tokens']:,.0f})"
            for row in (found[TASKS[task], method, budget] for budget in budgets)
        ]
        for label, method in METHODS.items()
    ]
    assert cells(parts[task]) == expected
    full = found[TASKS[task], "full", None]
    said = re.search(r"\*Send everything\* got (\d+%)\S*\s+with\s+([\d,]+)\s+tokens", parts[task])
    assert said
    assert said.groups() == (f"{full['accuracy']:.0%}", f"{full['mean_prompt_tokens']:,.0f}")

    evidence = cells(parts["Was the needed information in the prompt?"])
    assert [row for row in evidence if row[0] == task] == [
        [task, label]
        + [f"{found[TASKS[task], method, budget]['evidence_rate']:.0%}" for budget in budgets]
        for label, method in METHODS.items()
    ]


def test_benchmark_page_shows_what_each_part_adds() -> None:
    found = results("ablations/latest.json")
    assert cells(sections(read("benchmarks.md"))["What each part adds"]) == [
        [label]
        + [
            f"{found[suite, method, budget]['accuracy']:.0%}"
            for suite in ("tool_selection", "doc_qa")
            for budget in (1000, 2000, 4000)
        ]
        for label, method in CHANGES.items()
    ]


@pytest.mark.parametrize(
    ("task", "point"),
    [
        ("tool_selection", "Choosing a tool"),
        ("doc_qa", "Document questions"),
        ("long_conversation", "Long chats"),
        ("mixed_intent", "All of it mixed"),
    ],
)
def test_launch_post_shows_the_committed_results(task: str, point: str) -> None:
    found = results("latest.json")
    ours, full = found[task, "contextanvil", 2000], found[task, "full", None]
    line = next(x for x in read("blog/launch.md").splitlines() if x.startswith(f"- **{point}:**"))
    fewer = 1 - ours["mean_prompt_tokens"] / full["mean_prompt_tokens"]
    true = {f"{row['accuracy']:.0%}" for row in (ours, full)} | {f"{fewer:.0%}"}
    true |= {f"{row['mean_prompt_tokens']:,.0f}" for row in (ours, full)}
    said = set(re.findall(r"\d[\d,]*%?(?<!,)", line))
    assert said
    assert said <= true
    if point == "Long chats":
        assert ours["accuracy"] == full["accuracy"] == 1
