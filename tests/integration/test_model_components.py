"""Scorers and compressors with real local models. Downloads them on first use (free).

uv run pytest -m integration tests/integration

Summaries are not tested here: they need a paid model.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from contextanvil import Assembler, AssemblerConfig, Budget, Item, Section, VariantKind
from contextanvil.cache import LRUCache
from contextanvil.compressors.llmlingua import load_llmlingua
from contextanvil.config import CompressionConfig, ScoringConfig
from contextanvil.encoder import load_encoder
from contextanvil.scorers.reranker import load_onnx_reranker, load_torch_reranker

pytestmark = pytest.mark.integration

QUERY = "Can I get my money back for a broken lamp?"
DOCS = [
    {"id": "gift", "text": "Gift cards never expire and can be used for every order."},
    {"id": "refund", "text": "Damaged goods are refunded in full within five business days."},
    {"id": "hours", "text": "The shop is open from nine to five, and closed on Sunday."},
]
TOOLS = [
    {"type": "function", "function": {"name": name, "description": description}}
    for name, description in (
        ("get_weather", "Current weather for a city."),
        ("issue_reimbursement", "Return a customer's payment."),
        ("play_music", "Play a song."),
    )
]


def assembler(total: int = 2000, **config: object) -> Assembler:
    # These tests check the choices, not the speed.
    data = {"scorer_timeout_s": 60, **config}
    return Assembler("gpt-4o-mini", Budget(total=total), AssemblerConfig.from_dict(data))


@pytest.mark.parametrize("docs", ["embedding", "reranker"])
def test_real_models_find_the_document_that_bm25_misses(docs: str) -> None:
    pytest.importorskip("sentence_transformers")
    pytest.importorskip("onnxruntime")
    asm = assembler(scoring={"docs": docs, "tools": "embedding", "history": "embedding"})
    result = asm.build(query=QUERY, docs=DOCS, tools=TOOLS)
    scores = {d.item_id: d.score for d in result.report.decisions}
    assert not any("failed" in w for w in result.report.warnings)
    assert max(("gift", "refund", "hours"), key=lambda i: scores[i]) == "refund"
    assert max(("get_weather", "issue_reimbursement", "play_music"), key=lambda i: scores[i]) == (
        "issue_reimbursement"
    )
    again = asm.build(query=QUERY, docs=DOCS, tools=TOOLS)
    assert (again.messages, again.tools) == (result.messages, result.tools)
    lexical = assembler().build(query=QUERY, docs=DOCS)
    assert {d.item_id: d.score for d in lexical.report.decisions}["refund"] == 0.0


def test_onnx_and_torch_give_the_same_reranker_scores() -> None:
    pytest.importorskip("sentence_transformers")
    pytest.importorskip("onnxruntime")
    name = ScoringConfig().reranker_model
    texts = [*(d["text"] for d in DOCS), "A long text. " * 400]  # the last one is cut at 512
    onnx, torch = load_onnx_reranker(name)(QUERY, texts), load_torch_reranker(name)(QUERY, texts)
    assert onnx == pytest.approx(torch, abs=1e-3)


def test_llmlingua_compresses_a_real_document() -> None:
    pytest.importorskip("llmlingua")
    text = (
        "Refunds are issued to the original payment method within five business days of us "
        "receiving the returned item. Shipping costs are not refunded unless the item arrived "
        "damaged. Items can be returned within thirty days of delivery, in the original box. "
    )
    asm = assembler(90, compression={"docs": "llmlingua", "lingua_timeout_s": 120})
    result = asm.build(query="refund shipping costs", docs=[{"id": "d", "text": text * 2}])
    row = next(d for d in result.report.decisions if d.item_id == "d")
    assert row.decision is VariantKind.COMPRESSED and "refund" in row.preview.lower()
    assert result.total_tokens <= 90
    assert asm.doc_compressor is not None
    item = Item(section=Section.DOCS, content=text * 2)
    variants = asm.doc_compressor.variants(item, asm.tokenizer)
    assert variants == asm.doc_compressor.variants(item, asm.tokenizer)


def test_faster_llmlingua_gives_the_same_text() -> None:
    llmlingua = pytest.importorskip("llmlingua")
    name = CompressionConfig().lingua_model
    plain = llmlingua.PromptCompressor(name, use_llmlingua2=True, device_map="cpu")
    quick = load_llmlingua(name)
    texts = [str(d["text"]) for d in DOCS] + ["Orders over 50 euros ship for free. " * 90]
    for text in texts:  # the last one is longer than one 512-token window
        for rate in (0.5, 0.33):
            expected = plain.compress_prompt([text], rate=rate)["compressed_prompt"]
            assert quick(text, rate) == expected


def test_a_score_does_not_depend_on_the_other_texts() -> None:
    pytest.importorskip("sentence_transformers")
    encoder = load_encoder(ScoringConfig().embedding_model)
    texts = [str(d["text"]) for d in DOCS] + ["A long text. " * 100]
    together = encoder.encode(texts)
    alone = [encoder.encode([text])[0] for text in texts]
    assert all((a == b).all() for a, b in zip(together, alone, strict=True))


def test_builds_in_several_threads_agree() -> None:
    pytest.importorskip("sentence_transformers")
    pytest.importorskip("onnxruntime")
    scoring = {"docs": "reranker", "tools": "embedding", "history": "embedding"}

    def build(_: int) -> object:
        # A new cache each time, so that every thread really runs the shared models.
        asm = Assembler(
            "gpt-4o-mini",
            Budget(total=2000),
            AssemblerConfig.from_dict({"scoring": scoring, "scorer_timeout_s": 60}),
            cache=LRUCache(),
        )
        result = asm.build(query=QUERY, docs=DOCS, tools=TOOLS)
        assert not any("failed" in w for w in result.report.warnings)
        return result.messages, result.tools, result.report.decisions

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(build, range(16)))
    assert all(r == results[0] for r in results)
