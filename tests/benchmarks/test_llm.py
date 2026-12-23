"""The answer models, the reply cache and the cost estimate. Nothing here uses the network."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from typing import Any

import pytest
from benchmarks.cost import Estimate, Prices, lookup_prices
from benchmarks.llm import FAKE_MODEL, FakeLLM, LiteLLMBackend, LLMRequest, LLMResponse, ToolCall
from benchmarks.suites.base import Sample

TOOL_SAMPLE = Sample(
    "t",
    "tool_selection",
    "tool_call",
    "Area of a 10 by 5 triangle?",
    "tools",
    {"name": "area", "arguments": {"base": [10], "height": [5], "unit": ["units", ""]}},
    evidence_tools=("area",),
)
AREA_TOOL = {"type": "function", "function": {"name": "area", "parameters": {}}}


def request(
    messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None
) -> LLMRequest:
    return LLMRequest(FAKE_MODEL, messages, tools or [], 64, 0.0, 0)


def test_fake_model_calls_the_tool_only_if_it_is_offered() -> None:
    hit = FakeLLM().complete(request([], [AREA_TOOL]), TOOL_SAMPLE)
    assert hit.tool_calls == (
        ToolCall(
            "area", {"base": 10, "height": 5, "unit": "units"}, hit.tool_calls[0].raw_arguments
        ),
    )
    assert FakeLLM().complete(request([]), TOOL_SAMPLE).tool_calls == ()


def test_fake_model_small_talk_never_calls_tools() -> None:
    chat = Sample("c", "mixed_intent", "chitchat", "hi", "chitchat", {})
    reply = FakeLLM().complete(request([], [AREA_TOOL]), chat)
    assert reply.text and not reply.tool_calls and reply.cost_usd is None


def test_cache_key_changes_with_anything_that_changes_the_reply() -> None:
    base = LLMRequest("m", [{"role": "user", "content": "hi"}], [], 64, 0.0, 0)
    variants = [
        LLMRequest("m2", base.messages, [], 64, 0.0, 0),
        LLMRequest("m", [{"role": "user", "content": "hi!"}], [], 64, 0.0, 0),
        LLMRequest("m", base.messages, [AREA_TOOL], 64, 0.0, 0),
        LLMRequest("m", base.messages, [], 65, 0.0, 0),
        LLMRequest("m", base.messages, [], 64, None, 0),
        LLMRequest("m", base.messages, [], 64, 0.0, 1),
    ]
    keys = {v.cache_key() for v in variants}
    assert len(keys) == len(variants) and base.cache_key() not in keys


def test_response_round_trips_through_a_dict() -> None:
    reply = LLMResponse("x", (ToolCall("f", {"a": 1}, '{"a": 1}'),), 10, 2, 0.5, 12.0)
    assert LLMResponse.from_dict(reply.to_dict()) == reply


class _Function:
    def __init__(self, name: str, arguments: str) -> None:
        self.name, self.arguments = name, arguments


def _fake_litellm(calls: list[dict[str, Any]], arguments: str) -> types.ModuleType:
    """A stand-in ``litellm`` module that records calls and returns one tool call."""

    def completion(**kwargs: Any) -> Any:
        calls.append(kwargs)
        tool_call = types.SimpleNamespace(function=_Function("area", arguments))
        message = types.SimpleNamespace(content=None, tool_calls=[tool_call])
        choice = types.SimpleNamespace(message=message, finish_reason="tool_calls")
        usage = types.SimpleNamespace(prompt_tokens=100, completion_tokens=7)
        return types.SimpleNamespace(choices=[choice], usage=usage)

    module = types.ModuleType("litellm")
    module.completion = completion  # type: ignore[attr-defined]
    module.completion_cost = lambda completion_response: 0.001  # type: ignore[attr-defined]
    return module


def test_litellm_backend_sends_the_request_and_parses_tool_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setitem(sys.modules, "litellm", _fake_litellm(calls, '{"base": 10}'))
    reply = LiteLLMBackend().complete(
        LLMRequest("gpt-4o-mini", [{"role": "user", "content": "q"}], [AREA_TOOL], 64, None, 3),
        TOOL_SAMPLE,
    )
    assert reply.tool_calls == (ToolCall("area", {"base": 10}, '{"base": 10}'),)
    assert (reply.prompt_tokens, reply.completion_tokens, reply.cost_usd) == (100, 7, 0.001)
    sent = calls[0]
    assert sent["tools"] == [AREA_TOOL] and sent["seed"] == 3 and sent["max_tokens"] == 64
    assert "temperature" not in sent  # None means: do not send it


def test_litellm_backend_keeps_invalid_tool_arguments_as_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "litellm", _fake_litellm([], "{not json"))
    reply = LiteLLMBackend().complete(request([]), TOOL_SAMPLE)
    assert (
        reply.tool_calls[0].arguments is None and reply.tool_calls[0].raw_arguments == "{not json"
    )


def test_cached_llm_answers_a_repeat_from_disk(tmp_path: Path) -> None:
    pytest.importorskip("diskcache")
    from benchmarks.llm_cache import CachedLLM, LLMCache

    class Counting:
        calls = 0

        def complete(self, request: LLMRequest, sample: Sample) -> LLMResponse:
            Counting.calls += 1
            return LLMResponse("answer", cost_usd=0.01, latency_ms=50.0)

    cache = LLMCache(tmp_path)
    llm = CachedLLM(Counting(), cache)
    first = llm.complete(request([{"role": "user", "content": "q"}]), TOOL_SAMPLE)
    second = llm.complete(request([{"role": "user", "content": "q"}]), TOOL_SAMPLE)
    cache.close()
    assert Counting.calls == 1
    assert not first.cached and second.cached
    assert second.cost_usd == 0.01 and second.text == "answer"  # the original call's cost
    reopened = LLMCache(tmp_path)  # it survives a restart
    assert request([{"role": "user", "content": "q"}]).cache_key() in reopened
    reopened.close()


def test_estimate_is_a_range_over_new_calls_only() -> None:
    estimate = Estimate(10, 4, 6000, 100, Prices(1e-6, 2e-6))
    assert estimate.new_calls == 6
    assert estimate.low_usd == pytest.approx(0.006)
    assert estimate.high_usd == pytest.approx(0.006 + 6 * 100 * 2e-6)


def test_repeated_calls_are_not_new_calls() -> None:
    estimate = Estimate(10, 4, 6000, 100, Prices(1e-6, 2e-6), repeated_calls=3)
    assert estimate.new_calls == 3
    assert estimate.high_usd == pytest.approx(0.006 + 3 * 100 * 2e-6)


def test_estimate_with_unknown_prices_says_so() -> None:
    text = Estimate(1, 0, 10, 10, None).describe("mystery-model")
    assert "unknown" in text and "mystery-model" in text


def test_prices_for_an_unknown_model_are_none() -> None:
    assert lookup_prices("no-such-model-xyz") is None
