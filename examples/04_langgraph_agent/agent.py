"""A LangGraph agent whose prompt is assembled before every call to the model.

    START -> search -> context -> model -> (tools -> context -> model ...) -> END

``context`` is ContextAnvil's node. The chat in the graph's state is never shortened; only what
the model gets is.

By default the model's answers are scripted: no key, no cost. Needs the ``langgraph`` and
``llm`` extras:

    uv run python examples/04_langgraph_agent/agent.py

To use a real model, which costs money, set CONTEXTANVIL_EXAMPLE_MODEL and its provider's key.
"""

from __future__ import annotations

import json
import os
from typing import Any

from langchain_core.documents import Document
from langchain_core.messages import convert_to_messages
from langchain_core.tools import tool
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from contextanvil import Assembler, Budget
from contextanvil.integrations.langgraph import AssembledContext, context_node
from contextanvil.integrations.litellm import load_litellm

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")  # no download when it starts
REAL_MODEL = os.environ.get("CONTEXTANVIL_EXAMPLE_MODEL")
MODEL = REAL_MODEL or "gpt-4o-mini"


class State(MessagesState):
    docs: list[Document]
    context: AssembledContext


@tool
def order_status(order_id: str) -> str:
    """Look up the delivery status of an order."""
    return f"Order {order_id}: sent 9 days ago, no tracking update for 8 days."


@tool
def play_music(song: str) -> str:
    """Play a song on the shop's speakers."""
    return f"Playing {song}."


@tool
def book_repair(product: str) -> str:
    """Book a warranty repair for a broken product."""
    return f"Repair booked for {product}."


TOOLS = [order_status, play_music, book_repair]
ARTICLES = [
    Document(
        id="lost-orders",
        page_content="An order counts as lost after 7 days without a tracking update. The "
        "customer then chooses a refund or a new delivery.",
    ),
    Document(id="gift-cards", page_content="Gift cards never expire. " * 20),
    Document(id="opening-hours", page_content="The shop is open from 9 to 18. " * 20),
]


def search(state: State) -> dict[str, Any]:
    """A real agent would search its documents here. This one hands over all of them."""
    return {"docs": ARTICLES}


def scripted_answer(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Options that make LiteLLM return an answer instead of calling a model."""
    if messages[-1]["role"] == "tool":
        return {"mock_response": "Your order counts as lost. Refund or a new delivery?"}
    function = {"name": "order_status", "arguments": json.dumps({"order_id": "B42"})}
    return {"mock_tool_calls": [{"id": "call_1", "type": "function", "function": function}]}


def model(state: State) -> dict[str, Any]:
    context = state["context"]
    options = {} if REAL_MODEL else scripted_answer(context["messages"])
    if context["tools"]:
        options["tools"] = context["tools"]
    response = load_litellm().completion(
        model=MODEL, messages=context["messages"], max_tokens=200, **options
    )
    answer = response.choices[0].message
    reply = answer.model_dump(include={"role", "content", "tool_calls"})
    return {"messages": convert_to_messages([reply])}


assembler = Assembler(MODEL, Budget(total=500, reserve_output=200))
graph = StateGraph(State)
graph.add_node("search", search)
graph.add_node(
    "context", context_node(assembler, system="You are a support agent for a shop.", tools=TOOLS)
)
graph.add_node("model", model)
graph.add_node("tools", ToolNode(TOOLS))
graph.add_edge(START, "search")
graph.add_edge("search", "context")
graph.add_edge("context", "model")
graph.add_conditional_edges("model", tools_condition, {"tools": "tools", END: END})
graph.add_edge("tools", "context")
app = graph.compile()

if __name__ == "__main__":
    print(f"Model: {REAL_MODEL or 'scripted answers'}")
    question = {"role": "user", "content": "Where is my order B42? Is the order lost?"}
    for update in app.stream(
        {"messages": [question]}, {"recursion_limit": 20}, stream_mode="updates"
    ):
        for node, change in update.items():
            if node == "context":
                report = change["context"]["report"]
                kept = [d["item_id"] for d in report["decisions"] if d["tokens_final"]]
                sizes = f"{report['tokens_before']} -> {report['tokens_after']} tokens"
                print(f"context: {sizes}, kept {', '.join(kept)}")
            for message in change.get("messages", []):
                calls = [f"{c['name']}({c['args']})" for c in getattr(message, "tool_calls", ())]
                print(f"{node}: {', '.join(calls) or message.content}")
