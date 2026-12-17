"""Routing: use less context for requests that need less.

A rule router looks at each query and picks a profile before anything is scored. The system
prompt is modular, so its optional parts are chosen per query too.

Runs offline (no LLM calls, no models). Run with:  uv run python examples/05_routing.py
"""

from __future__ import annotations

from typing import Any

from contextanvil import Assembler, VariantKind

CONFIG: dict[str, Any] = {
    "model": "gpt-4o-mini",
    "budget": {"total": 2000, "reserve_output": 500},
    "routing": {
        "router": "rules",
        "profiles": {
            "chitchat": {
                "sections_enabled": {"docs": False, "tools": False},
                "budget_scale": 0.25,
                "model_hint": "small",
            },
            "lookup": {"sections_enabled": {"tools": False}},
            "action": {"section_limits": {"tools": {"min": 60}}, "model_hint": "large"},
        },
        # The first rule that matches wins. The greeting pattern is anchored with ^ and $, so
        # "Hi, please cancel my order" is not small talk.
        "rules": [
            {"profile": "chitchat", "patterns": [r"^(hi|hello|hey|thanks|thank you)[!. ]*$"]},
            {"profile": "action", "keywords": ["cancel", "refund my", "change my"]},
            {"profile": "lookup", "patterns": [r"^(what|how|when|where|do|does)\b"]},
        ],
    },
}

SYSTEM: list[str | dict[str, Any]] = [
    "You are a support agent for an online home-goods shop.",
    {"id": "safety", "text": "Never change an order before the customer confirms it."},
    {
        "id": "cancel-steps",
        "text": "To cancel an order: look it up, check it has not shipped, confirm, then cancel.",
        "required": False,
        "priority": 0.0,
    },
    {
        "id": "shipping-style",
        "text": "For shipping questions, always give a range of days and mention tracking.",
        "required": False,
        "priority": 0.0,
    },
]

DOCS = [
    {"id": "shipping", "text": "Shipping takes 3 to 7 business days. Express takes 1 to 2."},
    {"id": "cancellation", "text": "You can cancel an order until it ships. Refunds take 5 days."},
    {"id": "gift-cards", "text": "Gift cards never expire and cannot be exchanged for cash."},
]


def tool(name: str, description: str) -> dict[str, Any]:
    parameters = {"type": "object", "properties": {"order_id": {"type": "string"}}}
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": parameters},
    }


TOOLS = [
    tool("cancel_order", "Cancel an order that has not shipped."),
    tool("lookup_order", "Look up the status of an order."),
]

QUERIES = [
    "Hello!",
    "How long does shipping take?",
    "Please cancel my order 7781.",
    "My lamp arrived broken.",  # no rule matches: the default profile
]


def main() -> None:
    assembler = Assembler.from_config(CONFIG)
    for query in QUERIES:
        result = assembler.build(query=query, system=SYSTEM, docs=DOCS, tools=TOOLS)
        kept: dict[str, list[str]] = {"system": [], "docs": [], "tools": []}
        for d in result.report.decisions:
            if d.section.value in kept and d.decision is not VariantKind.DROPPED:
                # Modules without an id get a generated one such as "system-3f2a...".
                kept[d.section.value].append(
                    "(persona)" if d.item_id.startswith("system-") else d.item_id
                )
        route = result.route
        print(f"{query}")
        print(f"  profile {route.profile} ({route.reason}), model hint: {route.model_hint}")
        print(f"  {result.total_tokens} tokens, limit {result.report.budget_effective}")
        for section, names in kept.items():
            print(f"  {section + ':':<8}{', '.join(names) or '-'}")
        print()


if __name__ == "__main__":
    main()
