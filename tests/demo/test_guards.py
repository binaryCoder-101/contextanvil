"""Limits on size, rate and money, and the live answers they protect."""

from __future__ import annotations

import asyncio
import io
import json
import logging
from typing import Any

import pytest
from demo.api import guards, live
from demo.api.guards import RateLimiter, SpendCap, client_address
from demo.api.live import LiteLLMModel, LivePrompt, Usage, answer_all, highest_cost
from demo.api.settings import Settings
from fastapi import HTTPException
from starlette.requests import Request

from tests.demo.helpers import (
    PRICES,
    SERVER_KEY,
    USER_KEY,
    FakeModel,
    FakeRedis,
    custom,
    events,
    long_chat,
    running,
)

pytestmark = pytest.mark.anyio

LIVE = {"custom": custom(), "budget": 500}
OWN_KEY = {"X-User-Api-Key": USER_KEY}


class AuthenticationError(Exception):
    """Has the name of the provider's error, and like the real one quotes part of the key."""


# --- size -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"docs": [{"id": str(i), "text": "x"} for i in range(201)]}, "custom.docs"),
        ({"tools": [{"function": {"name": f"t{i}"}} for i in range(301)]}, "custom.tools"),
        ({"history": [{"role": "user", "content": "x"}] * 201}, "custom.history"),
    ],
)
async def test_too_many_items(changes: dict[str, Any], field: str) -> None:
    async with running() as client:
        for path in ("/assemble", "/answers/live"):
            response = await client.post(path, json={"custom": custom(**changes), "budget": 500})
            assert response.status_code == 422
            assert response.json()["detail"].startswith(field)


async def test_too_many_tokens_and_bytes() -> None:
    async with running() as client:
        body = {"custom": custom(docs=[{"id": "a", "text": "word " * 50_000}]), "budget": 500}
        for path in ("/assemble", "/answers/live"):
            response = await client.post(path, json=body)
            assert response.status_code == 413
            assert "at most 50,000" in response.json()["detail"]
        assert (await client.post("/assemble", content=b"x" * 1_000_001)).status_code == 413


# --- rate -------------------------------------------------------------------------------------


async def test_custom_prompts_are_limited_but_scenarios_are_not() -> None:
    async with running() as client:
        body = {"custom": custom(), "budget": 500}
        codes = [(await client.post("/assemble", json=body)).status_code for _ in range(21)]
        assert codes == [200] * 20 + [429]
        refused = await client.post("/assemble", json=body)
        assert 0 < int(refused.headers["retry-after"]) <= 60
        assert "try again in" in refused.json()["detail"]
        ready = {"scenario_id": "long-chat", "budget": 1000}
        assert (await client.post("/assemble", json=ready)).status_code == 200


async def test_sweeps_of_own_input_have_a_limit_of_their_own() -> None:
    async with running() as client:
        body = {"custom": custom()}
        codes = [(await client.post("/assemble/sweep", json=body)).status_code for _ in range(6)]
        assert codes == [200] * 5 + [429]
        single = await client.post("/assemble", json={**body, "budget": 500})
        assert single.status_code == 200
        ready = await client.post("/assemble/sweep", json={"scenario_id": "long-chat"})
        assert ready.status_code == 200


async def test_live_answers_are_limited_even_with_an_own_key() -> None:
    async with running() as client:
        codes = [
            (await client.post("/answers/live", json=LIVE, headers=OWN_KEY)).status_code
            for _ in range(6)
        ]
    assert codes == [200] * 5 + [429]


async def test_visitors_behind_a_proxy_are_counted_separately() -> None:
    async with running({"trusted_proxies": 1}) as client:

        async def ask(forwarded: str) -> int:
            headers = {"X-Forwarded-For": forwarded}
            return (await client.post("/answers/live", json=LIVE, headers=headers)).status_code

        # The visitor writes a new address each time; the proxy adds the real one at the end.
        assert [await ask(f"10.0.0.{i}, 7.7.7.7") for i in range(6)] == [200] * 5 + [429]
        assert await ask("8.8.8.8") == 200


