"""What every suite produces: a list of :class:`Sample` objects.

A sample is one question plus everything an app could put in the prompt for it (system prompt,
history, documents, tools), the correct answer, and the *evidence*: the text or tool the
answer depends on. Strategies decide what of the sample goes into the prompt; scoring compares
the model's reply with ``gold``.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

Task = Literal["tool_call", "qa", "contains", "chitchat"]
"""How a reply is scored: a tool call, a short answer (EM/F1), a fact in the reply, or small
talk (any reply without a tool call)."""

SYSTEM_MODULES: tuple[Mapping[str, Any], ...] = (
    {
        "id": "core",
        "text": "You are a helpful assistant inside a customer app. Reply to the user's last "
        "message.",
        "required": True,
    },
    {
        "id": "answer_style",
        "text": "Keep replies short. For a factual question, reply with only the answer (a "
        "name, number, date, place, or yes/no), with no explanation.",
        "required": True,
    },
    {
        "id": "tool_policy",
        "text": "When a tool can do what the user asks, call exactly one tool. Pick the tool "
        "whose description matches the request best. Fill in every required argument from the "
        "user's message, use the units and spelling the user gave, and leave optional "
        "arguments out unless the user mentioned them.",
        "required": False,
        "priority": 0.6,
    },
    {
        "id": "docs_policy",
        "text": "Documents may be provided between <document> tags. Answer from the documents "
        "when they contain the answer. Several documents may be needed for one answer: combine "
        "facts from them. Ignore documents that are about other topics.",
        "required": False,
        "priority": 0.6,
    },
    {
        "id": "memory_policy",
        "text": "The user may have told you facts about themselves earlier in the conversation, "
        "such as names, numbers, places or preferences. When asked, answer from those earlier "
        "messages exactly as the user wrote them.",
        "required": False,
        "priority": 0.5,
    },
    {
        "id": "tone",
        "text": "For greetings, thanks and small talk, reply in one friendly sentence and do not "
        "call any tool.",
        "required": False,
        "priority": 0.4,
    },
)
"""A modular system prompt (PLAN §5.14): two required modules and four optional ones."""


@dataclass(frozen=True)
class Sample:
    """One benchmark question with its candidate context and answer key.

    ``evidence_text`` lists strings that must appear in the prompt for the answer to be
    findable; ``evidence_tools`` lists tool names that must be offered. ``gold`` depends on
    ``task``: ``{"answer": str}`` for ``qa`` and ``contains``, ``{"name": str, "arguments":
    {param: [acceptable values]}}`` for ``tool_call``, and ``{}`` for ``chitchat``.
    """

    id: str
    suite: str
    task: Task
    query: str
    true_profile: str
    gold: Mapping[str, Any]
    size: int = 0
    evidence_text: tuple[str, ...] = ()
    evidence_tools: tuple[str, ...] = ()
    system: tuple[Mapping[str, Any], ...] = SYSTEM_MODULES
    history: tuple[Mapping[str, Any], ...] = ()
    docs: tuple[Mapping[str, Any], ...] = ()
    tools: tuple[Mapping[str, Any], ...] = ()
    meta: Mapping[str, Any] = field(default_factory=dict[str, Any])


def rng_for(seed: int, *parts: object) -> random.Random:
    """A random generator that depends only on ``seed`` and ``parts``.

    String seeds are hashed with SHA-512 by :class:`random.Random`, so the result does not
    depend on ``PYTHONHASHSEED`` and is the same on every run and machine.
    """
    return random.Random(":".join(str(p) for p in (seed, *parts)))


def interleave(groups: list[list[Sample]]) -> list[Sample]:
    """Merge lists round-robin, so a cap of n samples covers every group.

    Example:
        >>> a = Sample("a", "s", "qa", "q", "docs", {})
        >>> b = Sample("b", "s", "qa", "q", "docs", {})
        >>> c = Sample("c", "s", "qa", "q", "docs", {})
        >>> [s.id for s in interleave([[a, c], [b]])]
        ['a', 'b', 'c']
    """
    merged: list[Sample] = []
    longest = max((len(g) for g in groups), default=0)
    for i in range(longest):
        merged.extend(g[i] for g in groups if i < len(g))
    return merged
