"""End to end: the run command with the fake model, the cost gate, results and the report."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from benchmarks.config import SMOKE_MAX_SAMPLES, BenchConfig, SuiteConfig
from benchmarks.llm import LLMRequest, LLMResponse
from benchmarks.routing import HashingEncoder
from benchmarks.runner import estimate, make_jobs, run_jobs
from benchmarks.strategies import make_strategy
from benchmarks.suites import load_suite
from benchmarks.suites.base import Sample

from benchmarks import run as run_module

TINY = {
    "answer_model": "gpt-4o-mini",
    "budgets": [1500, 3000],
    "strategies": ["full", "truncate", "contextanvil", "contextanvil-routed"],
    "suites": [
        {"name": "tool_selection", "questions": 2, "sizes": [10, 50]},
        {"name": "doc_qa", "questions": 2, "sizes": [20]},
        {"name": "long_conversation", "questions": 2, "sizes": [20]},
        {"name": "mixed_intent", "questions": 1},
    ],
}


def write_config(tmp_path: Path, **overrides: Any) -> Path:
    path = tmp_path / "config.yaml"
    data = {**TINY, "cache_dir": str(tmp_path / "cache"), **overrides}
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def tiny_jobs(config: BenchConfig) -> list[Any]:
    strategies = [make_strategy(n, "gpt-4o-mini", 256, HashingEncoder) for n in config.strategies]
    samples = load_suite(SuiteConfig(name="doc_qa", questions=2, sizes=(20,)), 0)
    return make_jobs(samples, strategies, config.budgets)


def test_full_runs_once_per_sample_and_the_others_once_per_budget() -> None:
    config = BenchConfig.model_validate(TINY)
    jobs = tiny_jobs(config)
    assert sum(j.strategy.name == "full" for j in jobs) == 2
    assert {j.budget for j in jobs if j.strategy.name == "full"} == {None}
    assert sum(j.strategy.name == "truncate" for j in jobs) == 4


def test_a_failed_call_becomes_an_error_row_and_the_run_goes_on() -> None:
    config = BenchConfig.model_validate(TINY)
    jobs = tiny_jobs(config)
    broken = jobs[0].sample.id

    class Flaky:
        def complete(self, request: LLMRequest, sample: Sample) -> LLMResponse:
            if sample.id == broken:
                raise RuntimeError("rate limited")
            return LLMResponse("x")

    rows = run_jobs(config, jobs, Flaky(), "m")
    assert len(rows) == len(jobs)
    failed = [r for r in rows if r["error"] is not None]
    assert {r["sample_id"] for r in failed} == {broken}
    assert len(failed) == sum(j.sample.id == broken for j in jobs)
    assert all(not r["correct"] and "rate limited" in r["error"] for r in failed)
    assert all(r["error"] is None for r in rows if r["sample_id"] != broken)


def test_rows_come_back_in_job_order_with_concurrency() -> None:
    config = BenchConfig.model_validate({**TINY, "concurrency": 3})
    jobs = tiny_jobs(config)

    class Echo:
        def complete(self, request: LLMRequest, sample: Sample) -> LLMResponse:
            return LLMResponse(sample.id)

    rows = run_jobs(config, jobs, Echo(), "m")
    assert [(r["sample_id"], r["strategy"], r["budget"]) for r in rows] == [
        (j.sample.id, j.strategy.name, j.budget) for j in jobs
    ]


def test_a_request_repeated_in_one_run_is_sent_once() -> None:
    config = BenchConfig.model_validate({**TINY, "concurrency": 4})
    jobs = tiny_jobs(config)
    twice = [*jobs, *jobs]  # every request appears twice
    sent: list[str] = []

    class Counting:
        def complete(self, request: LLMRequest, sample: Sample) -> LLMResponse:
            sent.append(request.cache_key())
            return LLMResponse(f"reply {len(sent)}", cost_usd=0.01)

    rows = run_jobs(config, twice, Counting(), "m")
    assert len(sent) == len(set(sent))  # no request was sent twice
    first, second = rows[: len(jobs)], rows[len(jobs) :]
    assert all(a["reply"] == b["reply"] for a, b in zip(first, second, strict=True))
    assert all(b["cached"] for b in second)  # reused replies are not new spend


def test_estimate_counts_a_repeated_request_once() -> None:
    config = BenchConfig.model_validate(TINY)
    jobs = tiny_jobs(config)
    once = estimate(config, jobs, lambda key: False)
    twice = estimate(config, [*jobs, *jobs], lambda key: False)
    assert twice.calls == 2 * once.calls
    assert twice.repeated_calls == once.repeated_calls + len(jobs)
    assert twice.new_calls == once.new_calls
    assert twice.prompt_tokens == once.prompt_tokens


def test_estimate_skips_cached_calls() -> None:
    config = BenchConfig.model_validate(TINY)
    jobs = tiny_jobs(config)
    nothing = estimate(config, jobs, lambda key: False)
    everything = estimate(config, jobs, lambda key: True)
    assert nothing.calls == everything.calls == len(jobs)
    assert nothing.cached_calls == 0 and nothing.prompt_tokens > 0
    assert everything.new_calls == 0 and everything.prompt_tokens == 0


def test_fake_run_end_to_end_writes_results_and_a_report(tmp_path: Path) -> None:
    pytest.importorskip("pyarrow")
    pytest.importorskip("matplotlib")
    from benchmarks.report import build_report
    from benchmarks.results import load_latest

    out = tmp_path / "results"
    argv = ["--config", str(write_config(tmp_path)), "--fake-llm", "--output-dir", str(out)]
    assert run_module.main(argv) == 0
    latest, rows = load_latest(out)
    assert latest["fake_llm"] and latest["model"] == "fake-llm"
    assert set(rows) == {"tool_selection", "doc_qa", "long_conversation", "mixed_intent"}
    all_rows = [r for suite_rows in rows.values() for r in suite_rows]
    assert all(r["error"] is None for r in all_rows)
    assert all(r["prompt_tokens"] <= r["budget"] for r in all_rows if r["budget"] is not None)
    # The fake model is right exactly when the evidence reached the prompt.
    scored = [r for r in all_rows if r["true_profile"] != "chitchat"]
    assert all(r["correct"] == r["evidence_included"] for r in scored)

    report = build_report(out)
    text = report.read_text(encoding="utf-8")
    assert "Fake model" in text and "## Routing (mixed-intent suite)" in text
    for suite in rows:
        assert (out / "charts" / f"{suite}.svg").is_file()
        assert (out / "charts" / f"{suite}.png").is_file()


def test_two_fake_runs_give_the_same_answers(tmp_path: Path) -> None:
    pytest.importorskip("pyarrow")
    from benchmarks.results import load_latest

    config = write_config(tmp_path)
    stable = ("sample_id", "strategy", "budget", "correct", "prompt_tokens", "reply")
    results = []
    for name in ("a", "b"):
        out = tmp_path / name
        run_module.main(["--config", str(config), "--fake-llm", "--output-dir", str(out)])
        _, rows = load_latest(out)
        results.append({s: [tuple(r[k] for k in stable) for r in rs] for s, rs in rows.items()})
    assert results[0] == results[1]


def test_smoke_caps_samples_and_budgets(tmp_path: Path) -> None:
    pytest.importorskip("pyarrow")
    from benchmarks.results import load_latest

    config = write_config(
        tmp_path,
        budgets=[1000, 2000, 4000],
        suites=[{"name": "tool_selection", "questions": 30, "sizes": [10]}],
        strategies=["truncate"],
    )
    out = tmp_path / "smoke"
    run_module.main(["--config", str(config), "--smoke", "--fake-llm", "--output-dir", str(out)])
    latest, rows = load_latest(out)
    assert latest["config"]["budgets"] == [1000, 2000]
    assert len({r["sample_id"] for r in rows["tool_selection"]}) == SMOKE_MAX_SAMPLES


def test_a_real_run_asks_first_and_sends_nothing_if_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("diskcache")

    def no_backend(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("the model must not be contacted")

    monkeypatch.setattr(run_module, "LiteLLMBackend", no_backend)
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    monkeypatch.chdir(tmp_path)  # no .env is read from the repository
    config = write_config(tmp_path, strategies=["truncate"], router_encoder="hashing")
    assert run_module.main(["--config", str(config), "--output-dir", str(tmp_path / "r")]) == 1
    printed = capsys.readouterr().out
    assert "Estimated cost" in printed and "Cancelled" in printed
    assert not (tmp_path / "r" / "latest.json").exists()


def test_an_approved_real_run_calls_the_model_once_then_uses_the_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("diskcache")
    pytest.importorskip("pyarrow")
    from benchmarks.results import load_latest

    calls: list[str] = []

    class Backend:
        def complete(self, request: LLMRequest, sample: Sample) -> LLMResponse:
            calls.append(sample.id)
            return LLMResponse("I don't know.", prompt_tokens=1, cost_usd=0.001)

    monkeypatch.setattr(run_module, "LiteLLMBackend", Backend)
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    monkeypatch.chdir(tmp_path)
    config = write_config(
        tmp_path,
        strategies=["truncate"],
        suites=[{"name": "doc_qa", "questions": 2, "sizes": [20]}],
    )
    out = tmp_path / "r"
    assert run_module.main(["--config", str(config), "--output-dir", str(out)]) == 0
    first = len(calls)
    assert first == 4  # 2 samples x 2 budgets
    assert run_module.main(["--config", str(config), "--output-dir", str(out)]) == 0
    assert len(calls) == first  # every reply came from the cache
    assert "0 new" in capsys.readouterr().out
    _, rows = load_latest(out)
    assert all(r["cached"] and r["cost_usd"] == 0.001 for r in rows["doc_qa"])


def test_dotenv_does_not_override_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = tmp_path / ".env"
    env.write_text('# comment\nCA_TEST_KEY="from-file"\nCA_TEST_OTHER=x\n', encoding="utf-8")
    monkeypatch.setenv("CA_TEST_OTHER", "from-shell")
    monkeypatch.delenv("CA_TEST_KEY", raising=False)
    run_module.load_dotenv(env)
    import os

    assert os.environ["CA_TEST_KEY"] == "from-file"
    assert os.environ["CA_TEST_OTHER"] == "from-shell"
    monkeypatch.delenv("CA_TEST_KEY")


def test_latest_json_is_valid_json(tmp_path: Path) -> None:
    pytest.importorskip("pyarrow")
    out = tmp_path / "r"
    run_module.main(
        ["--config", str(write_config(tmp_path)), "--fake-llm", "--output-dir", str(out)]
    )
    data = json.loads((out / "latest.json").read_text(encoding="utf-8"))
    assert {"created", "model", "config", "files", "summary"} <= set(data)
