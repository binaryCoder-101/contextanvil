"""Shared test fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def tokenizer_fixtures() -> dict[str, Any]:
    """Texts, chat messages and tool schemas used to check token counts."""
    return json.loads((FIXTURES / "tokenizer_fixtures.json").read_text(encoding="utf-8"))
