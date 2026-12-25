"""The ways of building a prompt that the benchmark compares (PLAN §7.2).

* ``full``: everything, ignoring the budget (the cost-is-no-object reference).
* ``truncate``: system + query, then history newest-first, docs and tools in the given order,
  stopping at the first piece that does not fit.
* ``topk``: like ``truncate``, but docs ranked by the same BM25 scorer contextanvil uses.
* ``contextanvil``: the full default pipeline.
* ``contextanvil-routed``: the pipeline with the embedding router (``benchmarks/routing.py``).
* ``contextanvil-relevance-order``: ablation, ``ordering="relevance"``.
* ``contextanvil-all-modules``: ablation, every optional system module kept (no scoring).
* ``contextanvil-no-compression``: ablation, items are kept whole or dropped.
* ``contextanvil-no-tools-retrieval``: ablation, every tool scores the same.
* ``contextanvil-embedding``: documents, tools and history scored by embeddings.
* ``contextanvil-reranker``: like ``-embedding``, but documents scored by a cross-encoder.
* ``contextanvil-llmlingua``: documents compressed by LLMLingua-2 instead of truncated.
* ``contextanvil-summary``: old chat turns can be replaced by an LLM-written summary.

The last four switch one Milestone 4 feature *on*, because all of them are off by default.

All strategies render documents, the system prompt and tools the same way contextanvil does
and count tokens with the same tokenizer, so prompt sizes are comparable.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from benchmarks.routing import EXAMPLES, PROFILES
from benchmarks.suites.base import Sample
from contextanvil import Assembler, AssemblerConfig, Budget, Section, VariantKind
from contextanvil.compressors import LLMLinguaCompressor, SummarizeCompressor
from contextanvil.config import DEFAULT_DOC_TEMPLATE, RoutingConfig, SystemConfig
from contextanvil.ordering import DOCS_SEPARATOR, render_doc
from contextanvil.routing.embedding import EmbeddingRouter, Encoder
from contextanvil.scorers import CompositeScorer, ConstantScorer, default_scorer
from contextanvil.scorers.lexical import LexicalScorer
from contextanvil.tokenizers import REPLY_PRIMING, Tokenizer, get_tokenizer

if TYPE_CHECKING:
    from benchmarks.models import Models

REPAIR_REASON = "dropped after exact recount"
"""The reason contextanvil gives an item dropped by the final exact recount."""


@dataclass(frozen=True)
class Assembled:
    """A prompt ready to send, and what it took to build it."""

    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]]
    prompt_tokens: int
    assemble_ms: float
    items_kept: int
    items_compressed: int
    items_dropped: int
    warnings: tuple[str, ...] = ()
    route_profile: str | None = None
    repaired: bool = False


class Strategy(Protocol):
    """Builds a prompt for a sample. ``budgeted`` is false for ``full``, which runs once."""

    name: str
    budgeted: bool

    def assemble(self, sample: Sample, budget: int | None) -> Assembled: ...


def count_prompt(
    tokenizer: Tokenizer, messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]]
) -> int:
    """Prompt tokens exactly as contextanvil counts its final prompt."""
    return (
        sum(tokenizer.count_message(m) for m in messages)
        + sum(tokenizer.count_tool(t) for t in tools)
        + REPLY_PRIMING
    )


def _system_text(sample: Sample) -> str:
    """Every system module, joined as contextanvil joins kept modules."""
    return SystemConfig().separator.join(str(m["text"]) for m in sample.system)


def _doc_block(doc: Mapping[str, Any]) -> str:
    return render_doc(DEFAULT_DOC_TEMPLATE, str(doc["id"]), str(doc["text"]))


def render(
    sample: Sample,
    history: Sequence[Mapping[str, Any]],
    docs: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """System, then all docs in one user message, then history, then the query."""
    messages: list[dict[str, Any]] = [{"role": "system", "content": _system_text(sample)}]
    if docs:
        content = DOCS_SEPARATOR.join(_doc_block(d) for d in docs)
        messages.append({"role": "user", "content": content})
    messages.extend(dict(m) for m in history)
    messages.append({"role": "user", "content": sample.query})
    return messages


def _item_count(sample: Sample) -> int:
    return len(sample.system) + 1 + len(sample.history) + len(sample.docs) + len(sample.tools)


class FullStrategy:
    """Send everything."""

    budgeted = False

    def __init__(self, tokenizer: Tokenizer, name: str = "full") -> None:
        self.name = name
        self.tokenizer = tokenizer

    def assemble(self, sample: Sample, budget: int | None) -> Assembled:
        start = time.perf_counter()
        messages = render(sample, sample.history, sample.docs)
        tools = [dict(t) for t in sample.tools]
        tokens = count_prompt(self.tokenizer, messages, tools)
        return Assembled(
            messages, tools, tokens, (time.perf_counter() - start) * 1000, _item_count(sample), 0, 0
        )


DocRanker = Callable[[Sample], list[Mapping[str, Any]]]


def given_order(sample: Sample) -> list[Mapping[str, Any]]:
    return list(sample.docs)


def bm25_order(sample: Sample) -> list[Mapping[str, Any]]:
    """Docs by BM25 score against the query, ties in the given order."""
    ids = [str(d["id"]) for d in sample.docs]
    scores = LexicalScorer().score_texts(sample.query, ids, [str(d["text"]) for d in sample.docs])
    order = sorted(range(len(ids)), key=lambda i: (-scores.get(ids[i], 0.0), i))
    return [sample.docs[i] for i in order]


class FillStrategy:
    """Fixed parts first, then pieces in a fixed order until one does not fit.

    Piece costs are added up as estimates; the finished prompt is then counted exactly and the
    last added pieces are removed until it fits, so the budget always holds (unless the system
    prompt and query alone are larger than the budget).
    """

    budgeted = True

    def __init__(self, name: str, tokenizer: Tokenizer, doc_order: DocRanker) -> None:
        self.name = name
        self.tokenizer = tokenizer
        self.doc_order = doc_order

    def assemble(self, sample: Sample, budget: int | None) -> Assembled:
        if budget is None:
            raise ValueError(f"{self.name} needs a budget")
        start = time.perf_counter()
        tok = self.tokenizer
        used = count_prompt(tok, render(sample, (), ()), ())
        empty_docs = tok.count_message({"role": "user", "content": ""})

        pieces: list[tuple[str, Mapping[str, Any]]] = [
            *(("history", m) for m in reversed(sample.history)),
            *(("docs", d) for d in self.doc_order(sample)),
            *(("tools", t) for t in sample.tools),
        ]
        kept: list[tuple[str, Mapping[str, Any]]] = []
        for kind, piece in pieces:
            if kind == "history":
                cost = tok.count_message(piece)
            elif kind == "docs":
                has_docs = any(k == "docs" for k, _ in kept)
                cost = tok.count_text(_doc_block(piece) + DOCS_SEPARATOR) + (
                    0 if has_docs else empty_docs
                )
            else:
                cost = tok.count_tool(piece)
            if used + cost > budget:
                break
            used += cost
            kept.append((kind, piece))

        def build(chosen: list[tuple[str, Mapping[str, Any]]]) -> tuple[list[Any], list[Any]]:
            history = [p for k, p in reversed(chosen) if k == "history"]  # chronological again
            docs = [p for k, p in chosen if k == "docs"]
            tools = [dict(p) for k, p in chosen if k == "tools"]
            return render(sample, history, docs), tools

        messages, tools = build(kept)
        tokens = count_prompt(tok, messages, tools)
        while tokens > budget and kept:  # the estimates were a little low
            kept.pop()
            messages, tools = build(kept)
            tokens = count_prompt(tok, messages, tools)
        total = _item_count(sample)
        kept_count = len(sample.system) + 1 + len(kept)
        return Assembled(
            messages,
            tools,
            tokens,
            (time.perf_counter() - start) * 1000,
            kept_count,
            0,
            total - kept_count,
        )


class ContextAnvilStrategy:
    """contextanvil's pipeline; one :class:`Assembler` per budget, created on first use."""

    budgeted = True

    def __init__(
        self,
        name: str,
        model: str,
        max_tokens: int,
        config: AssemblerConfig | None = None,
        *,
        encoder: Encoder | None = None,
        all_modules: bool = False,
        scorer: CompositeScorer | None = None,
        doc_compressor: LLMLinguaCompressor | None = None,
        summarizer: SummarizeCompressor | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self.max_tokens = max_tokens
        self.config = config or AssemblerConfig()
        self.all_modules = all_modules
        self.router = (
            EmbeddingRouter(EXAMPLES, PROFILES, encoder=encoder) if encoder is not None else None
        )
        self.scorer = scorer
        self.doc_compressor = doc_compressor
        self.summarizer = summarizer
        self._assemblers: dict[int, Assembler] = {}

    def assembler(self, budget: int) -> Assembler:
        if budget not in self._assemblers:
            self._assemblers[budget] = Assembler(
                model=self.model,
                budget=Budget(total=budget + self.max_tokens, reserve_output=self.max_tokens),
                config=self.config,
                router=self.router,
                scorer=self.scorer,
                doc_compressor=self.doc_compressor,
                summarizer=self.summarizer,
            )
        return self._assemblers[budget]

    def assemble(self, sample: Sample, budget: int | None) -> Assembled:
        if budget is None:
            raise ValueError(f"{self.name} needs a budget")
        system = [{**m, "required": True} if self.all_modules else dict(m) for m in sample.system]
        start = time.perf_counter()
        result = self.assembler(budget).build(
            query=sample.query,
            system=system,
            history=[dict(m) for m in sample.history] or None,
            docs=[dict(d) for d in sample.docs] or None,
            tools=[dict(t) for t in sample.tools] or None,
        )
        elapsed_ms = (time.perf_counter() - start) * 1000
        decisions = result.report.decisions
        kept = sum(d.decision is VariantKind.FULL for d in decisions)
        dropped = sum(d.decision is VariantKind.DROPPED for d in decisions)
        return Assembled(
            messages=result.messages,
            tools=result.tools,
            prompt_tokens=result.total_tokens,
            assemble_ms=elapsed_ms,
            items_kept=kept,
            items_compressed=len(decisions) - kept - dropped,
            items_dropped=dropped,
            warnings=tuple(result.report.warnings),
            route_profile=result.route.profile if self.router is not None else None,
            repaired=any(d.reason == REPAIR_REASON for d in decisions),
        )


STRATEGY_NAMES = (
    "full",
    "truncate",
    "topk",
    "contextanvil",
    "contextanvil-routed",
    "contextanvil-relevance-order",
    "contextanvil-all-modules",
    "contextanvil-no-compression",
    "contextanvil-no-tools-retrieval",
    "contextanvil-embedding",
    "contextanvil-reranker",
    "contextanvil-llmlingua",
    "contextanvil-summary",
)

NO_HURRY_S = 600.0
"""Time limit for local models in a benchmark: the results must not depend on how fast this
computer is. (An app would use the library's much shorter defaults.)"""


class _ForgetfulCache:
    """Stores nothing. Summaries are cached by the harness, and a placeholder made while
    planning must not be reused in the real run."""

    def get(self, namespace: str, key: str) -> Any | None:
        return None

    def set(self, namespace: str, key: str, value: Any) -> None:
        pass


def _model_strategy(name: str, model: str, max_tokens: int, models: Models) -> Strategy:
    """The strategies that switch on one model-based feature."""
    if name == "contextanvil-llmlingua":
        config = AssemblerConfig.from_dict({"compression": {"lingua_timeout_s": NO_HURRY_S}})
        compressor = LLMLinguaCompressor(models.compressor())
        return ContextAnvilStrategy(name, model, max_tokens, config, doc_compressor=compressor)
    if name == "contextanvil-summary":
        config = AssemblerConfig.from_dict({"compression": {"summary": {"timeout_s": NO_HURRY_S}}})
        summarizer = SummarizeCompressor(
            models.summarize, models.summary_model, cache=_ForgetfulCache()
        )
        return ContextAnvilStrategy(name, model, max_tokens, config, summarizer=summarizer)
    reranked = name == "contextanvil-reranker"
    config = AssemblerConfig.from_dict(
        {
            "scoring": {
                "docs": "reranker" if reranked else "embedding",
                "tools": "embedding",
                "history": "embedding",
                "embedding_floor": models.embedding_floor,
            },
            "scorer_timeout_s": NO_HURRY_S,
        }
    )
    scorer = default_scorer(
        config, encoder=models.encoder(), reranker=models.reranker() if reranked else None
    )
    return ContextAnvilStrategy(name, model, max_tokens, config, scorer=scorer)


def make_strategy(
    name: str,
    model: str,
    max_tokens: int,
    encoder_factory: Callable[[], Encoder],
    router_min_confidence: float = 0.6,
    models: Models | None = None,
) -> Strategy:
    """Create a strategy by name.

    ``encoder_factory`` is only called for the routed one; ``models`` is only needed by the
    strategies that switch on a model-based feature.
    """
    if name == "full":
        return FullStrategy(get_tokenizer(model))
    if name == "truncate":
        return FillStrategy(name, get_tokenizer(model), given_order)
    if name == "topk":
        return FillStrategy(name, get_tokenizer(model), bm25_order)
    if name == "contextanvil":
        return ContextAnvilStrategy(name, model, max_tokens)
    if name == "contextanvil-routed":
        config = AssemblerConfig(routing=RoutingConfig(min_confidence=router_min_confidence))
        return ContextAnvilStrategy(name, model, max_tokens, config, encoder=encoder_factory())
    if name == "contextanvil-relevance-order":
        config = AssemblerConfig(ordering="relevance")
        return ContextAnvilStrategy(name, model, max_tokens, config)
    if name == "contextanvil-all-modules":
        return ContextAnvilStrategy(name, model, max_tokens, all_modules=True)
    if name == "contextanvil-no-compression":
        config = AssemblerConfig.from_dict({"compression": {"enabled": False}})
        return ContextAnvilStrategy(name, model, max_tokens, config)
    if name == "contextanvil-no-tools-retrieval":
        routes = default_scorer(AssemblerConfig()).routes
        scorer = CompositeScorer({**routes, Section.TOOLS: [(ConstantScorer(1.0), 1.0)]})
        return ContextAnvilStrategy(name, model, max_tokens, scorer=scorer)
    if name in STRATEGY_NAMES:
        if models is None:
            raise ValueError(f"{name} needs models")
        return _model_strategy(name, model, max_tokens, models)
    raise ValueError(f"unknown strategy {name!r}; choose from {', '.join(STRATEGY_NAMES)}")
