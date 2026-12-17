"""Router protocol, RouteDecision and Inventory, plus the default NoopRouter.

A router looks at the query and at *how much* context there is (never at the context itself)
and picks a profile: which sections this request needs and how much of the budget to use. It
runs before scoring, so a "hello" never pays for ranking 50 documents.
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from contextanvil.budget import SectionLimit
from contextanvil.config import DEFAULT_PROFILE, ProfileConfig
from contextanvil.types import Section


class RouteDecision(BaseModel):
    """The profile chosen for one request, and what it changes.

    Example:
        >>> d = RouteDecision(profile="chitchat", budget_scale=0.25,
        ...                   sections_enabled={"tools": False}, reason="greeting")
        >>> d.is_enabled(Section.TOOLS), d.is_enabled(Section.DOCS)
        (False, True)
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    profile: str
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    sections_enabled: dict[Section, bool] = Field(default_factory=dict[Section, bool])
    section_limits: dict[Section, SectionLimit] = Field(default_factory=dict[Section, SectionLimit])
    budget_scale: float = Field(default=1.0, gt=0.0, le=1.0)
    model_hint: str | None = None
    reason: str = ""

    def is_enabled(self, section: Section) -> bool:
        """Whether ``section`` may be used. Sections that are not mentioned are enabled."""
        return self.sections_enabled.get(section, True)

    @classmethod
    def from_profile(
        cls, name: str, profile: ProfileConfig | None, *, confidence: float, reason: str
    ) -> RouteDecision:
        """The decision that applies a configured profile (``None``: no overrides)."""
        profile = profile if profile is not None else ProfileConfig()
        return cls(
            profile=name,
            confidence=confidence,
            sections_enabled=profile.sections_enabled,
            section_limits=profile.section_limits,
            budget_scale=profile.budget_scale,
            model_hint=profile.model_hint,
            reason=reason,
        )


def default_decision(reason: str) -> RouteDecision:
    """The ``default`` profile: no overrides."""
    return RouteDecision(profile=DEFAULT_PROFILE, reason=reason)


class SectionInventory(BaseModel):
    """How much context one section holds before anything is selected."""

    model_config = ConfigDict(frozen=True)

    items: int = 0
    tokens: int = 0


class Inventory(BaseModel):
    """Item counts and token totals per section, plus the configured prompt budget."""

    model_config = ConfigDict(frozen=True)

    sections: dict[Section, SectionInventory]
    budget_available: int


class Router(Protocol):
    """Chooses a profile for one request."""

    def route(self, query: str, inventory: Inventory) -> RouteDecision: ...


class NoopRouter:
    """Always the default profile: routing is off."""

    def route(self, query: str, inventory: Inventory) -> RouteDecision:
        return default_decision("routing is off")
