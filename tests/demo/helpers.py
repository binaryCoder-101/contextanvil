"""Stand-ins for everything the demo server normally reaches over the network."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from benchmarks.cost import Prices
from demo.api.live import Usage
from demo.api.main import create_app
from demo.api.settings import Settings

USER_KEY = "sk-visitor-secret-123456"
SERVER_KEY = "sk-server-secret-987654"
PRICES = Prices(input=1e-6, output=2e-6)


def pair_model(query: str, texts: Sequence[str]) -> list[float]:
    """Stands in for the reranker: likes texts that contain the word ``winner``."""
    return [4.0 if "winner" in text else -4.0 for text in texts]


class FakeModel:
    """Answers in two pieces and remembers who asked for what."""

    def __init__(self, error: Exception | None = None, prices: Prices | None = PRICES) -> None:
        self.error, self.prices = error, prices
        self.calls: list[tuple[list[dict[str, Any]], list[dict[str, Any]], str]] = []
        self.summaries = 0

    async def stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], api_key: str
    ) -> AsyncIterator[str | Usage]:
        self.calls.append((messages, tools, api_key))
        yield "Five "
        if self.error is not None:
            raise self.error
        yield "days."
        yield Usage(100, 10)

    def complete(
        self, messages: list[dict[str, Any]], max_tokens: int, api_key: str
    ) -> tuple[str, Usage]:
        self.summaries += 1
        self.calls.append((messages, [], api_key))
        if self.error is not None:
            raise self.error
        return "Ana bought a lamp.", Usage(1000, 10)


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, float] = {}
        self.expiry: dict[str, int] = {}
        self.broken = False

    async def incrbyfloat(self, key: str, increment: float) -> float:
        if self.broken:
            raise ConnectionError("https://user:password@redis.example is down")
        self.values[key] = self.values.get(key, 0.0) + increment
        return self.values[key]

    async def expire(self, key: str, seconds: int) -> bool:
        self.expiry[key] = seconds
        return True

    @property
    def spent(self) -> float:
        return round(sum(self.values.values()), 9)


@asynccontextmanager
async def running(
    settings: dict[str, Any] | None = None,
    *,
    reranker: Any = pair_model,
    model: FakeModel | None = None,
    redis: FakeRedis | None = None,
    **kwargs: Any,
) -> AsyncIterator[httpx.AsyncClient]:
    """A started server without network, and a client for it."""
    app = create_app(
        Settings.model_validate({"server_key": SERVER_KEY, **(settings or {})}),
        load_reranker=lambda: reranker,
        model=model or FakeModel(),
        redis=redis or FakeRedis(),
        **kwargs,
    )
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://demo") as client,
    ):
        yield client


def custom(**changes: Any) -> dict[str, Any]:
    """A small input of a visitor's own."""
    return {
        "system": "Be brief.",
        "history": [
            {"role": "user", "content": "Hi, I am Ana."},
            {"role": "assistant", "content": "Hello Ana!"},
        ],
        "docs": [{"id": "refunds", "text": "Refunds take 5 days."}],
        "tools": [{"type": "function", "function": {"name": "issue_refund"}}],
        "query": "How long do refunds take?",
        **changes,
    }


def long_chat(turns: int = 30) -> list[dict[str, str]]:
    """Too long for a small budget, so that a summary is worth it."""
    return [
        {"role": role, "content": f"Turn {t}: we talk about sofas, rugs and lamps for a while."}
        for t in range(turns)
        for role in ("user", "assistant")
    ]


def events(response: httpx.Response) -> list[dict[str, Any]]:
    """The data of each server-sent event."""
    lines = response.text.splitlines()
    return [json.loads(line[len("data: ") :]) for line in lines if line.startswith("data: ")]


REPO = Path(__file__).parents[2]
