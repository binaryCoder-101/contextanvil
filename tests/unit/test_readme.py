"""The README's own code runs, prints what the README says, and links to files that exist."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from contextanvil import Assembler

ROOT = Path(__file__).parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")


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


def test_links_lead_to_files_and_headings() -> None:
    targets = re.findall(r'\]\(([^)\s]+)\)|(?:src|href)="([^"]+)"', README)
    links = {a or b for a, b in targets}
    headings = {
        "#" + re.sub(r"[^\w\s-]", "", title).strip().lower().replace(" ", "-")
        for title in re.findall(r"^#+ (.+)$", README, re.MULTILINE)
    }
    local = {link for link in links if not link.startswith(("http://", "https://"))}
    assert len(local) > 10
    missing = [
        link
        for link in sorted(local)
        if not (link in headings if link.startswith("#") else (ROOT / link).exists())
    ]
    assert missing == []
