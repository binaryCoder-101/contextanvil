"""Greedy multiple-choice knapsack allocator (production).

The problem: each unit picks one option; maximize total utility so that total tokens stay
within ``available`` and each section stays within its [min, max] limits.

Algorithm (PLAN §5.6, with two standard refinements):

1. Start every unit at its cheapest option (``DROPPED`` for normal units; the cheapest real
   variant for pinned ones). If that alone breaks the total or a section maximum, raise
   :class:`BudgetInfeasibleError`.
2. Meet section minimums by upgrading the best-scored units of that section.
3. Upgrade by *value per token*. For each unit we compute the "upper convex hull" of its
   options: the chain of upgrades where each step is the best deal available from the
   previous one. All steps go into one priority queue ordered by utility gained per token
   (ties: higher score, then unit id) and are applied best-first if they fit.
   *Refinement A:* when a step does not fit, that unit's hull is recomputed using only the
   options that still fit, and those steps go back into the queue. Otherwise a big FULL
   upgrade that no longer fits would hide a smaller TRUNCATED one that does.
4. A final pass gives each unit (best score first) the most useful option that still fits.
5. *Refinement B:* greedy-by-ratio can be fooled by a small, efficient item that blocks a
   large, valuable one. So greedy is also re-run "seeded" with one upgrade chosen first, and
   the best result wins. With at most :data:`SEED_ALL_MAX_UNITS` units every possible seed
   is tried (small inputs are cheap to search and are where greedy errs most, because each
   item is a large share of the budget). Larger inputs try only the most useful upgrade.
6. *Refinement C* (small inputs only): a local search that moves one unit to a cheaper
   option and refills the freed space, keeping the move if utility improves. Forward-only
   greedy can never undo an upgrade it made too early; this can.

Using a priority queue of hull steps, instead of re-scanning every unit after each upgrade,
is what keeps 200 units x 4 options at around a millisecond.
"""

from __future__ import annotations

import heapq
import itertools
from collections.abc import Mapping, Sequence

from contextanvil.allocator.base import Allocation, AllocOption, AllocUnit
from contextanvil.budget import SectionLimit
from contextanvil.errors import BudgetInfeasibleError
from contextanvil.types import Section, VariantKind

# Heap entry: (-ratio, -score, unit id, sequence, unit index, src option, dst option, tokens)
_Entry = tuple[float, float, str, int, int, int, int, int]


def _start_index(unit: AllocUnit) -> int:
    """Cheapest option; among equally cheap ones, the most useful (then lowest index)."""
    return min(
        range(len(unit.options)),
        key=lambda j: (unit.options[j].tokens, -unit.options[j].utility, j),
    )


def hull_chain(
    options: Sequence[AllocOption], current: int, max_delta: int | None = None
) -> list[int]:
    """Option indices along the upper convex hull of (tokens, utility), starting at ``current``.

    Only options that add utility and tokens are considered, and only those costing at most
    ``max_delta`` more tokens than ``current`` (if given).
    """
    t0, u0 = options[current].tokens, options[current].utility
    candidates = sorted(
        (o.tokens, -o.utility, j)
        for j, o in enumerate(options)
        if o.utility > u0 and o.tokens > t0 and (max_delta is None or o.tokens - t0 <= max_delta)
    )
    # Keep only options strictly more useful than every cheaper one (the Pareto frontier).
    frontier: list[tuple[int, float, int]] = []
    best = u0
    for tokens, neg_utility, j in candidates:
        if -neg_utility > best:
            frontier.append((tokens, -neg_utility, j))
            best = -neg_utility
    # Upper convex hull: drop points on or below the line joining their neighbours.
    hull: list[tuple[int, float, int]] = [(t0, u0, current)]
    for point in frontier:
        while len(hull) >= 2:
            (ta, ua, _), (tb, ub, _) = hull[-2], hull[-1]
            if (ub - ua) * (point[0] - tb) <= (point[1] - ub) * (tb - ta):
                hull.pop()
            else:
                break
        hull.append(point)
    return [j for _, _, j in hull]


