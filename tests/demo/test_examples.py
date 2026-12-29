"""The files with which the website works without a server."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from demo.api import export_examples as export
from demo.api.answers import ANSWERS_FILE, Answers
from demo.api.engine import Engine
from demo.api.main import summarize_scenario
from demo.api.scenarios import load_scenarios
from demo.api.schemas import SweepResponse, Toggles
from demo.api.sweep import SLIDER_BUDGETS

SCENARIOS = load_scenarios()


@pytest.fixture(scope="module")
def engine() -> Engine:
    return Engine("gpt-4o-mini", None)


def stored(scenario_id: str) -> dict[str, Any]:
    return export.read(export.EXAMPLES_DIR / f"{scenario_id}.json.gz")


def test_every_example_has_a_file() -> None:
    files = {p.name for p in export.EXAMPLES_DIR.iterdir()}
    assert files == {f"{scenario_id}.json.gz" for scenario_id in SCENARIOS}


@pytest.mark.parametrize("scenario_id", SCENARIOS)
def test_the_files_say_what_the_library_does(engine: Engine, scenario_id: str) -> None:
    """If this fails, an example or the library changed: run ``demo.api.export_examples`` again.

    The reranker is not used here. CI compares its results with ``--check``.
    """
    data, scenario = stored(scenario_id), SCENARIOS[scenario_id]
    offline = [t for t in export.combinations() if not t.reranker]
    assert export.differences(data, engine, scenario, offline) == []
    assert data["scenario"] == scenario.model_dump(mode="json")
    assert data["summary"] == summarize_scenario(engine, scenario).model_dump(mode="json")
    answers = Answers.load(ANSWERS_FILE, SCENARIOS).all(scenario_id)
    assert data["answers"] == [a.model_dump(mode="json") for a in answers]


@pytest.mark.parametrize("scenario_id", SCENARIOS)
def test_every_combination_has_every_position(scenario_id: str) -> None:
    data = stored(scenario_id)
    assert list(data["sweeps"]) == [export.name_of(t) for t in export.combinations()]
    for raw in data["sweeps"].values():
        swept = SweepResponse.model_validate(raw)
        reports = [b.report for b in swept.builds]
        assert tuple(r.budget_available for r in reports) == SLIDER_BUDGETS
        assert all(r.tokens_after <= r.budget_available for r in reports)
        short = [d for d in swept.decisions if d.decision not in ("full", "dropped")]
        assert [d.item_id for d in short if export.text_key(d) not in data["texts"]] == []


def test_a_change_is_noticed(engine: Engine) -> None:
    changed = SCENARIOS["research-qa"].model_copy(update={"query": "What is a llama?"})
    assert export.differences(stored("research-qa"), engine, changed, [Toggles()])


def test_without_shortening_a_summary_makes_no_difference(engine: Engine) -> None:
    """That is why the website stores only one of the two."""
    for scenario in SCENARIOS.values():
        without, with_summary = (
            engine.assemble(
                scenario, 2000, Toggles(compression=False, history_summary=summary)
            ).messages
            for summary in (False, True)
        )
        assert without == with_summary


def test_a_file_is_only_written_if_more_than_the_times_changed(tmp_path: Path) -> None:
    report: dict[str, Any] = {"budget_available": 1, "timings": [{"stage": "count", "ms": 1.0}]}
    data = {"sweeps": {"a": {"decisions": [], "builds": [{"report": report}]}}}
    path = tmp_path / "x.json.gz"
    assert export.write(path, data)
    report["timings"] = [{"stage": "count", "ms": 2.0}]
    assert not export.write(path, data)
    report["budget_available"] = 2
    assert export.write(path, data)
    assert export.read(path) == data
