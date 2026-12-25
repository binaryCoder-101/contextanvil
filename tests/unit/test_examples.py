"""The examples run offline, with scripted model answers, and show what they say they show."""

from __future__ import annotations

import runpy
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).parents[2] / "examples"


def run(name: str, capsys: pytest.CaptureFixture[str]) -> str:
    runpy.run_path(str(EXAMPLES / name), run_name="__main__")
    return capsys.readouterr().out


@pytest.fixture(autouse=True)
def no_real_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Even if the developer's shell has a key and a model for the examples."""
    for name in ("CONTEXTANVIL_EXAMPLE_MODEL", "CONTEXTANVIL_EXAMPLE_SMALL_MODEL"):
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
