"""The answer model: a real one through LiteLLM, or a fake one for offline runs.

Both take an :class:`LLMRequest` and return an :class:`LLMResponse`. The fake model reads the
sample's answer key, so its numbers only show whether the needed context reached the prompt;
they are never published as results (see ``benchmarks/README.md``).
"""

from __future__ import annotations

import hashlib
import importlib
import json
import time
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from benchmarks.scoring import evidence_included
from benchmarks.suites.base import Sample

FAKE_MODEL = "fake-llm"


@dataclass(frozen=True)
class LLMRequest:
    """One chat completion call. ``temperature=None`` sends no temperature."""

    model: str
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]]
    max_tokens: int
    temperature: float | None
    seed: int

    def cache_key(self) -> str:
        """SHA-256 of everything that can change the reply, as canonical JSON.

        Example:
            >>> r = LLMRequest("m", [{"role": "user", "content": "hi"}], [], 10, 0.0, 1)
            >>> r.cache_key() == LLMRequest("m", [{"content": "hi", "role": "user"}], [], 10,
            ...                             0.0, 1).cache_key()
            True
        """
        payload = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ToolCall:
    """A tool call in a reply. ``arguments`` is ``None`` if the model sent invalid JSON."""

    name: str
    arguments: dict[str, Any] | None
    raw_arguments: str = ""


@dataclass(frozen=True)
class LLMResponse:
    """A reply and what it cost. Token counts and cost are ``None`` if the API gave none."""

    text: str
    tool_calls: tuple[ToolCall, ...] = ()
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost_usd: float | None = None
    latency_ms: float = 0.0
    cached: bool = False
    meta: Mapping[str, Any] = field(default_factory=dict[str, Any])

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> LLMResponse:
        calls = tuple(ToolCall(**c) for c in data.get("tool_calls", ()))
        return cls(**{**data, "tool_calls": calls})


class LLM(Protocol):
    """Anything that answers a request. ``sample`` is only read by the fake model."""

    def complete(self, request: LLMRequest, sample: Sample) -> LLMResponse: ...


def _first_value(acceptable: list[Any]) -> Any:
    """The first acceptable value that is not ``""`` (BFCL's marker for "may be omitted")."""
    for value in acceptable:
        if value != "":
            return value
    return None


class FakeLLM:
    """A deterministic stand-in that answers correctly exactly when the evidence is present.

    It never uses the network and costs nothing. A missing piece of evidence gives a wrong
    reply ("I don't know", or no tool call), like a model that cannot see the needed context.

    Example:
        >>> s = Sample("q1", "doc_qa", "qa", "Capital?", "docs", {"answer": "Paris"},
        ...            evidence_text=("Paris is the capital",))
        >>> msgs = [{"role": "user", "content": "Paris is the capital of France. Capital?"}]
        >>> FakeLLM().complete(LLMRequest(FAKE_MODEL, msgs, [], 10, 0.0, 0), s).text
        'Paris'
        >>> FakeLLM().complete(LLMRequest(FAKE_MODEL, msgs[:0], [], 10, 0.0, 0), s).text
        "I don't know."
    """

    def complete(self, request: LLMRequest, sample: Sample) -> LLMResponse:
        found = evidence_included(sample, request.messages, request.tools)
        if sample.task == "chitchat":
            return LLMResponse(text="Happy to help!", completion_tokens=4)
        if sample.task == "tool_call":
            if not found:
                return LLMResponse(text="I can't do that.", completion_tokens=5)
            arguments = {
                name: value
                for name, acceptable in sample.gold["arguments"].items()
                if (value := _first_value(acceptable)) is not None
            }
            call = ToolCall(sample.gold["name"], arguments, json.dumps(arguments))
            return LLMResponse(text="", tool_calls=(call,), completion_tokens=10)
        if not found:
            return LLMResponse(text="I don't know.", completion_tokens=4)
        answer = str(sample.gold["answer"])
        return LLMResponse(text=answer, completion_tokens=max(1, len(answer.split())))


def _as_int(value: Any) -> int | None:
    return value if isinstance(value, int) else None


class LiteLLMBackend:
    """Calls a real model through LiteLLM (bench dependency group). Costs money."""

    def __init__(self, num_retries: int = 3, timeout_s: float = 120.0) -> None:
        self._litellm: Any = importlib.import_module("litellm")
        self.num_retries = num_retries
        self.timeout_s = timeout_s

    def complete(self, request: LLMRequest, sample: Sample) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": request.model,
            "messages": request.messages,
            "max_tokens": request.max_tokens,
            "seed": request.seed,
            "num_retries": self.num_retries,
            "timeout": self.timeout_s,
            "drop_params": True,  # e.g. providers without `seed` get the call without it
        }
        if request.tools:
            kwargs["tools"] = request.tools
        if request.temperature is not None:
            kwargs["temperature"] = request.temperature

        start = time.perf_counter()
        response: Any = self._litellm.completion(**kwargs)
        latency_ms = (time.perf_counter() - start) * 1000

        message: Any = response.choices[0].message
        calls: list[ToolCall] = []
        for tool_call in message.tool_calls or []:
            raw = tool_call.function.arguments or ""
            try:
                parsed = json.loads(raw) if raw else {}
                arguments = parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                arguments = None
            calls.append(ToolCall(tool_call.function.name or "", arguments, raw))

        usage: Any = getattr(response, "usage", None)
        try:
            cost: float | None = float(self._litellm.completion_cost(completion_response=response))
        except Exception:  # unknown price: record no cost rather than fail the run
            cost = None
        return LLMResponse(
            text=message.content or "",
            tool_calls=tuple(calls),
            prompt_tokens=_as_int(getattr(usage, "prompt_tokens", None)),
            completion_tokens=_as_int(getattr(usage, "completion_tokens", None)),
            cost_usd=cost,
            latency_ms=latency_ms,
            meta={"finish_reason": getattr(response.choices[0], "finish_reason", None)},
        )
