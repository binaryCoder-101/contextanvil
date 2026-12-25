"""Split an ordinary chat (a list of OpenAI-format messages) into the inputs of ``build()``."""

from __future__ import annotations

import copy
from collections.abc import Collection, Mapping, Sequence
from typing import Any, TypedDict, cast

from contextanvil.errors import InputError
from contextanvil.normalize import (
    AFTER_QUERY,
    BACKGROUND,
    HistoryInput,
    ToolsInput,
    follows_query,
    tool_name,
)
from contextanvil.scorers.base import item_text
from contextanvil.types import Item, Section

SYSTEM_ROLES = frozenset({"system", "developer"})


class ChatInput(TypedDict):
    """Three of the arguments of :meth:`contextanvil.Assembler.build`."""

    query: Item
    system: list[Item]
    history: list[Item]


def _called_tools(message: Mapping[str, Any]) -> list[str]:
    calls: object = message.get("tool_calls")
    entries = cast(list[object], calls) if isinstance(calls, list) else []
    names = [tool_name(cast(Mapping[str, Any], c)) for c in entries if isinstance(c, Mapping)]
    return [name for name in names if name is not None]


def _background(messages: Sequence[Mapping[str, Any]]) -> str:
    """What was said in the last turn of ``messages``, and the names of the tools it used."""
    asked = [i for i, message in enumerate(messages) if message["role"] == "user"]
    parts: list[str] = []
    for message in messages[asked[-1] if asked else len(messages) :]:
        if message["role"] in ("user", "assistant"):
            if message.get("content"):
                parts.append(item_text(Item(section=Section.HISTORY, content=dict(message))))
            parts += _called_tools(message)
    return "\n".join(parts)


def tools_in_use(history: HistoryInput) -> set[str]:
    """Names of the tools called since the query, for a history from :func:`from_messages`."""
    return {
        name
        for item in history or []
        if isinstance(item, Item) and follows_query(item) and isinstance(item.content, dict)
        for name in _called_tools(item.content)
    }


def pin_tools(tools: ToolsInput, names: Collection[str]) -> ToolsInput:
    """``tools``, with the ones in ``names`` marked as pinned, so that they are always kept."""
    if not names or not isinstance(tools, Sequence):
        return tools

    def pin(tool: Mapping[str, Any] | Item) -> Mapping[str, Any] | Item:
        if isinstance(tool, Item):
            return tool.model_copy(update={"pinned": True}) if tool.id in names else tool
        name = tool_name(tool) if isinstance(tool, Mapping) else None  # pyright: ignore[reportUnnecessaryIsInstance]
        if name is None or name not in names:
            return tool
        return Item(id=name, section=Section.TOOLS, content=dict(tool), pinned=True)

    return [pin(tool) for tool in tools]


def _item(section: Section, message: Mapping[str, Any], *, pinned: bool, after: bool) -> Item:
    content = message.get("content")
    plain = isinstance(content, str) and set(message) <= {"role", "content"}
    return Item(
        section=section,
        content=cast(str, content) if plain else copy.deepcopy(dict(message)),
        role=message["role"],
        pinned=pinned,
        metadata={AFTER_QUERY: True} if after else {},
    )


def from_messages(messages: Sequence[Mapping[str, Any]]) -> ChatInput:
    """The arguments ``query``, ``system`` and ``history`` for a chat.

    * System messages at the start are the system prompt. Later ones stay where they are and
      are never dropped.
    * The last user message is the query. Everything before it is history.
    * What follows the query, usually an agent's tool calls and their results, stays after it.
      The latest step is always kept; earlier ones can be dropped if the budget is too small.
    * The turn before the query is attached to it. If no document or no tool matches the query
      itself ("Yes, please do that"), it is used to find them.

    Example:
        >>> chat = [{"role": "system", "content": "Be brief."},
        ...         {"role": "user", "content": "Hi!"},
        ...         {"role": "assistant", "content": "Hello!"},
        ...         {"role": "user", "content": "How long do refunds take?"}]
        >>> parts = from_messages(chat)
        >>> parts["query"].content
        'How long do refunds take?'
        >>> from contextanvil import Assembler, Budget
        >>> result = Assembler("gpt-4o-mini", Budget(total=200)).build(**parts)
        >>> result.messages == chat
        True

    Raises:
        InputError: a message is not a dict with a ``role``, or there is no user message.
    """
    roles: list[str] = []
    for i, message in enumerate(messages):
        role = message.get("role") if isinstance(message, Mapping) else None  # pyright: ignore[reportUnnecessaryIsInstance]
        if not isinstance(role, str) or not role:
            raise InputError(f"messages[{i}] must be a dict with a 'role'")
        roles.append(role)
    if "user" not in roles:
        raise InputError("the messages contain no user message, so there is no question to answer")

    start = next(i for i, role in enumerate(roles) if role not in SYSTEM_ROLES)
    asked = len(roles) - 1 - roles[::-1].index("user")
    # The latest step: the last assistant message and the tool results that answer it.
    steps = [i for i in range(asked + 1, len(roles)) if roles[i] == "assistant"]
    latest = steps[-1] if steps else asked + 1

    query = _item(Section.QUERY, messages[asked], pinned=True, after=False)
    if background := _background(messages[start:asked]):
        query = query.model_copy(update={"metadata": {BACKGROUND: background}})
    return ChatInput(
        query=query,
        system=[
            _item(Section.SYSTEM, message, pinned=True, after=False)
            for message in messages[:start]
            if message.get("content")
        ],
        history=[
            _item(
                Section.HISTORY,
                messages[i],
                pinned=roles[i] in SYSTEM_ROLES or i >= latest,
                after=i > asked,
            )
            for i in range(start, len(roles))
            if i != asked
        ],
    )
