"""Data structures shared by the allocators.

The allocator does not see items or text, only *units*: one per item, or one per group of
items that must share a decision. Each unit has a few *options* (its variants), each with a
token cost and a utility. The allocator picks exactly one option per unit.

These are plain frozen dataclasses rather than Pydantic models because the allocator is on
the hot path and must handle hundreds of units in a few milliseconds.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from contextanvil.types import Section, VariantKind


@dataclass(frozen=True, slots=True)
class AllocOption:
    """One way to include a unit: its variant kind, token cost and utility."""

    kind: VariantKind
    tokens: int
    utility: float


@dataclass(frozen=True, slots=True)
class AllocUnit:
    """Something the allocator makes one decision about (an item or a group of items).

    ``score`` is used for tie-breaking and explanations. Pinned units must not offer a
    ``DROPPED`` option.
    """

    id: str
    section: Section
    score: float
    pinned: bool
    options: tuple[AllocOption, ...]

    def __post_init__(self) -> None:
        if not self.options:
            raise ValueError(f"unit {self.id!r} has no options")
        if self.pinned and any(o.kind is VariantKind.DROPPED for o in self.options):
            raise ValueError(f"pinned unit {self.id!r} must not offer a DROPPED option")


@dataclass(frozen=True)
class Allocation:
    """The allocator's result. ``choices[i]`` is the option index chosen for unit ``i``."""

    choices: tuple[int, ...]
    reasons: tuple[str, ...]
    tokens: int
    utility: float
    section_tokens: Mapping[Section, int] = field(default_factory=dict[Section, int])
    warnings: tuple[str, ...] = ()
