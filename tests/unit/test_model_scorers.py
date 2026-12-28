"""Model-based scorers with fake models: no downloads, no network."""

from __future__ import annotations

import sys
import threading
import time
from collections.abc import Sequence
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from contextanvil import Assembler, AssemblerConfig, Budget, Item, MissingExtraError, Section
from contextanvil._timeout import TimeLimit
from contextanvil.encoder import CachedEncoder, load_encoder
from contextanvil.scorers import (
    EmbeddingScorer,
    FallbackScorer,
    LexicalScorer,
    RerankerScorer,
    ToolScorer,
    composite,
    default_scorer,
    reranker,
    resolve_scoring,
)

TOPICS = {"refund": 0, "money": 0, "back": 0, "ship": 1, "parcel": 1, "weather": 2, "rain": 2}


class TopicEncoder:
    """Knows that "money back" and "refund" mean the same. Counts the texts it was given."""

    def __init__(self) -> None:
        self.batches: list[list[str]] = []

    def encode(self, sentences: list[str]) -> Any:
        self.batches.append(list(sentences))
        rows = np.zeros((len(sentences), 3))
        for row, text in enumerate(sentences):
            for word, topic in TOPICS.items():
                rows[row, topic] += text.lower().count(word)
        return rows


class Slow:
    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self.calls = 0

    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        self.calls += 1
        time.sleep(self.seconds)
        return {item.id: 0.123 for item in items}


def doc(item_id: str, text: str) -> Item:
    return Item(id=item_id, section=Section.DOCS, content=text)


def tool(name: str, description: str) -> Item:
    schema = {"type": "function", "function": {"name": name, "description": description}}
    return Item(id=name, section=Section.TOOLS, content=schema)


DOCS = [doc("r", "Refund policy."), doc("s", "We ship today."), doc("w", "Rain and weather.")]
QUERY = "Can I get my money back?"  # shares no word with "Refund policy."


# --- time limit ------------------------------------------------------------------------------


def test_time_limit_passes_results_and_errors_through() -> None:
    limit = TimeLimit(5)
    assert limit.run(lambda: "ok") == "ok"
    with pytest.raises(KeyError):
        limit.run(lambda: {}["missing"])
    with pytest.raises(ValueError):
        TimeLimit(0)


def test_time_limit_refuses_new_calls_while_a_late_one_runs() -> None:
    limit, release = TimeLimit(0.02), threading.Event()
    with pytest.raises(TimeoutError, match="no result within 20 ms"):
        limit.run(release.wait)
    with pytest.raises(TimeoutError, match="still running"):
        limit.run(lambda: "never started")
    release.set()
    assert limit._late is not None
    limit._late.join(5)
    limit.timeout_s = 5
    assert limit.run(lambda: "ok") == "ok"


# --- embeddings ------------------------------------------------------------------------------


def test_embedding_scorer_finds_meaning_that_bm25_misses() -> None:
    assert LexicalScorer().score(QUERY, DOCS)["r"] == 0.0
    scores = EmbeddingScorer(TopicEncoder()).score(QUERY, DOCS)
    assert scores == {"r": 1.0, "s": 0.0, "w": 0.0}


def test_embedding_floor_stretches_the_useful_range() -> None:
    mixed = [doc("m", "refund ship")]  # 45 degrees from the query: similarity 0.7071
    encoder = CachedEncoder(TopicEncoder())
    assert EmbeddingScorer(encoder).score("refund", mixed) == {"m": 0.7071}
    assert EmbeddingScorer(encoder, floor=0.5).score("refund", mixed) == {"m": 0.4142}
    assert EmbeddingScorer(encoder, floor=0.8).score("refund", mixed) == {"m": 0.0}
    with pytest.raises(ValueError):
        EmbeddingScorer(encoder, floor=1.0)


def test_embedding_scorer_without_items_or_vectors() -> None:
    encoder = TopicEncoder()
    scorer = EmbeddingScorer(encoder)
    assert scorer.score(QUERY, []) == {}
    assert encoder.batches == []
    assert scorer.score("nothing known", DOCS) == {"r": 0.0, "s": 0.0, "w": 0.0}  # no NaN


def test_each_text_is_encoded_once() -> None:
    inner = TopicEncoder()
    scorer = EmbeddingScorer(inner)
    twins = [*DOCS, doc("r2", "Refund policy.")]
    first = scorer.score(QUERY, twins)
    assert inner.batches == [[QUERY, *(d.content for d in DOCS)]]  # one batch, no duplicate
    assert first["r"] == first["r2"]
    assert scorer.score(QUERY, twins) == first
    assert len(inner.batches) == 1
    scorer.score("refund?", twins)
    assert inner.batches[1] == ["refund?"]  # only the new query


