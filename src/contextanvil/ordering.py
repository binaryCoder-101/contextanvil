"""Ordering policies and rendering: turn the kept items into chat messages and tools.

Policies (PLAN §5.7):

* ``cache_friendly`` (default): system → older kept history → docs → recent history →
  query. Tools are sorted by name. Content that rarely changes comes first, so providers
  that cache a prompt's prefix can reuse more of it between calls. Within the docs block the
  best documents go to the **start and end**, because models attend less to the middle of
  long contexts ("lost in the middle").
* ``relevance``: system → docs (best first) → history → query. Tools are sorted by score.

History always stays in chronological order.

A modular system prompt is rendered into one message. With ``cache_friendly``, required stable
modules come first, then optional stable ones, then the rest; with ``relevance`` the modules
keep their input order. Only the required stable modules are certain to be the same in every
request: from the first optional module on, the text can depend on the query.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, TypeVar

from contextanvil.config import SystemConfig
from contextanvil.normalize import SystemModule
from contextanvil.types import Content, Item, Section, VariantKind, canonical_json

OrderingPolicy = Literal["cache_friendly", "relevance"]
DOCS_SEPARATOR = "\n\n"
_PLACEHOLDER = re.compile(r"\{(id|text)\}")
_DEFAULT_ROLE = {Section.SYSTEM: "system", Section.HISTORY: "user", Section.QUERY: "user"}

T = TypeVar("T")


@dataclass(frozen=True)
class Placed:
    """A kept item with the content of its chosen variant."""

    item: Item
    content: Content
    score: float
    kind: VariantKind


def doc_text(content: Content) -> str:
    """The text of a document's content (dict content is rendered as canonical JSON)."""
    return content if isinstance(content, str) else canonical_json(content)


def render_doc(template: str, doc_id: str, text: str) -> str:
    """Fill ``{id}`` and ``{text}`` in a document template (no other braces are touched).

    Example:
        >>> render_doc('<document id="{id}">{text}</document>', "faq-1", "Refunds: 5 days")
        '<document id="faq-1">Refunds: 5 days</document>'
    """
    values = {"id": doc_id, "text": text}
    return _PLACEHOLDER.sub(lambda m: values[m.group(1)], template)


def render_module(item: Item, text: str, module: SystemModule, config: SystemConfig) -> str:
    """One system module as it appears in the system message, with its header if enabled."""
    return f"## {item.id}\n{text}" if config.module_headers and module.titled else text


def to_message(item: Item, content: Content) -> dict[str, Any]:
    """The chat message for a system, history or query item."""
    if isinstance(content, dict):
        return copy.deepcopy(content)
    return {"role": item.role or _DEFAULT_ROLE.get(item.section, "user"), "content": content}


def edges_first(ranked: Sequence[T]) -> list[T]:
    """Place ranked items so the best are at both ends and the weakest in the middle.

    Example:
        >>> edges_first([1, 2, 3, 4, 5])  # 1 is best
        [1, 3, 5, 4, 2]
    """
    result: list[T] = [ranked[0]] * len(ranked) if ranked else []
    left, right = 0, len(ranked) - 1
    for rank, value in enumerate(ranked):
        if rank % 2 == 0:
            result[left] = value
            left += 1
        else:
            result[right] = value
            right -= 1
    return result


def _position(placed: Placed) -> int:
    position = placed.item.metadata.get("position", 0)
    return position if isinstance(position, int) else 0


def _module_group(module: SystemModule) -> int:
    """0: never changes; 1: stable text that can be dropped; 2: text that may change."""
    if not module.stable:
        return 2
    return 0 if module.required else 1


def _system_messages(
    placed: Sequence[Placed],
    modules: Mapping[str, SystemModule],
    config: SystemConfig,
    policy: OrderingPolicy,
) -> list[dict[str, Any]]:
    if not modules:
        return [to_message(p.item, p.content) for p in placed]
    if not placed:
        return []
    if policy == "cache_friendly":
        placed = sorted(placed, key=lambda p: _module_group(modules[p.item.id]))  # keeps ties
    parts = [render_module(p.item, doc_text(p.content), modules[p.item.id], config) for p in placed]
    return [{"role": "system", "content": config.separator.join(parts)}]


def _by_score(placed: Placed) -> tuple[float, int, str]:
    return (-placed.score, _position(placed), placed.item.id)


def _tool_name(placed: Placed) -> str:
    return placed.item.id


def arrange(
    placed: Sequence[Placed],
    *,
    policy: OrderingPolicy = "cache_friendly",
    recent: frozenset[str] = frozenset(),
    doc_template: str = '<document id="{id}">\n{text}\n</document>',
    docs_role: str = "user",
    modules: Mapping[str, SystemModule] | None = None,
    system_config: SystemConfig | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Order kept items and render them into ``(messages, tools)``.

    ``placed`` may be in any order; the output depends only on the items, their scores and
    positions, so it is deterministic. ``modules`` holds the settings of a modular system
    prompt by item id; without it, every system item is its own message.
    """
    by_section: dict[Section, list[Placed]] = {section: [] for section in Section}
    for p in placed:
        by_section[p.item.section].append(p)

    system = _system_messages(
        sorted(by_section[Section.SYSTEM], key=_position),
        modules or {},
        system_config or SystemConfig(),
        policy,
    )
    history = sorted(by_section[Section.HISTORY], key=_position)
    query = by_section[Section.QUERY]

    docs_ranked = sorted(by_section[Section.DOCS], key=_by_score)
    tool_key: Callable[[Placed], Any] = _tool_name if policy == "cache_friendly" else _by_score
    tools_sorted = sorted(by_section[Section.TOOLS], key=tool_key)

    docs_message: list[dict[str, Any]] = []
    if docs_ranked:
        docs = edges_first(docs_ranked) if policy == "cache_friendly" else docs_ranked
        blocks = [render_doc(doc_template, d.item.id, doc_text(d.content)) for d in docs]
        docs_message = [{"role": docs_role, "content": DOCS_SEPARATOR.join(blocks)}]

    def messages_of(group: Sequence[Placed]) -> list[dict[str, Any]]:
        return [to_message(p.item, p.content) for p in group]

    if policy == "cache_friendly":
        old = [p for p in history if p.item.id not in recent]
        new = [p for p in history if p.item.id in recent]
        messages = [
            *system,
            *messages_of(old),
            *docs_message,
            *messages_of(new),
            *messages_of(query),
        ]
    else:
        messages = [
            *system,
            *docs_message,
            *messages_of(history),
            *messages_of(query),
        ]

    tools = [copy.deepcopy(dict(p.content)) for p in tools_sorted if isinstance(p.content, dict)]
    return messages, tools
