"""Routers with real models. Downloads them on first use; skipped unless asked for:

uv run pytest -m integration tests/integration
"""

from __future__ import annotations

import pytest

from contextanvil import AssemblerConfig, Inventory
from contextanvil.routing import build_router, run_router

pytestmark = pytest.mark.integration

ROUTING = {
    "profiles": {
        "chitchat": {"description": "greetings, thanks or small talk"},
        "lookup": {"description": "a question about a policy or a product"},
    },
    "examples": {
        "chitchat": ["hi there", "hello!", "thanks, that's all", "good morning"],
        "lookup": [
            "what is your return policy?",
            "do you ship to Canada?",
            "how long does delivery take?",
        ],
    },
    "timeout_ms": 10_000,  # these tests check the decisions, not the speed
}


@pytest.mark.parametrize(
    ("router", "module"), [("embedding", "sentence_transformers"), ("zeroshot", "transformers")]
)
def test_real_model_separates_small_talk_from_questions(router: str, module: str) -> None:
    pytest.importorskip(module)
    config = AssemblerConfig.from_dict({"routing": {**ROUTING, "router": router}}).routing
    model = build_router(config)
    inventory = Inventory(sections={}, budget_available=1000)
    for query, expected in (
        ("hey, good evening", "chitchat"),
        ("How long does shipping to Canada take?", "lookup"),
    ):
        decision, warnings = run_router(model, query, inventory, config)
        assert (decision.profile, warnings) == (expected, [])
        assert run_router(model, query, inventory, config)[0] == decision
