"""These tests need the dependency group ``demo``. Nothing leaves this computer."""

from __future__ import annotations

import importlib.util

import pytest

NEEDED = ("fastapi", "httpx", "litellm", "pyarrow", "sse_starlette", "upstash_redis")
if any(importlib.util.find_spec(name) is None for name in NEEDED):
    collect_ignore_glob = ["*.py"]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
