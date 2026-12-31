"""What scripts/docs_hooks.py and docs_figures.py make of the pages in docs/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from scripts import docs_figures
from scripts.docs_hooks import (
    ICONS,
    PAGE_ICONS,
    first_paragraph,
    on_page_content,
    on_page_markdown,
    on_post_build,
    pages,
)

DOCS = Path(__file__).parents[2] / "docs"
CONFIG = {"repo_url": "https://github.com/me/repo/"}


def new_page(name: str = "api.md") -> Any:
    return SimpleNamespace(file=SimpleNamespace(src_uri=name), meta={})


# What GitHub or our tests understand, and MkDocs doesn't


def test_no_run_mark_is_removed_only_where_a_code_block_starts() -> None:
    page = "Write `python no-run`.\n\n```python no-run\nx = 1\n# ```python no-run\n```\n"
    expected = "Write `python no-run`.\n\n```python\nx = 1\n# ```python no-run\n```\n"
    assert on_page_markdown(page, page=new_page(), config=CONFIG) == expected


def test_links_to_files_outside_docs_lead_to_github() -> None:
    page = "[a](../examples) [b](../demo/web/README.md#hosting) [c](api.md#report) [d](https://x.y)"
    assert on_page_markdown(page, page=new_page(), config=CONFIG) == (
        "[a](https://github.com/me/repo/tree/main/examples) "
        "[b](https://github.com/me/repo/blob/main/demo/web/README.md#hosting) "
        "[c](api.md#report) [d](https://x.y)"
    )


def test_links_from_a_folder_in_docs_can_stay_inside_docs() -> None:
    page = "[a](../quickstart.md#send-it) [b](../../examples)"
    assert on_page_markdown(page, page=new_page("blog/launch.md"), config=CONFIG) == (
        "[a](../quickstart.md#send-it) [b](https://github.com/me/repo/tree/main/examples)"
    )


def test_code_blocks_keep_their_links() -> None:
    page = "```markdown\n[a](../examples)\n```\n"
    assert on_page_markdown(page, page=new_page(), config=CONFIG) == page


def test_a_figure_takes_the_place_of_the_picture_that_github_shows() -> None:
    page = "A\n\n<!-- figure: steps -->\n![The steps](assets/steps.png)\n\n![Other](b.png)\n"
    assert on_page_markdown(page, page=new_page(), config=CONFIG) == (
        "A\n\n<!-- figure: steps -->\n\n![Other](b.png)\n"
    )


# What a page says about itself


def test_pages_about_the_project_come_last_in_the_search() -> None:
    guide, decisions = new_page("quickstart.md"), new_page("decisions.md")
    for page in (guide, decisions):
        on_page_markdown("", page=page, config=CONFIG)
    assert "search" not in guide.meta
    assert decisions.meta["search"]["boost"] < 1


def test_every_page_has_an_icon_that_exists() -> None:
    assert set(PAGE_ICONS) == {path.relative_to(DOCS).as_posix() for path in DOCS.rglob("*.md")}
    for icon in PAGE_ICONS.values():
        assert (ICONS / f"{icon}.svg").is_file(), icon


def test_first_paragraph_is_plain_text() -> None:
    page = (
        "<!-- note\n\nfor us -->\n# Title\n\nUse `build()` and\n**read** [this](a.md).\n\nMore.\n"
    )
    assert first_paragraph(page) == "Use build() and read this."
    assert first_paragraph("No title here.") == ""


# Cards, steps and tabs


def test_cards_get_their_icons_in_order() -> None:
    html = on_page_content(
        "<!-- cards: rocket, layers -->\n<ul>\n"
        '<li><strong><a href="a">A</a></strong>: first</li>\n'
        '<li><strong><a href="b">B</a></strong>: second</li>\n</ul>\n<ul><li>c</li></ul>'
    )
    assert html.count("<svg") == 2
    assert '<strong><a href="a">A</a></strong><p>first</p>' in html
    assert '<strong><a href="b">B</a></strong><p>second</p>' in html
    assert html.endswith("<ul><li>c</li></ul>")


@pytest.mark.parametrize(
    "points",
    [
        "<li><strong>A</strong>: one</li>",
        "<li><strong>A</strong>: one</li><li>no title</li>",
    ],
)
def test_cards_that_do_not_match_their_icons_stop_the_build(points: str) -> None:
    with pytest.raises(ValueError, match="2 icons"):
        on_page_content(f"<!-- cards: rocket, layers --><ul>{points}</ul>")


def test_steps_are_wrapped() -> None:
    html = on_page_content("<!-- steps --><h2>One</h2><!-- /steps --><p>After</p>")
    assert html == '<div class="steps"><h2>One</h2></div><p>After</p>'


def test_each_part_with_a_heading_becomes_a_tab() -> None:
    group = '<!-- tabs --><h4 id="a">A</h4><p>1</p><h4 id="b">B</h4><p>2</p><!-- /tabs -->'
    html = on_page_content(group * 2)
    assert re.findall(r"<label for=\"(\w+)\">(\w)</label>", html) == [
        ("__tabbed_1_1", "A"),
        ("__tabbed_1_2", "B"),
        ("__tabbed_2_1", "A"),
        ("__tabbed_2_2", "B"),
    ]
    assert html.count("<input checked ") == 2, "one open tab per group"
    assert html.count('<div class="tabbed-block"><p>2</p></div>') == 2
    assert "<h4" not in html


# Figures


def test_every_marked_figure_exists() -> None:
    marked = {
        name
        for path in DOCS.rglob("*.md")
        for name in re.findall(r"<!-- figure: (\w+) -->", path.read_text(encoding="utf-8"))
    }
    assert marked == set(docs_figures.FIGURES)


def test_the_budget_figure_never_shows_more_tokens_than_the_budget() -> None:
    found = re.search(r'data-total="(\d+)" data-runs="(.*?)"', docs_figures.budget())
    assert found
    runs = json.loads(found[2])
    assert len(runs) > 1
    for budget, after, *rest in runs:
        sizes = rest[:5]
        assert sum(sizes) <= after <= budget, "the format around the parts costs tokens too"
        assert after <= int(found[1])


def test_the_benchmark_figure_shows_the_committed_results() -> None:
    results = json.loads(
        (docs_figures.ROOT / "benchmarks/results/latest.json").read_text(encoding="utf-8")
    )
    html = docs_figures.accuracy()
    ours = [
        row
        for row in results["summary"]
        if row["strategy"] == "contextanvil" and row["budget"] == docs_figures.LIMIT
    ]
    assert len(ours) == len(docs_figures.SUITES)
    for row in ours:
        assert f"<td>{row['accuracy']:.0%}</td><td>{row['mean_prompt_tokens']:,.0f}</td>" in html


@pytest.mark.parametrize("suite", docs_figures.SUITES)
def test_each_line_has_a_point_per_budget(suite: str) -> None:
    html = docs_figures.curves(suite)
    lines = re.findall(r'<polyline class="(\w+)" points="([^"]+)"', html)
    assert [name for name, _ in lines] == ["truncate", "topk", "contextanvil"]
    for _, points in lines:
        assert [point.split(",")[0] for point in points.split()] == ["0", "25", "50", "75", "100"]


# For AI assistants


def test_every_page_is_there_as_markdown_and_listed_in_llms_txt(tmp_path: Path) -> None:
    docs, site = tmp_path / "docs", tmp_path / "site"
    docs.mkdir()
    site.mkdir()
    (docs / "index.md").write_text("# Home\n\n<!-- steps -->\nHello.\n", encoding="utf-8")
    (docs / "api.md").write_text("# API\n\nAll [names](index.md).\n", encoding="utf-8")
    nav = [{"Start": [{"Home": "index.md"}]}, {"API": "api.md"}]
    on_post_build(
        config=CONFIG
        | {
            "docs_dir": str(docs),
            "site_dir": str(site),
            "site_url": "https://me.dev/repo/",
            "site_name": "Repo",
            "site_description": "What it is.",
            "nav": nav,
        }
    )
    assert list(pages(nav)) == [("Home", "index.md"), ("API", "api.md")]
    assert (site / "index.md").read_text(encoding="utf-8") == "# Home\n\nHello.\n"
    assert (site / "llms.txt").read_text(encoding="utf-8").splitlines() == [
        "# Repo",
        "",
        "> What it is.",
        "",
        "## Docs",
        "",
        "- [Home](https://me.dev/repo/index.md): Hello.",
        "- [API](https://me.dev/repo/api.md): All names.",
    ]
