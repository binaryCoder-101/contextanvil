"""Cache interface and backends.

``LRUCache`` keeps token counts, embeddings and compressed texts in memory. ``DiskCache``
(extra ``llm``) keeps summaries between runs, because each one cost an LLM call. A Redis
backend arrives in Milestone 5.
"""

from __future__ import annotations

import importlib
import os
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Protocol

from contextanvil.errors import MissingExtraError


class Cache(Protocol):
    """A namespaced key-value cache."""

    def get(self, namespace: str, key: str) -> Any | None:
        """Return the cached value, or ``None`` on a miss."""
        ...

    def set(self, namespace: str, key: str, value: Any) -> None:
        """Store ``value`` under ``(namespace, key)``."""
        ...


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
    changed can run their code.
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

    def close(self) -> None:
        self._store.close()
