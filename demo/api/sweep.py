"""One prompt, built for every position of the website's budget slider.

The website asks for this once and then has the result of each position ready, so everything on
the page follows the slider at once, however far away the server is.
"""

from __future__ import annotations

from collections.abc import Callable

from contextanvil.errors import BudgetInfeasibleError
from contextanvil.report import ItemDecision, Report
from demo.api.schemas import Build, SweepResponse

STEPS_PER_DOUBLING = 20
SLIDER_BUDGETS = (
    *(
        start + start // STEPS_PER_DOUBLING * step
        for start in (1_000, 2_000, 4_000, 8_000, 16_000)
        for step in range(STEPS_PER_DOUBLING)
    ),
    32_000,
)
"""The same positions as in ``demo/web/lib/budget.ts``. For any other budget, the website asks
``/assemble``. The list is fixed here, so that nobody can order thousands of builds."""


def sweep(build: Callable[[int], Report]) -> SweepResponse:
    """Call ``build`` with each budget. A budget that is too small for the prompt is left out.

    Most items are decided in the same way at many budgets. Written out, 101 reports can be over
    4 MB; with every different decision only once, they are about 200 KB.
    """
    places: dict[ItemDecision, int] = {}
    builds: list[Build] = []
    for budget in SLIDER_BUDGETS:
        try:
            report = build(budget)
        except BudgetInfeasibleError:
            continue
        builds.append(
            Build(
                report=report.model_copy(update={"decisions": []}),
                decisions=[places.setdefault(d, len(places)) for d in report.decisions],
            )
        )
    return SweepResponse(decisions=list(places), builds=builds)
