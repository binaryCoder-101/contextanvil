from __future__ import annotations

import itertools
from collections.abc import Mapping, Sequence

import pytest

from contextanvil import BudgetInfeasibleError, Section, SectionLimit
from contextanvil.allocator import AllocOption, AllocUnit, allocate_greedy, best_utility_exact
from contextanvil.allocator.greedy import hull_chain
from contextanvil.types import VariantKind

FULL, TRUNC, DROP = VariantKind.FULL, VariantKind.TRUNCATED, VariantKind.DROPPED


def unit(
    uid: str,
    tokens: int,
    score: float,
    *,
    section: Section = Section.DOCS,
    pinned: bool = False,
    truncated: Sequence[tuple[int, float]] = (),
) -> AllocUnit:
    options = [AllocOption(FULL, tokens, score)]
    options += [AllocOption(TRUNC, t, score * f) for t, f in truncated]
    if not pinned:
        options.append(AllocOption(DROP, 0, 0.0))
    return AllocUnit(uid, section, score, pinned, tuple(options))


def brute_force(
    units: Sequence[AllocUnit], available: int, limits: Mapping[Section, SectionLimit]
) -> float | None:
    best: float | None = None
    for combo in itertools.product(*(range(len(u.options)) for u in units)):
        tokens = sum(u.options[c].tokens for u, c in zip(units, combo, strict=True))
        if tokens > available:
            continue
        ok = True
        for section, limit in limits.items():
            used = sum(
                u.options[c].tokens
                for u, c in zip(units, combo, strict=True)
                if u.section is section
            )
            if used < limit.min or (limit.max is not None and used > limit.max):
                ok = False
        if ok:
            utility = sum(u.options[c].utility for u, c in zip(units, combo, strict=True))
            best = utility if best is None else max(best, utility)
    return best


# --- data structure validation -------------------------------------------------------------


def test_unit_validation() -> None:
    with pytest.raises(ValueError):
        AllocUnit("x", Section.DOCS, 1.0, False, ())
    with pytest.raises(ValueError):
        AllocUnit("x", Section.DOCS, 1.0, True, (AllocOption(DROP, 0, 0.0),))
    with pytest.raises(ValueError, match="unique"):
        allocate_greedy([unit("a", 1, 1.0), unit("a", 1, 1.0)], 10)


# --- greedy behaviour ----------------------------------------------------------------------


def test_everything_fits() -> None:
    units = [unit("a", 10, 0.5), unit("b", 20, 0.9)]
    result = allocate_greedy(units, 100)
    assert result.choices == (0, 0)
    assert result.tokens == 30
    assert result.reasons == ("relevant (0.50)", "relevant (0.90)")


def test_prefers_value_per_token() -> None:
    units = [unit("big", 90, 0.9), unit("small1", 45, 0.6), unit("small2", 45, 0.6)]
    result = allocate_greedy(units, 90)
    assert result.choices == (1, 0, 0)
    assert result.utility == pytest.approx(1.2)


def test_zero_score_items_are_not_kept() -> None:
    result = allocate_greedy([unit("a", 10, 0.0)], 100)
    assert result.choices == (1,)
    assert result.reasons == ("low relevance (0.00)",)


def test_uses_truncated_variant_when_full_does_not_fit() -> None:
    units = [unit("doc", 100, 1.0, truncated=[(50, 0.6), (25, 0.35)])]
    assert allocate_greedy(units, 60).choices == (1,)
    assert allocate_greedy(units, 30).choices == (2,)
    assert allocate_greedy(units, 20).choices == (3,)
    assert allocate_greedy(units, 20).reasons == ("budget exhausted",)
    assert allocate_greedy(units, 60).reasons == ("truncated to fit budget (1.00)",)


def test_refinement_a_smaller_variant_after_big_step_fails() -> None:
    # FULL is the best deal for "a" but does not fit once "b" is in; TRUNCATED still does.
    units = [
        unit("a", 100, 0.776, truncated=[(41, 0.35)]),
        unit("b", 10, 0.5),
    ]
    result = allocate_greedy(units, 53)
    assert result.choices == (1, 0)


def test_refinement_b_seed_beats_ratio_greedy() -> None:
    # Ratio greedy takes the tiny efficient item and can no longer fit the valuable one.
    units = [unit("tiny", 1, 0.02), unit("valuable", 100, 1.0)]
    result = allocate_greedy(units, 100)
    assert result.choices == (1, 0)
    assert result.utility == pytest.approx(1.0)


def test_pinned_items_are_never_dropped() -> None:
    units = [unit("sys", 50, 1.0, pinned=True), unit("doc", 60, 0.9)]
    result = allocate_greedy(units, 100)
    assert result.choices == (0, 1)
    assert result.reasons == ("pinned", "budget exhausted")


def test_pinned_starts_at_cheapest_variant_and_upgrades() -> None:
    pinned = unit("doc", 100, 1.0, pinned=True, truncated=[(40, 0.6)])
    assert allocate_greedy([pinned], 50).choices == (1,)
    assert allocate_greedy([pinned], 100).choices == (0,)


