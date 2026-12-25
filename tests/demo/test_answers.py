"""The answers stored for the scenarios, and the script that computes them."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from benchmarks.config import BenchConfig, SuiteConfig
from benchmarks.llm import FakeLLM
from benchmarks.results import read_parquet
from demo.api import precompute
from demo.api.answers import ANSWERS_FILE, BUDGET_STEPS, STRATEGIES, Answers, nearest_step
from demo.api.scenarios import load_scenarios


def test_nearest_step_compares_ratios() -> None:
    assert [nearest_step(b) for b in (1, 1000, 1400, 1500, 24_000, 10**6)] == [
        1000,
        1000,
        1000,
        2000,
        32000,
        32000,
    ]


def test_missing_answers_stop_the_server(tmp_path: Path) -> None:
    rows = read_parquet(ANSWERS_FILE)
    precompute.write_parquet(rows[1:], tmp_path / "a.parquet")
    with pytest.raises(ValueError, match=r"has no answer for .*precompute"):
        Answers.load(tmp_path / "a.parquet", load_scenarios())


def plan_config() -> BenchConfig:
    return BenchConfig(
        suites=(SuiteConfig(name="doc_qa", questions=1),),
        budgets=BUDGET_STEPS,
        strategies=STRATEGIES,
        answer_model="gpt-4o-mini",
    )


def test_the_stored_answers_belong_to_the_current_prompts() -> None:
    """If this fails, a scenario or the library changed: run ``demo.api.precompute`` again."""
    plan = precompute.make_plan(load_scenarios(), "gpt-4o-mini")
    fresh = precompute.compute_rows(plan_config(), plan, FakeLLM(), "fake-llm", fake=True)
    names = ("scenario_id", "strategy", "budget_step", "prompt_tokens")
    stored = [tuple(r[n] for n in names) for r in read_parquet(ANSWERS_FILE)]
    assert stored == [tuple(r[n] for n in names) for r in fresh]
    assert len(stored) == 4 * 4 * 6


def test_the_same_request_is_sent_once() -> None:
    class Counting(FakeLLM):
        calls = 0

        def complete(self, request: Any, sample: Any) -> Any:
            self.calls += 1
            return super().complete(request, sample)

    llm = Counting()
    plan = precompute.make_plan(load_scenarios(), "gpt-4o-mini")
    rows = precompute.compute_rows(plan_config(), plan, llm, "m", fake=True)
    assert llm.calls < len(rows) == 96
    full = [r for r in rows if r["strategy"] == "full" and r["scenario_id"] == "long-chat"]
    assert len({r["answer"] for r in full}) == 1


def test_precompute_asks_before_it_spends(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_model(*args: Any) -> Any:
        raise AssertionError("a paid model was created without permission")

    class EmptyCache:
        def __init__(self, directory: str) -> None: ...
        def __contains__(self, key: str) -> bool:
            return False

        def close(self) -> None: ...

    monkeypatch.setattr(precompute, "LiteLLMBackend", no_model)
    monkeypatch.setattr(precompute, "LLMCache", EmptyCache)
    monkeypatch.setattr(precompute, "load_dotenv", lambda: None)
    monkeypatch.setattr(precompute, "confirm", lambda prompt: False)
    output = tmp_path / "a.parquet"
    assert precompute.main(["--output", str(output)]) == 1
    assert "Estimated cost: $" in capsys.readouterr().out
    assert not output.exists()


def test_fake_answers_are_marked_as_placeholders(tmp_path: Path) -> None:
    output = tmp_path / "a.parquet"
    assert precompute.main(["--fake-llm", "--output", str(output)]) == 0
    rows = read_parquet(output)
    assert {(r["placeholder"], r["model"], r["cost_usd"]) for r in rows} == {
        (True, "fake-llm", None)
    }
