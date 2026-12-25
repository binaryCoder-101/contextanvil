"""ZeroShotRouter: classify the query against profile descriptions (extra: ``route``).

Uses a natural-language-inference (NLI) model: for each profile it asks whether the query
implies "This request is about <description>", and the best-supported description wins. No
example queries are needed, but it runs the model once per profile, so it is the slowest
router.
"""

from __future__ import annotations

import importlib
import threading
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from contextanvil._shared import shared
from contextanvil.config import ProfileConfig
from contextanvil.errors import MissingExtraError
from contextanvil.routing.base import Inventory, RouteDecision

Classifier = Callable[[str, Sequence[str]], Mapping[str, float]]
"""Maps ``(query, labels)`` to a score in ``[0, 1]`` for each label."""

HYPOTHESIS = "This request is about {}."


def load_classifier(model_name: str) -> Classifier:
    """Load a Hugging Face zero-shot pipeline (downloads on first use), or reuse a loaded one."""
    try:
        importlib.import_module("torch")
        transformers = importlib.import_module("transformers")
    except ImportError as exc:
        raise MissingExtraError("route", "The zero-shot router") from exc

    def load() -> Classifier:
        pipeline: Any = transformers.pipeline("zero-shot-classification", model=model_name)
        one_at_a_time = threading.Lock()

        def classify(query: str, labels: Sequence[str]) -> Mapping[str, float]:
            with one_at_a_time:
                output: Any = pipeline(
                    query, candidate_labels=list(labels), hypothesis_template=HYPOTHESIS
                )
            return {
                str(label): float(score)
                for label, score in zip(output["labels"], output["scores"], strict=True)
            }

        return classify

    return shared("classifier", model_name, load)


class ZeroShotRouter:
    """Picks the profile whose description best fits the query.

    Profiles without a description are described by their name. Creating the router also runs
    the model once, so that first-call setup work does not count against the routing timeout.
    """

    def __init__(
        self,
        profiles: Mapping[str, ProfileConfig],
        *,
        model_name: str = "typeform/distilbert-base-uncased-mnli",
        classifier: Classifier | None = None,
    ) -> None:
        if not profiles:
            raise ValueError("the zero-shot router needs at least one profile")
        self.profiles = dict(profiles)
        self._labels = {name: p.description or name for name, p in sorted(profiles.items())}
        if len(set(self._labels.values())) != len(self._labels):
            raise ValueError("profile descriptions must be different from each other")
        self._classify = classifier if classifier is not None else load_classifier(model_name)
        self._classify("warm-up", list(self._labels.values()))

    def route(self, query: str, inventory: Inventory) -> RouteDecision:
        scores = self._classify(query, list(self._labels.values()))
        name = min(self._labels, key=lambda n: (-scores[self._labels[n]], n))
        score = scores[self._labels[name]]
        return RouteDecision.from_profile(
            name,
            self.profiles[name],
            confidence=round(min(max(score, 0.0), 1.0), 6),
            reason=f"best match: {self._labels[name]!r}",
        )