class _State:
    """Mutable allocation state with constraint checks."""

    def __init__(
        self, units: Sequence[AllocUnit], available: int, limits: Mapping[Section, SectionLimit]
    ) -> None:
        self.units = units
        self.available = available
        self.limits = limits
        self.choices = [_start_index(u) for u in units]
        self.section_tokens = dict.fromkeys(Section, 0)
        for unit, choice in zip(units, self.choices, strict=True):
            self.section_tokens[unit.section] += unit.options[choice].tokens
        self.total = sum(self.section_tokens.values())

    def copy(self) -> _State:
        other = _State.__new__(_State)
        other.units, other.available, other.limits = self.units, self.available, self.limits
        other.choices = list(self.choices)
        other.section_tokens = dict(self.section_tokens)
        other.total = self.total
        return other

    def option(self, i: int) -> AllocOption:
        return self.units[i].options[self.choices[i]]

    @property
    def utility(self) -> float:
        return sum(self.option(i).utility for i in range(len(self.units)))

    def headroom(self, section: Section) -> int:
        """Most extra tokens this section can still take."""
        room = self.available - self.total
        limit = self.limits.get(section)
        if limit is not None and limit.max is not None:
            room = min(room, limit.max - self.section_tokens[section])
        return room

    def fits(self, section: Section, delta: int) -> bool:
        return delta <= self.headroom(section)

    def apply(self, i: int, j: int) -> None:
        delta = self.units[i].options[j].tokens - self.option(i).tokens
        self.choices[i] = j
        self.total += delta
        self.section_tokens[self.units[i].section] += delta

    def best_fitting(self, i: int, *, require_more_tokens: bool) -> int | None:
        """The most useful option for unit ``i`` that fits and improves on the current one."""
        unit = self.units[i]
        current = self.option(i)
        best: tuple[float, int, int] | None = None
        for j, o in enumerate(unit.options):
            delta = o.tokens - current.tokens
            if require_more_tokens:
                if delta <= 0:
                    continue
            elif o.utility <= current.utility or delta < 0:
                continue
            if not self.fits(unit.section, delta):
                continue
            key = (o.utility, -o.tokens, -j)
            if best is None or key > best:
                best = key
        return None if best is None else -best[2]


def _check_feasible(state: _State) -> None:
    problems: list[str] = []
    if state.total > state.available:
        problems.append(
            f"pinned items need {state.total} tokens but {state.available} are available"
        )
    for section, limit in state.limits.items():
        used = state.section_tokens[section]
        if limit.max is not None and used > limit.max:
            problems.append(f"pinned {section.value} items need {used} tokens (max {limit.max})")
    if problems:
        breakdown = ", ".join(
            f"{s.value}={state.section_tokens[s]}" for s in Section if state.section_tokens[s]
        )
        message = "; ".join(problems)
        raise BudgetInfeasibleError(f"{message}. Pinned tokens by section: {breakdown}")


def _meet_minimums(state: _State) -> set[int]:
    """Upgrade the best-scored units of each section up to its minimum. Returns their indices."""
    units = state.units
    from_minimum: set[int] = set()
    for section in Section:
        limit = state.limits.get(section)
        if limit is None or limit.min <= 0 or state.section_tokens[section] >= limit.min:
            continue
        members = sorted(
            (i for i, u in enumerate(units) if u.section is section),
            key=lambda i: (-units[i].score, units[i].id),
        )
        for i in members:
            if state.section_tokens[section] >= limit.min:
                break
            j = state.best_fitting(i, require_more_tokens=True)
            if j is not None:
                state.apply(i, j)
                from_minimum.add(i)
    return from_minimum


def _unmet_minimums(state: _State) -> tuple[str, ...]:
    """A warning for every section below its minimum. Call it last: later steps add tokens."""
    return tuple(
        f"{section.value} minimum of {limit.min} tokens not met "
        f"({state.section_tokens[section]} used)."
        for section in Section
        if (limit := state.limits.get(section)) is not None
        and state.section_tokens[section] < limit.min
    )


def _greedy_pass(state: _State) -> None:
    """Steps 3 and 4: ratio-ordered hull upgrades, then a final fill pass (in place)."""
    units = state.units
    heap: list[_Entry] = []
    sequence = itertools.count()

    def push_chain(i: int, max_delta: int | None) -> None:
        chain = hull_chain(units[i].options, state.choices[i], max_delta)
        for src, dst in itertools.pairwise(chain):
            a, b = units[i].options[src], units[i].options[dst]
            ratio = (b.utility - a.utility) / (b.tokens - a.tokens)
            entry = (
                -ratio,
                -units[i].score,
                units[i].id,
                next(sequence),
                i,
                src,
                dst,
                b.tokens - a.tokens,
            )
            heapq.heappush(heap, entry)

    for i in range(len(units)):
        push_chain(i, None)

    retried: set[tuple[int, int, int]] = set()
    while heap:
        _, _, _, _, i, src, dst, delta = heapq.heappop(heap)
        if state.choices[i] != src:
            continue  # stale: this unit has moved on (or an earlier step failed)
        section = units[i].section
        if state.fits(section, delta):
            state.apply(i, dst)
            continue
        room = state.headroom(section)
        if room > 0 and (i, src, room) not in retried:
            retried.add((i, src, room))
            push_chain(i, room)  # refinement A: smaller upgrades that still fit

    for i in sorted(range(len(units)), key=lambda i: (-units[i].score, units[i].id)):
        j = state.best_fitting(i, require_more_tokens=False)
        if j is not None:
            state.apply(i, j)


SEED_ALL_MAX_UNITS = 16
"""Up to this many units, every single upgrade is tried as a seed (refinement B)."""


