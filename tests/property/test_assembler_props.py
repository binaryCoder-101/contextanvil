"""End-to-end property tests for Assembler.build (PLAN §6.2, properties 1-5)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from contextanvil import (
    Assembler,
    AssemblerConfig,
    Budget,
    BudgetInfeasibleError,
    Item,
    Section,
    SectionLimit,
    VariantKind,
)
from contextanvil.cache import TieredCache
from contextanvil.compressors import LLMLinguaCompressor, SummarizeCompressor
from contextanvil.encoder import CachedEncoder
from contextanvil.scorers import default_scorer
from contextanvil.tokenizers import REPLY_PRIMING, get_tokenizer

TOK = get_tokenizer("gpt-4o-mini")
WORDS = [
    "order",
    "refund",
    "shipping",
    "account",
    "password",
    "invoice",
    "weather",
    "music",
    "delay",
    "lost",
    "box",
]

words = st.lists(st.sampled_from(WORDS), min_size=1, max_size=60).map(" ".join)


@dataclass
class Scenario:
    query: str
    system: str
    history: list[dict[str, Any]]
    docs: list[Any]
    tools: list[dict[str, Any]]
    budget: Budget
    ordering: str
    compression: bool
    pinned_doc_ids: set[str] = field(default_factory=set[str])


@st.composite
def histories(draw: st.DrawFn) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    for turn in range(draw(st.integers(0, 8))):
        messages.append({"role": "user", "content": draw(words)})
        if draw(st.booleans()):
            call_id = f"call{turn}"
            messages.append(
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {"name": "f", "arguments": "{}"},
                        }
                    ],
                }
            )
            messages.append({"role": "tool", "tool_call_id": call_id, "content": draw(words)})
        messages.append({"role": "assistant", "content": draw(words)})
    return messages


@st.composite
def scenarios(draw: st.DrawFn) -> Scenario:
    docs: list[Any] = []
    pinned: set[str] = set()
    for i in range(draw(st.integers(0, 8))):
        text = draw(words)
        if draw(st.integers(0, 5)) == 0:
            docs.append(Item(id=f"pin{i}", section=Section.DOCS, content=text, pinned=True))
            pinned.add(f"pin{i}")
        else:
            docs.append({"id": f"d{i}", "text": text})
    tools = [
        {
            "type": "function",
            "function": {
                "name": f"tool_{i}",
                "description": draw(words),
                "parameters": {
                    "type": "object",
                    "properties": {"x": {"type": "string", "description": draw(words)}},
                },
            },
        }
        for i in range(draw(st.integers(0, 6)))
    ]
    total = draw(st.integers(20, 1500))
    reserve = draw(st.integers(0, total // 4))
    sections: dict[Section, SectionLimit] = {}
    if draw(st.booleans()):
        sections[Section.TOOLS] = SectionLimit(max=draw(st.integers(0, 400)))
    if draw(st.booleans()):
        sections[Section.DOCS] = SectionLimit(min=draw(st.integers(0, (total - reserve) // 2)))
    return Scenario(
        query=draw(words),
        system=draw(st.sampled_from(["", "You are helpful."])),
        history=draw(histories()),
        docs=docs,
        tools=tools,
        budget=Budget(total=total, reserve_output=reserve, sections=sections),
        ordering=draw(st.sampled_from(["cache_friendly", "relevance"])),
        compression=draw(st.booleans()),
        pinned_doc_ids=pinned,
    )


def _assembler(s: Scenario) -> Assembler:
    config = AssemblerConfig.from_dict(
        {
            "ordering": s.ordering,
            "compression": {"enabled": s.compression, "truncate_min_tokens": 5},
        }
    )
    return Assembler(model="gpt-4o-mini", budget=s.budget, config=config, tokenizer=TOK)


class HashEncoder:
    """Deterministic made-up vectors, so model scores are arbitrary but repeatable."""

    def encode(self, sentences: list[str]) -> list[list[float]]:
        return [[float(b) for b in hashlib.sha1(t.encode()).digest()[:4]] for t in sentences]


class TextStore:
    """Keeps values as JSON text, like the disk and Redis caches. Every ``fail_every``-th use of
    it fails."""

    def __init__(self, fail_every: int = 0) -> None:
        self.data: dict[tuple[str, str], str] = {}
        self.fail_every = fail_every
        self.uses = 0

    def _use(self) -> None:
        self.uses += 1
        if self.fail_every and self.uses % self.fail_every == 0:
            raise ConnectionError("lost")

    def get(self, namespace: str, key: str) -> Any | None:
        self._use()
        text = self.data.get((namespace, key))
        return None if text is None else json.loads(text)

    def set(self, namespace: str, key: str, value: Any) -> None:
        self._use()
        self.data[namespace, key] = json.dumps(value)


def _model_assembler(s: Scenario, store: TextStore | None = None) -> Assembler:
    """Every model-based component at once, with fake models behind them."""
    # Always a new, empty memory in front of the store, as after a restart.
    cache = TieredCache(store if store is not None else TextStore(), retry_after_s=0)
    plain = _assembler(s)
    config = AssemblerConfig.from_dict(
        {
            "ordering": s.ordering,
            "history": {"keep_recent_turns": 2},
            "scoring": {"docs": "reranker", "tools": "embedding", "history": "embedding"},
            "compression": plain.config.compression.model_dump(),
        }
    )
    return Assembler(
        model="gpt-4o-mini",
        budget=s.budget,
        config=config,
        tokenizer=TOK,
        scorer=default_scorer(
            config,
            encoder=CachedEncoder(HashEncoder(), cache, "hash"),
            reranker=lambda query, texts: [float(len(t) % 7 - 3) for t in texts],
        ),
        doc_compressor=LLMLinguaCompressor(
            lambda text, rate: " ".join(text.split()[:: round(1 / rate)]),
            min_tokens=5,
            cache=cache,
        ),
        summarizer=SummarizeCompressor(
            lambda m, limit: "refund delay " * 9, "m", max_tokens=12, cache=cache
        ),
    )


@given(scenarios())
def test_build_properties(s: Scenario) -> None:
    _check_properties(s, _assembler(s))


@given(scenarios())
def test_build_properties_with_model_components(s: Scenario) -> None:
    _check_properties(s, _model_assembler(s))


@given(scenarios(), st.integers(1, 5))
def test_the_cache_never_changes_a_prompt(s: Scenario, fail_every: int) -> None:
    """Empty, full or failing now and then: the prompt is the same."""

    def build(store: TextStore) -> Any:
        try:
            result = _model_assembler(s, store).build(
                query=s.query, system=s.system, history=s.history, docs=s.docs, tools=s.tools
            )
        except BudgetInfeasibleError as exc:
            return str(exc)
        return result.messages, result.tools, result.report.decisions

    store = TextStore()
    empty, full = build(store), build(store)
    assert empty == full == build(TextStore(fail_every))


def _check_properties(s: Scenario, asm: Assembler) -> None:
    try:
        result = asm.build(
            query=s.query, system=s.system, history=s.history, docs=s.docs, tools=s.tools
        )
    except BudgetInfeasibleError:
        return  # only allowed when pinned items (system, query, pinned docs) cannot fit

    report = result.report
    # 1. Budget: an independent exact recount of what will actually be sent.
    recount = (
        sum(TOK.count_message(m) for m in result.messages)
        + sum(TOK.count_tool(t) for t in result.tools)
        + REPLY_PRIMING
    )
    assert recount == result.total_tokens == report.tokens_after <= s.budget.available

    # 2. Pinned items are never dropped.
    for d in report.decisions:
        if d.section in (Section.SYSTEM, Section.QUERY) or d.item_id in s.pinned_doc_ids:
            assert d.decision is not VariantKind.DROPPED

    # 3. Grouped items share one decision, and kept tool results follow their call.
    groups: dict[str, set[VariantKind]] = {}
    for d in report.decisions:
        if "; group " in d.reason:
            groups.setdefault(d.reason.split("; group ")[1], set()).add(d.decision)
    assert all(len(kinds) == 1 for kinds in groups.values())
    for i, message in enumerate(result.messages):
        if message["role"] == "tool":
            previous = result.messages[i - 1]
            assert previous.get("tool_calls") or previous["role"] == "tool"

    # 4. Section maximums are never exceeded.
    for section, limit in s.budget.sections.items():
        if limit.max is not None:
            assert report.per_section[section].after <= limit.max

    # The report's numbers add up, whatever was compressed or summarized.
    kept = sum(stats.after for stats in report.per_section.values())
    assert kept == sum(d.tokens_final for d in report.decisions)
    assert kept + report.tokens_overhead == report.tokens_after

    # 5. Determinism.
    again = asm.build(query=s.query, system=s.system, history=s.history, docs=s.docs, tools=s.tools)
    assert again.messages == result.messages
    assert again.tools == result.tools
    assert again.report.decisions == report.decisions
