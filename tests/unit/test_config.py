from __future__ import annotations

from pathlib import Path

import pytest

from contextanvil import AssemblerConfig, ConfigError, Section
from contextanvil.config import context_window, preset_budget


def test_defaults() -> None:
    cfg = AssemblerConfig()
    assert cfg.budget is None
    assert cfg.history.keep_recent_turns == 4
    assert cfg.ordering == "cache_friendly"


def test_from_dict() -> None:
    cfg = AssemblerConfig.from_dict(
        {
            "model": "gpt-4o-mini",
            "budget": {"total": 8000, "reserve_output": 1000, "sections": {"docs": {"max": 5000}}},
            "history": {"keep_recent_turns": 2},
            "ordering": "relevance",
        }
    )
    assert cfg.budget is not None
    assert cfg.budget.available == 7000
    assert cfg.budget.limit_for(Section.DOCS).max == 5000
    assert cfg.history.keep_recent_turns == 2


@pytest.mark.parametrize(
    "data",
    [
        {"unknown_key": 1},
        {"ordering": "random"},
        {"budget": {"total": 10, "reserve_output": 20}},
        {"history": {"keep_recent_turns": -1}},
    ],
)
def test_from_dict_invalid(data: dict[str, object]) -> None:
    with pytest.raises(ConfigError):
        AssemblerConfig.from_dict(data)


def test_from_yaml(tmp_path: Path) -> None:
    path = tmp_path / "contextanvil.yaml"
    path.write_text(
        "model: gpt-4o\nbudget:\n  total: 4000\n  reserve_output: 500\n", encoding="utf-8"
    )
    cfg = AssemblerConfig.from_yaml(path)
    assert cfg.model == "gpt-4o"
    assert cfg.budget is not None and cfg.budget.available == 3500


def test_from_yaml_empty_file_gives_defaults(tmp_path: Path) -> None:
    path = tmp_path / "empty.yaml"
    path.write_text("", encoding="utf-8")
    assert AssemblerConfig.from_yaml(path) == AssemblerConfig()


@pytest.mark.parametrize("content", ["- a list\n- not a mapping\n", "key: [unclosed\n"])
def test_from_yaml_invalid(tmp_path: Path, content: str) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigError):
        AssemblerConfig.from_yaml(path)


def test_from_yaml_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        AssemblerConfig.from_yaml(tmp_path / "missing.yaml")


def test_config_hash_is_stable_and_sensitive() -> None:
    a = AssemblerConfig.from_dict({"budget": {"total": 8000, "sections": {"docs": {"max": 10}}}})
    b = AssemblerConfig.from_dict({"budget": {"sections": {"docs": {"max": 10}}, "total": 8000}})
    c = AssemblerConfig.from_dict({"budget": {"total": 8001, "sections": {"docs": {"max": 10}}}})
    assert a.config_hash() == b.config_hash()
    assert a.config_hash() != c.config_hash()
    assert len(a.config_hash()) == 16


def test_config_hash_changes_with_any_field() -> None:
    assert AssemblerConfig().config_hash() == AssemblerConfig().config_hash()
    assert AssemblerConfig().config_hash() != AssemblerConfig(ordering="relevance").config_hash()


@pytest.mark.parametrize(
    ("model", "window"),
    [
        ("gpt-4o-mini", 128_000),
        ("openai/gpt-4o-2024-08-06", 128_000),
        ("gpt-4", 8_192),
        ("gpt-4-turbo", 128_000),
        ("claude-sonnet-4", 200_000),
        ("totally-unknown", None),
    ],
)
def test_context_window(model: str, window: int | None) -> None:
    assert context_window(model) == window


def test_preset_budget() -> None:
    small = preset_budget("gpt-4")
    assert small is not None and small.total == 8_192 and small.reserve_output == 1_024
    large = preset_budget("gpt-4o")
    assert large is not None and large.reserve_output == 4_096
    assert preset_budget("unknown-model") is None


@pytest.mark.parametrize(
    "data",
    [
        {"scoring": {"history_recency_weight": 0, "history_similarity_weight": 0}},
        {"compression": {"truncate_ratios": [0.5], "truncate_utility_factors": [0.6, 0.3]}},
        {"compression": {"truncate_ratios": [1.5], "truncate_utility_factors": [0.6]}},
        {"compression": {"truncate_ratios": [0.5], "truncate_utility_factors": [1.6]}},
        {"doc_template": "<doc>{id}</doc>"},
        {"docs_role": "assistant"},
        {"history": {"recent_min_score": 2}},
    ],
    ids=[
        "zero-weights",
        "ratio-length",
        "ratio-range",
        "utility-range",
        "no-text",
        "role",
        "floor",
    ],
)
def test_m2_settings_are_validated(data: dict[str, object]) -> None:
    with pytest.raises(ConfigError):
        AssemblerConfig.from_dict(data)


def test_m2_settings_defaults() -> None:
    cfg = AssemblerConfig()
    assert cfg.scoring.half_life_turns == 6
    assert cfg.compression.truncate_ratios == (0.5, 0.25)
    assert cfg.compression.minify_utility_factor == 0.85
    assert cfg.history.recent_min_score == 0.9
    assert cfg.docs_role == "user"