@pytest.mark.parametrize(
    ("header", "proxies", "expected"),
    [
        ("1.1.1.1", 0, "9.9.9.9"),  # nobody should have sent the header, so it is a trick
        ("1.1.1.1, 2.2.2.2", 1, "2.2.2.2"),
        ("1.1.1.1, 2.2.2.2", 2, "1.1.1.1"),
        ("1.1.1.1", 2, "9.9.9.9"),
        (None, 1, "9.9.9.9"),
        ("2001:db8:1:2:3:4:5:6", 1, "2001:db8:1:2::/64"),
        ("not an address", 1, "not an address"),
    ],
)
async def test_client_address(header: str | None, proxies: int, expected: str) -> None:
    headers = [] if header is None else [(b"x-forwarded-for", header.encode())]
    request = Request({"type": "http", "headers": headers, "client": ("9.9.9.9", 1)})
    assert client_address(request, proxies) == expected


async def test_the_limiter_forgets_visitors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(guards, "MAX_TRACKED_KEYS", 3)
    now = [0.0]
    limiter = RateLimiter(1, 60, clock=lambda: now[0])
    for key in "abcd":  # all recent: the oldest makes room
        limiter.wait_s(key)
    assert set(limiter._times) == {"b", "c", "d"}
    now[0] = 100.0
    limiter.wait_s("e")
    assert set(limiter._times) == {"e"}


# --- money ------------------------------------------------------------------------------------


async def test_live_answers_and_what_they_cost() -> None:
    model, redis = FakeModel(), FakeRedis()
    async with running(model=model, redis=redis) as client:
        response = await client.post("/answers/live", json=LIVE)
    assert response.headers["content-type"].startswith("text/event-stream")
    received = events(response)
    for name in ("full", "truncate", "contextanvil"):
        mine = [e for e in received if e["strategy"] == name]
        assert [e["delta"] for e in mine[:-1]] == ["Five ", "days."]
        assert mine[-1]["done"] is True
        assert (mine[-1]["prompt_tokens"], mine[-1]["cost_usd"]) == (100, pytest.approx(0.00012))
        assert mine[-1]["latency_ms"] >= 0
    assert len(received) == 9
    assert [key for _, _, key in model.calls] == [SERVER_KEY] * 3
    assert redis.spent == pytest.approx(3 * 0.00012)
    assert list(redis.expiry.values()) == [2 * 24 * 3600]


async def test_the_daily_limit_is_checked_before_the_model_is_asked() -> None:
    model, redis = FakeModel(), FakeRedis()
    async with running({"daily_spend_cap_usd": 0.001}, model=model, redis=redis) as client:
        response = await client.post("/answers/live", json=LIVE)
        assert response.status_code == 429
        assert "budget for today" in response.json()["detail"]
        assert (model.calls, redis.spent) == ([], 0.0)
        own = await client.post("/answers/live", json=LIVE, headers=OWN_KEY)
        assert own.status_code == 200
        assert [key for _, _, key in model.calls] == [USER_KEY] * 3
        assert redis.spent == 0.0


async def test_requests_that_arrive_together_cannot_pass_the_limit_together() -> None:
    redis = FakeRedis()
    cap = SpendCap(redis, 1.0, today=lambda: "2026-12-26")

    async def spend() -> bool:
        try:
            await cap.reserve(0.3)
        except HTTPException:
            return False
        return True

    assert sum(await asyncio.gather(*(spend() for _ in range(10)))) == 3
    assert redis.values == {"contextanvil-demo:spend:2026-12-26": pytest.approx(0.9)}


async def test_a_new_day_starts_at_zero() -> None:
    day = ["2026-12-26"]
    cap = SpendCap(FakeRedis(), 1.0, today=lambda: day[0])
    await cap.reserve(0.9)
    with pytest.raises(HTTPException):
        await cap.reserve(0.9)
    day[0] = "2026-12-27"
    await cap.reserve(0.9)


