"""The latency script: its settings are valid, and a feature that did not run is not measured."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from benchmarks import latency


@pytest.mark.parametrize("name", list(latency.FEATURES))
def test_every_setting_is_a_valid_config(name: str, tmp_path: Path) -> None:
    config = latency.feature_config(latency.FEATURES[name], tmp_path)
    assert config.scorer_timeout_s == latency.NO_LIMIT_S
    default = latency.feature_config({}, tmp_path)
    assert (config == default) == (name == "default")


def test_the_default_is_measured_on_a_full_request() -> None:
    questions, _ = latency.request()  # checks the number of documents, tools and messages
    assert len(questions) >= 6
    loading, fresh, again = latency.measure({})
    assert loading > 0
    assert fresh > 0
    assert again > 0


def test_a_fallback_is_an_error() -> None:
    def build() -> Any:
        return SimpleNamespace(report=SimpleNamespace(warnings=["EmbeddingScorer failed: x"]))

    with pytest.raises(RuntimeError, match="did not run"):
        latency.timed(build)
