"""Core data model: Item, Section, Variant, VariantKind."""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Content = str | dict[str, Any]
"""Item content: plain text, or a dict (tool schemas and structured chat messages)."""


class Section(StrEnum):
    """The category an item belongs to. Each section has its own scoring and budget limits."""

    SYSTEM = "system"
    HISTORY = "history"
    DOCS = "docs"
    TOOLS = "tools"
    QUERY = "query"


class VariantKind(StrEnum):
    """How an item is represented in the final prompt."""

    FULL = "full"
    COMPRESSED = "compressed"
    SUMMARIZED = "summarized"
    TRUNCATED = "truncated"
    MINIFIED = "minified"
    DROPPED = "dropped"


def canonical_json(value: Any) -> str:
    """Serialize ``value`` to JSON deterministically (sorted keys, no extra whitespace)."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def content_hash(content: Content) -> str:
    """Return the SHA-1 hex digest of ``content``. Dicts are hashed in canonical form."""
    text = content if isinstance(content, str) else canonical_json(content)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def auto_id(section: Section, content: Content) -> str:
    """The id an :class:`Item` gets when none is given: ``<section>-<12 hex digits>``."""
    return f"{section.value}-{content_hash(content)[:12]}"


class Item(BaseModel):
    """One candidate piece of context.

    If ``id`` is omitted, it is derived from the section and a hash of the content, so the
    same content always gets the same id.

    Example:
        >>> Item(section="docs", content="Refunds take 5 days.").id.startswith("docs-")
        True
    """

    model_config = ConfigDict(frozen=True)

    id: str = ""
    section: Section
    content: Content
    role: str | None = None
    pinned: bool = False
    group: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict[str, Any])

    @model_validator(mode="after")
    def _fill_id(self) -> Self:
        if not self.id:
            object.__setattr__(self, "id", auto_id(self.section, self.content))
        return self

    @property
    def has_auto_id(self) -> bool:
        """True if ``id`` was derived from the content rather than given explicitly."""
        return self.id == auto_id(self.section, self.content)


class Variant(BaseModel):
    """One way to represent an item, with its token cost and estimated usefulness."""

    model_config = ConfigDict(frozen=True)

    kind: VariantKind
    content: Content | None
    tokens: int = Field(ge=0)
    utility_factor: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _check_dropped(self) -> Self:
        if self.kind is VariantKind.DROPPED:
            if self.content is not None or self.tokens != 0 or self.utility_factor != 0.0:
                raise ValueError("a DROPPED variant must have content=None, tokens=0, utility 0")
        elif self.content is None:
            raise ValueError(f"a {self.kind.value} variant needs content")
        return self
