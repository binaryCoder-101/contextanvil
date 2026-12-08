"""Token budget models: Budget and SectionLimit."""

from __future__ import annotations

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from contextanvil.types import Section


class SectionLimit(BaseModel):
    """Minimum and maximum tokens for one section.

    ``min`` is met whenever feasible; ``max`` is never exceeded. ``max=None`` means no cap.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    min: int = Field(default=0, ge=0)
    max: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _check_order(self) -> Self:
        if self.max is not None and self.min > self.max:
            raise ValueError(f"min ({self.min}) is greater than max ({self.max})")
        return self


class Budget(BaseModel):
    """Token limits for one assembled prompt.

    Example:
        >>> b = Budget(total=8000, reserve_output=1000,
        ...            sections={"docs": SectionLimit(min=1000, max=5000)})
        >>> b.available
        7000
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    total: int = Field(gt=0, description="Maximum prompt tokens, including the output reserve.")
    reserve_output: int = Field(default=0, ge=0, description="Tokens kept free for the answer.")
    sections: dict[Section, SectionLimit] = Field(default_factory=dict[Section, SectionLimit])

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.reserve_output >= self.total:
            raise ValueError(
                f"reserve_output ({self.reserve_output}) must be less than total ({self.total})"
            )
        mins = sum(limit.min for limit in self.sections.values())
        if mins > self.available:
            raise ValueError(
                f"section minimums sum to {mins}, more than the {self.available} tokens available"
            )
        return self

    @property
    def available(self) -> int:
        """Tokens available for the prompt: ``total - reserve_output``."""
        return self.total - self.reserve_output

    def limit_for(self, section: Section) -> SectionLimit:
        """Return the limit for ``section``, or an unrestricted limit if none is set."""
        return self.sections.get(section, SectionLimit())
