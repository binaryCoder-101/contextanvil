"""Tokenizer protocol, overhead constants and caching wrapper.

Overhead constants
------------------
Chat APIs add hidden tokens around each message and each tool definition. These are kept
in one place so every count in the library uses the same numbers.

* ``TOKENS_PER_MESSAGE`` (3): role and separator tokens around every chat message, as
  documented in OpenAI's token-counting cookbook for current chat models.
* ``TOKENS_PER_NAME`` (1): extra cost when a message carries a ``name`` field.
* ``REPLY_PRIMING`` (3): tokens the API adds to prime the assistant reply. Counted once per
  prompt, as part of the allocator's fixed overhead.
* ``TOKENS_PER_TOOL`` (8): wrapper cost per tool definition. Tools are counted as their
  compact JSON plus this constant. Providers render tools in their own internal format,
  which is usually shorter than JSON, so this errs on the side of over-counting.
"""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any, Protocol, runtime_checkable

from contextanvil.cache import Cache, LRUCache
from contextanvil.types import canonical_json

TOKENS_PER_MESSAGE = 3
TOKENS_PER_NAME = 1
REPLY_PRIMING = 3
TOKENS_PER_TOOL = 8


@runtime_checkable
class Tokenizer(Protocol):
    """Counts tokens for text, chat messages and tool schemas."""

    @property
    def name(self) -> str:
        """Stable identifier, e.g. ``tiktoken:o200k_base``. Used in cache keys."""
        ...

    @property
    def exact(self) -> bool:
        """True if counts come from the model's real tokenizer rather than an estimate."""
        ...

    @property
    def warnings(self) -> tuple[str, ...]:
        """Problems found while choosing this tokenizer, for the report."""
        ...

    def count_text(self, text: str) -> int:
        """Tokens in ``text``, with no overhead."""
        ...

    def count_message(self, message: Mapping[str, Any]) -> int:
        """Tokens for one OpenAI-format chat message, including per-message overhead."""
        ...

    def count_tool(self, tool: Mapping[str, Any]) -> int:
        """Tokens for one OpenAI-format tool schema, including per-tool overhead."""
        ...


class BaseTokenizer(ABC):
    """Implements message and tool counting on top of a single ``count_text`` method."""

    def __init__(self, *, warnings: tuple[str, ...] = ()) -> None:
        self._warnings = warnings

    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    def exact(self) -> bool:
        return True

    @property
    def warnings(self) -> tuple[str, ...]:
        return self._warnings

    @abstractmethod
    def count_text(self, text: str) -> int: ...

    def count_message(self, message: Mapping[str, Any]) -> int:
        total = TOKENS_PER_MESSAGE
        for key in sorted(message):
            value = message[key]
            if value is None:
                continue
            total += self.count_text(value if isinstance(value, str) else canonical_json(value))
            if key == "name":
                total += TOKENS_PER_NAME
        return total

    def count_tool(self, tool: Mapping[str, Any]) -> int:
        return TOKENS_PER_TOOL + self.count_text(canonical_json(dict(tool)))


def _digest(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


_DEFAULT_CACHE = LRUCache(maxsize=200_000)


class CachedTokenizer:
    """Wraps a tokenizer and caches every count by ``(tokenizer name, sha1(content))``.

    Example:
        >>> from contextanvil.tokenizers.heuristic import HeuristicTokenizer
        >>> tok = CachedTokenizer(HeuristicTokenizer())
        >>> tok.count_text("hello world")
        4
    """

    def __init__(self, inner: Tokenizer, cache: Cache | None = None) -> None:
        self.inner = inner
        self._cache: Cache = cache if cache is not None else _DEFAULT_CACHE

    @property
    def name(self) -> str:
        return self.inner.name

    @property
    def exact(self) -> bool:
        return self.inner.exact

    @property
    def warnings(self) -> tuple[str, ...]:
        return self.inner.warnings

    def _cached(self, kind: str, payload: str, compute: Any) -> int:
        namespace = f"tokens:{self.inner.name}:{kind}"
        key = _digest(payload)
        hit = self._cache.get(namespace, key)
        if isinstance(hit, int):
            return hit
        value: int = compute()
        self._cache.set(namespace, key, value)
        return value

    def count_text(self, text: str) -> int:
        return self._cached("text", text, lambda: self.inner.count_text(text))

    def count_message(self, message: Mapping[str, Any]) -> int:
        payload = canonical_json(dict(message))
        return self._cached("message", payload, lambda: self.inner.count_message(message))

    def count_tool(self, tool: Mapping[str, Any]) -> int:
        payload = canonical_json(dict(tool))
        return self._cached("tool", payload, lambda: self.inner.count_tool(tool))