def test_cached_encoder_handles_an_empty_list() -> None:
    assert CachedEncoder(TopicEncoder()).encode([]).shape == (0, 0)


# --- reranker --------------------------------------------------------------------------------


def test_reranker_scores_are_squashed_into_range() -> None:
    raw = {"Refund policy.": 1e9, "We ship today.": 0.0, "Rain and weather.": -11.0}
    scores = RerankerScorer(lambda q, texts: [raw[t] for t in texts]).score(QUERY, DOCS)
    assert scores == {"r": 1.0, "s": 0.5, "w": 0.000017}
    assert RerankerScorer(lambda q, texts: []).score(QUERY, []) == {}


def test_reranker_keeps_the_ranking_of_very_low_scores() -> None:
    # Real scores for "Can I get my money back for a broken lamp?". Rounded to four digits all
    # three became 0, and the right document (the second) was dropped with room to spare.
    raw = [-11.26, -10.13, -11.35]
    scores = RerankerScorer(lambda q, texts: raw).score(QUERY, DOCS)
    assert scores["s"] > 2 * scores["r"] > 0 and scores["w"] > 0


@pytest.mark.parametrize("bad", [[1.0], [1.0, 2.0, float("nan")]])
def test_reranker_rejects_a_broken_model(bad: list[float]) -> None:
    with pytest.raises(ValueError):
        RerankerScorer(lambda q, texts: bad).score(QUERY, DOCS)


@pytest.mark.parametrize("downloaded", [True, False])
def test_a_downloaded_model_file_is_used_without_the_network(
    monkeypatch: pytest.MonkeyPatch, downloaded: bool
) -> None:
    asked: list[str] = []

    def hf_hub_download(repo: str, name: str, local_files_only: bool = False) -> str:
        asked.append("disk" if local_files_only else "network")
        if local_files_only and not downloaded:
            raise FileNotFoundError(name)
        return f"/cache/{repo}/{name}"

    hub = SimpleNamespace(hf_hub_download=hf_hub_download)
    monkeypatch.setitem(sys.modules, "huggingface_hub", hub)
    assert reranker._model_file("org/m", "tokenizer.json") == "/cache/org/m/tokenizer.json"
    assert asked == (["disk"] if downloaded else ["disk", "network"])


def test_auto_backend_uses_torch_when_there_is_no_onnx_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_file(name: str) -> Any:
        raise FileNotFoundError("onnx/model.onnx")

    monkeypatch.setattr(reranker, "load_onnx_reranker", no_file)
    monkeypatch.setattr(reranker, "load_torch_reranker", lambda name: f"torch:{name}")
    assert reranker.load_reranker("m") == "torch:m"
    assert reranker.load_reranker("m", "torch") == "torch:m"
    with pytest.raises(FileNotFoundError):
        reranker.load_reranker("m", "onnx")


# --- fallback and tools ----------------------------------------------------------------------


def test_fallback_on_timeout_uses_bm25_and_warns() -> None:
    slow = Slow(0.3)
    scorer = FallbackScorer(slow, LexicalScorer(), timeout_s=0.02)
    scores, warnings = scorer.score_with_warnings("refund", DOCS)
    assert scores == LexicalScorer().score("refund", DOCS)
    assert "Slow failed on docs (TimeoutError" in warnings[0] and "LexicalScorer" in warnings[0]
    scorer.score("refund", DOCS)
    assert slow.calls == 1  # the late call is still busy, so no second one was started
    assert scorer.score_with_warnings("refund", []) == ({}, [])


def test_tool_scorer_with_embeddings_keeps_always_include() -> None:
    tools = [tool("issue_refund", "Refund a payment"), tool("forecast", "Weather"), tool("esc", "")]
    scorer = ToolScorer(["esc"], EmbeddingScorer(TopicEncoder()))
    assert scorer.score(QUERY, tools) == {"issue_refund": 1.0, "forecast": 0.0, "esc": 1.0}


def test_tool_scorer_passes_warnings_on_and_still_includes() -> None:
    failing = FallbackScorer(Slow(0.2), LexicalScorer(), 0.01)
    scores, warnings = ToolScorer(["esc"], failing).score_with_warnings("x", [tool("esc", "")])
    assert scores == {"esc": 1.0} and len(warnings) == 1


# --- choosing scorers from the config -----------------------------------------------------------


def config(**scoring: Any) -> AssemblerConfig:
    return AssemblerConfig.from_dict({"scoring": scoring})


