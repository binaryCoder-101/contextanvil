"""Load the scenario files, and hand scenarios to the benchmark's code.

The demo compares the same strategies as the benchmark and marks answers in the same way, by
turning each scenario into one of the benchmark's samples.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from benchmarks.suites.base import Sample
from pydantic import ValidationError

from demo.api.schemas import ExpectedCall, PromptInput, Scenario

SCENARIO_DIR = Path(__file__).parent / "scenarios"


def load_scenarios(directory: Path = SCENARIO_DIR) -> dict[str, Scenario]:
    """All scenarios by id, in alphabetical order. A broken file stops the server at startup."""
    scenarios: dict[str, Scenario] = {}
    for path in sorted(directory.glob("*.yaml")):
        try:
            scenario = Scenario.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        except (yaml.YAMLError, ValidationError) as exc:
            raise ValueError(f"{path.name} is not a valid scenario: {exc}") from exc
        if scenario.id != path.stem:
            raise ValueError(f"{path.name} has the id {scenario.id!r}; both must be the same")
        scenarios[scenario.id] = scenario
    if not scenarios:
        raise ValueError(f"no scenarios in {directory}")
    return scenarios


def prompt_sample(prompt: PromptInput) -> Sample:
    """Any input as a benchmark sample, without an answer key."""
    return Sample(
        id="custom",
        suite="demo",
        task="contains",
        query=prompt.query,
        true_profile="",
        gold={},
        system=({"id": "system", "text": prompt.system, "required": True},),
        history=tuple(m.model_dump() for m in prompt.history),
        docs=tuple(d.model_dump() for d in prompt.docs),
        tools=tuple(prompt.tool_dicts()),
    )


def scenario_sample(scenario: Scenario) -> Sample:
    """A scenario as a benchmark sample, with its answer key and evidence."""
    base = prompt_sample(scenario)
    expected = scenario.expected
    call = isinstance(expected, ExpectedCall)
    return Sample(
        id=scenario.id,
        suite="demo",
        task="tool_call" if call else "contains",
        query=base.query,
        true_profile="",
        gold={"name": expected.tool_name, "arguments": expected.arguments}
        if call
        else {"answer": expected},
        evidence_text=tuple(scenario.evidence),
        evidence_tools=(expected.tool_name,) if call else (),
        system=base.system,
        history=base.history,
        docs=base.docs,
        tools=base.tools,
    )
