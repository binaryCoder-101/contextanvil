"""The examples run offline, with scripted model answers, and show what they say they show."""

from __future__ import annotations

import runpy
import subprocess
import sys
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).parents[2] / "examples"


def run(name: str, capsys: pytest.CaptureFixture[str]) -> str:
    runpy.run_path(str(EXAMPLES / name), run_name="__main__")
    return capsys.readouterr().out


@pytest.fixture(autouse=True)
def no_real_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Even if the developer's shell has a key and a model for the examples."""
    for name in (
        "CONTEXTANVIL_EXAMPLE_MODEL",
        "CONTEXTANVIL_EXAMPLE_SMALL_MODEL",
        "LANGFUSE_PUBLIC_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "not-a-key")
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")


@pytest.mark.parametrize("name", ["01_quickstart.py", "02_support_bot.py", "05_routing.py"])
def test_core_examples_run(name: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(name, capsys)


def test_many_tools_agent(capsys: pytest.CaptureFixture[str]) -> None:
    pytest.importorskip("litellm")
    output = run("03_many_tools_agent.py", capsys)
    assert output.count("Tools sent: lookup_order, refund_order\n") == 3
    assert "Answer: Your order was lost" in output


def test_langgraph_agent(capsys: pytest.CaptureFixture[str]) -> None:
    pytest.importorskip("litellm")
    pytest.importorskip("langgraph")
    output = run("04_langgraph_agent/agent.py", capsys)
    assert output.count("context: ") == 2
    assert "lost-orders, order_status" in output
    assert "play_music" not in output
    assert "tools: Order B42" in output
    assert "model: Your order counts as lost" in output


def test_litellm_example(capsys: pytest.CaptureFixture[str]) -> None:
    pytest.importorskip("litellm")
    output = run("06_litellm.py", capsys)
    assert "Hi! How can I help?\n  (gpt-4o-mini," in output
    assert "Refunds take 5 business days.\n  (gpt-4o," in output


def test_tracing_example() -> None:
    pytest.importorskip("opentelemetry.sdk")
    # In a process of its own: a program can choose where its spans go only once.
    done = subprocess.run(
        [sys.executable, str(EXAMPLES / "07_tracing.py")],
        capture_output=True,
        text=True,
        check=True,
    )
    lines = done.stdout.splitlines()
    assert lines[0].startswith("answer a customer ")
    assert lines[1].startswith("  contextanvil.build ")
    assert lines[2].startswith("    contextanvil.normalize ")
    assert "contextanvil.tokens.after" in done.stdout


def test_langfuse_example(capsys: pytest.CaptureFixture[str]) -> None:
    output = run("08_langfuse.py", capsys)
    assert '"tokens_after"' in output and '"item_id": "gift-cards"' in output
    assert "preview" not in output
    assert "Gift cards never expire" not in output


def test_langfuse_helper_hides_texts_unless_asked() -> None:
    from contextanvil import Assembler, Budget

    helper = runpy.run_path(str(EXAMPLES / "08_langfuse.py"))["report_to_langfuse"]
    report = Assembler("gpt-4o-mini", Budget(total=100)).build(query="a private question").report
    report = report.model_copy(update={"warnings": ["cannot read: a private question"]})

    class Span:
        def __init__(self) -> None:
            self.sent, self.ended = "", False

        def start_observation(self, **fields: object) -> Span:
            self.update(**fields)
            return self

        def update(self, **fields: object) -> None:
            self.sent += str(fields)

        def end(self) -> None:
            self.ended = True

    hidden, shown = Span(), Span()
    helper(report, hidden)
    helper(report, shown, previews=True)
    assert "private" not in hidden.sent and "1 warning(s)" in hidden.sent and hidden.ended
    assert shown.sent.count("a private question") == 2
