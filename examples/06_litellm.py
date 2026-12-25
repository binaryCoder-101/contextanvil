"""Call a model through LiteLLM, let the router choose which one, and stream the answer.

By default the answers are scripted: no key, no cost. Needs the ``llm`` extra:

    uv run python examples/06_litellm.py

To use real models, which costs money, set CONTEXTANVIL_EXAMPLE_MODEL and its provider's key.
CONTEXTANVIL_EXAMPLE_SMALL_MODEL may name a cheaper model for small talk.
"""

from __future__ import annotations

import os
from typing import Any

from contextanvil import Assembler
from contextanvil.integrations.litellm import completion

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")  # no download when it starts
REAL_MODEL = os.environ.get("CONTEXTANVIL_EXAMPLE_MODEL")
MODEL = REAL_MODEL or "gpt-4o"
SMALL_MODEL = os.environ.get("CONTEXTANVIL_EXAMPLE_SMALL_MODEL") or REAL_MODEL or "gpt-4o-mini"

config: dict[str, Any] = {
    "model": MODEL,
    "budget": {"total": 1500, "reserve_output": 200},
    "routing": {
        "router": "rules",
        "profiles": {
            "smalltalk": {"sections_enabled": {"docs": False}, "model_hint": "small"},
        },
        "rules": [{"profile": "smalltalk", "patterns": [r"^(hi|hello|thanks)[!. ]*$"]}],
    },
}
assembler = Assembler.from_config(config)
docs = ["Refunds take 5 business days.", "Standard shipping takes 3 to 7 business days."]
QUESTIONS = {
    "Hello!": "Hi! How can I help?",
    "How long do refunds take?": "Refunds take 5 business days.",
}

for question, scripted in QUESTIONS.items():
    options = {} if REAL_MODEL else {"mock_response": scripted}
    stream, report = completion(
        MODEL,
        query=question,
        system="You are a support agent. Answer in one sentence.",
        docs=docs,
        assembler=assembler,
        hint_models={"small": SMALL_MODEL},  # the profile's hint -> the model to call
        stream=True,
        max_tokens=200,
        **options,
    )
    print(f"> {question}")
    model = ""
    for chunk in stream:
        model = chunk.model
        print(chunk.choices[0].delta.content or "", end="")
    print(f"\n  ({model}, {report.tokens_after} prompt tokens)\n")