def pretend_installed(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    monkeypatch.setattr(
        composite.importlib.util, "find_spec", lambda name: object() if name in names else None
    )


@pytest.mark.parametrize(
    ("installed", "docs", "tools"),
    [
        ((), "lexical", "lexical"),
        (("sentence_transformers",), "embedding", "embedding"),
        (("sentence_transformers", "onnxruntime"), "reranker", "embedding"),
    ],
)
def test_auto_picks_what_is_installed(
    monkeypatch: pytest.MonkeyPatch, installed: tuple[str, ...], docs: str, tools: str
) -> None:
    pretend_installed(monkeypatch, *installed)
    resolved = resolve_scoring(config(docs="auto", tools="auto", history="auto").scoring)
    assert (resolved.docs, resolved.tools, resolved.history) == (docs, tools, tools)


def test_the_report_hash_names_the_resolved_scorers(monkeypatch: pytest.MonkeyPatch) -> None:
    pretend_installed(monkeypatch)
    budget = Budget(total=500)
    auto = Assembler("gpt-4o-mini", budget, config(docs="auto", tools="auto"))
    lexical = Assembler("gpt-4o-mini", budget, config())
    assert auto.config.config_hash() == lexical.config.config_hash()


def test_defaults_load_no_model() -> None:
    scorer = default_scorer(AssemblerConfig())
    assert isinstance(scorer.routes[Section.DOCS][0][0], LexicalScorer)
    tools = scorer.routes[Section.TOOLS][0][0]
    assert isinstance(tools, ToolScorer) and isinstance(tools.relevance, LexicalScorer)


def test_embedding_everywhere_shares_one_encoder() -> None:
    inner = TopicEncoder()
    scorer = default_scorer(
        config(docs="embedding", tools="embedding", history="embedding", embedding_floor=0.0),
        encoder=inner,
    )
    items = [*DOCS, tool("issue_refund", "Refund a payment")]
    items.append(Item(id="h", section=Section.HISTORY, content="Refund?", metadata={"turn": 0}))
    scores, warnings = scorer.score_all(QUERY, items)
    assert warnings == []
    assert scores["r"] == scores["issue_refund"] == scores["h"] == 1.0
    assert sum(batch.count(QUERY) for batch in inner.batches) == 1


def test_reranker_for_docs_and_a_failure_during_a_build() -> None:
    calls = 0

    def model(query: str, texts: Sequence[str]) -> list[float]:
        nonlocal calls
        calls += 1
        if calls > 2:
            raise RuntimeError("out of memory")
        return [5.0 if "Refund" in t else -20.0 for t in texts]

    cfg = config(docs="reranker")
    asm = Assembler(
        "gpt-4o-mini", Budget(total=500), cfg, scorer=default_scorer(cfg, reranker=model)
    )
    docs = {str(d.id): str(d.content) for d in DOCS}
    inputs = {"query": QUERY, "docs": [{"id": k, "text": v} for k, v in docs.items()]}
    result = asm.build(**inputs)
    assert not any("failed" in w for w in result.report.warnings)
    assert {d.item_id: d.score for d in result.report.decisions if d.item_id == "r"} == {
        "r": 0.993307
    }
    broken = asm.build(**inputs)
    assert any("RerankerScorer failed on docs" in w for w in broken.report.warnings)
    assert broken.total_tokens <= 500


def test_a_model_that_cannot_load_warns_in_every_build(monkeypatch: pytest.MonkeyPatch) -> None:
    def offline(name: str, feature: str) -> Any:
        raise OSError("no network")

    monkeypatch.setattr(composite, "load_encoder", offline)
    asm = Assembler("gpt-4o-mini", Budget(total=500), config(docs="embedding"))
    for _ in range(2):
        warnings = asm.build(query="refund", docs=["Refund policy."]).report.warnings
        assert any("no network" in w and "LexicalScorer" in w for w in warnings)


@pytest.mark.parametrize(
    ("scoring", "extra"), [({"docs": "embedding"}, "embed"), ({"docs": "reranker"}, "rerank")]
)
def test_a_missing_extra_is_a_setup_error(
    monkeypatch: pytest.MonkeyPatch, scoring: dict[str, str], extra: str
) -> None:
    def missing(name: str) -> Any:
        raise ImportError(name)

    monkeypatch.setattr("importlib.import_module", missing)
    with pytest.raises(MissingExtraError, match=rf"contextanvil\[{extra}\]"):
        default_scorer(config(**scoring))


def test_load_encoder_names_the_feature(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(name: str) -> Any:
        raise ImportError(name)

    monkeypatch.setattr("importlib.import_module", missing)
    with pytest.raises(MissingExtraError, match="EmbeddingScorer requires"):
        load_encoder("m", "EmbeddingScorer")
