from __future__ import annotations

import pytest

from contextanvil.cache import LRUCache


def test_get_set_and_namespaces() -> None:
    cache = LRUCache(maxsize=10)
    cache.set("a", "k", 1)
    cache.set("b", "k", 2)
    assert cache.get("a", "k") == 1
    assert cache.get("b", "k") == 2
    assert cache.get("a", "missing") is None


def test_evicts_least_recently_used() -> None:
    cache = LRUCache(maxsize=2)
    cache.set("n", "a", 1)
    cache.set("n", "b", 2)
    assert cache.get("n", "a") == 1  # "a" is now most recent
    cache.set("n", "c", 3)
    assert cache.get("n", "b") is None
    assert cache.get("n", "a") == 1
    assert len(cache) == 2


def test_clear() -> None:
    cache = LRUCache()
    cache.set("n", "a", 1)
    cache.clear()
    assert len(cache) == 0


def test_rejects_non_positive_size() -> None:
    with pytest.raises(ValueError):
        LRUCache(maxsize=0)
