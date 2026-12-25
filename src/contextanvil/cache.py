"""Cache interface and backends: results that are slow or cost money are computed once.

* ``LRUCache``: in memory. Fast, and gone when the program ends.
* ``DiskCache`` (extra ``llm``): a folder on this computer.
* ``RedisCache`` (needs the ``redis`` package): a server that several machines can share.
* ``TieredCache``: memory in front of one of the other two. A build never fails, and never
  waits long, because its cache is broken.

A cached value must be JSON data (text, numbers, lists, dicts), so that every backend can keep
it, and must never be ``None``, which means "not found". The key must name everything the value
depends on, the model included.
"""

from __future__ import annotations

import importlib
import json
import os
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any, Protocol, TypeVar, runtime_checkable

from contextanvil.config import CacheConfig
from contextanvil.errors import ConfigError, MissingExtraError

T = TypeVar("T")


class Cache(Protocol):
    """A namespaced key-value cache."""

    def get(self, namespace: str, key: str) -> Any | None:
        """Return the cached value, or ``None`` on a miss."""
        ...

    def set(self, namespace: str, key: str, value: Any) -> None:
        """Store ``value`` under ``(namespace, key)``."""
        ...


@runtime_checkable
class BatchCache(Protocol):
    """A cache that is faster when it is asked for many keys at once."""

    def get_many(self, namespace: str, keys: Iterable[str]) -> dict[str, Any]: ...

    def set_many(self, namespace: str, values: Mapping[str, Any]) -> None: ...


def get_many(cache: Cache, namespace: str, keys: Iterable[str]) -> dict[str, Any]:
    """The values that ``cache`` has, by key. Works with any cache."""
    if isinstance(cache, BatchCache):
        return cache.get_many(namespace, keys)
    found = {key: cache.get(namespace, key) for key in keys}
    return {key: value for key, value in found.items() if value is not None}


def set_many(cache: Cache, namespace: str, values: Mapping[str, Any]) -> None:
    """Store several values. Works with any cache."""
    if isinstance(cache, BatchCache):
        cache.set_many(namespace, values)
        return
    for key, value in values.items():
        cache.set(namespace, key, value)


class LRUCache:
    """Thread-safe in-memory LRU cache with a fixed number of entries.

    Example:
        >>> cache = LRUCache(maxsize=2)
        >>> cache.set("tokens", "abc", 3)
        >>> cache.get("tokens", "abc")
        3
    """

    def __init__(self, maxsize: int = 100_000) -> None:
        if maxsize <= 0:
            raise ValueError("maxsize must be positive")
        self.maxsize = maxsize
        self._data: OrderedDict[tuple[str, str], Any] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, namespace: str, key: str) -> Any | None:
        with self._lock:
            full_key = (namespace, key)
            if full_key not in self._data:
                # Cache Miss
                return None
            # Cache Hit
            self._data.move_to_end(full_key)
            return self._data[full_key]

    def set(self, namespace: str, key: str, value: Any) -> None:
        with self._lock:
            full_key = (namespace, key)
            self._data[full_key] = value
            self._data.move_to_end(full_key)
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)

    def clear(self) -> None:
        """Remove every entry."""
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        return len(self._data)


def default_cache_dir() -> Path:
    """``$XDG_CACHE_HOME/contextanvil``, or ``~/.cache/contextanvil`` if that is not set."""
    base = os.environ.get("XDG_CACHE_HOME")
    return (Path(base) if base else Path.home() / ".cache") / "contextanvil"


class DiskCache:
    """Values that can be written as JSON, kept in a folder between runs (extra: ``llm``).

    JSON rather than diskcache's default, pickle: reading a pickle file that someone else has
    changed can run their code. diskcache removes old entries once the folder reaches 1 GB.
    """

    def __init__(self, directory: str | Path | None = None) -> None:
        try:
            diskcache: Any = importlib.import_module("diskcache")
        except ImportError as exc:
            raise MissingExtraError("llm", "The disk cache") from exc
        folder = Path(directory) if directory is not None else default_cache_dir()
        self._store: Any = diskcache.Cache(str(folder), disk=diskcache.JSONDisk)

    def get(self, namespace: str, key: str) -> Any | None:
        return self._store.get(f"{namespace}:{key}")

    def set(self, namespace: str, key: str, value: Any) -> None:
        self._store.set(f"{namespace}:{key}", value)

    def get_many(self, namespace: str, keys: Iterable[str]) -> dict[str, Any]:
        found = {key: self.get(namespace, key) for key in keys}
        return {key: value for key, value in found.items() if value is not None}

    def set_many(self, namespace: str, values: Mapping[str, Any]) -> None:
        with self._store.transact():  # one write to the disk instead of one per value
            for key, value in values.items():
                self.set(namespace, key, value)

    def close(self) -> None:
        self._store.close()


