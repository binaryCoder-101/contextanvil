"""Cache interface and backends.

Milestone 1 provides the in-memory LRU backend used for token counts. Disk and Redis
backends arrive in Milestone 5.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Any, Protocol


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
