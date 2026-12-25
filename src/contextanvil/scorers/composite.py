"""CompositeScorer: route each section to its scorers and combine them with weights."""

from __future__ import annotations

import importlib.util
from collections.abc import Callable, Mapping, Sequence

from contextanvil.cache import Cache, build_cache
from contextanvil.config import AssemblerConfig, ScoringConfig
from contextanvil.encoder import CachedEncoder, Encoder, load_encoder
from contextanvil.errors import MissingExtraError
from contextanvil.scorers.base import ConstantScorer, Scorer
from contextanvil.scorers.embedding import EmbeddingScorer
from contextanvil.scorers.fallback import FallbackScorer, UnavailableScorer, score_with_warnings
from contextanvil.scorers.lexical import LexicalScorer
from contextanvil.scorers.recency import RecencyScorer
from contextanvil.scorers.reranker import PairModel, RerankerScorer, load_reranker
from contextanvil.scorers.tools import ToolScorer
from contextanvil.types import Item, Section

Route = Sequence[tuple[Scorer, float]]

FALLBACK_SCORE = 0.5
"""Score given to items whose scorer failed, so a failure neither keeps nor drops everything."""


class CompositeScorer:
    """Scores every item with the scorers configured for its section.

    Each section maps to a list of ``(scorer, weight)`` pairs; the item's score is the
    weighted average. Sections without a route get ``default``. A scorer that raises never
    breaks the build: its items get :data:`FALLBACK_SCORE` and a warning is recorded.

    Example:
        >>> scorer = CompositeScorer({Section.DOCS: [(LexicalScorer(), 1.0)]})
        >>> scores, warnings = scorer.score_all("refund", [
        ...     Item(id="d", section="docs", content="refund policy"),
        ...     Item(id="s", section="system", content="be nice")])
        >>> scores
        {'s': 1.0, 'd': 1.0}
    """

    def __init__(self, routes: Mapping[Section, Route], default: float = 1.0) -> None:
        for section, route in routes.items():
            if not route or sum(weight for _, weight in route) <= 0:
                raise ValueError(f"route for {section.value!r} needs a positive total weight")
        self.routes = dict(routes)
        self.default = default

    def score(self, query: str, items: Sequence[Item]) -> dict[str, float]:
        """Scorer-protocol entry point; warnings are discarded. Prefer :meth:`score_all`."""
        return self.score_all(query, items)[0]

    def score_all(self, query: str, items: Sequence[Item]) -> tuple[dict[str, float], list[str]]:
        """Return ``(scores, warnings)``. Scores are in ``[0, 1]`` for every item."""
        scores: dict[str, float] = {}
        warnings: list[str] = []
        for section in Section:
            members = [item for item in items if item.section is section]
            if members:
                section_scores, section_warnings = self.score_as(section, query, members)
                scores.update(section_scores)
                warnings += section_warnings
        return scores, warnings

    def score_as(
        self, section: Section, query: str, items: Sequence[Item]
    ) -> tuple[dict[str, float], list[str]]:
        """Score ``items`` with the route of ``section``, whatever section they belong to.

        Optional system modules use this to be ranked by the same scorers as documents.
        """
        route = self.routes.get(section)
        if route is None:
            return dict.fromkeys((item.id for item in items), self.default), []
        warnings: list[str] = []
        total_weight = sum(weight for _, weight in route)
        combined = dict.fromkeys((item.id for item in items), 0.0)
        for scorer, weight in route:
            if weight <= 0:
                continue
            try:
                result, problems = score_with_warnings(scorer, query, items)
                warnings += problems
            except Exception as exc:
                warnings.append(
                    f"{type(scorer).__name__} failed on {items[0].section.value} "
                    f"({type(exc).__name__}: {exc}); using fallback score {FALLBACK_SCORE}."
                )
                result = dict.fromkeys(combined, FALLBACK_SCORE)
            for item_id in combined:
                value = min(max(float(result.get(item_id, 0.0)), 0.0), 1.0)
                combined[item_id] += weight * value
        return {i: round(value / total_weight, 6) for i, value in combined.items()}, warnings


