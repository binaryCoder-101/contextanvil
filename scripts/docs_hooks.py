"""Turns the pages in docs/ into the documentation website. MkDocs calls the ``on_...`` functions.

The pages are written for GitHub, and must look right there too. So everything that only the website
has is marked with a comment, which GitHub doesn't show:

* ``<!-- cards: rocket, layers -->`` before a list makes cards of its points, with these icons.
* ``<!-- steps -->`` to ``<!-- /steps -->`` numbers the headings in between.
* ``<!-- tabs -->`` to ``<!-- /tabs -->`` makes a tab of each part with a heading of level 4.
* ``<!-- figure: budget -->`` before a picture shows a figure instead (see docs_figures.py).

Two more things mean nothing to MkDocs: the mark ``no-run`` on code that our tests should skip, and
links to files outside docs/.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parents[1]
ICONS = ROOT / "docs/.theme/.icons/lucide"
CODE_BLOCK = re.compile(r"(^ *```.*?^ *```$)", re.DOTALL | re.MULTILINE)
LINK_UPWARD = re.compile(r"\]\((\.\./[^)#\s]*)")
PICTURE = re.compile(r"(<!-- figure: \w+ -->)\s+!\[[^\]]*\]\([^)]*\)")

# The icon of each page in the menu.
PAGE_ICONS = {
    "index.md": "house",
    "quickstart.md": "rocket",
    "concepts.md": "layers",
    "integrations.md": "plug-zap",
    "proxy.md": "network",
    "tracing.md": "activity",
    "configuration.md": "sliders-horizontal",
    "api.md": "braces",
    "blog/launch.md": "newspaper",
    "benchmarks.md": "chart-column",
    "decisions.md": "scale",
    "deploying.md": "cloud-upload",
}
# Long pages about the project itself. Without this, a search finds them before the guides.
LAST_IN_SEARCH = ("blog/launch.md", "decisions.md", "deploying.md")


def on_page_markdown(markdown: str, *, page: Any, config: Any, **_: Any) -> str:
    """The text of a page, as MkDocs should read it."""
    name = page.file.src_uri
    if name in PAGE_ICONS:
        page.meta["icon"] = f"lucide/{PAGE_ICONS[name]}"
    if name in LAST_IN_SEARCH:
        page.meta["search"] = {"boost": 0.1}
    if name == "index.md":
        page.meta["hide"] = ["toc"]
    else:
        page.meta["description"] = first_paragraph(markdown)
    return readable(markdown, name, config["repo_url"])


def readable(markdown: str, name: str, repo_url: str) -> str:
    """The page without what only GitHub or our tests understand. ``name`` is its file in docs/."""

    def link(found: re.Match[str]) -> str:
        path = posixpath.normpath(posixpath.join("docs", posixpath.dirname(name), found[1]))
        # From docs/blog/, a link such as ../quickstart.md stays inside docs/.
        return found[0] if path.startswith("docs/") else f"]({address(repo_url, path)}"

    parts = CODE_BLOCK.split(markdown)
    for i, part in enumerate(parts):
        if i % 2:  # the pattern has one group, so every second part is a code block
            parts[i] = re.sub(r"^( *```\w+) no-run$", r"\1", part, count=1, flags=re.MULTILINE)
        else:
            part = PICTURE.sub(r"\1", part)
            parts[i] = LINK_UPWARD.sub(link, part)
    return "".join(parts)


def address(repo_url: str, path: str) -> str:
    """Where GitHub shows a file or folder of this repository."""
    kind = "tree" if (ROOT / path).is_dir() else "blob"
    return f"{repo_url.rstrip('/')}/{kind}/main/{path}"


def first_paragraph(markdown: str) -> str:
    """What a page says about itself, below its title, as plain text."""
    text = re.sub(r"<!--.*?-->", "", markdown, flags=re.DOTALL)
    found = re.search(r"^# .+\n+((?:.+\n?)+)", text, re.MULTILINE)
    plain = re.sub(r"\[([^\]]*)\]\([^)]*\)|[*`]", r"\1", found[1]) if found else ""
    return " ".join(plain.split())


def on_page_content(html: str, **_: Any) -> str:
    """The finished text of a page, with cards, steps and tabs in place of the comments."""
    html = re.sub(
        r"<!-- cards: ([\w, -]+) -->\s*<ul>(.*?)</ul>",
        lambda m: cards(m[2], [name.strip() for name in m[1].split(",")]),
        html,
        flags=re.DOTALL,
    )
    html = html.replace("<!-- steps -->", '<div class="steps">')
    html = html.replace("<!-- /steps -->", "</div>")
    number = iter(range(1, 100))
    return re.sub(
        r"<!-- tabs -->(.*?)<!-- /tabs -->",
        lambda m: tabs(m[1], next(number)),
        html,
        flags=re.DOTALL,
    )


def cards(points: str, icons: list[str]) -> str:
    """Points such as ``**[Title](page.md)**: text`` as cards. The whole card is the link."""
    found = re.findall(r"<li>\s*<strong>(.*?)</strong>:?\s*(.*?)\s*</li>", points, re.DOTALL)
    if len(found) != len(icons) or len(found) != points.count("<li>"):
        raise ValueError(f"{points.count('<li>')} cards, but {len(icons)} icons: {icons}")
    drawings = [(ICONS / f"{icon}.svg").read_text(encoding="utf-8").strip() for icon in icons]
    made = "".join(
        f"<li>{drawing}<strong>{title}</strong><p>{text}</p></li>"
        for drawing, (title, text) in zip(drawings, found, strict=True)
    )
    return f'<ul class="cards">{made}</ul>'


def tabs(html: str, number: int) -> str:
    """Parts that begin with a heading of level 4 as tabs, in the form that the theme expects."""
    parts = re.split(r"<h4[^>]*>(.*?)</h4>", html, flags=re.DOTALL)[1:]
    labels = [re.sub(r"<a class=\"headerlink\".*?</a>", "", label) for label in parts[::2]]
    group = f"__tabbed_{number}"
    places = range(1, len(labels) + 1)
    return (
        f'<div class="tabbed-set tabbed-alternate" data-tabs="{number}:{len(labels)}">'
        + "".join(
            f'<input {"checked " if i == 1 else ""}id="{group}_{i}" name="{group}" type="radio">'
            for i in places
        )
        + '<div class="tabbed-labels">'
        + "".join(f'<label for="{group}_{i}">{labels[i - 1]}</label>' for i in places)
        + '</div><div class="tabbed-content">'
        + "".join(f'<div class="tabbed-block">{block}</div>' for block in parts[1::2])
        + "</div></div>"
    )


def on_post_build(*, config: Any, **_: Any) -> None:
    """Every page as Markdown too, and a list of them in llms.txt, for AI assistants."""
    site = Path(config["site_dir"])
    lines = [f"# {config['site_name']}", "", f"> {config['site_description']}", "", "## Docs", ""]
    for title, name in pages(config["nav"]):
        markdown = (Path(config["docs_dir"]) / name).read_text(encoding="utf-8")
        text = re.sub(r"<!--.*?-->\n*", "", readable(markdown, name, config["repo_url"]))
        (site / name).write_text(text, encoding="utf-8")
        lines.append(f"- [{title}]({config['site_url']}{name}): {first_paragraph(markdown)}")
    (site / "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def pages(nav: list[Any]) -> Iterator[tuple[str, str]]:
    """Title and file of each page in the menu, in order."""
    for entry in nav:
        for title, target in entry.items():
            if isinstance(target, list):
                yield from pages(target)
            else:
                yield title, target
