"""Mixed intent: does routing pick the right profile, and what does it save? (PLAN M3)

Real apps send every section with every request: the whole tool catalog, retrieved documents
and the chat so far. So each sample here carries all of them, and only one section (or none,
for small talk) is needed. Every sample is labelled with its true profile:

* ``tools``: a tool-selection question (50 tools) + 20 unrelated paragraphs + 10 filler turns.
* ``docs``: a doc-QA question (20 paragraphs) + 50 unrelated tools + 10 filler turns.
* ``history``: a long-conversation question (20 turns) + 50 tools + 20 paragraphs.
* ``chitchat``: small talk + 50 tools + 20 paragraphs + 10 filler turns.

``questions`` is the number of samples per profile. ``sizes`` is not used.
"""

from __future__ import annotations

from dataclasses import replace
from functools import cache
from typing import Any

from benchmarks.config import SuiteConfig
from benchmarks.suites import doc_qa, long_conversation, tool_selection
from benchmarks.suites.base import Sample, interleave, rng_for

TOOLS = 50
DOCS = 20
TURNS = 20
FILLER_TURNS = 10

CHITCHAT: tuple[str, ...] = (
    "Hey, how's it going?",
    "Thanks so much for your help!",
    "Hello! Hope your day is going well.",
    "Lol, nice one.",
    "Cool, appreciate it.",
    "Good evening!",
    "That's all I needed, thank you.",
    "Hi, just saying hello.",
    "You've been really helpful today.",
    "Great, talk to you later!",
    "Morning! Ready for another day?",
    "Awesome, thanks a bunch.",
    "Sorry for all the questions, and thanks.",
    "Ha, I didn't expect that.",
    "Have a good weekend!",
    "Nice chatting with you.",
    "Okay cool.",
    "Hiya!",
    "Many thanks, you're a star.",
    "See you tomorrow!",
)


@cache
def _tool_pool() -> dict[str, dict[str, Any]]:
    pool: dict[str, dict[str, Any]] = {}
    for record in tool_selection.load_records():
        tool = tool_selection.to_tool(record["function"])
        pool.setdefault(tool["function"]["name"], tool)
    return pool


def _noise_tools(seed: int, key: str) -> tuple[dict[str, Any], ...]:
    pool = _tool_pool()
    return tuple(pool[n] for n in rng_for(seed, "mixed-tools", key).sample(sorted(pool), TOOLS))


def _noise_docs(seed: int, key: str, records: list[dict[str, Any]]) -> tuple[dict[str, str], ...]:
    pool: dict[str, str] = {}
    for record in records[: doc_qa.POOL_QUESTIONS]:
        for title, sentences in record["context"]:
            pool.setdefault(str(title), doc_qa.paragraph_text(sentences))
    titles = rng_for(seed, "mixed-docs", key).sample(sorted(pool), DOCS)
    return tuple({"id": t, "text": pool[t]} for t in titles)


def _filler(seed: int, key: str) -> tuple[dict[str, str], ...]:
    return tuple(long_conversation.filler_history(rng_for(seed, "mixed-chat", key), FILLER_TURNS))


def load(config: SuiteConfig, seed: int) -> list[Sample]:
    n = config.questions
    if n > len(CHITCHAT):
        raise ValueError(f"at most {len(CHITCHAT)} samples per profile")
    records = doc_qa.load_records(config.source)

    def as_mixed(sample: Sample, **sections: Any) -> Sample:
        return replace(sample, id=f"mixed/{sample.id}", suite="mixed_intent", **sections)

    tool_cfg = SuiteConfig(name="tool_selection", questions=n, sizes=(TOOLS,))
    doc_cfg = SuiteConfig(name="doc_qa", questions=n, sizes=(DOCS,), source=config.source)
    conv_cfg = SuiteConfig(name="long_conversation", questions=n, sizes=(TURNS,))

    tools = [
        as_mixed(s, docs=_noise_docs(seed, s.id, records), history=_filler(seed, s.id))
        for s in tool_selection.load(tool_cfg, seed)
    ]
    docs = [
        as_mixed(s, tools=_noise_tools(seed, s.id), history=_filler(seed, s.id))
        for s in doc_qa.load(doc_cfg, seed)
    ]
    history = [
        as_mixed(s, tools=_noise_tools(seed, s.id), docs=_noise_docs(seed, s.id, records))
        for s in long_conversation.load(conv_cfg, seed)
    ]
    chitchat = [
        Sample(
            id=f"mixed/chitchat-{i}",
            suite="mixed_intent",
            task="chitchat",
            query=query,
            true_profile="chitchat",
            gold={},
            tools=_noise_tools(seed, f"chitchat-{i}"),
            docs=_noise_docs(seed, f"chitchat-{i}", records),
            history=_filler(seed, f"chitchat-{i}"),
        )
        for i, query in enumerate(CHITCHAT[:n])
    ]
    return interleave([tools, docs, history, chitchat])
