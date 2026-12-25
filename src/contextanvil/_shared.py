"""Load each model once per program and share it.

An app may create many assemblers, for example one per budget. Loading takes seconds and a
model needs hundreds of megabytes, so assemblers that use the same model get the same object.
It stays in memory until the program ends.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any, TypeVar, cast

T = TypeVar("T")

_models: dict[tuple[str, str], Any] = {}
_locks: dict[tuple[str, str], threading.Lock] = {}
_registry_lock = threading.Lock()


def shared(kind: str, name: str, load: Callable[[], T]) -> T:
    """The model stored as ``(kind, name)``; ``load`` is called only if there is none yet.

    Two threads that ask for the same model at the same time wait for one load. A load that
    raises is not remembered, so the next call tries again.

    Example:
        >>> shared("example", "m", lambda: [1]) is shared("example", "m", lambda: [2])
        True
    """
    key = (kind, name)
    with _registry_lock:
        lock = _locks.setdefault(key, threading.Lock())
    with lock:
        if key not in _models:
            _models[key] = load()
        return cast(T, _models[key])


def forget_models() -> None:
    """Drop every shared model. For tests."""
    with _registry_lock:
        _models.clear()
