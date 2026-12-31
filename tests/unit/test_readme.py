"""The README's own code runs, prints what the README says, and links to files that exist."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from contextanvil import Assembler

ROOT = Path(__file__).parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
# PyPI shows the README too, and there only full addresses work.
IN_REPO = re.compile(
    r"https://(?:github\.com/binaryCoder-101/contextanvil/(?:blob|tree)"
    r"|raw\.githubusercontent\.com/binaryCoder-101/contextanvil)/main/"
)
# The documentation website has the pages of docs/.
DOCS_SITE = re.compile(r"https://binarycoder-101\.github\.io/contextanvil/(?:([\w/-]*\w)/)?")


def block(language: str) -> str:
    """The first code block in this language."""
    found = re.search(rf"^```{language}\n(.*?)^```", README, re.DOTALL | re.MULTILINE)
    assert found is not None
    return found[1]


def test_quickstart_prints_the_report_shown(capsys: pytest.CaptureFixture[str]) -> None:
    exec(compile(block("python"), "README.md", "exec"), {})
    printed = capsys.readouterr().out.splitlines()
    shown = [line for line in block("text").splitlines() if line]
    assert len(shown) == 7
    assert [line for line in shown if line not in printed] == []


def test_config_example_is_valid(tmp_path: Path) -> None:
    path = tmp_path / "contextanvil.yaml"
    path.write_text(block("yaml"), encoding="utf-8")
    result = Assembler.from_config(path).build(query="Where is my order?")
    assert result.report.budget_available == 7000


def results(name: str) -> dict[tuple[str, str, int | None], dict[str, Any]]:
    text = (ROOT / "benchmarks/results" / name).read_text(encoding="utf-8")
    return {(r["suite"], r["strategy"], r["budget"]): r for r in json.loads(text)["summary"]}


def test_benchmark_table_shows_the_committed_results() -> None:
    found = results("latest.json")
    table = [line for line in README.splitlines() if re.match(r"\| .* \(.*\d\) \|", line)]
    shown = [re.findall(r"(\d+%)\W*\(([\d,]+)\)(\*?)", line) for line in table]
    suites = ("tool_selection", "doc_qa", "long_conversation", "mixed_intent")
    columns = (("contextanvil", 2000), ("full", None), ("topk", 2000), ("truncate", 2000))
    assert shown == [
        [
            (
                f"{row['accuracy']:.0%}",
                f"{row['mean_prompt_tokens']:,.0f}",
                "*" if row["errors"] else "",
            )
            for row in (found[suite, method, budget] for method, budget in columns)
        ]
        for suite in suites
    ]


def test_what_i_learned_agrees_with_the_committed_results() -> None:
    found = results("ablations/latest.json")

    def right(suite: str, method: str, budget: int) -> int:
        return round(found[suite, method, budget]["accuracy"] * 100)

    default, tools = "contextanvil", "tool_selection"
    no_scores = right(tools, f"{default}-no-tools-retrieval", 2000)
    assert f"fell from {right(tools, default, 2000)}% to {no_scores}%" in README

    kinds = [(suite, budget) for suite in (tools, "doc_qa") for budget in (1000, 2000, 4000)]
    for part in ("embedding", "reranker", "llmlingua", "summary"):
        gains = [right(s, f"{default}-{part}", b) - right(s, default, b) for s, b in kinds]
        assert max(gains) <= 0, part
    apart = [abs(right(s, f"{default}-no-compression", b) - right(s, default, b)) for s, b in kinds]
    assert f"at most {max(apart)} points apart" in README

    chats = "long_conversation"
    lost = right(chats, default, 1000) - right(chats, f"{default}-summary", 1000)
    assert f"cost {lost} of 100 right answers" in README


def headings(text: str) -> set[str]:
    """The anchors that GitHub makes from the headings."""
    return {
        re.sub(r"[^\w\s-]", "", title).strip().lower().replace(" ", "-")
        for title in re.findall(r"^#+ (.+)$", text, re.MULTILINE)
    }


def test_links_lead_to_files_and_headings() -> None:
    targets = re.findall(r'\]\(([^)\s]+)\)|(?:src|href)="([^"]+)"', README)
    links = {a or b for a, b in targets}
    assert [link for link in links if not link.startswith(("https://", "#"))] == []
    in_repo = "https://github.com/binaryCoder-101/contextanvil/blob/main"
    links = {DOCS_SITE.sub(lambda m: f"{in_repo}/docs/{m[1] or 'index'}.md", x) for x in links}
    local = {IN_REPO.sub("", link) for link in links if link[0] == "#" or IN_REPO.match(link)}
    assert len(local) > 10
    missing: list[str] = []
    for link in sorted(local):
        name, _, anchor = link.partition("#")
        target = ROOT / (name or "README.md")
        if not target.exists() or (
            anchor and anchor not in headings(target.read_text(encoding="utf-8"))
        ):
            missing.append(link)
    assert missing == []


def test_website_links_to_pages_that_exist() -> None:
    web = ROOT / "demo/web"
    code = "\n".join(
        path.read_text(encoding="utf-8")
        for folder in ("app", "components")
        for path in sorted((web / folder).rglob("*.tsx"))
    )
    linked = set(re.findall(r'docUrl\("([^"]*)"\)|path: "([^"]*)"', code))
    pages = {a or b for a, b in linked}
    assert len(pages) >= 5
    assert [page for page in sorted(pages) if not (ROOT / f"docs/{page}.md").is_file()] == []