def test_infeasible_pinned_total() -> None:
    units = [unit("a", 80, 1.0, pinned=True), unit("b", 30, 1.0, pinned=True)]
    with pytest.raises(BudgetInfeasibleError, match="110 tokens"):
        allocate_greedy(units, 100)


def test_infeasible_pinned_section_max() -> None:
    units = [unit("a", 80, 1.0, pinned=True, section=Section.TOOLS)]
    with pytest.raises(BudgetInfeasibleError, match="max 50"):
        allocate_greedy(units, 1000, {Section.TOOLS: SectionLimit(max=50)})


def test_section_max_is_respected() -> None:
    units = [unit("t1", 40, 0.9, section=Section.TOOLS), unit("t2", 40, 0.8, section=Section.TOOLS)]
    result = allocate_greedy(units, 1000, {Section.TOOLS: SectionLimit(max=50)})
    assert result.choices == (0, 1)
    assert result.reasons[1] == "tools limit reached"
    assert result.section_tokens[Section.TOOLS] == 40


def test_section_min_upgrades_best_scored_first() -> None:
    units = [
        unit("hist", 50, 0.9, section=Section.HISTORY),
        unit("d_low", 30, 0.0),
        unit("d_high", 30, 0.1),
    ]
    result = allocate_greedy(units, 60, {Section.DOCS: SectionLimit(min=30)})
    assert result.choices == (1, 1, 0)
    assert result.reasons[2] == "section minimum (0.10)"
    assert result.warnings == ()


def test_section_min_unmet_produces_warning() -> None:
    result = allocate_greedy([unit("d", 10, 0.5)], 100, {Section.DOCS: SectionLimit(min=50)})
    assert result.choices == (0,)
    assert "minimum of 50" in result.warnings[0]


def test_reserved_item_stays_when_the_minimum_is_larger_than_the_section() -> None:
    # 60 tokens are reserved and the only tool has 43. The two documents are worth more together,
    # so the local search used to take the tool out again, and the warning still said "43 used".
    units = [
        unit("tool", 43, 1.0, section=Section.TOOLS),
        unit("d1", 22, 1.0),
        unit("d2", 24, 0.8),
    ]
    for available in (46, 60, 64):
        result = allocate_greedy(units, available, {Section.TOOLS: SectionLimit(min=60)})
        assert result.choices == (0, 1, 1)
        assert result.section_tokens[Section.TOOLS] == 43
        assert result.warnings == ("tools minimum of 60 tokens not met (43 used).",)


def test_deterministic_tie_breaking() -> None:
    units = [unit("b", 10, 0.5), unit("a", 10, 0.5)]
    first = allocate_greedy(units, 10)
    assert first.choices == (1, 0)  # equal value: "a" wins on id
    assert allocate_greedy(units, 10) == first


def test_hull_chain_skips_dominated_and_concave_points() -> None:
    options = (
        AllocOption(DROP, 0, 0.0),
        AllocOption(TRUNC, 10, 0.1),  # below the line from 0 to 20 → skipped
        AllocOption(TRUNC, 20, 0.5),
        AllocOption(TRUNC, 25, 0.4),  # dominated: costs more, worth less
        AllocOption(FULL, 40, 0.8),
    )
    assert hull_chain(options, 0) == [0, 2, 4]
    assert hull_chain(options, 0, max_delta=30) == [0, 2]


# --- exact solver --------------------------------------------------------------------------


@pytest.mark.parametrize("available", [0, 10, 37, 60, 100, 150])
def test_exact_matches_brute_force(available: int) -> None:
    units = [
        unit("a", 40, 0.9, truncated=[(20, 0.6)]),
        unit("b", 35, 0.5, section=Section.TOOLS),
        unit("c", 25, 0.7, truncated=[(10, 0.5)]),
        unit("p", 5, 1.0, pinned=True, section=Section.SYSTEM),
    ]
    limits = {Section.TOOLS: SectionLimit(max=30), Section.DOCS: SectionLimit(min=10)}
    expected = brute_force(units, available, limits)
    actual = best_utility_exact(units, available, limits)
    if expected is None:
        assert actual is None
    else:
        assert actual == pytest.approx(expected)


def test_exact_infeasible_cases() -> None:
    assert best_utility_exact([unit("p", 50, 1.0, pinned=True)], 10) is None
    assert best_utility_exact([], -1) is None
    assert best_utility_exact([], 10) == 0.0


def test_greedy_never_beats_exact() -> None:
    units = [unit(f"u{i}", 10 + 7 * i, 0.1 * (i + 1), truncated=[(5 + i, 0.5)]) for i in range(8)]
    for available in (0, 20, 50, 120, 400):
        greedy = allocate_greedy(units, available).utility
        exact = best_utility_exact(units, available)
        assert exact is not None
        assert greedy <= exact + 1e-9
        assert greedy >= 0.85 * exact
