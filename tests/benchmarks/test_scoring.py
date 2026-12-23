"""Answer marking: the numbers in every benchmark table depend on these rules."""

from __future__ import annotations

from typing import Any

import pytest
from benchmarks.llm import LLMResponse, ToolCall
from benchmarks.scoring import (
    check_tool_call,
    contains_answer,
    evidence_included,
    exact_match,
    f1_score,
    normalize_answer,
    score,
)
from benchmarks.suites.base import Sample

GOLD = {"name": "calc_area", "arguments": {"base": [10], "height": [5], "unit": ["units", ""]}}


def call(name: str = "calc_area", arguments: dict[str, Any] | None = None) -> ToolCall:
    return ToolCall(name, {"base": 10, "height": 5} if arguments is None else arguments)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("The Beatles", "beatles"), ("  U.S.A.  ", "usa"), ("an apple a day", "apple day")],
)
def test_normalize_answer(text: str, expected: str) -> None:
    assert normalize_answer(text) == expected


def test_exact_match_ignores_case_articles_and_punctuation() -> None:
    assert exact_match("the Eiffel Tower.", "Eiffel Tower")
    assert not exact_match("Eiffel", "Eiffel Tower")


def test_f1_gives_partial_credit_but_not_for_yes_no() -> None:
    assert f1_score("Eiffel", "Eiffel Tower") == pytest.approx(2 / 3)
    assert f1_score("yes indeed", "yes") == 0.0  # yes/no must match exactly, as in HotpotQA
    assert f1_score("", "Paris") == 0.0


def test_contains_answer_needs_whole_words() -> None:
    assert contains_answer("Your dog is called Mochi!", "Mochi")
    assert contains_answer("It's ORD-48213.", "ORD-48213")
    assert not contains_answer("Mochiko", "Mochi")
    assert not contains_answer("anything", "")


def test_tool_call_right() -> None:
    assert check_tool_call(call(), GOLD) == (True, True)


def test_tool_call_optional_argument_may_be_given_or_left_out() -> None:
    assert check_tool_call(call(arguments={"base": 10, "height": 5, "unit": "units"}), GOLD)[1]
    assert check_tool_call(call(arguments={"base": 10, "height": 5}), GOLD)[1]


def test_tool_call_wrong_function_or_arguments() -> None:
    assert check_tool_call(call(name="calc_volume"), GOLD) == (False, False)
    assert check_tool_call(call(arguments={"base": 10}), GOLD) == (True, False)  # missing
    assert check_tool_call(call(arguments={"base": 11, "height": 5}), GOLD) == (True, False)
    extra = {"base": 10, "height": 5, "colour": "red"}
    assert check_tool_call(call(arguments=extra), GOLD) == (True, False)
    assert check_tool_call(None, GOLD) == (False, False)


def test_tool_call_invalid_json_arguments_get_function_credit_only() -> None:
    assert check_tool_call(ToolCall("calc_area", None, "{oops"), GOLD) == (True, False)


def test_tool_call_value_rules_follow_bfcl() -> None:
    gold = {
        "name": "f",
        "arguments": {"n": [5], "city": ["New York"], "flag": [True], "xs": [[1, 2]]},
    }
    given = {"n": 5.0, "city": "new-york", "flag": True, "xs": [1, 2]}
    assert check_tool_call(ToolCall("f", given), gold)[1]
    assert not check_tool_call(ToolCall("f", {**given, "flag": 1}), gold)[1]  # bool is not int
    assert not check_tool_call(ToolCall("f", {**given, "xs": [2, 1]}), gold)[1]


def test_score_by_task() -> None:
    qa = Sample("q", "doc_qa", "qa", "?", "docs", {"answer": "Paris"})
    assert score(qa, LLMResponse(text="paris")).correct
    assert score(qa, LLMResponse(text="Paris, France")).f1 == pytest.approx(2 / 3)
    tool = Sample("t", "tool_selection", "tool_call", "?", "tools", GOLD)
    marks = score(tool, LLMResponse(text="", tool_calls=(call(),)))
    assert marks.correct and marks.function_correct
    chat = Sample("c", "mixed_intent", "chitchat", "hi", "chitchat", {})
    assert score(chat, LLMResponse(text="Hello!")).correct
    assert not score(chat, LLMResponse(text="", tool_calls=(call(),))).correct


def test_evidence_included_checks_text_and_tools() -> None:
    sample = Sample(
        "s", "x", "qa", "?", "docs", {}, evidence_text=("needle",), evidence_tools=("t1",)
    )
    messages = [{"role": "user", "content": "a needle here"}]
    tools = [{"type": "function", "function": {"name": "t1"}}]
    assert evidence_included(sample, messages, tools)
    assert not evidence_included(sample, messages, [])
    assert not evidence_included(sample, [{"role": "user", "content": "nothing"}], tools)