class RedisCache:
    """Values kept in a Redis server, so several machines can share them.

    ``client`` is a ``redis.Redis`` object; :meth:`from_url` creates one. Entries expire after
    ``ttl_s`` seconds, so the server does not fill up with texts nobody uses any more.
    """

    def __init__(self, client: Any, *, ttl_s: int = 30 * 86_400, prefix: str = "contextanvil"):
        if ttl_s <= 0:
            raise ValueError("ttl_s must be positive")
        self._client = client
        self._ttl_s = ttl_s
        self._prefix = prefix

    @classmethod
    def from_url(cls, url: str, *, ttl_s: int = 30 * 86_400, timeout_s: float = 0.5) -> RedisCache:
        """Connect to ``redis://...``. The connection is opened on first use."""
        try:
            redis: Any = importlib.import_module("redis")
        except ImportError as exc:
            raise ConfigError(
                "the Redis cache needs the 'redis' package: pip install redis"
            ) from exc
        client: Any = redis.Redis.from_url(
            url, socket_timeout=timeout_s, socket_connect_timeout=timeout_s
        )
        return cls(client, ttl_s=ttl_s)

    def _name(self, namespace: str, key: str) -> str:
        return f"{self._prefix}:{namespace}:{key}"

    @staticmethod
    def _decode(raw: Any) -> Any | None:
        try:
            return None if raw is None else json.loads(raw)
        except ValueError:  # written by something else: treat it as not found
            return None

    def get(self, namespace: str, key: str) -> Any | None:
        return self._decode(self._client.get(self._name(namespace, key)))

    def set(self, namespace: str, key: str, value: Any) -> None:
        self.set_many(namespace, {key: value})

    def get_many(self, namespace: str, keys: Iterable[str]) -> dict[str, Any]:
        wanted = list(keys)
        if not wanted:
            return {}
        raw: Any = self._client.mget([self._name(namespace, key) for key in wanted])
        found = {key: self._decode(value) for key, value in zip(wanted, raw, strict=True)}
        return {key: value for key, value in found.items() if value is not None}

    def set_many(self, namespace: str, values: Mapping[str, Any]) -> None:
        if not values:
            return
        pipeline: Any = self._client.pipeline(transaction=False)  # one round trip for all
        for key, value in values.items():
            text = json.dumps(value, ensure_ascii=False)
            pipeline.set(self._name(namespace, key), text, ex=self._ttl_s)
        pipeline.execute()


MEMORY_ENTRIES = 20_000
"""Entries in memory. 20,000 vectors of 384 numbers take about 80 MB."""


class TieredCache:
    """Looks in memory first, then in a slower ``store`` that outlives the program.

    If the store raises (server down, disk full), the value counts as not found, and the store
    is left alone for ``retry_after_s`` seconds, so that not every build waits for it.
    ``problem`` then says what went wrong; the assembler adds it to the report's warnings.

    Example:
        >>> store = LRUCache()  # stands in for a disk or a server
        >>> TieredCache(store).set("n", "k", "value")
        >>> TieredCache(store).get("n", "k")  # a new program: not in memory, but in the store
        'value'
    """

    def __init__(
        self, store: Cache, memory: LRUCache | None = None, *, retry_after_s: float = 30.0
    ) -> None:
        self.store = store
        self.memory = memory if memory is not None else LRUCache(MEMORY_ENTRIES)
        self.problem: str | None = None
        self._retry_after_s = retry_after_s
        self._paused_until = 0.0

    def _try(self, work: Callable[[], T], otherwise: T) -> T:
        if self.problem is not None and time.monotonic() < self._paused_until:
            return otherwise
        try:
            result = work()
        except Exception as exc:
            self._paused_until = time.monotonic() + self._retry_after_s
            self.problem = (
                f"{type(self.store).__name__} failed ({type(exc).__name__}: {exc}); "
                "results are kept in memory only."
            )
            return otherwise
        self.problem = None
        return result

    def get(self, namespace: str, key: str) -> Any | None:
        value = self.memory.get(namespace, key)
        if value is None:
            value = self._try(lambda: self.store.get(namespace, key), None)
            if value is not None:
                self.memory.set(namespace, key, value)
        return value

    def set(self, namespace: str, key: str, value: Any) -> None:
        self.set_many(namespace, {key: value})

    def get_many(self, namespace: str, keys: Iterable[str]) -> dict[str, Any]:
        wanted = list(keys)
        found = get_many(self.memory, namespace, wanted)
        missing = [key for key in wanted if key not in found]
        if missing:
            nothing: dict[str, Any] = {}
            stored = self._try(lambda: get_many(self.store, namespace, missing), nothing)
            set_many(self.memory, namespace, stored)
            found.update(stored)
        return found

    def set_many(self, namespace: str, values: Mapping[str, Any]) -> None:
        set_many(self.memory, namespace, values)
        self._try(lambda: set_many(self.store, namespace, values), None)


_MEMORY = LRUCache(MEMORY_ENTRIES)
"""The default cache, shared by every assembler in the program."""


def protected(cache: Cache) -> LRUCache | TieredCache:
    """``cache`` itself if it cannot fail, else with memory in front and failures handled."""
    return cache if isinstance(cache, LRUCache | TieredCache) else TieredCache(cache)


def build_cache(config: CacheConfig) -> LRUCache | TieredCache:
    """The cache chosen by the ``cache:`` settings.

    Raises:
        MissingExtraError: ``disk`` without the ``llm`` extra.
        ConfigError: the folder cannot be used, the ``redis`` package is missing, or the
            environment variable with the server's address is not set.
    """
    if config.backend == "memory":
        return _MEMORY
    if config.backend == "disk":
        return TieredCache(open_disk_cache(config.dir))
    url = os.environ.get(config.redis_url_env)
    if not url:
        raise ConfigError(
            f"cache.backend is 'redis', but the environment variable {config.redis_url_env} "
            "with its address is not set"
        )
    return TieredCache(RedisCache.from_url(url, ttl_s=int(config.redis_ttl_days * 86_400)))


def open_disk_cache(directory: str | None) -> DiskCache:
    """A :class:`DiskCache`, or a :class:`ConfigError` if its folder cannot be used."""
    try:
        return DiskCache(directory)
    except MissingExtraError:
        raise
    except Exception as exc:
        folder = directory if directory is not None else default_cache_dir()
        raise ConfigError(
            f"cannot use the cache folder {folder} ({type(exc).__name__}: {exc})"
        ) from exc
