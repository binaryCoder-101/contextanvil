"""An agent with 120 tools, where every call to the model has to fit into 900 tokens.

The agent looks up an order, refunds it and answers. The whole chat and all the tools are
passed to every call; ContextAnvil picks what is sent.

By default the model's answers are scripted: no key, no cost. Needs the ``llm`` extra:

    uv run python examples/03_many_tools_agent.py

To use a real model, which costs money, set its name and the key of its provider:

    CONTEXTANVIL_EXAMPLE_MODEL=gpt-4o-mini uv run python examples/03_many_tools_agent.py
"""

from __future__ import annotations

import json
import os
from typing import Any

from contextanvil import Assembler, Budget, SectionLimit
from contextanvil.integrations.litellm import completion
from contextanvil.integrations.messages import from_messages

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")  # no download when it starts
REAL_MODEL = os.environ.get("CONTEXTANVIL_EXAMPLE_MODEL")
MODEL = REAL_MODEL or "gpt-4o-mini"


def tool(name: str, description: str, *parameters: str) -> dict[str, Any]:
    fields = {p: {"type": "string", "description": f"The {p}."} for p in parameters}
    schema = {"type": "object", "properties": fields, "required": list(parameters)}
    function = {"name": name, "description": description, "parameters": schema}
    return {"type": "function", "function": function}


THINGS = ["address", "calendar", "camera", "contact", "document", "email", "employee"]
THINGS += ["invoice", "lamp", "playlist", "printer", "project", "report", "room", "survey"]
THINGS += ["task", "ticket", "vehicle", "visitor", "website"]
ACTIONS = {
    "create": "Create a new {}.",
    "delete": "Delete a {} for good.",
    "list": "List every {} in the workspace.",
    "rename": "Give a {} another name.",
    "share": "Share a {} with a colleague.",
    "archive": "Move a {} to the archive.",
}
TOOLS = [
    tool(f"{action}_{thing}", text.format(thing), f"{thing}_id")
    for thing in THINGS
    for action, text in ACTIONS.items()
]
TOOLS[40] = tool("lookup_order", "Look up an order: its status and what was paid.", "order_id")
TOOLS[90] = tool("refund_order", "Refund an order to the customer.", "order_id", "amount")

ORDERS = {"A17": {"order_id": "A17", "status": "lost by the carrier", "paid": "49.00 USD"}}


def run_tool(name: str, arguments: dict[str, Any]) -> str:
    """The agent's tools. A real agent would call its own services here."""
    order = ORDERS.get(str(arguments.get("order_id")))
    if name not in ("lookup_order", "refund_order"):
        return json.dumps({"error": f"{name} is not part of this example"})
    if order is None:
        return json.dumps({"error": "no such order"})
    if name == "lookup_order":
        return json.dumps(order)
    return json.dumps({"refunded": arguments.get("amount"), "order_id": order["order_id"]})


def scripted(call_id: str, name: str, **arguments: str) -> dict[str, Any]:
    function = {"name": name, "arguments": json.dumps(arguments)}
    return {"mock_tool_calls": [{"id": call_id, "type": "function", "function": function}]}


# LiteLLM returns these instead of calling a model.
SCRIPT: list[dict[str, Any]] = [
    scripted("call_1", "lookup_order", order_id="A17"),
    scripted("call_2", "refund_order", order_id="A17", amount="49.00 USD"),
    {"mock_response": "Your order was lost on the way, so I refunded the 49.00 USD you paid."},
]

assembler = Assembler(
    MODEL, Budget(total=900, reserve_output=300, sections={"tools": SectionLimit(max=300)})
)
chat: list[dict[str, Any]] = [
    {"role": "system", "content": "You are a support agent. Look an order up before refunding."},
    {"role": "user", "content": "My order A17 never arrived. Please refund the order."},
]

print(f"Model: {REAL_MODEL or 'scripted answers'}")
print(f"{len(TOOLS)} tools, at most {assembler.budget.available} tokens for each prompt\n")

for step in range(6):  # a real model may need another number of steps, but not endlessly many
    options = {} if REAL_MODEL else SCRIPT[step]
    response, report = completion(
        MODEL, **from_messages(chat), tools=TOOLS, assembler=assembler, max_tokens=300, **options
    )
    kept = [d.item_id for d in report.decisions if d.section == "tools" and d.tokens_final]
    print(f"Call {step + 1}: {report.tokens_before:,} -> {report.tokens_after} tokens")
    print(f"  Tools sent: {', '.join(kept)}")

    answer = response.choices[0].message
    if not answer.tool_calls:
        print(f"  Answer: {answer.content}")
        break
    chat.append(answer.model_dump(include={"role", "content", "tool_calls"}))
    for call in answer.tool_calls:
        output = run_tool(call.function.name, json.loads(call.function.arguments))
        print(f"  {call.function.name}({call.function.arguments}) -> {output}")
        chat.append({"role": "tool", "tool_call_id": call.id, "content": output})
