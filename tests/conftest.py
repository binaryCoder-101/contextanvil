"""Shared test fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from contextanvil import _shared, cache

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def tokenizer_fixtures() -> dict[str, Any]:
    """Texts, chat messages and tool schemas used to check token counts."""
    return json.loads((FIXTURES / "tokenizer_fixtures.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fresh_shared_state() -> None:
    """Models and the default cache are shared by a whole program, but not between tests."""
    _shared.forget_models()
    cache._MEMORY.clear()
