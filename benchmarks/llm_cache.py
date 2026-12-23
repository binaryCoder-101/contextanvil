"""A disk cache for model replies, so a rerun of the same calls costs nothing (PLAN §7.1).

Keys are :meth:`LLMRequest.cache_key`: a SHA-256 of the model, messages, tools, temperature,
seed and ``max_tokens``. Values are the reply as JSON. ``diskcache`` (bench group) stores them
in SQLite, which is safe to use from several threads and processes at once.
"""

from __future__ import annotations

import importlib
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from benchmarks.llm import LLM, LLMRequest, LLMResponse
from benchmarks.suites.base import Sample


class LLMCache:
    """Replies stored on disk under their request's cache key."""

    def __init__(self, directory: str | Path) -> None:
        diskcache: Any = importlib.import_module("diskcache")
        self._store: Any = diskcache.Cache(str(directory))

    def get(self, key: str) -> LLMResponse | None:
        raw = self._store.get(key)
        return None if raw is None else LLMResponse.from_dict(json.loads(raw))

    def set(self, key: str, response: LLMResponse) -> None:
        self._store.set(key, json.dumps(response.to_dict(), sort_keys=True))

    def __contains__(self, key: str) -> bool:
        return key in self._store

    def close(self) -> None:
        self._store.close()


class CachedLLM:
    """Wraps a model: a request seen before is answered from the cache, marked ``cached``.

    A cached reply keeps the cost and latency of the original call, so the results describe
    the call, not the replay.
    """

    def __init__(self, inner: LLM, cache: LLMCache) -> None:
        self.inner = inner
        self.cache = cache

    def complete(self, request: LLMRequest, sample: Sample) -> LLMResponse:
        key = request.cache_key()
        hit = self.cache.get(key)
        if hit is not None:
            return replace(hit, cached=True)
        response = self.inner.complete(request, sample)
        self.cache.set(key, response)
        return response