async def test_without_the_counter_nothing_is_spent() -> None:
    model, redis = FakeModel(), FakeRedis()
    redis.broken = True
    async with running(model=model, redis=redis) as client:
        response = await client.post("/answers/live", json=LIVE)
        assert response.status_code == 503
        assert "redis" not in response.text
        assert model.calls == []
        own = await client.post("/answers/live", json=LIVE, headers=OWN_KEY)
        assert own.status_code == 200


@pytest.mark.parametrize("problem", ["no key", "no price"])
async def test_without_key_or_price_visitors_need_their_own_key(problem: str) -> None:
    settings = {"server_key": None} if problem == "no key" else {}
    model = FakeModel(prices=PRICES if problem == "no key" else None)
    async with running(settings, model=model) as client:
        response = await client.post("/answers/live", json=LIVE)
        assert response.status_code == 503
        assert "API key of your own" in response.json()["detail"]
        assert (await client.post("/answers/live", json=LIVE, headers=OWN_KEY)).status_code == 200


async def test_an_error_does_not_reveal_the_key(capsys: pytest.CaptureFixture[str]) -> None:
    redis = FakeRedis()
    model = FakeModel(error=AuthenticationError(f"Incorrect API key provided: {USER_KEY}"))
    async with running(model=model, redis=redis) as client:
        response = await client.post("/answers/live", json=LIVE, headers=OWN_KEY)
        errors = [e for e in events(response) if "error" in e]
        assert {e["error"] for e in errors} == {"The provider did not accept the API key."}
        await client.post("/answers/live", json=LIVE)
    printed = capsys.readouterr()
    assert USER_KEY not in response.text + printed.out + printed.err
    # What a failed call cost is unknown, so the highest price stays counted.
    assert redis.spent > 0.001


async def test_a_broken_log_does_not_reveal_the_key(capsys: pytest.CaptureFixture[str]) -> None:
    class Full(io.StringIO):
        def write(self, text: str) -> int:
            raise OSError("disk full")

    model = FakeModel(error=AuthenticationError(f"Incorrect API key provided: {USER_KEY}"))
    logger = logging.getLogger("contextanvil.demo")
    logger.handlers.clear()
    async with running(model=model) as client:
        [handler] = logger.handlers
        assert isinstance(handler, logging.StreamHandler)
        handler.setStream(Full())
        response = await client.post("/answers/live", json=LIVE, headers=OWN_KEY)
    logger.handlers.clear()
    assert response.status_code == 200
    assert USER_KEY not in capsys.readouterr().err


async def test_a_summary_of_your_own_chat_is_paid_for() -> None:
    body = {
        "custom": custom(history=long_chat()),
        "budget": 400,
        "toggles": {"history_summary": True},
    }
    model, redis = FakeModel(), FakeRedis()
    async with running(model=model, redis=redis) as client:
        result = (await client.post("/assemble", json=body)).json()
        assert "Ana bought a lamp." in json.dumps(result["messages"])
        assert (model.summaries, redis.spent) == (1, pytest.approx(0.00102))
        await client.post("/assemble", json=body)
        assert model.summaries == 2  # nothing of a visitor's chat is kept
        roomy = {**body, "budget": 20_000}
        await client.post("/assemble", json=roomy)
        assert (model.summaries, redis.spent) == (2, pytest.approx(0.00204))
        await client.post("/assemble", json=body, headers=OWN_KEY)
        assert (model.calls[-1][2], redis.spent) == (USER_KEY, pytest.approx(0.00204))


async def test_a_failed_summary_leaves_a_plain_prompt() -> None:
    body = {
        "custom": custom(history=long_chat()),
        "budget": 400,
        "toggles": {"history_summary": True},
    }
    model = FakeModel(error=AuthenticationError(f"bad key {USER_KEY}"))
    async with running(model=model) as client:
        response = await client.post("/assemble", json=body, headers=OWN_KEY)
    assert response.status_code == 200
    assert "did not accept the API key" in " ".join(response.json()["report"]["warnings"])
    assert USER_KEY not in response.text


# --- the model --------------------------------------------------------------------------------


def prompt(tools: int = 0) -> LivePrompt:
    return LivePrompt("full", [{"role": "user", "content": "hi"}], [{}] * tools, 10)


