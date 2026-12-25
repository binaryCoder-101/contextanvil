"""Build the two scenarios that use public benchmark data.

    uv run --group demo python -m demo.api.build_scenarios

``support-bot`` and ``long-chat`` are written by hand; edit their YAML files directly.
Both questions here are ones that the benchmark's model answered correctly with everything in
the prompt, so a wrong answer in the demo says something about the prompt.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from benchmarks.config import SuiteConfig
from benchmarks.suites import doc_qa, tool_selection

from demo.api.scenarios import SCENARIO_DIR
from demo.api.schemas import Scenario

SEED = 0
TOOL_QUESTION = "simple_85"
TOOL_COUNT = 120
QA_QUESTION = "5a8ef2a75542995a26add583"
QA_DOCS = 40


def many_tools_agent() -> dict[str, Any]:
    suite = SuiteConfig(name="tool_selection", questions=100, sizes=(TOOL_COUNT,))
    sample = next(
        s for s in tool_selection.load(suite, SEED) if s.meta["source_id"] == TOOL_QUESTION
    )
    return {
        "id": "many-tools-agent",
        "title": "Agent with 120 tools",
        "description": "An agent can use 120 tools, and the question needs exactly one of them.",
        "system": "You are a helpful assistant with many tools. When a tool can do what the user "
        "asks, call exactly one tool: the one whose description matches best. Take the "
        "arguments from the user's message, and leave optional arguments out unless the user "
        "mentioned them.",
        "history": [],
        "docs": [],
        "tools": [dict(t) for t in sample.tools],
        "query": sample.query,
        "expected": {
            "tool_name": sample.gold["name"],
            "arguments": dict(sample.gold["arguments"]),
        },
        "source": f"Berkeley Function Calling Leaderboard v3, question {TOOL_QUESTION} and tools "
        "of other questions; Gorilla team, UC Berkeley; Apache License 2.0",
    }


def research_qa() -> dict[str, Any]:
    suite = SuiteConfig(name="doc_qa", questions=doc_qa.POOL_QUESTIONS, sizes=(QA_DOCS,))
    sample = next(s for s in doc_qa.load(suite, SEED) if s.meta["source_id"] == QA_QUESTION)
    return {
        "id": "research-qa",
        "title": "Research question",
        "description": "The answer needs facts from two passages; 38 others are distractions.",
        "system": "You answer questions from the documents between <document> tags. Several "
        "documents may be needed for one answer: combine facts from them. Ignore documents "
        "about other topics. Reply with only the answer, without an explanation.",
        "history": [],
        "docs": [dict(d) for d in sample.docs],
        "tools": [],
        "query": sample.query,
        "expected": sample.gold["answer"],
        "evidence": list(sample.evidence_text),
        "source": f"HotpotQA, distractor setting, question {QA_QUESTION} and passages of other "
        "questions; Yang et al., EMNLP 2018; CC BY-SA 4.0",
    }


def to_yaml(data: dict[str, Any]) -> str:
    """The scenario file, after checking that it is valid."""
    Scenario.model_validate(data)
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)


def main(directory: Path = SCENARIO_DIR) -> None:
    for data in (many_tools_agent(), research_qa()):
        path = directory / f"{data['id']}.yaml"
        path.write_text(to_yaml(data), encoding="utf-8")
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
