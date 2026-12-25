"""The models behind the ablation strategies, and that planning a run never pays."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from benchmarks.config import SuiteConfig
from benchmarks.cost import Estimate, PlannedSummaries, Prices
from benchmarks.llm import LLMRequest, LLMResponse
from benchmarks.models import Summaries, fake_models, real_models, remember
from benchmarks.routing import HashingEncoder
from benchmarks.strategies import make_strategy
from benchmarks.suites import load_suite
from benchmarks.suites.base import Sample

from benchmarks import run as run_module
from contextanvil.compressors.summarize import SUMMARY_PREFIX

MODEL = "gpt-4o-mini"
CHAT = SuiteConfig(name="long_conversation", questions=1, sizes=(60,))
ASK = [{"role": "user", "content": "summarize this"}]


class PaidModel:
    """Records what it is asked. Every call costs ten cents."""

    def __init__(self, error: Exception | None = None) -> None:
        self.requests: list[LLMRequest] = []
        self.error = error

    def complete(self, request: LLMRequest, sample: Sample) -> LLMResponse:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return LLMResponse("They like tea.", cost_usd=0.1)


def test_planning_notes_each_call_once_and_uses_the_cache() -> None:
    summaries = Summaries("openai/gpt-4o-mini", 0, lambda key: None)
    assert summaries.llm is None
    assert len(summaries(ASK, 50).split()) == 50
    summaries(ASK, 50)
    assert summaries.planned == PlannedSummaries(1, summaries.planned.prompt_tokens, 50)
    assert summaries.planned.prompt_tokens > 0

    cached = Summaries("openai/gpt-4o-mini", 0, lambda key: LLMResponse("from the cache"))
    assert cached(ASK, 50) == "from the cache"
    assert cached.planned == PlannedSummaries()


def test_with_a_model_the_spend_is_counted() -> None:
    summaries = Summaries(MODEL, 0, lambda key: None)
    summaries.llm = PaidModel()
    assert summaries(ASK, 50) == "They like tea."
    assert (summaries.calls, summaries.cost_usd, summaries.failed) == (1, 0.1, 0)
    summaries.llm = PaidModel(RuntimeError("rate limited"))
    with pytest.raises(RuntimeError):
        summaries(ASK, 50)
    assert (summaries.calls, summaries.failed) == (1, 1)


def test_the_placeholder_is_not_reused_after_planning() -> None:
    summaries = Summaries(MODEL, 0, lambda key: None)
    models = real_models(HashingEncoder, summaries)
    strategy = make_strategy("contextanvil-summary", MODEL, 256, HashingEncoder, models=models)
    sample = load_suite(CHAT, 0)[0]
    planned = strategy.assemble(sample, 1000)
    assert summaries.planned.calls == 1
    summaries.llm = model = PaidModel()
    real = strategy.assemble(sample, 1000)
    assert len(model.requests) == 1
    assert any(m["content"] == SUMMARY_PREFIX + "They like tea." for m in real.messages)
    assert real.prompt_tokens < planned.prompt_tokens <= 1000


def test_summaries_are_part_of_the_estimate() -> None:
    plain = Estimate(10, 10, 0, 100, Prices(1e-6, 2e-6))
    assert (plain.paid_calls, plain.high_usd) == (0, 0.0)
    more = Estimate(10, 10, 0, 100, Prices(1e-6, 2e-6), 0, PlannedSummaries(3, 6000, 600))
    assert more.paid_calls == 3
    assert more.low_usd == pytest.approx(0.006)
    assert more.high_usd == pytest.approx(0.0072)
    assert "Summaries: 3 more new calls, 6,000 prompt tokens" in more.describe("m")


def test_a_refused_run_with_summaries_pays_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("diskcache")

    def no_backend(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("the model must not be contacted")

    monkeypatch.setattr(run_module, "LiteLLMBackend", no_backend)
    monkeypatch.setattr(run_module, "load_dotenv", lambda: None)
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    config = {
        "answer_model": MODEL,
        "budgets": [1000],
        "strategies": ["contextanvil-summary"],
        "suites": [CHAT.model_dump(mode="json")],
        "cache_dir": str(tmp_path / "cache"),
        "output_dir": str(tmp_path / "results"),
    }
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    assert run_module.main(["--config", str(path)]) == 1
    out = capsys.readouterr().out
    assert "Summaries: 1 more new calls" in out and "nothing was sent" in out
    assert not (tmp_path / "results").exists()


def test_the_reranker_scores_each_pair_once() -> None:
    seen: list[str] = []

    def model(query: str, texts: Any) -> list[float]:
        seen.extend(texts)
        return [float(len(t)) for t in texts]

    predict = remember(model)
    assert predict("q", ["a", "bb", "a"]) == [1.0, 2.0, 1.0]
    assert predict("q", ["bb", "ccc"]) == [2.0, 3.0]
    assert seen == ["a", "bb", "ccc"]


def test_model_strategies_need_models_and_do_what_they_say() -> None:
    with pytest.raises(ValueError, match="needs models"):
        make_strategy("contextanvil-embedding", MODEL, 256, HashingEncoder)
    docs = load_suite(SuiteConfig(name="doc_qa", questions=1, sizes=(100,)), 0)[0]
    tools = load_suite(SuiteConfig(name="tool_selection", questions=1, sizes=(200,)), 0)[0]

    def build(name: str, sample: Sample, budget: int) -> Any:
        strategy = make_strategy(name, MODEL, 256, HashingEncoder, models=fake_models())
        return strategy.assemble(sample, budget)

    base = build("contextanvil", docs, 1000)
    assert base.items_compressed > 0
    assert build("contextanvil-no-compression", docs, 1000).items_compressed == 0
    assert build("contextanvil-llmlingua", docs, 1000).messages != base.messages
    assert build("contextanvil-reranker", docs, 1000).messages != base.messages
    assert build("contextanvil-no-tools-retrieval", tools, 1000).tools != (
        build("contextanvil", tools, 1000).tools
    )