async def test_too_many_tools_for_the_model() -> None:
    model = FakeModel()
    received = [e async for e in answer_all(model, [prompt(tools=129)], "k")]
    assert [e.error for e in received] == ["This prompt has 129 tools; the model takes 128."]
    assert model.calls == []
    assert highest_cost(PRICES, [prompt(tools=129)]) == 0


async def test_the_model_is_stopped_when_the_visitor_leaves() -> None:
    stopped = asyncio.Event()

    class Endless(FakeModel):
        async def stream(self, messages: Any, tools: Any, api_key: str) -> Any:
            try:
                while True:
                    yield "more "
                    await asyncio.sleep(0)
            finally:
                stopped.set()

    stream = answer_all(Endless(), [prompt()], "k")
    assert (await anext(stream)).delta == "more "
    await stream.aclose()
    await asyncio.wait_for(stopped.wait(), 5)


async def test_the_real_client_with_a_pretend_reply() -> None:
    """``mock_response`` makes LiteLLM answer by itself, in its real format, without network."""
    model = LiteLLMModel("gpt-4o-mini", mock_response="Five days.")
    assert model.prices is not None
    messages = [{"role": "user", "content": "How long?"}]
    pieces = [p async for p in model.stream(messages, [], "k")]
    assert "".join(p for p in pieces if isinstance(p, str)) == "Five days."
    assert isinstance(pieces[-1], Usage) and pieces[-1].prompt_tokens > 0
    text, usage = model.complete(messages, 20, "k")
    assert (text, usage.completion_tokens > 0) == ("Five days.", True)


async def test_a_tool_call_arrives_in_pieces(monkeypatch: pytest.MonkeyPatch) -> None:
    """Real providers send the name first and then the arguments, a few characters at a time."""
    from litellm.types.utils import ModelResponseStream

    async def chunks() -> Any:
        for name, arguments in (("issue_refund", ""), (None, '{"order_id": '), (None, '"7781"}')):
            call = {"index": 0, "type": "function"}
            call["function"] = {"name": name, "arguments": arguments}
            yield ModelResponseStream(choices=[{"index": 0, "delta": {"tool_calls": [call]}}])
        usage = {"prompt_tokens": 50, "completion_tokens": 9, "total_tokens": 59}
        yield ModelResponseStream(choices=[], usage=usage)

    sent: dict[str, Any] = {}

    async def acompletion(**arguments: Any) -> Any:
        sent.update(arguments)
        return chunks()

    model = LiteLLMModel("gpt-4o-mini")
    monkeypatch.setattr(model._litellm, "acompletion", acompletion)
    pieces = [p async for p in model.stream([], [{"type": "function"}], "k")]
    assert pieces == ['issue_refund({"order_id": "7781"})', Usage(50, 9)]
    assert (sent["api_key"], sent["temperature"], sent["tools"]) == ("k", 0, [{"type": "function"}])


def test_errors_are_explained_by_their_kind() -> None:
    kinds = ("AuthenticationError", "RateLimitError", "Timeout", "BadRequestError")
    texts = [live.explain(type(kind, (Exception,), {})("secret")) for kind in kinds]
    assert len(set(texts)) == 4
    assert "secret" not in "".join(texts)


# --- settings ---------------------------------------------------------------------------------


def test_settings_hide_secrets_and_refuse_nonsense() -> None:
    env = {"OPENAI_API_KEY": SERVER_KEY, "UPSTASH_REDIS_REST_TOKEN": "token-1", "DEMO_MODEL": "x/y"}
    settings = Settings.from_env(env)
    assert SERVER_KEY not in repr(settings) and "token-1" not in repr(settings)
    assert (settings.tokenizer_model, settings.daily_spend_cap_usd) == ("y", 2.0)
    for wrong in (
        {"DAILY_SPEND_CAP_USD": "nan"},
        {"DAILY_SPEND_CAP_USD": "-1"},
        {"UPSTASH_REDIS_REST_URL": "your-url-here"},
    ):
        with pytest.raises(ValueError):
            Settings.from_env(wrong)
