"""Show ContextAnvil's reports in Langfuse, a monitoring tool for LLM apps.

``report_to_langfuse`` below is a helper to copy into your app. Without keys, this example prints
what it would send:

    uv run python examples/08_langfuse.py

To send it, install the ``langfuse`` package (written for version 5) and set LANGFUSE_PUBLIC_KEY,
LANGFUSE_SECRET_KEY and, if you host Langfuse yourself, LANGFUSE_BASE_URL.
"""

from __future__ import annotations

import json
import os
from typing import Any

from contextanvil import Assembler, Budget, Report


def report_to_langfuse(report: Report, trace: Any, *, previews: bool = False) -> None:
    """Add the report as a step of ``trace``, a Langfuse span.

    The start of each text is only included with ``previews=True``, because it leaves your computer.
    """
    data = report.to_dict()
    hidden = set() if previews else {"preview"}
    decisions = [{k: v for k, v in d.items() if k not in hidden} for d in data["decisions"]]
    step = trace.start_observation(
        name="contextanvil",
        as_type="span",
        metadata={
            "model": report.model,
            "config_hash": report.config_hash,
            "budget": report.budget_effective,
            "tokens_before": report.tokens_before,
            "tokens_after": report.tokens_after,
            "ms": round(sum(t.ms for t in report.timings), 1),
        },
        output={"counts": report.counts(), "decisions": decisions},
    )
    if report.warnings:
        # Warnings can quote an error message, so only their number is sent by default.
        text = "\n".join(report.warnings) if previews else f"{len(report.warnings)} warning(s)"
        step.update(level="WARNING", status_message=text)
    step.end()


class PrintedSpan:
    """Stands in for a Langfuse span and prints what it is given."""

    def start_observation(self, **fields: Any) -> PrintedSpan:
        print(json.dumps(fields, indent=2))
        return self

    def update(self, **fields: Any) -> None:
        print(json.dumps(fields, indent=2))

    def end(self) -> None:
        print("(end of step)")


def answer(question: str, trace: Any) -> None:
    result = Assembler("gpt-4o-mini", Budget(total=120)).build(
        query=question,
        docs=[
            {"id": "refunds", "text": "Refunds take 5 business days."},
            {"id": "gift-cards", "text": "Gift cards never expire."},
        ],
    )
    report_to_langfuse(result.report, trace)
    # Call your model here, with result.messages.


if __name__ == "__main__":
    question = "How long do refunds take?"
    if os.environ.get("LANGFUSE_PUBLIC_KEY"):
        from langfuse import get_client

        langfuse = get_client()
        with langfuse.start_as_current_observation(as_type="span", name="answer") as span:
            answer(question, span)
        langfuse.flush()
        print("Sent to Langfuse.")
    else:
        answer(question, PrintedSpan())
