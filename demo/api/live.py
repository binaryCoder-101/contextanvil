"""Ask a real model while the visitor watches: the only part of the demo that costs money.

A visitor can send a key of their own. It is passed on with that one request and appears in no
log and no error message. Providers repeat parts of a key in their error texts, so those texts
are never passed on either; only the kind of error is.
"""

from __future__ import annotations

import asyncio
import importlib
import logging
import time
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from benchmarks.cost import Prices, lookup_prices

from demo.api.schemas import LiveEvent, StrategyName
from demo.api.settings import MAX_ANSWER_TOKENS

logger = logging.getLogger("contextanvil.demo")

MAX_MODEL_TOOLS = 128
"""OpenAI refuses a request with more tools."""
TIMEOUT_S = 60.0


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int
    completion_tokens: int


class LiveModel(Protocol):
    """A model that can be asked. ``api_key`` pays for the call."""

    prices: Prices | None

    def stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], api_key: str
    ) -> AsyncIterator[str | Usage]:
        """Pieces of the answer, and at the end what was used."""
        ...

    def complete(
        self, messages: list[dict[str, Any]], max_tokens: int, api_key: str
    ) -> tuple[str, Usage]: ...


class LiteLLMModel:
    """The real thing. ``extra`` is added to every call (the tests use it for fake replies)."""

    def __init__(self, model: str, **extra: Any) -> None:
        self._litellm: Any = importlib.import_module("litellm")
        self._litellm.suppress_debug_info = True
        self._litellm.telemetry = False
        for name in ("LiteLLM", "LiteLLM Router", "LiteLLM Proxy"):
            logging.getLogger(name).setLevel(logging.CRITICAL)  # its errors quote the request
        self.model = model
        self.prices = lookup_prices(model)
        self._extra = extra

    def _arguments(
        self, messages: list[dict[str, Any]], max_tokens: int, api_key: str
    ) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0,
            "timeout": TIMEOUT_S,
            "num_retries": 0,
            "drop_params": True,
            "api_key": api_key,
            **self._extra,
        }

    async def stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], api_key: str
    ) -> AsyncIterator[str | Usage]:
        arguments = self._arguments(messages, MAX_ANSWER_TOKENS, api_key)
        if tools:
            arguments["tools"] = tools
        chunks: Any = await self._litellm.acompletion(
            **arguments, stream=True, stream_options={"include_usage": True}
        )
        calls: dict[int, list[str]] = {}  # a tool call arrives in pieces: name, then arguments
        used: Usage | None = None
        async for chunk in chunks:
            usage = getattr(chunk, "usage", None)
            if usage is not None:
                used = Usage(int(usage.prompt_tokens), int(usage.completion_tokens))
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta.content:
                yield str(delta.content)
            pieces: list[Any] = delta.tool_calls or []
            for call in pieces:
                parts = calls.setdefault(int(call.index or 0), ["", ""])
                parts[0] += call.function.name or ""
                parts[1] += call.function.arguments or ""
        for name, call_arguments in calls.values():
            yield f"{name}({call_arguments})"
        if used is None:
            raise RuntimeError("the provider did not say how many tokens were used")
        yield used

    def complete(
        self, messages: list[dict[str, Any]], max_tokens: int, api_key: str
    ) -> tuple[str, Usage]:
        reply: Any = self._litellm.completion(**self._arguments(messages, max_tokens, api_key))
        usage = Usage(int(reply.usage.prompt_tokens), int(reply.usage.completion_tokens))
        return str(reply.choices[0].message.content or ""), usage


def cost_usd(prices: Prices | None, usage: Usage) -> float | None:
    if prices is None:
        return None
    cost = usage.prompt_tokens * prices.input + usage.completion_tokens * prices.output
    return round(cost, 9)  # 0.00012 instead of 0.00011999999999999999


def explain(exc: Exception) -> str:
    """An error in our own words, by its type only."""
    kind = type(exc).__name__
    if kind in ("AuthenticationError", "PermissionDeniedError"):
        return "The provider did not accept the API key."
    if kind == "RateLimitError":
        return "The provider is busy, or the key has no credit left. Please try again later."
    if kind == "Timeout":
        return "The model took too long to answer."
    return "The model could not answer this prompt."


@dataclass(frozen=True)
class LivePrompt:
    """One strategy's prompt, ready to send."""

    strategy: StrategyName
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]]
    prompt_tokens: int

    @property
    def refused(self) -> bool:
        return len(self.tools) > MAX_MODEL_TOOLS


def highest_cost(prices: Prices, prompts: Sequence[LivePrompt]) -> float:
    """What the prompts cost if every answer has the maximum length."""
    return sum(
        p.prompt_tokens * prices.input + MAX_ANSWER_TOKENS * prices.output
        for p in prompts
        if not p.refused
    )


async def answer_all(
    model: LiveModel, prompts: Sequence[LivePrompt], api_key: str
) -> AsyncIterator[LiveEvent]:
    """Ask for all answers at the same time and pass the pieces on as they arrive."""
    queue: asyncio.Queue[LiveEvent | None] = asyncio.Queue()

    async def ask(prompt: LivePrompt) -> None:
        name = prompt.strategy
        if prompt.refused:
            text = f"This prompt has {len(prompt.tools)} tools; the model takes {MAX_MODEL_TOOLS}."
            queue.put_nowait(LiveEvent(strategy=name, error=text))
            return
        start = time.perf_counter()
        try:
            async for piece in model.stream(prompt.messages, prompt.tools, api_key):
                if isinstance(piece, str):
                    queue.put_nowait(LiveEvent(strategy=name, delta=piece))
                    continue
                queue.put_nowait(
                    LiveEvent(
                        strategy=name,
                        done=True,
                        prompt_tokens=piece.prompt_tokens,
                        cost_usd=cost_usd(model.prices, piece),
                        latency_ms=round((time.perf_counter() - start) * 1000, 1),
                    )
                )
        except Exception as exc:
            logger.warning("live answer failed", extra={"error": type(exc).__name__})
            queue.put_nowait(LiveEvent(strategy=name, error=explain(exc)))

    async def ask_all() -> None:
        try:
            await asyncio.gather(*(ask(p) for p in prompts))
        finally:
            queue.put_nowait(None)

    task = asyncio.create_task(ask_all())
    try:
        while (event := await queue.get()) is not None:
            yield event
    finally:
        task.cancel()  # the visitor left: stop paying for text nobody reads
