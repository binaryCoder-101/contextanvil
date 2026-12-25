"""Turn an input, a budget and the playground's switches into a prompt.

Two kinds of input are treated differently:

* **Scenarios** never change, so the reranker's scores for them are computed once and kept, and
  their history summary was written in advance. Nothing about them costs money.
* **A visitor's own input** is not kept anywhere. The reranker gets the library's normal time
  limit (after it, BM25 is used), and a summary has to be written by a model.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from benchmarks.models import remember
from benchmarks.strategies import count_prompt, render

from contextanvil import Assembler, AssemblerConfig, AssemblyResult, Budget, Section
from contextanvil.compressors import SummarizeCompressor
from contextanvil.compressors.summarize import Completion
from contextanvil.scorers import CompositeScorer, ConstantScorer, default_scorer
from contextanvil.scorers.reranker import PairModel, load_reranker
from contextanvil.tokenizers import get_tokenizer
from demo.api.scenarios import prompt_sample
from demo.api.schemas import PromptInput, Scenario, Toggles
from demo.api.settings import MAX_ANSWER_TOKENS

logger = logging.getLogger("contextanvil.demo")

NO_HURRY_S = 600.0
"""Time limit of the reranker for scenarios: their result must not depend on a slow start."""


def load_demo_reranker() -> PairModel | None:
    """The reranker, or ``None`` if it cannot be loaded. The demo then works without it."""
    try:
        return load_reranker("cross-encoder/ms-marco-MiniLM-L-6-v2", "onnx")
    except Exception as exc:
        logger.warning("reranker not loaded", extra={"error": type(exc).__name__})
        return None


def _missing_reranker(query: str, texts: Sequence[str]) -> Sequence[float]:
    raise RuntimeError("the reranker is not loaded on this server")


class _NoCache:
    """Keeps nothing. A visitor's chat must not stay on the server as a cached summary."""

    def get(self, namespace: str, key: str) -> Any | None:
        return None

    def set(self, namespace: str, key: str, value: Any) -> None:
        pass


class Engine:
    """Builds prompts. Safe to use from several threads."""

    def __init__(self, model: str, reranker: PairModel | None) -> None:
        self.model = model
        self.models_loaded = reranker is not None
        self.tokenizer = get_tokenizer(model)
        custom = reranker or _missing_reranker
        self._scorers: dict[tuple[bool, bool, bool], CompositeScorer] = {}
        for is_scenario, pair_model in ((True, remember(custom)), (False, custom)):
            for reranked in (True, False):
                config = self._config(Toggles(reranker=reranked), is_scenario)
                scorer = default_scorer(config, reranker=pair_model)
                equal = CompositeScorer(
                    {**scorer.routes, Section.TOOLS: [(ConstantScorer(1.0), 1.0)]}
                )
                self._scorers[is_scenario, reranked, True] = scorer
                self._scorers[is_scenario, reranked, False] = equal

    @staticmethod
    def _config(toggles: Toggles, is_scenario: bool) -> AssemblerConfig:
        settings: dict[str, Any] = {
            "scoring": {"docs": "reranker" if toggles.reranker else "lexical"},
            "compression": {"enabled": toggles.compression},
            "ordering": toggles.ordering,
        }
        if is_scenario:
            settings["scorer_timeout_s"] = NO_HURRY_S
        return AssemblerConfig.from_dict(settings)

    def assemble(
        self,
        prompt: PromptInput,
        budget: int,
        toggles: Toggles,
        summarize: Completion | None = None,
    ) -> AssemblyResult:
        """Fit ``prompt`` into ``budget`` prompt tokens.

        ``summarize`` writes the history summary of a visitor's input; a scenario brings its own.
        Raises the library's errors, for example if the question alone is over the budget.
        """
        is_scenario = isinstance(prompt, Scenario)
        summarizer: SummarizeCompressor | None = None
        if toggles.history_summary:
            if isinstance(prompt, Scenario):
                ready = prompt.history_summary
                summarize = (lambda messages, max_tokens: ready) if ready else None
            if summarize is not None:
                summarizer = SummarizeCompressor(summarize, self.model, cache=_NoCache())
        assembler = Assembler(
            model=self.model,
            budget=Budget(total=budget + MAX_ANSWER_TOKENS, reserve_output=MAX_ANSWER_TOKENS),
            config=self._config(toggles, is_scenario),
            scorer=self._scorers[is_scenario, toggles.reranker, toggles.tool_retrieval],
            summarizer=summarizer,
        )
        return assembler.build(
            query=prompt.query,
            system=prompt.system or None,
            history=[m.model_dump() for m in prompt.history] or None,
            docs=[d.model_dump() for d in prompt.docs] or None,
            tools=prompt.tool_dicts() or None,
        )

    def tokens_full(self, prompt: PromptInput) -> int:
        """Prompt tokens if everything is sent."""
        sample = prompt_sample(prompt)
        messages = render(sample, sample.history, sample.docs)
        return count_prompt(self.tokenizer, messages, sample.tools)
