"""A LangGraph node that assembles the context for the node that calls the LLM.

Put it in front of that node. In an agent, the tools go back to it, so that every call to the
LLM gets a prompt that fits. The chat in the graph's state is only read, never shortened.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Mapping, Sequence
from typing import Any, TypedDict, cast

from contextanvil.assembler import Assembler
from contextanvil.errors import MissingExtraError
from contextanvil.integrations.messages import from_messages, pin_tools, tools_in_use
from contextanvil.normalize import SystemInput
from contextanvil.scorers.base import item_text
from contextanvil.types import Item, Section


class AssembledContext(TypedDict):
    """What the node writes to the state. Plain JSON data, so checkpoints can store it."""

    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]]
    report: dict[str, Any]


def _langchain(module: str) -> Any:
    try:
        return importlib.import_module(f"langchain_core.{module}")
    except ImportError as exc:
        raise MissingExtraError("langgraph", "Using LangChain objects") from exc


def _messages(messages: Sequence[Any]) -> list[Mapping[str, Any]]:
    if all(isinstance(m, Mapping) for m in messages):
        return list(messages)
    return _langchain("messages").convert_to_openai_messages(list(messages))


def _tool(tool: Any) -> Mapping[str, Any] | Item:
    if isinstance(tool, Mapping | Item):
        return cast(Mapping[str, Any] | Item, tool)
    return _langchain("utils.function_calling").convert_to_openai_tool(tool)


def _doc(doc: Any) -> Any:
    """A LangChain ``Document`` as a dict; anything else unchanged."""
    if not hasattr(doc, "page_content"):
        return doc
    found = {"text": doc.page_content, "metadata": doc.metadata}
    return {"id": doc.id, **found} if getattr(doc, "id", None) else found


def _read(state: Any, key: str) -> Any:
    if isinstance(state, Mapping):
        return cast(Mapping[str, Any], state).get(key)
    return getattr(state, key, None)


def _join_system(system: SystemInput, found: list[Item]) -> SystemInput:
    """The fixed system prompt, then the system messages of the chat."""
    if not system:
        return found
    if not found:
        return system
    if isinstance(system, str):
        return [Item(section=Section.SYSTEM, content=system, pinned=True), *found]
    if all(isinstance(entry, Item) for entry in system):
        return [*system, *found]
    return [*system, *(item_text(item) for item in found)]  # modules share one message


def context_node(
    assembler: Assembler,
    *,
    system: SystemInput = None,
    tools: Sequence[Any] | None = None,
    messages_key: str = "messages",
    docs_key: str = "docs",
    output_key: str = "context",
) -> Callable[[Any], dict[str, AssembledContext]]:
    """A node that reads the chat and the documents from the state and writes a fitting prompt.

    ``tools`` are OpenAI tool dicts or LangChain tools. The state may hold LangChain messages
    and ``Document`` objects or plain dicts; ``docs_key`` may be missing. The node writes an
    :class:`AssembledContext` to ``output_key``: pass its ``messages`` and ``tools`` to the LLM.

    Example:
        >>> from contextanvil import Budget
        >>> node = context_node(Assembler("gpt-4o-mini", Budget(total=300)), system="Be brief.")
        >>> state = {"messages": [{"role": "user", "content": "How long do refunds take?"}],
        ...          "docs": ["Refunds take 5 business days."]}
        >>> [m["role"] for m in node(state)["context"]["messages"]]
        ['system', 'user', 'user']
    """
    schemas = [_tool(tool) for tool in tools or []]

    def assemble_context(state: Any) -> dict[str, AssembledContext]:
        chat = from_messages(_messages(_read(state, messages_key) or []))
        docs: list[Any] = list(_read(state, docs_key) or [])
        result = assembler.build(
            query=chat["query"],
            system=_join_system(system, chat["system"]),
            history=chat["history"],
            docs=[_doc(doc) for doc in docs],
            tools=pin_tools(schemas, tools_in_use(chat["history"])),
        )
        return {
            output_key: AssembledContext(
                messages=result.messages, tools=result.tools, report=result.report.to_dict()
            )
        }

    return assemble_context
