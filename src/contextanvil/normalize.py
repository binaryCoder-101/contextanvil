"""Input normalization: turn every accepted input shape into :class:`Item` objects.

Rules (PLAN §4):

* ``system: str`` becomes one pinned system item. A list of only ``Item`` objects is used as
  given, one message per item. A list with at least one string or dict is a *modular* system
  prompt: every entry is a :class:`SystemModule`, and the kept ones share one message.
* ``history`` is a list of OpenAI-format message dicts (or ``Item`` objects). Each message
  becomes one item with ``position`` and ``turn`` in its metadata. An assistant message with
  ``tool_calls`` and the ``tool`` messages answering it share a ``group``, so they are kept or
  dropped together. The legacy ``function_call`` / ``function`` pair is grouped the same way.
* ``docs`` accepts strings, ``{"id", "text", "metadata"}`` dicts or ``Item`` objects.
* ``tools`` accepts OpenAI tool dicts (``{"type": "function", "function": {...}}``), bare
  function dicts (``{"name": ...}``) or ``Item`` objects. A tool's id is its function name.
* ``query`` becomes a pinned query item. It is placed last, except that history ``Item``
  objects with ``metadata={"after_query": True}`` follow it. An agent needs that in the middle
  of its work: the tool calls it made for a question come after the question.
  :func:`contextanvil.integrations.messages.from_messages` sets this, and also the query's
  ``metadata={"background": "..."}``: text of the previous turn. It is used to score the docs
  or the tools if none of them matches the query itself, as for "Yes, please do that".

Ids: items without an explicit id get a content-hash id. If two such items collide (e.g.
two identical "ok" messages), later ones get ``-2``, ``-3``... suffixes in input order.
Explicit ids (doc ids, tool names, ids on ``Item`` objects) must be unique.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, cast

from contextanvil.errors import InputError
from contextanvil.types import Item, Section

SystemInput = str | Sequence[str | Mapping[str, Any] | Item] | None
HistoryInput = Sequence[Mapping[str, Any] | Item] | None
DocsInput = Sequence[str | Mapping[str, Any] | Item] | None
ToolsInput = Sequence[Mapping[str, Any] | Item] | None
QueryInput = str | Item

_DOC_KEYS = frozenset({"id", "text", "metadata"})
_MODULE_KEYS = frozenset({"id", "text", "required", "priority", "stable"})
DEFAULT_PRIORITY = 0.5
AFTER_QUERY = "after_query"
BACKGROUND = "background"


@dataclass(frozen=True)
class SystemModule:
    """How one part of a modular system prompt is scored and rendered.

    Required modules are pinned items. ``priority`` only matters for optional ones.
    ``stable`` modules are placed first so providers can cache them. ``titled`` is true if
    the module was given an id, which can then be shown as a header.
    """

    required: bool = True
    priority: float = DEFAULT_PRIORITY
    stable: bool = True
    titled: bool = False


@dataclass(frozen=True)
class NormalizedInput:
    """The normalized items for one ``build()`` call, plus any warnings found.

    ``modules`` maps item ids to their settings if the system prompt is modular, and is empty
    otherwise.
    """

    system: tuple[Item, ...]
    history: tuple[Item, ...]
    docs: tuple[Item, ...]
    tools: tuple[Item, ...]
    query: Item
    warnings: tuple[str, ...] = field(default=())
    modules: Mapping[str, SystemModule] = field(default_factory=dict[str, SystemModule])

    def all_items(self) -> tuple[Item, ...]:
        """Every item, in section order: system, history, docs, tools, query."""
        return (*self.system, *self.history, *self.docs, *self.tools, self.query)


@dataclass
class _Draft:
    item: Item
    explicit_id: bool
    module: SystemModule | None = None


def _check_sequence(value: object, name: str) -> Sequence[Any]:
    kind = type(value).__name__
    if isinstance(value, str | bytes | Mapping) or not isinstance(value, Sequence):
        raise InputError(f"{name} must be a list, got {kind}")
    return cast(Sequence[Any], value)


def _check_item(item: Item, section: Section, where: str) -> Item:
    if item.section is not section:
        raise InputError(f"{where}: Item {item.id!r} has section {item.section.value!r}")
    return item


def _with_metadata(item: Item, extra: Mapping[str, Any]) -> Item:
    return item.model_copy(update={"metadata": {**item.metadata, **extra}})


def _normalize_system(system: SystemInput) -> list[_Draft]:
    if system is None:
        return []
    if isinstance(system, str):
        if not system:
            return []
        return [_Draft(Item(section=Section.SYSTEM, content=system, pinned=True), False)]
    entries = _check_sequence(system, "system")
    if any(isinstance(entry, str | Mapping) for entry in entries):
        return _normalize_modules(entries)
    drafts: list[_Draft] = []
    for i, entry in enumerate(entries):
        if not isinstance(entry, Item):
            raise InputError(f"system[{i}] must be a str, dict or Item, got {type(entry).__name__}")
        item = _check_item(entry, Section.SYSTEM, f"system[{i}]")
        drafts.append(_Draft(item, not item.has_auto_id))
    return drafts


def _normalize_modules(entries: Sequence[Any]) -> list[_Draft]:
    """A modular system prompt. Modules with empty text are skipped."""
    drafts: list[_Draft] = []
    for i, entry in enumerate(entries):
        where = f"system[{i}]"
        if isinstance(entry, str):
            item = Item(section=Section.SYSTEM, content=entry)
            module = SystemModule()
        elif isinstance(entry, Mapping):
            spec = cast(Mapping[str, Any], entry)
            unknown = sorted(str(key) for key in set(spec) - _MODULE_KEYS)
            if unknown:
                raise InputError(
                    f"{where} has unknown keys {unknown}; allowed: {sorted(_MODULE_KEYS)}"
                )
            text = spec.get("text")
            if not isinstance(text, str):
                raise InputError(f"{where} needs a string 'text'")
            module_id = spec.get("id")
            if module_id is not None and (not isinstance(module_id, str) or not module_id):
                raise InputError(f"{where}['id'] must be a non-empty string")
            item = Item(id=module_id or "", section=Section.SYSTEM, content=text)
            required = _flag(spec, "required", True, where)
            module = _module(spec, required, module_id is not None, where)
        elif isinstance(entry, Item):
            item = _check_item(entry, Section.SYSTEM, where)
            if not isinstance(item.content, str) or item.role not in (None, "system"):
                raise InputError(f"{where}: an Item among system modules must be plain system text")
            module = _module(item.metadata, item.pinned, not item.has_auto_id, where)
        else:
            raise InputError(f"{where} must be a str, dict or Item, got {type(entry).__name__}")
        if not item.content:
            continue
        item = _with_metadata(item, {"position": i}).model_copy(update={"pinned": module.required})
        drafts.append(_Draft(item, module.titled, module))
    return drafts


def _flag(spec: Mapping[str, Any], key: str, default: bool, where: str) -> bool:
    value = spec.get(key, default)
    if not isinstance(value, bool):
        raise InputError(f"{where}[{key!r}] must be true or false")
    return value


def _module(spec: Mapping[str, Any], required: bool, titled: bool, where: str) -> SystemModule:
    priority = spec.get("priority", DEFAULT_PRIORITY)
    if isinstance(priority, bool) or not isinstance(priority, int | float):
        raise InputError(f"{where}['priority'] must be a number")
    if not 0 <= priority <= 1:
        raise InputError(f"{where}['priority'] must be between 0 and 1, got {priority}")
    stable = _flag(spec, "stable", required, where)
    return SystemModule(required, float(priority), stable, titled)


def follows_query(item: Item) -> bool:
    """True for a history item that belongs after the query (see the module docstring)."""
    return item.section is Section.HISTORY and item.metadata.get(AFTER_QUERY) is True


def _message_view(item: Item) -> Mapping[str, Any]:
    """The OpenAI-format message an item represents, used for tool-call pairing."""
    if isinstance(item.content, dict):
        return item.content
    return {"role": item.role, "content": item.content}


def _normalize_history(history: HistoryInput) -> tuple[list[_Draft], list[str]]:
    if history is None:
        return [], []
    drafts: list[_Draft] = []
    warnings: list[str] = []
    users_seen = 0

    for i, entry in enumerate(_check_sequence(history, "history")):
        if isinstance(entry, Item):
            item = _check_item(entry, Section.HISTORY, f"history[{i}]")
            explicit = not item.has_auto_id
        elif isinstance(entry, Mapping):
            message = cast(Mapping[str, Any], entry)
            role = message.get("role")
            if not isinstance(role, str) or not role:
                raise InputError(f"history[{i}] has no 'role'")
            content = message.get("content")
            plain = isinstance(content, str) and set(message) <= {"role", "content"}
            item = Item(
                section=Section.HISTORY,
                content=cast(str, content) if plain else copy.deepcopy(dict(message)),
                role=role,
            )
            explicit = False
        else:
            raise InputError(
                f"history[{i}] must be a message dict or Item, got {type(entry).__name__}"
            )

        role = item.role or _message_view(item).get("role")
        if role == "user":
            users_seen += 1
        # The query starts a new turn, and what follows it belongs to that turn.
        turn = users_seen if follows_query(item) else max(users_seen - 1, 0)
        drafts.append(_Draft(_with_metadata(item, {"position": i, "turn": turn}), explicit))

    _pair_tool_calls(drafts, warnings)
    return drafts, warnings


def _pair_tool_calls(drafts: list[_Draft], warnings: list[str]) -> None:
    """Give each assistant tool call and its results a shared group (in place)."""
    call_groups: dict[str, str] = {}
    pending_function_group: str | None = None

    for draft in drafts:
        item = draft.item
        message = _message_view(item)
        role = item.role or message.get("role")
        position = item.metadata.get("position")
        group: str | None = None

        raw_calls: object = message.get("tool_calls")
        if role == "assistant" and isinstance(raw_calls, list) and raw_calls:
            group = f"tool-call-{position}"
            for call in cast(list[object], raw_calls):
                if isinstance(call, Mapping):
                    call_id = cast(Mapping[str, Any], call).get("id")
                    if isinstance(call_id, str):
                        call_groups[call_id] = group
        elif role == "assistant" and message.get("function_call") is not None:
            group = f"tool-call-{position}"
            pending_function_group = group
        elif role == "tool":
            call_id = message.get("tool_call_id")
            group = call_groups.get(call_id) if isinstance(call_id, str) else None
            if group is None:
                warnings.append(
                    f"history[{position}]: tool result {call_id!r} has no matching assistant "
                    "tool call; it is treated as a standalone message."
                )
        elif role == "function":
            group = pending_function_group
            pending_function_group = None
            if group is None:
                warnings.append(
                    f"history[{position}]: function result has no matching function_call; "
                    "it is treated as a standalone message."
                )

        if group is not None and item.group is None:
            draft.item = item.model_copy(update={"group": group})


def _normalize_docs(docs: DocsInput) -> list[_Draft]:
    if docs is None:
        return []
    drafts: list[_Draft] = []
    for i, entry in enumerate(_check_sequence(docs, "docs")):
        if isinstance(entry, Item):
            item = _check_item(entry, Section.DOCS, f"docs[{i}]")
            drafts.append(_Draft(_with_metadata(item, {"position": i}), not item.has_auto_id))
        elif isinstance(entry, str):
            drafts.append(
                _Draft(Item(section=Section.DOCS, content=entry, metadata={"position": i}), False)
            )
        elif isinstance(entry, Mapping):
            doc = cast(Mapping[str, Any], entry)
            unknown = sorted(set(doc) - _DOC_KEYS)
            if unknown:
                raise InputError(
                    f"docs[{i}] has unknown keys {unknown}; allowed: id, text, metadata"
                )
            text = doc.get("text")
            if not isinstance(text, str):
                raise InputError(f"docs[{i}] needs a string 'text'")
            doc_id = doc.get("id")
            if doc_id is not None and (not isinstance(doc_id, str) or not doc_id):
                raise InputError(f"docs[{i}]['id'] must be a non-empty string")
            raw_meta: object = doc.get("metadata")
            if raw_meta is None:
                user_meta: dict[str, Any] = {}
            elif isinstance(raw_meta, Mapping):
                user_meta = copy.deepcopy(dict(cast(Mapping[str, Any], raw_meta)))
            else:
                raise InputError(f"docs[{i}]['metadata'] must be a dict")
            metadata = {**user_meta, "position": i}
            item = Item(id=doc_id or "", section=Section.DOCS, content=text, metadata=metadata)
            drafts.append(_Draft(item, doc_id is not None))
        else:
            raise InputError(f"docs[{i}] must be a str, dict or Item, got {type(entry).__name__}")
    return drafts


def tool_name(tool: Mapping[str, Any]) -> str | None:
    """Return the function name of an OpenAI tool dict or bare function dict, if present."""
    function: object = tool.get("function")
    source = cast(Mapping[str, Any], function) if isinstance(function, Mapping) else tool
    name = source.get("name")
    return name if isinstance(name, str) and name else None


def _normalize_tools(tools: ToolsInput) -> list[_Draft]:
    if tools is None:
        return []
    drafts: list[_Draft] = []
    for i, entry in enumerate(_check_sequence(tools, "tools")):
        if isinstance(entry, Item):
            item = _check_item(entry, Section.TOOLS, f"tools[{i}]")
            drafts.append(_Draft(_with_metadata(item, {"position": i}), not item.has_auto_id))
        elif isinstance(entry, Mapping):
            tool = cast(Mapping[str, Any], entry)
            name = tool_name(tool)
            if name is None:
                raise InputError(f"tools[{i}] has no function name")
            item = Item(
                id=name,
                section=Section.TOOLS,
                content=copy.deepcopy(dict(tool)),
                metadata={"position": i},
            )
            drafts.append(_Draft(item, True))
        else:
            raise InputError(f"tools[{i}] must be a tool dict or Item, got {type(entry).__name__}")
    return drafts


def _normalize_query(query: QueryInput) -> _Draft:
    if isinstance(query, Item):
        item = _check_item(query, Section.QUERY, "query")
        return _Draft(item.model_copy(update={"pinned": True}), not item.has_auto_id)
    if not isinstance(query, str):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise InputError(f"query must be a str or Item, got {type(query).__name__}")
    return _Draft(Item(section=Section.QUERY, content=query, pinned=True), False)


def _assign_unique_ids(drafts: list[_Draft]) -> None:
    """Reject duplicate explicit ids; suffix colliding auto-generated ids (in place)."""
    taken: set[str] = set()
    for draft in drafts:
        if draft.explicit_id:
            if draft.item.id in taken:
                raise InputError(f"duplicate item id {draft.item.id!r}")
            taken.add(draft.item.id)
    for draft in drafts:
        if draft.explicit_id:
            continue
        base = draft.item.id
        candidate, n = base, 1
        while candidate in taken:
            n += 1
            candidate = f"{base}-{n}"
        taken.add(candidate)
        if candidate != base:
            draft.item = draft.item.model_copy(update={"id": candidate})


def normalize_inputs(
    *,
    query: QueryInput,
    system: SystemInput = None,
    history: HistoryInput = None,
    docs: DocsInput = None,
    tools: ToolsInput = None,
) -> NormalizedInput:
    """Normalize ``build()`` inputs into items. Raises :class:`InputError` on bad shapes.

    Example:
        >>> n = normalize_inputs(query="Where is my order?", system="Be brief.",
        ...                      docs=["Orders ship in 2 days."])
        >>> [i.section.value for i in n.all_items()]
        ['system', 'docs', 'query']
    """
    system_d = _normalize_system(system)
    history_d, warnings = _normalize_history(history)
    docs_d = _normalize_docs(docs)
    tools_d = _normalize_tools(tools)
    query_d = _normalize_query(query)

    _assign_unique_ids([*system_d, *history_d, *docs_d, *tools_d, query_d])

    return NormalizedInput(
        system=tuple(d.item for d in system_d),
        history=tuple(d.item for d in history_d),
        docs=tuple(d.item for d in docs_d),
        tools=tuple(d.item for d in tools_d),
        query=query_d.item,
        warnings=tuple(warnings),
        modules={d.item.id: d.module for d in system_d if d.module is not None},
    )
