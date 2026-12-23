"""Benchmark suites: each turns a :class:`SuiteConfig` into a list of samples."""

from __future__ import annotations

from benchmarks.config import SuiteConfig
from benchmarks.suites import doc_qa, long_conversation, mixed_intent, tool_selection
from benchmarks.suites.base import Sample


def load_suite(config: SuiteConfig, seed: int) -> list[Sample]:
    """The samples of one suite, in a fixed order."""
    if config.name == "tool_selection":
        return tool_selection.load(config, seed)
    if config.name == "doc_qa":
        return doc_qa.load(config, seed)
    if config.name == "long_conversation":
        return long_conversation.load(config, seed)
    return mixed_intent.load(config, seed)