def _seeds(state: _State) -> list[tuple[int, int]]:
    """Upgrades to try first: all of them for small inputs, else the most useful one."""
    candidates: list[tuple[float, int, int]] = []
    for i, unit in enumerate(state.units):
        current = state.option(i)
        for j, o in enumerate(unit.options):
            if o.utility > current.utility and state.fits(unit.section, o.tokens - current.tokens):
                candidates.append((o.utility - current.utility, i, j))
    if not candidates:
        return []
    if len(state.units) <= SEED_ALL_MAX_UNITS:
        return [(i, j) for _, i, j in candidates]
    _, i, j = max(candidates, key=lambda c: (c[0], -c[1], -c[2]))
    return [(i, j)]


def _fill(state: _State, frozen: int | None = None) -> None:
    """Give each unit (best score first) its most useful option that still fits."""
    units = state.units
    for i in sorted(range(len(units)), key=lambda i: (-units[i].score, units[i].id)):
        if i == frozen:
            continue
        j = state.best_fitting(i, require_more_tokens=False)
        if j is not None:
            state.apply(i, j)


LOCAL_SEARCH_ROUNDS = 5


def _local_search(state: _State) -> _State:
    """Refinement C: try moving one unit to a cheaper option and refilling the space freed.

    Keeps a move only if total utility goes up; repeats until nothing improves (at most
    :data:`LOCAL_SEARCH_ROUNDS` rounds). This undoes upgrades that greedy made too early.
    """
    best = state
    for _ in range(LOCAL_SEARCH_ROUNDS):
        improved = False
        for i, unit in enumerate(best.units):
            current = best.option(i)
            for j, option in enumerate(unit.options):
                if option.tokens >= current.tokens:
                    continue
                candidate = best.copy()
                candidate.apply(i, j)
                if candidate.section_tokens[unit.section] < _section_min(best, unit.section):
                    continue  # never take from a section's reserved room, even if it isn't full
                _fill(candidate, frozen=i)  # refill the others; keep this unit where we put it
                if candidate.utility > best.utility + 1e-12:
                    best = candidate
                    improved = True
                    break
            if improved:
                break
        if not improved:
            break
    return best


def _section_min(state: _State, section: Section) -> int:
    limit = state.limits.get(section)
    return 0 if limit is None else limit.min


def _reason(state: _State, i: int, from_minimum: set[int]) -> str:
    unit = state.units[i]
    option = state.option(i)
    if option.kind is not VariantKind.DROPPED:
        if unit.pinned:
            return "pinned"
        if i in from_minimum:
            return f"section minimum ({unit.score:.2f})"
        if option.kind is VariantKind.FULL:
            return f"relevant ({unit.score:.2f})"
        return f"{option.kind.value} to fit budget ({unit.score:.2f})"
    useful = [o for o in unit.options if o.kind is not VariantKind.DROPPED and o.utility > 0]
    if not useful:
        return f"low relevance ({unit.score:.2f})"
    cheapest = min(o.tokens for o in useful)
    if state.total + cheapest > state.available:
        return "budget exhausted"
    if not state.fits(unit.section, cheapest):
        return f"{unit.section.value} limit reached"
    return f"outranked ({unit.score:.2f})"


def allocate_greedy(
    units: Sequence[AllocUnit],
    available: int,
    limits: Mapping[Section, SectionLimit] | None = None,
) -> Allocation:
    """Choose one option per unit, maximizing utility within the token limits.

    Raises:
        BudgetInfeasibleError: pinned units alone exceed ``available`` or a section maximum.

    Example:
        >>> full, drop = VariantKind.FULL, VariantKind.DROPPED
        >>> units = [AllocUnit("a", Section.DOCS, 0.9, False,
        ...                    (AllocOption(full, 50, 0.9), AllocOption(drop, 0, 0.0))),
        ...          AllocUnit("b", Section.DOCS, 0.2, False,
        ...                    (AllocOption(full, 80, 0.2), AllocOption(drop, 0, 0.0)))]
        >>> allocate_greedy(units, available=100).choices  # keep a, drop b
        (0, 1)
    """
    if len({u.id for u in units}) != len(units):
        raise ValueError("unit ids must be unique")
    base = _State(units, available, dict(limits or {}))
    _check_feasible(base)
    from_minimum = _meet_minimums(base)

    result = base.copy()
    _greedy_pass(result)
    for i, j in _seeds(base):
        seeded = base.copy()
        seeded.apply(i, j)
        _greedy_pass(seeded)
        if seeded.utility > result.utility + 1e-12:
            result = seeded
    if len(units) <= SEED_ALL_MAX_UNITS:
        result = _local_search(result)

    return Allocation(
        choices=tuple(result.choices),
        reasons=tuple(_reason(result, i, from_minimum) for i in range(len(units))),
        tokens=result.total,
        utility=result.utility,
        section_tokens=dict(result.section_tokens),
        warnings=_unmet_minimums(result),
    )
