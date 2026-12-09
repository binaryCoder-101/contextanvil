"""Exact allocator for small inputs (testing and evaluation only).

Solves the same problem as the greedy allocator optimally with dynamic programming over
token counts, so tests and benchmarks can measure how far greedy is from the best possible
answer. Its cost grows with ``units x options x available`` (and ``available**2`` per
section), so keep inputs small: about 15 units and a few thousand tokens.

Section minimums are hard constraints here (``None`` if they cannot be met), while the
greedy allocator treats them as best-effort.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import numpy.typing as npt

from contextanvil.allocator.base import AllocUnit
from contextanvil.budget import SectionLimit
from contextanvil.types import Section

_NEG = -np.inf


def _shift_add(base: npt.NDArray[np.float64], tokens: int, value: float) -> npt.NDArray[np.float64]:
    """``out[t] = base[t - tokens] + value`` (``-inf`` where ``t < tokens``)."""
    out = np.full_like(base, _NEG)
    if tokens < len(base):
        out[tokens:] = base[: len(base) - tokens] + value
    return out


def best_utility_exact(
    units: Sequence[AllocUnit],
    available: int,
    limits: Mapping[Section, SectionLimit] | None = None,
) -> float | None:
    """The maximum total utility achievable, or ``None`` if no choice satisfies the limits.

    Example:
        >>> from contextanvil.allocator.base import AllocOption
        >>> from contextanvil.types import VariantKind
        >>> full, drop = VariantKind.FULL, VariantKind.DROPPED
        >>> units = [AllocUnit(n, Section.DOCS, u, False,
        ...                    (AllocOption(full, t, u), AllocOption(drop, 0, 0.0)))
        ...          for n, t, u in [("a", 60, 0.6), ("b", 50, 0.5), ("c", 50, 0.5)]]
        >>> best_utility_exact(units, available=100)  # b + c beats a
        1.0
    """
    if available < 0:
        return None
    limits = dict(limits or {})
    size = available + 1
    total = np.full(size, _NEG)
    total[0] = 0.0
    for section in Section:
        members = [u for u in units if u.section is section]
        per_section = np.full(size, _NEG)
        per_section[0] = 0.0
        for unit in members:
            nxt = np.full(size, _NEG)
            for option in unit.options:
                nxt = np.maximum(nxt, _shift_add(per_section, option.tokens, option.utility))
            per_section = nxt
        limit = limits.get(section)
        if limit is not None:
            per_section[: min(limit.min, size)] = _NEG
            if limit.max is not None and limit.max + 1 < size:
                per_section[limit.max + 1 :] = _NEG
        combined = np.full(size, _NEG)
        for tokens in np.isfinite(per_section).nonzero()[0]:
            combined = np.maximum(
                combined, _shift_add(total, int(tokens), float(per_section[tokens]))
            )
        total = combined
    best = float(total.max())
    return None if best == _NEG else best
