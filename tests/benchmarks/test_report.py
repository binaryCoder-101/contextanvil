"""The report's headline compares contextanvil with `full` on the same questions."""

from __future__ import annotations

from typing import Any

from benchmarks.report import headline


def row(
    sample: str,
    strategy: str,
    budget: int | None,
    correct: bool,
    tokens: int,
    error: str | None = None,
) -> dict[str, Any]:
    return {
        "suite": "s",
        "sample_id": sample,
        "strategy": strategy,
        "budget": budget,
        "correct": correct,
        "f1": None,
        "evidence_included": True,
        "prompt_tokens": tokens,
        "cost_usd": None,
        "repaired": False,
        "error": error,
    }


def test_headline_leaves_out_questions_where_full_failed() -> None:
    rows = [
        row("a", "full", None, True, 1000),
        row("b", "full", None, False, 0, error="too many tools"),
        row("a", "contextanvil", 500, True, 400),
        row("b", "contextanvil", 500, False, 450),  # wrong where full could not even run
    ]
    text = headline(rows, "s", [500])
    # over both questions contextanvil would be at 50% and "not reach" full's 100%
    assert text.startswith("contextanvil matches `full` (100%) at a budget of 500")
    assert "400 prompt tokens instead of 1,000" in text
    assert "Compared on the 1 questions where `full` ran; it failed on the other 1" in text


def test_headline_without_failures_uses_every_question() -> None:
    rows = [
        row("a", "full", None, True, 1000),
        row("b", "full", None, False, 1000),
        row("a", "contextanvil", 500, True, 400),
        row("b", "contextanvil", 500, False, 400),
    ]
    text = headline(rows, "s", [500])
    assert text.startswith("contextanvil matches `full` (50%)")
    assert "Compared on" not in text
