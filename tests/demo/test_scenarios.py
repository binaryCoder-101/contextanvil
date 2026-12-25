"""The scenario files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from demo.api import build_scenarios
from demo.api.scenarios import SCENARIO_DIR, load_scenarios
from demo.api.schemas import Scenario
from pydantic import ValidationError


def minimal(**changes: Any) -> dict[str, Any]:
    return {
        "id": "s",
        "title": "T",
        "description": "D",
        "query": "Q?",
        "expected": "A",
        "source": "me",
        **changes,
    }


def test_the_four_scenarios_have_the_planned_sizes() -> None:
    sizes = {
        s.id: (len(s.history) // 2, len(s.docs), len(s.tools)) for s in load_scenarios().values()
    }
    assert sizes == {
        "long-chat": (50, 0, 0),
        "many-tools-agent": (0, 0, 120),
        "research-qa": (0, 40, 0),
        "support-bot": (30, 12, 60),
    }


def test_the_long_chat_mentions_the_code_only_in_the_fourth_turn() -> None:
    history = load_scenarios()["long-chat"].history
    turns = [i // 2 + 1 for i, m in enumerate(history) if "KTR-4482" in m.content]
    assert turns == [4]


@pytest.mark.parametrize("build", [build_scenarios.many_tools_agent, build_scenarios.research_qa])
def test_the_files_from_public_data_are_what_the_script_builds(build: Any) -> None:
    data = build()
    path = SCENARIO_DIR / f"{data['id']}.yaml"
    assert path.read_text(encoding="utf-8") == build_scenarios.to_yaml(data)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"evidence": ["not there"]}, "is in no message and no document"),
        ({"expected": {"tool_name": "x", "arguments": {}}}, "is not in 'tools'"),
        ({"extra": 1}, "Extra inputs"),
        ({"history": [{"role": "system", "content": "x"}]}, "user"),
        (
            {
                "expected": {"tool_name": "t", "arguments": {"b": [1]}},
                "tools": [{"function": {"name": "t", "parameters": {"properties": {"a": {}}}}}],
            },
            "are not parameters",
        ),
    ],
)
def test_an_impossible_scenario_is_refused(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Scenario.model_validate(minimal(**changes))


def test_a_broken_file_is_named(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no scenarios"):
        load_scenarios(tmp_path)
    (tmp_path / "other.yaml").write_text(yaml.safe_dump(minimal()))
    with pytest.raises(ValueError, match=r"other\.yaml has the id 's'"):
        load_scenarios(tmp_path)
    (tmp_path / "other.yaml").write_text("id: [")
    with pytest.raises(ValueError, match=r"other\.yaml is not a valid scenario"):
        load_scenarios(tmp_path)
