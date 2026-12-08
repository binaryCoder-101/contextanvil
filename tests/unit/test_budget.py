from __future__ import annotations

import pytest
from pydantic import ValidationError

from contextanvil import Budget, Section, SectionLimit


def test_available_and_string_section_keys() -> None:
    budget = Budget(
        total=8000,
        reserve_output=1000,
        sections={"tools": SectionLimit(min=300, max=2000)},  # type: ignore[dict-item]
    )
    assert budget.available == 7000
    assert budget.limit_for(Section.TOOLS) == SectionLimit(min=300, max=2000)


def test_limit_for_missing_section_is_unrestricted() -> None:
    assert Budget(total=100).limit_for(Section.DOCS) == SectionLimit(min=0, max=None)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"total": 0},
        {"total": 100, "reserve_output": -1},
        {"total": 100, "reserve_output": 100},
        {"total": 100, "sections": {"docs": {"min": 60}, "tools": {"min": 50}}},
        {"total": 100, "sections": {"nonsense": {"min": 1}}},
        {"total": 100, "extra_field": 1},
    ],
    ids=["zero-total", "neg-reserve", "reserve-eq-total", "mins-exceed", "bad-section", "extra"],
)
def test_invalid_budgets(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Budget.model_validate(kwargs)


def test_section_limit_min_above_max() -> None:
    with pytest.raises(ValidationError):
        SectionLimit(min=10, max=5)