def _installed(*modules: str) -> bool:
    return all(importlib.util.find_spec(m) is not None for m in modules)


def resolve_scoring(scoring: ScoringConfig) -> ScoringConfig:
    """Replace every ``auto`` with the best scorer whose packages are installed.

    The assembler does this once, so its config (and the config hash in each report) names the
    scorers that were really used.
    """
    embedding = "embedding" if _installed("sentence_transformers") else "lexical"
    reranker = _installed("sentence_transformers", "onnxruntime")
    updates: dict[str, str] = {}
    if scoring.docs == "auto":
        updates["docs"] = "reranker" if reranker else embedding
    if scoring.tools == "auto":
        updates["tools"] = embedding
    if scoring.history == "auto":
        updates["history"] = embedding
    return scoring.model_copy(update=updates)


def _load(create: Callable[[], Scorer]) -> Scorer:
    """Load a model and run it once, so that slow first call is not part of any build.

    A missing extra raises, because it is a setup mistake. Any other problem (no network, a
    damaged download) must not stop the program: each build then uses the fallback and warns.
    """
    try:
        scorer = create()
        scorer.score("warm-up", [Item(section=Section.DOCS, content="warm-up")])
    except MissingExtraError:
        raise
    except Exception as exc:
        return UnavailableScorer(f"the model could not be loaded: {type(exc).__name__}: {exc}")
    return scorer


def default_scorer(
    config: AssemblerConfig,
    *,
    encoder: Encoder | None = None,
    reranker: PairModel | None = None,
    cache: Cache | None = None,
) -> CompositeScorer:
    """The scorers selected by ``config.scoring``.

    system, query: 1.0 · history: recency + similarity · docs and tools: relevance. Similarity
    and relevance are BM25 unless the config picks a model; every model has a time limit
    (``scorer_timeout_s``) and falls back to BM25. ``encoder`` and ``reranker`` replace the
    models that would be loaded, to use your own or to test without them. ``cache`` keeps the
    embeddings (default: ``config.cache``); those of your own ``encoder`` stay in memory,
    because nothing says which model they come from.
    """
    scoring = resolve_scoring(config.scoring)
    lexical = LexicalScorer()
    embedding: Scorer | None = None
    if "embedding" in (scoring.docs, scoring.tools, scoring.history):
        name = scoring.embedding_model
        if encoder is None and cache is None:
            cache = build_cache(config.cache)  # here, so that a wrong setting raises
        embedding = _load(
            lambda: EmbeddingScorer(
                CachedEncoder(encoder)
                if encoder is not None
                else CachedEncoder(load_encoder(name, "EmbeddingScorer"), cache, name),
                scoring.embedding_floor,
            )
        )

    def with_fallback(model: Scorer | None) -> Scorer:
        if model is None:
            return lexical
        return FallbackScorer(model, lexical, config.scorer_timeout_s)

    docs = embedding if scoring.docs == "embedding" else None
    if scoring.docs == "reranker":
        docs = _load(
            lambda: RerankerScorer(
                reranker or load_reranker(scoring.reranker_model, scoring.reranker_backend)
            )
        )
    tools = with_fallback(embedding if scoring.tools == "embedding" else None)
    history = with_fallback(embedding if scoring.history == "embedding" else None)
    return CompositeScorer(
        {
            Section.SYSTEM: [(ConstantScorer(1.0), 1.0)],
            Section.QUERY: [(ConstantScorer(1.0), 1.0)],
            Section.HISTORY: [
                (RecencyScorer(scoring.half_life_turns), scoring.history_recency_weight),
                (history, scoring.history_similarity_weight),
            ],
            Section.DOCS: [(with_fallback(docs), 1.0)],
            Section.TOOLS: [(ToolScorer(scoring.tools_always_include, tools), 1.0)],
        }
    )
