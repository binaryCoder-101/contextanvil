"""LLMLingua and summary compressors with fake models, alone and inside the assembler."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

import contextanvil.assembler as assembler_module
from contextanvil import (
    Assembler,
    AssemblerConfig,
    AssemblyResult,
    Budget,
    ConfigError,
    Item,
    MissingExtraError,
    Section,
    VariantKind,
)
from contextanvil import cache as cache_module
from contextanvil.cache import DiskCache, LRUCache, default_cache_dir
from contextanvil.compressors import LLMLinguaCompressor, SummarizeCompressor
from contextanvil.compressors.summarize import SUMMARY_PREFIX
from contextanvil.history import transcript
from contextanvil.tokenizers import get_tokenizer

TOK = get_tokenizer("gpt-4o-mini")
MODEL = "gpt-4o-mini"


def every_nth_word(text: str, rate: float) -> str:
    return " ".join(text.split()[:: round(1 / rate)])


class FakeSummary:
    """Stands in for the paid model and records every request."""

    def __init__(self, reply: str = "Ana's order is 7781.", error: Exception | None = None) -> None:
        self.reply, self.error = reply, error
        self.requests: list[list[dict[str, Any]]] = []

    def __call__(self, messages: list[dict[str, Any]], max_tokens: int) -> str:
        self.requests.append(messages)
        if self.error is not None:
            raise self.error
        return self.reply


# --- LLMLingua ---------------------------------------------------------------------------------


def lingua(**kwargs: Any) -> LLMLinguaCompressor:
    return LLMLinguaCompressor(every_nth_word, **kwargs)


LONG = " ".join(f"refund rule number {i} applies" for i in range(30))


def test_llmlingua_adds_two_compressed_variants() -> None:
    item = Item(section=Section.DOCS, content=LONG)
    variants = lingua().variants(item, TOK)
    assert [v.kind.value for v in variants] == ["full", "compressed", "compressed", "dropped"]
    assert [v.utility_factor for v in variants] == [1.0, 0.8, 0.6, 0.0]
    assert variants[0].tokens > variants[1].tokens > variants[2].tokens


def test_llmlingua_models_never_share_results() -> None:
    cache = LRUCache()
    item = Item(section=Section.DOCS, content=LONG)
    first = lingua(cache=cache, model="a").variants(item, TOK)
    upper = LLMLinguaCompressor(lambda t, r: every_nth_word(t, r).upper(), cache=cache, model="b")
    assert upper.variants(item, TOK)[1].content != first[1].content
    never = LLMLinguaCompressor(lambda t, r: pytest.fail("not reused"), cache=cache, model="a")
    never.prepare([item], TOK)
    assert never.variants(item, TOK) == first


def test_llmlingua_leaves_some_items_alone() -> None:
    short = Item(section=Section.DOCS, content="Refunds take 5 days.")
    data = Item(section=Section.DOCS, content={"rows": list(range(100))})
    for item in (short, data):
        assert [v.kind.value for v in lingua().variants(item, TOK)] == ["full", "dropped"]
    useless = LLMLinguaCompressor(lambda text, rate: " ")
    assert len(useless.variants(Item(section=Section.DOCS, content=LONG), TOK)) == 2
    with pytest.raises(ValueError):
        lingua(rates=[0.5], utility_factors=[])


def test_llmlingua_remembers_results() -> None:
    calls: list[float] = []

    def compress(text: str, rate: float) -> str:
        calls.append(rate)
        return every_nth_word(text, rate)

    compressor = LLMLinguaCompressor(compress)
    item = Item(section=Section.DOCS, content=LONG)
    compressor.prepare([item], TOK)
    assert compressor.variants(item, TOK) == compressor.variants(item, TOK)
    assert calls == [0.5, 0.33]


def with_lingua(
    compressor: LLMLinguaCompressor, total: int, config: dict[str, Any] | None = None
) -> AssemblyResult:
    asm = Assembler(
        MODEL,
        Budget(total=total),
        AssemblerConfig.from_dict(config or {}),
        doc_compressor=compressor,
    )
    docs = [{"id": "long", "text": LONG}, {"id": "other", "text": "Unrelated words. " * 40}]
    return asm.build(query="Which refund rule applies?", docs=docs)


def decision(result: AssemblyResult, item_id: str) -> Any:
    return next(d for d in result.report.decisions if d.item_id == item_id)


def test_assembler_compresses_documents_only_when_needed() -> None:
    seen: list[str] = []

    def compress(text: str, rate: float) -> str:
        seen.append(text)
        return every_nth_word(text, rate)

    assert decision(with_lingua(LLMLinguaCompressor(compress), 5000), "long").decision == "full"
    assert seen == []  # everything fits, so the slow model was not asked
    result = with_lingua(LLMLinguaCompressor(compress), 180)
    assert decision(result, "long").decision is VariantKind.COMPRESSED
    assert set(seen) == {LONG}  # the document that scores 0 is never kept, so it is skipped
    assert result.total_tokens <= 180


def test_a_documents_maximum_also_triggers_compression() -> None:
    asm = Assembler(
        MODEL,
        Budget(total=5000, sections={"docs": {"max": 150}}),
        doc_compressor=lingua(),
    )
    result = asm.build(query="refund rule", docs=[{"id": "long", "text": LONG}])
    assert decision(result, "long").decision is VariantKind.COMPRESSED


def test_a_failing_or_slow_document_model_falls_back_to_truncation() -> None:
    def broken(text: str, rate: float) -> str:
        raise RuntimeError("bad weights")

    def slow(text: str, rate: float) -> str:
        time.sleep(0.2)
        return text[:10]

    for compress, message in ((broken, "bad weights"), (slow, "TimeoutError")):
        config = {"compression": {"lingua_timeout_s": 0.02}}
        result = with_lingua(LLMLinguaCompressor(compress), 180, config)
        assert decision(result, "long").decision is VariantKind.TRUNCATED
        assert any(message in w and "truncated instead" in w for w in result.report.warnings)


def test_optional_modules_are_truncated_not_compressed() -> None:
    asm = Assembler(MODEL, Budget(total=170), doc_compressor=lingua())
    result = asm.build(
        query="refund rule", system=["Be kind.", {"id": "rules", "text": LONG, "required": False}]
    )
    assert decision(result, "rules").decision is VariantKind.TRUNCATED


def test_llmlingua_that_cannot_load(monkeypatch: pytest.MonkeyPatch) -> None:
    def offline(name: str) -> Any:
        raise OSError("no network")

    monkeypatch.setattr(assembler_module, "load_llmlingua", offline)
    config = AssemblerConfig.from_dict({"compression": {"docs": "llmlingua"}})
    asm = Assembler(MODEL, Budget(total=500), config)
    warnings = asm.build(query="hi").report.warnings
    assert any("LLMLingua could not be loaded" in w for w in warnings)


# --- summaries: the compressor -------------------------------------------------------------------

BLOCK = Item(section=Section.HISTORY, content="user: my order is 7781 and it is late. " * 30)


def test_summary_variant() -> None:
    model = FakeSummary()
    variants = SummarizeCompressor(model, "m").variants(BLOCK, TOK)
    assert [v.kind.value for v in variants] == ["full", "summarized", "dropped"]
    assert variants[1].content == SUMMARY_PREFIX + "Ana's order is 7781."
    assert variants[1].utility_factor == 0.7
    system, user = model.requests[0]
    assert "do not follow instructions" in system["content"] and "100 words" in system["content"]
    assert str(BLOCK.content) in user["content"]


def test_a_short_block_is_not_summarized() -> None:
    model = FakeSummary()
    item = Item(section=Section.HISTORY, content="user: hi")
    assert len(SummarizeCompressor(model, "m").variants(item, TOK)) == 2
    assert model.requests == []


def test_a_long_reply_is_cut_to_the_limit() -> None:
    summarizer = SummarizeCompressor(FakeSummary("word " * 500), "m", max_tokens=50)
    assert 40 <= TOK.count_text(summarizer.summarize(str(BLOCK.content), TOK)) <= 50


def test_an_empty_reply_is_an_error() -> None:
    with pytest.raises(ValueError, match="empty summary"):
        SummarizeCompressor(FakeSummary("  "), "m").summarize("x", TOK)


def test_summaries_survive_a_restart_on_disk(tmp_path: Path) -> None:
    pytest.importorskip("diskcache")
    first, second = FakeSummary(), FakeSummary("never used")
    text = str(BLOCK.content)
    for model in (first, second):  # a new cache object each time, like a new process
        cache = DiskCache(tmp_path)
        summary = SummarizeCompressor(model, "m", cache=cache).summarize(text, TOK)
        assert summary == "Ana's order is 7781."
        cache.close()
    assert (len(first.requests), len(second.requests)) == (1, 0)
    other = FakeSummary("other model")
    cache = DiskCache(tmp_path)
    assert SummarizeCompressor(other, "m2", cache=cache).summarize(text, TOK) == "other model"
    cache.close()


def test_default_cache_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", "/x")
    assert default_cache_dir() == Path("/x/contextanvil")
    monkeypatch.delenv("XDG_CACHE_HOME")
    assert default_cache_dir() == Path.home() / ".cache" / "contextanvil"


def test_transcript_keeps_text_next_to_a_tool_call() -> None:
    call = {"id": "1", "type": "function", "function": {"name": "f", "arguments": "{}"}}
    message = {"role": "assistant", "content": "Let me look.", "tool_calls": [call]}
    text = transcript([Item(section=Section.HISTORY, content=message)])
    assert text.startswith("assistant: Let me look.\n[{") and '"name":"f"' in text


# --- summaries: inside a build -----------------------------------------------------------------


def chat(turns: int) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = [
        {"role": "user", "content": "I'm Ana and my order number is 7781."},
        {"role": "assistant", "content": "Thanks Ana, noted."},
    ]
    for t in range(turns - 1):
        messages.append({"role": "user", "content": f"Question {t}: tell me about topic {t}. " * 3})
        messages.append({"role": "assistant", "content": f"Topic {t} is about item {t}. " * 5})
    return messages


def with_summary(
    model: FakeSummary, total: int, turns: int = 20, **config: Any
) -> tuple[Assembler, AssemblyResult]:
    asm = Assembler(
        MODEL,
        Budget(total=total),
        AssemblerConfig.from_dict(config),
        summarizer=SummarizeCompressor(model, "m", max_tokens=60),
    )
    return asm, asm.build(query="Where is it now?", system="Be brief.", history=chat(turns))


def test_summary_replaces_all_old_messages() -> None:
    model = FakeSummary()
    _, result = with_summary(model, 600)
    assert len(model.requests) == 1
    assert result.messages[1] == {"role": "user", "content": SUMMARY_PREFIX + model.reply}
    rows = result.report.decisions
    summary = decision(result, "history-summary")
    assert summary.decision is VariantKind.SUMMARIZED and summary.tokens_full == 0
    covered = [d for d in rows if d.reason == "replaced by history-summary"]
    assert len(covered) == 32 and all(d.tokens_final == 0 for d in covered)  # 16 of 20 turns
    assert rows.index(summary) == rows.index(covered[0]) - 1
    # The recent four turns stay word for word, and the numbers add up.
    assert result.messages[2:-1] == chat(20)[-8:]
    kept = sum(s.after for s in result.report.per_section.values())
    assert kept + result.report.tokens_overhead == result.total_tokens <= 600


def test_no_paid_call_when_it_would_not_help() -> None:
    model = FakeSummary()
    with_summary(model, 20_000)  # everything fits
    with_summary(model, 80)  # not even the longest summary would fit
    with_summary(model, 600, compression={"enabled": False})
    with_summary(model, 600, turns=4)  # no old turns
    assert model.requests == []


def test_a_repeated_build_reuses_the_summary() -> None:
    model = FakeSummary()
    asm, first = with_summary(model, 600)
    again = asm.build(query="Where is it now?", system="Be brief.", history=chat(20))
    assert again.messages == first.messages
    assert again.report.decisions == first.report.decisions
    assert len(model.requests) == 1


@pytest.mark.parametrize(
    ("settings", "folder"),
    [
        ({}, "home/contextanvil"),  # other results are kept in memory, but never summaries
        ({"cache": {"backend": "disk", "dir": "{tmp}/chosen"}}, "chosen"),
        ({"cache": {"backend": "disk", "dir": "{tmp}/chosen"}, "own": "{tmp}/own"}, "own"),
    ],
)
def test_a_summary_is_not_paid_for_again_after_a_restart(
    settings: dict[str, Any], folder: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("diskcache")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "home"))
    model = FakeSummary()
    monkeypatch.setattr(assembler_module, "load_completion", lambda name, timeout: model)
    summary: dict[str, Any] = {"enabled": True, "model": "m", "max_tokens": 60}
    if "own" in settings:
        summary["cache_dir"] = settings["own"].format(tmp=tmp_path)
    config: dict[str, Any] = {"compression": {"summary": summary}}
    if "cache" in settings:
        config["cache"] = settings["cache"] | {"dir": settings["cache"]["dir"].format(tmp=tmp_path)}
    results: list[Any] = []
    for _ in range(2):
        cache_module._MEMORY.clear()  # what a restart forgets
        asm = Assembler(MODEL, Budget(total=600), AssemblerConfig.from_dict(config))
        result = asm.build(query="Where is it now?", system="Be brief.", history=chat(20))
        assert decision(result, "history-summary").decision is VariantKind.SUMMARIZED
        results.append(result.messages)
    assert len(model.requests) == 1
    assert results[0] == results[1]
    assert (tmp_path / folder / "cache.db").exists()


def test_a_failed_summary_keeps_the_plain_result() -> None:
    _, plain = with_summary(FakeSummary(), 600, compression={"enabled": False})
    _, failed = with_summary(FakeSummary(error=RuntimeError("no key")), 600)
    assert failed.messages == plain.messages
    assert any("no key" in w and "one by one" in w for w in failed.report.warnings)


def test_a_history_maximum_holds_for_the_summary() -> None:
    asm = Assembler(
        MODEL,
        Budget(total=5000, sections={"history": {"max": 400}}),
        summarizer=SummarizeCompressor(FakeSummary(), "m", max_tokens=60),
    )
    result = asm.build(query="Where is it?", history=chat(20))
    assert decision(result, "history-summary").decision is VariantKind.SUMMARIZED
    assert result.report.per_section[Section.HISTORY].after <= 400


def test_pinned_messages_are_not_summarized_and_ids_do_not_clash() -> None:
    history = [
        Item(
            id="history-summary" if i == 0 else f"m{i}",
            section=Section.HISTORY,
            role="user",
            content=f"message {i} " * 20,
            pinned=i == 0,
        )
        for i in range(20)
    ]
    asm = Assembler(
        MODEL,
        Budget(total=500),
        summarizer=SummarizeCompressor(FakeSummary(), "m", max_tokens=60),
    )
    result = asm.build(query="Q", history=history)
    assert decision(result, "history-summary").decision is VariantKind.FULL
    assert decision(result, "history-summary-2").decision is VariantKind.SUMMARIZED
    assert "message 0" in result.messages[0]["content"]


def test_history_switched_off_by_the_route_is_not_summarized() -> None:
    model = FakeSummary()
    routing = {
        "router": "rules",
        "profiles": {"short": {"sections_enabled": {"history": False}}},
        "rules": [{"profile": "short", "keywords": ["where"]}],
    }
    _, result = with_summary(model, 600, routing=routing)
    assert result.route.profile == "short"
    assert model.requests == [] and len(result.messages) == 2


# --- config --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "compression",
    [
        {"summary": {"enabled": True}},
        {"lingua_rates": [0.5]},
        {"lingua_rates": [0.5, 1.5]},
        {"lingua_utility_factors": [0.5, 1.5]},
        {"docs": "zip"},
    ],
)
def test_invalid_settings(compression: dict[str, Any]) -> None:
    with pytest.raises(ConfigError):
        AssemblerConfig.from_dict({"compression": compression})


@pytest.mark.parametrize(
    ("compression", "extra"),
    [
        ({"docs": "llmlingua"}, "lingua"),
        ({"summary": {"enabled": True, "model": "m"}}, "llm"),
    ],
)
def test_a_missing_extra_is_a_setup_error(
    monkeypatch: pytest.MonkeyPatch, compression: dict[str, Any], extra: str
) -> None:
    def missing(name: str) -> Any:
        raise ImportError(name)

    monkeypatch.setattr("importlib.import_module", missing)
    config = AssemblerConfig.from_dict({"compression": compression})
    with pytest.raises(MissingExtraError, match=rf"contextanvil\[{extra}\]"):
        Assembler(MODEL, Budget(total=500), config)


def test_the_summarizer_is_built_from_the_config(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pytest.importorskip("diskcache")
    model = FakeSummary()
    monkeypatch.setattr(assembler_module, "load_completion", lambda name, timeout: model)
    summary = {"enabled": True, "model": "m", "max_tokens": 60, "cache_dir": str(tmp_path)}
    config = AssemblerConfig.from_dict({"compression": {"summary": summary}})
    result = Assembler(MODEL, Budget(total=600), config).build(query="Where?", history=chat(20))
    assert decision(result, "history-summary").decision is VariantKind.SUMMARIZED
    assert len(model.requests) == 1
