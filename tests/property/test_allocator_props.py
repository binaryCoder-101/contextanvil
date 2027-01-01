"""Property tests for the allocator (PLAN §6.2, properties 1, 2, 4, 5 and 6)."""

from __future__ import annotations

from dataclasses import dataclass

from hypothesis import given
from hypothesis import strategies as st

from contextanvil import BudgetInfeasibleError, Section, SectionLimit
from contextanvil.allocator import AllocOption, AllocUnit, allocate_greedy, best_utility_exact
from contextanvil.types import VariantKind

SECTIONS = [Section.SYSTEM, Section.HISTORY, Section.DOCS, Section.TOOLS]
EXTRA_KINDS = [VariantKind.TRUNCATED, VariantKind.MINIFIED, VariantKind.COMPRESSED]


@dataclass(frozen=True)
class Problem:
    units: list[AllocUnit]
    available: int
    limits: dict[Section, SectionLimit]


@st.composite
def units_strategy(draw: st.DrawFn, max_units: int, max_tokens: int) -> list[AllocUnit]:
    count = draw(st.integers(0, max_units))
    units: list[AllocUnit] = []
    for i in range(count):
        score = draw(st.floats(0.0, 1.0, allow_nan=False))
        pinned = draw(st.integers(0, 4)) == 0  # about 1 in 5 units is pinned
        full = draw(st.integers(1, max_tokens))
        options = [AllocOption(VariantKind.FULL, full, score)]
        for _ in range(draw(st.integers(0, 2))):
            tokens = draw(st.integers(1, full))
            factor = draw(st.floats(0.0, 1.0, allow_nan=False))
            options.append(AllocOption(draw(st.sampled_from(EXTRA_KINDS)), tokens, score * factor))
        if not pinned:
            options.append(AllocOption(VariantKind.DROPPED, 0, 0.0))
        units.append(
            AllocUnit(f"u{i}", draw(st.sampled_from(SECTIONS)), score, pinned, tuple(options))
        )
    return units


@st.composite
def limits_strategy(draw: st.DrawFn, *, with_minimums: bool) -> dict[Section, SectionLimit]:
    limits: dict[Section, SectionLimit] = {}
    for section in draw(st.lists(st.sampled_from(SECTIONS), unique=True, max_size=3)):
        minimum = draw(st.integers(0, 300)) if with_minimums else 0
        maximum = draw(st.one_of(st.none(), st.integers(minimum, minimum + 800)))
        limits[section] = SectionLimit(min=minimum, max=maximum)
    return limits


@st.composite
def problems(
    draw: st.DrawFn, *, max_units: int = 25, max_tokens: int = 400, with_minimums: bool = True
) -> Problem:
    return Problem(
        units=draw(units_strategy(max_units, max_tokens)),
        available=draw(st.integers(0, 2000)),
        limits=draw(limits_strategy(with_minimums=with_minimums)),
    )


def _pinned_baseline(problem: Problem) -> tuple[int, dict[Section, int]]:
    total, per_section = 0, dict.fromkeys(Section, 0)
    for unit in problem.units:
        cheapest = min(o.tokens for o in unit.options)
        total += cheapest
        per_section[unit.section] += cheapest
    return total, per_section


@given(problems())
def test_budget_never_exceeded_or_infeasible(problem: Problem) -> None:
    """Properties 1, 2 and 4: budget, pinned items, section maximums."""
    try:
        result = allocate_greedy(problem.units, problem.available, problem.limits)
    except BudgetInfeasibleError:
        total, per_section = _pinned_baseline(problem)
        over_max = any(
            limit.max is not None and per_section[s] > limit.max
            for s, limit in problem.limits.items()
        )
        assert total > problem.available or over_max
        return

    chosen = [u.options[c] for u, c in zip(problem.units, result.choices, strict=True)]
    assert sum(o.tokens for o in chosen) == result.tokens <= problem.available
    for unit, option in zip(problem.units, chosen, strict=True):
        if unit.pinned:
            assert option.kind is not VariantKind.DROPPED
    for section, limit in problem.limits.items():
        used = sum(
            o.tokens for u, o in zip(problem.units, chosen, strict=True) if u.section is section
        )
        assert used == result.section_tokens[section]
        if limit.max is not None:
            assert used <= limit.max
        expected = f"{section.value} minimum of {limit.min} tokens not met ({used} used)."
        assert (expected in result.warnings) == (used < limit.min)
    assert len(result.warnings) <= len(problem.limits)


@given(
    units_strategy(max_units=8, max_tokens=100), st.integers(1, 100), st.data(), st.integers(0, 200)
)
def test_reserved_room_keeps_the_only_item(
    others: list[AllocUnit], tokens: int, data: st.DataObject, more: int
) -> None:
    """Room reserved for a section is never given away while its only item fits into it."""
    score = data.draw(st.floats(0.01, 1.0))
    options = (
        AllocOption(VariantKind.FULL, tokens, score),
        AllocOption(VariantKind.DROPPED, 0, 0.0),
    )
    tool = AllocUnit("tool", Section.TOOLS, score, False, options)
    units = [tool, *(u for u in others if u.section is not Section.TOOLS)]
    pinned = sum(min(o.tokens for o in u.options) for u in units)
    minimum = data.draw(st.integers(1, 200))
    limits = {Section.TOOLS: SectionLimit(min=minimum)}
    assert allocate_greedy(units, pinned + tokens + more, limits).choices[0] == 0


@given(problems())
def test_result_is_maximal(problem: Problem) -> None:
    """No single unit can still move to a more useful option that fits."""
    try:
        result = allocate_greedy(problem.units, problem.available, problem.limits)
    except BudgetInfeasibleError:
        return
    for unit, choice in zip(problem.units, result.choices, strict=True):
        current = unit.options[choice]
        room = problem.available - result.tokens
        limit = problem.limits.get(unit.section)
        if limit is not None and limit.max is not None:
            room = min(room, limit.max - result.section_tokens[unit.section])
        for option in unit.options:
            delta = option.tokens - current.tokens
            if option.utility > current.utility and delta >= 0:
                assert delta > room


@given(problems())
def test_deterministic(problem: Problem) -> None:
    """Property 5 (allocator level): the same input gives the same allocation."""
    try:
        first = allocate_greedy(problem.units, problem.available, problem.limits)
    except BudgetInfeasibleError:
        return
    assert allocate_greedy(problem.units, problem.available, problem.limits) == first


@given(problems(max_units=12, max_tokens=300, with_minimums=False))
def test_greedy_close_to_exact(problem: Problem) -> None:
    """Property 6: greedy utility >= 0.85 x exact on inputs with <= 12 items."""
    try:
        greedy = allocate_greedy(problem.units, problem.available, problem.limits).utility
    except BudgetInfeasibleError:
        assert best_utility_exact(problem.units, problem.available, problem.limits) is None
        return
    exact = best_utility_exact(problem.units, problem.available, problem.limits)
    assert exact is not None
    assert greedy <= exact + 1e-9
    assert greedy >= 0.85 * exact - 1e-9, f"greedy {greedy:.4f} vs exact {exact:.4f}"
