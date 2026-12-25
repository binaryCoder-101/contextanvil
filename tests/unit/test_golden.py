"""Golden snapshots: default-config output must not change by accident.

``tests/fixtures/golden.json`` was first written by the M2 code. It was regenerated once, in
Milestone 4, when the default order of documents changed on purpose (best first): 2 of the 19
cases changed, and only in the order of their documents. It holds the messages, tools,
decisions and token counts for the M2 examples and the assembler test fixtures. Timings,
warnings and the config hash are left out: timings vary per run, and new settings legitimately
change the hash.

Regenerating the file throws the old reference away, so do it only for an intended change of
default behaviour:  ``uv run python -m tests.unit.test_golden``
"""

from __future__ import annotations

import contextlib
import io
import json
import runpy
from collections.abc import Callable
from typing import Any

import pytest

from contextanvil import Assembler, AssemblerConfig, AssemblyResult, Budget, Item, SectionLimit
from tests.conftest import FIXTURES
from tests.unit.test_assembler import DOCS, HISTORY, QUERY, SYSTEM, TOOLS

GOLDEN = FIXTURES / "golden.json"
EXAMPLES = FIXTURES.parent.parent / "examples"


def _run_example(name: str) -> dict[str, Any]:
    with contextlib.redirect_stdout(io.StringIO()):
        return runpy.run_path(str(EXAMPLES / name))


def _quickstart() -> AssemblyResult:
    return _run_example("01_quickstart.py")["result"]


def _support_bot(total: int) -> AssemblyResult:
    ex = _run_example("02_support_bot.py")
    tools = [ex["tool_schema"](*spec) for spec in ex["TOOL_SPECS"]]
    tools += [
        ex["tool_schema"](name, f"{name.replace('_', ' ').capitalize()}.", [])
        for name in ex["FILLER_TOOLS"]
    ]
    budget = Budget(
        total=total,
        reserve_output=300,
        sections={"tools": SectionLimit(min=60, max=total // 3), "docs": SectionLimit(min=100)},
    )
    return Assembler(model="gpt-4o-mini", budget=budget).build(
        query="My order 7781 still hasn't arrived. Can I get a refund?",
        system="You are a friendly support agent for an online home-goods shop. Be concise.",
        history=ex["build_history"](),
        docs=[{"id": key, "text": text} for key, text in ex["ARTICLES"].items()],
        tools=tools,
    )


def _fixture(
    total: int,
    reserve: int = 0,
    *,
    model: str = "gpt-4o-mini",
    config: dict[str, Any] | None = None,
    system: Any = SYSTEM,
    sections: dict[Any, SectionLimit] | None = None,
) -> AssemblyResult:
    asm = Assembler(
        model=model,
        budget=Budget(total=total, reserve_output=reserve, sections=sections or {}),
        config=AssemblerConfig.from_dict(config or {}),
    )
    return asm.build(query=QUERY, system=system, history=HISTORY, docs=DOCS, tools=TOOLS)


SYSTEM_ITEMS = [
    Item(id="persona", section="system", content="You are a support agent.", pinned=True),
    Item(id="tone", section="system", content="Be kind and brief."),
    Item(section="system", content={"role": "developer", "content": "Never guess."}),
]

CASES: dict[str, Callable[[], AssemblyResult]] = {
    "example-01": _quickstart,
    "example-02-4000": lambda: _support_bot(4000),
    "example-02-1800": lambda: _support_bot(1800),
    "example-02-900": lambda: _support_bot(900),
    "fixture-20000": lambda: _fixture(20_000),
    "fixture-2000": lambda: _fixture(2000),
    "fixture-800": lambda: _fixture(800),
    "fixture-600": lambda: _fixture(600),
    "fixture-400-reserve-100": lambda: _fixture(400, 100),
    "fixture-250": lambda: _fixture(250),
    "fixture-150": lambda: _fixture(150),
    "section-limits": lambda: _fixture(
        3000, sections={"tools": SectionLimit(max=60), "docs": SectionLimit(min=50)}
    ),
    "relevance-order": lambda: _fixture(
        20_000, config={"ordering": "relevance", "docs_role": "system"}
    ),
    "relevance-order-tight": lambda: _fixture(500, config={"ordering": "relevance"}),
    "no-compression": lambda: _fixture(400, 100, config={"compression": {"enabled": False}}),
    "system-items": lambda: _fixture(1000, system=SYSTEM_ITEMS),
    "system-items-tight": lambda: _fixture(150, system=SYSTEM_ITEMS),
    "no-system": lambda: _fixture(600, system=None),
    "heuristic-tokenizer": lambda: _fixture(600, model="my-local-model"),
}


def snapshot(result: AssemblyResult) -> dict[str, Any]:
    return {
        "messages": result.messages,
        "tools": result.tools,
        "total_tokens": result.total_tokens,
        "decisions": [d.model_dump(mode="json") for d in result.report.decisions],
    }


def test_golden_file_covers_every_case() -> None:
    assert set(json.loads(GOLDEN.read_text(encoding="utf-8"))) == set(CASES)


@pytest.mark.parametrize("name", CASES)
def test_output_is_byte_identical(name: str) -> None:
    expected = json.loads(GOLDEN.read_text(encoding="utf-8"))[name]
    # Compare serialized text, not dicts: key order is part of "byte-identical".
    assert json.dumps(snapshot(CASES[name]())) == json.dumps(expected)


if __name__ == "__main__":
    data = {name: snapshot(case()) for name, case in CASES.items()}
    GOLDEN.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(data)} snapshots to {GOLDEN}")
