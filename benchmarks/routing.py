"""Routing setup for ``contextanvil-routed``: four profiles, example queries and encoders.

The profiles match the suites, so the mixed-intent suite can label each query with its true
profile. The example queries are hand-written and none of them is a benchmark question, so the
router is not tested on its own examples.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping

import numpy as np
from numpy.typing import NDArray

from contextanvil.config import ProfileConfig
from contextanvil.routing.embedding import Encoder, load_encoder
from contextanvil.scorers.lexical import tokenize_words
from contextanvil.types import Section

PROFILES: Mapping[str, ProfileConfig] = {
    "tools": ProfileConfig(
        sections_enabled={Section.DOCS: False, Section.HISTORY: False},
        description="the user asks for an action that a tool performs",
    ),
    "docs": ProfileConfig(
        sections_enabled={Section.TOOLS: False, Section.HISTORY: False},
        description="a factual question answered from documents",
    ),
    "history": ProfileConfig(
        sections_enabled={Section.TOOLS: False, Section.DOCS: False},
        description="a question about something said earlier in the conversation",
    ),
    "chitchat": ProfileConfig(
        sections_enabled={Section.TOOLS: False, Section.DOCS: False},
        budget_scale=0.25,
        description="greetings, thanks and small talk",
    ),
}

EXAMPLES: Mapping[str, tuple[str, ...]] = {
    "tools": (
        "Calculate the compound interest on 2000 dollars at 4 percent for 6 years.",
        "Convert 30 degrees Celsius to Fahrenheit.",
        "Find restaurants near downtown Chicago that serve Thai food.",
        "Get the current stock price of a company with ticker XYZ.",
        "Book a flight from Boston to Denver for next Monday.",
        "What is the derivative of 3x^2 + 2x at x = 4? Use the math tool.",
    ),
    "docs": (
        "Which band released the album that won the award in 1998?",
        "Who directed the film that stars the actor born in Ohio?",
        "Are both of these companies headquartered in the same country?",
        "In what year was the university attended by the novelist founded?",
        "What river flows through the city where the painter was born?",
        "Which of the two magazines was started first?",
    ),
    "history": (
        "What did I say my brother does for work?",
        "Remind me, which hotel did I tell you I booked?",
        "What was the number I gave you earlier?",
        "Earlier I mentioned my favourite food. What was it?",
        "Which city did I say I am moving to?",
        "What did I tell you my landlord is called?",
    ),
    "chitchat": (
        "Hi there!",
        "Thanks, that was helpful.",
        "Good morning, how are you?",
        "You're awesome, have a nice day.",
        "Haha, that's funny.",
        "Okay, bye for now!",
    ),
}


class HashingEncoder:
    """Bag-of-words vectors by feature hashing: an offline, deterministic encoder.

    Used with ``--fake-llm`` (no model download) and in tests. It only sees shared words, so it
    routes worse than a sentence model; its numbers say nothing about real routing quality.

    Example:
        >>> v = HashingEncoder(dim=8).encode(["refund my order", "refund"])
        >>> v.shape, bool(v[0] @ v[1] > 0)
        ((2, 8), True)
    """

    def __init__(self, dim: int = 512) -> None:
        self.dim = dim

    def encode(self, sentences: list[str]) -> NDArray[np.float64]:
        matrix = np.zeros((len(sentences), self.dim))
        for row, text in enumerate(sentences):
            for word in tokenize_words(text):
                digest = hashlib.sha1(word.encode("utf-8")).digest()
                matrix[row, int.from_bytes(digest[:4], "big") % self.dim] += 1.0
        return matrix


def make_encoder(kind: str, model_name: str) -> Encoder:
    """``hashing`` (offline) or ``sentence-transformers`` (extra ``embed``, downloads once)."""
    if kind == "hashing":
        return HashingEncoder()
    return load_encoder(model_name)
