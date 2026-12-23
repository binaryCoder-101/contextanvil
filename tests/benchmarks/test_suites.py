"""The suites: deterministic, the right shapes, and every answer findable in its sample."""

from __future__ import annotations

import pytest
from benchmarks.config import SuiteConfig
from benchmarks.scoring import evidence_included, tool_name
from benchmarks.strategies import FullStrategy
from benchmarks.suites import load_suite
from benchmarks.suites.long_conversation import make_conversation
from benchmarks.suites.tool_selection import convert_schema, sanitize_name

from contextanvil.tokenizers import get_tokenizer

CONFIGS = {
    "tool_selection": SuiteConfig(name="tool_selection", questions=3, sizes=(10, 50)),
    "doc_qa": SuiteConfig(name="doc_qa", questions=3, sizes=(20, 50)),
    "long_conversation": SuiteConfig(name="long_conversation", questions=3, sizes=(20, 40)),
    "mixed_intent": SuiteConfig(name="mixed_intent", questions=2),
}


@pytest.mark.parametrize("name", sorted(CONFIGS))
def test_loading_twice_gives_identical_samples(name: str) -> None:
    assert load_suite(CONFIGS[name], 0) == load_suite(CONFIGS[name], 0)


@pytest.mark.parametrize("name", sorted(CONFIGS))
def test_a_different_seed_changes_the_samples(name: str) -> None:
    assert load_suite(CONFIGS[name], 0) != load_suite(CONFIGS[name], 1)


@pytest.mark.parametrize("name", sorted(CONFIGS))
def test_every_answer_is_findable_when_nothing_is_cut(name: str) -> None:
    full = FullStrategy(get_tokenizer("gpt-4o-mini"))
    for sample in load_suite(CONFIGS[name], 0):
        built = full.assemble(sample, None)
        assert evidence_included(sample, built.messages, built.tools), sample.id
        assert sample.evidence_text or sample.evidence_tools or sample.task == "chitchat"


def test_tool_catalogs_have_the_right_size_and_unique_names() -> None:
    for sample in load_suite(CONFIGS["tool_selection"], 0):
        names = [tool_name(t) for t in sample.tools]
        assert len(names) == sample.size == len(set(names))
        assert names.count(sample.gold["name"]) == 1
        assert all("." not in n for n in names)


def test_the_right_tool_is_not_always_first() -> None:
    samples = load_suite(SuiteConfig(name="tool_selection", questions=10, sizes=(50,)), 0)
    positions = {[tool_name(t) for t in s.tools].index(s.gold["name"]) for s in samples}
    assert len(positions) > 1


def test_doc_sets_have_the_right_size_and_unique_ids() -> None:
    for sample in load_suite(CONFIGS["doc_qa"], 0):
        ids = [d["id"] for d in sample.docs]
        assert len(ids) == sample.size == len(set(ids))


def test_doc_qa_bundled_and_hub_sources_share_the_question_order() -> None:
    # The hub source is not downloaded here; the bundled file must hold the first questions.
    samples = load_suite(SuiteConfig(name="doc_qa", questions=1, sizes=(20,)), 0)
    assert samples[0].meta["source_id"] == "5a8b57f25542995d1e6f1371"


def test_conversation_facts_are_planted_early_and_answered() -> None:
    for index in range(20):
        history, question, answer, statement = make_conversation(0, index, 40)
        assert len(history) == 80
        position = next(i for i, m in enumerate(history) if m["content"] == statement)
        assert position // 2 < 40 * 0.3
        assert answer and answer in statement and question.endswith("?")


def test_mixed_samples_carry_every_section_and_cover_every_profile() -> None:
    samples = load_suite(CONFIGS["mixed_intent"], 0)
    assert {s.true_profile for s in samples} == {"tools", "docs", "history", "chitchat"}
    assert [s.true_profile for s in samples[:4]] == ["tools", "docs", "history", "chitchat"]
    for sample in samples:
        assert sample.tools and sample.docs and sample.history, sample.id


def test_schema_conversion_keeps_parameters_named_type() -> None:
    schema = {
        "type": "dict",
        "properties": {
            "type": {"type": "string"},
            "ratio": {"type": "float"},
            "pair": {"type": "tuple", "items": {"type": "float"}},
            "anything": {"type": "any", "description": "d"},
        },
        "required": ["type"],
    }
    assert convert_schema(schema) == {
        "type": "object",
        "properties": {
            "type": {"type": "string"},
            "ratio": {"type": "number"},
            "pair": {"type": "array", "items": {"type": "number"}},
            "anything": {"description": "d"},
        },
        "required": ["type"],
    }
    assert sanitize_name("math.factorial") == "math_factorial"


def test_too_many_questions_is_an_error() -> None:
    with pytest.raises(ValueError, match="only"):
        load_suite(SuiteConfig(name="doc_qa", questions=51, sizes=(20,)), 0)
