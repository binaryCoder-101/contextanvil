"""The models behind the Milestone 4 strategies: real ones, or offline stand-ins.

``--fake-llm`` uses the stand-ins. They are simple word tricks that exercise the same code
paths; their results say nothing about the real models.

Summaries are written by a paid model *while a prompt is being built*, and the harness builds
every prompt once before it asks for permission to spend. :class:`Summaries` therefore starts
without a model, and gets one only after the user has agreed.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from benchmarks.cost import PlannedSummaries
from benchmarks.llm import LLM, LLMRequest, LLMResponse
from benchmarks.routing import HashingEncoder
from benchmarks.strategies import count_prompt
from benchmarks.suites.base import Sample
from contextanvil.compressors.llmlingua import TextCompressor, load_llmlingua
from contextanvil.compressors.summarize import Completion
from contextanvil.config import CompressionConfig, ScoringConfig
from contextanvil.routing.embedding import Encoder
from contextanvil.scorers.lexical import tokenize_words
from contextanvil.scorers.reranker import PairModel, load_reranker
from contextanvil.tokenizers import get_tokenizer

_NO_SAMPLE = Sample("summary", "long_conversation", "qa", "", "history", {})
"""``LLM.complete`` wants a sample; only the fake model reads it, and it writes no summaries."""


class Summaries:
    """Writes summaries with the answer model, through the same reply cache as the answers.

    While :attr:`llm` is ``None`` the run is only being planned: a cached summary is used if
    there is one, and otherwise the call is noted in :attr:`planned` and a placeholder of the
    maximum length stands in for it, so the estimate is an upper bound.
    """

    def __init__(self, model: str, seed: int, lookup: Callable[[str], LLMResponse | None]) -> None:
        self.llm: LLM | None = None
        self.model, self.seed = model, seed
        self._lookup = lookup
        self._tokenizer = get_tokenizer(model.split("/")[-1])
        self._planned: dict[str, tuple[int, int]] = {}
        self.calls = 0
        self.cost_usd = 0.0
        self.failed = 0

    def __call__(self, messages: list[dict[str, Any]], max_tokens: int) -> str:
        request = LLMRequest(self.model, messages, [], max_tokens, 0.0, self.seed)
        if self.llm is None:
            key = request.cache_key()
            hit = self._lookup(key)
            if hit is not None:
                return hit.text
            self._planned[key] = (count_prompt(self._tokenizer, messages, ()), max_tokens)
            return " ".join(["fact"] * max_tokens)
        try:
            response = self.llm.complete(request, _NO_SAMPLE)
        except Exception:
            self.failed += 1
            raise  # the library keeps the plain prompt and adds a warning
        if not response.cached:
            self.calls += 1
            self.cost_usd += response.cost_usd or 0.0
        return response.text

    @property
    def planned(self) -> PlannedSummaries:
        """The distinct calls noted while planning."""
        return PlannedSummaries(
            calls=len(self._planned),
            prompt_tokens=sum(prompt for prompt, _ in self._planned.values()),
            output_tokens=sum(output for _, output in self._planned.values()),
        )


@dataclass
class Models:
    """Everything the model-based strategies need. Loaders run only when a strategy asks."""

    encoder: Callable[[], Encoder]
    reranker: Callable[[], PairModel]
    compressor: Callable[[], TextCompressor]
    summarize: Completion
    summary_model: str
    embedding_floor: float = ScoringConfig().embedding_floor


def remember(model: PairModel) -> PairModel:
    """Score each (query, text) pair once per run.

    The same documents are ranked again for every budget, and in both passes of a run.
    """
    known: dict[bytes, float] = {}

    def predict(query: str, texts: Sequence[str]) -> Sequence[float]:
        keys = [hashlib.sha1(f"{query}\0{t}".encode()).digest() for t in texts]
        new = {k: t for k, t in zip(keys, texts, strict=True) if k not in known}
        if new:
            known.update(zip(new, model(query, list(new.values())), strict=True))
        return [known[k] for k in keys]

    return predict


def real_models(encoder: Callable[[], Encoder], summaries: Summaries) -> Models:
    """The library's default models (downloaded on first use)."""
    scoring, compression = ScoringConfig(), CompressionConfig()
    return Models(
        encoder=encoder,
        reranker=lambda: remember(load_reranker(scoring.reranker_model, scoring.reranker_backend)),
        compressor=lambda: load_llmlingua(compression.lingua_model),
        summarize=summaries,
        summary_model=summaries.model,
    )


def _shared_words(query: str, texts: Sequence[str]) -> list[float]:
    wanted = set(tokenize_words(query))
    return [2.0 * len(wanted & set(tokenize_words(t))) - 3.0 for t in texts]


def _drop_words(text: str, rate: float) -> str:
    """Remove the shortest words first, keeping about ``rate`` of them."""
    words = text.split()
    keep = max(1, round(len(words) * rate))
    longest = sorted(range(len(words)), key=lambda i: (-len(words[i]), i))[:keep]
    return " ".join(words[i] for i in sorted(longest))


def _first_words(messages: list[dict[str, Any]], max_tokens: int) -> str:
    return " ".join(str(messages[-1]["content"]).split()[1 : max_tokens // 2])


def fake_models() -> Models:
    """Offline stand-ins for ``--fake-llm`` and the tests."""
    return Models(
        encoder=HashingEncoder,
        reranker=lambda: _shared_words,
        compressor=lambda: _drop_words,
        summarize=_first_words,
        summary_model="fake",
        embedding_floor=0.0,  # word-count vectors of unrelated texts really are unrelated
    )
