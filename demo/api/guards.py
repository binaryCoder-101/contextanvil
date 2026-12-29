"""What keeps the public demo from being misused: size, rate and spending limits.

They matter for a visitor's own input. Scenarios are cheap: their prompts are kept in memory and
their answers were computed in advance.
"""

from __future__ import annotations

import ipaddress
import logging
import math
import time
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol

from fastapi import HTTPException, Request

from demo.api.engine import Engine
from demo.api.schemas import PromptInput

logger = logging.getLogger("contextanvil.demo")

MAX_BODY_BYTES = 1_000_000
MAX_CUSTOM_TOKENS = 50_000
CUSTOM_PER_MINUTE = 20
LIVE_PER_HOUR = 5
CUSTOM_SWEEPS_PER_MINUTE = 5
"""A sweep builds the prompt 101 times: up to 4 seconds of work for the largest input allowed."""
SCENARIO_PER_MINUTE = 600
"""Generous, because a scenario is cheap. It only stops a flood."""
MAX_TRACKED_KEYS = 10_000


def check_tokens(engine: Engine, prompt: PromptInput) -> int:
    """The input's size in tokens. Refuses more than :data:`MAX_CUSTOM_TOKENS`."""
    tokens = engine.tokens_full(prompt)
    if tokens > MAX_CUSTOM_TOKENS:
        raise HTTPException(
            413, f"Your input has {tokens:,} tokens; the demo takes at most {MAX_CUSTOM_TOKENS:,}."
        )
    return tokens


def client_address(request: Request, trusted_proxies: int) -> str:
    """Whom to count a request for.

    Every proxy appends the address it was called from to ``X-Forwarded-For``. A visitor can
    send that header too, so only the entries added by our own proxies can be believed: the
    last ``trusted_proxies`` ones. An IPv6 user owns a whole /64 block, so the block is counted.
    """
    address = request.client.host if request.client else "unknown"
    if trusted_proxies:
        header = ",".join(request.headers.getlist("x-forwarded-for"))
        entries = [e.strip() for e in header.split(",") if e.strip()]
        if len(entries) >= trusted_proxies:
            address = entries[-trusted_proxies]
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if ip.version == 6:
        return str(ipaddress.ip_network((int(ip) >> 64 << 64, 64)))
    return address


class RateLimiter:
    """At most ``limit`` requests per key within any ``window_s`` seconds.

    It remembers the times of the last requests in memory, so it starts empty after a restart.

    Example:
        >>> now = [0.0]
        >>> limiter = RateLimiter(2, 60, clock=lambda: now[0])
        >>> [limiter.wait_s("a") for _ in range(3)], limiter.wait_s("b")
        ([0.0, 0.0, 60.0], 0.0)
        >>> now[0] = 61.0
        >>> limiter.wait_s("a")
        0.0
    """

    def __init__(
        self, limit: int, window_s: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.limit, self.window_s, self._clock = limit, window_s, clock
        self._times: dict[str, deque[float]] = {}

    def wait_s(self, key: str) -> float:
        """Count a request and return 0, or return how long to wait without counting it."""
        now = self._clock()
        if len(self._times) >= MAX_TRACKED_KEYS and key not in self._times:
            self._forget_old(now)
        times = self._times.setdefault(key, deque())
        while times and now - times[0] >= self.window_s:
            times.popleft()
        if len(times) >= self.limit:
            return self.window_s - (now - times[0])
        times.append(now)
        return 0.0

    def _forget_old(self, now: float) -> None:
        """Drop keys without a recent request; if all are recent, the one seen first."""
        for key in [k for k, t in self._times.items() if not t or now - t[-1] >= self.window_s]:
            del self._times[key]
        while len(self._times) >= MAX_TRACKED_KEYS:
            del self._times[next(iter(self._times))]

    def check(self, key: str) -> None:
        """Raise a 429 error if ``key`` is over the limit."""
        wait = self.wait_s(key)
        if wait > 0:
            seconds = math.ceil(wait)
            when = f"{seconds} seconds" if seconds < 120 else f"{math.ceil(seconds / 60)} minutes"
            raise HTTPException(
                429,
                f"Too many requests. Please try again in {when}.",
                headers={"Retry-After": str(seconds)},
            )


class Redis(Protocol):
    """The two commands the spending limit needs (``upstash_redis.asyncio.Redis`` has them)."""

    async def incrbyfloat(self, key: str, increment: float) -> float: ...

    async def expire(self, key: str, seconds: int) -> Any: ...


class MemoryRedis:
    """Stands in for Redis on a developer's computer. It forgets everything at a restart."""

    def __init__(self) -> None:
        self._values: dict[str, float] = {}

    async def incrbyfloat(self, key: str, increment: float) -> float:
        self._values[key] = self._values.get(key, 0.0) + increment
        return self._values[key]

    async def expire(self, key: str, seconds: int) -> Any:
        return True


class Reservation:
    """Money set aside for one request."""

    def __init__(self, cap: SpendCap, key: str, usd: float) -> None:
        self._cap, self._key, self.usd = cap, key, usd

    async def settle(self, actual_usd: float) -> None:
        """Replace the reserved amount by what the request really cost."""
        await self._cap.change(self._key, actual_usd - self.usd)


class SpendCap:
    """The most the server's own key may spend per day (UTC), over all visitors.

    The highest possible price is set aside *before* the model is called. Checking first and
    adding afterwards would let requests that arrive together all pass the check. If a request
    is broken off, the reserved amount stays counted: too much is safer than too little.
    """

    def __init__(
        self,
        redis: Redis,
        cap_usd: float,
        today: Callable[[], str] = lambda: datetime.now(UTC).date().isoformat(),
    ) -> None:
        self._redis, self.cap_usd, self._today = redis, cap_usd, today

    async def change(self, key: str, usd: float) -> float:
        try:
            total = await self._redis.incrbyfloat(key, usd)
            await self._redis.expire(key, 2 * 24 * 3600)
        except Exception as exc:
            # Without the counter nobody knows what was spent, so nothing more may be.
            logger.error("spending counter not reachable", extra={"error": type(exc).__name__})
            raise HTTPException(
                503, "Live answers are not available right now. Please try again later."
            ) from None
        return float(total)

    async def reserve(self, usd: float) -> Reservation:
        """Set ``usd`` aside, or raise a 429 error if that would go over the cap."""
        key = f"contextanvil-demo:spend:{self._today()}"
        if await self.change(key, usd) > self.cap_usd:
            await self.change(key, -usd)
            raise HTTPException(
                429,
                "The demo has used up its budget for today. Please come back tomorrow, or use "
                "your own API key.",
            )
        return Reservation(self, key, usd)
