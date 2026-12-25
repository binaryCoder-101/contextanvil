"""History helpers: which messages are recent, and older messages as one block of text.

Tool calls and their results are already grouped during normalization. Older messages are
separate items that can be kept or dropped one by one. If a summarizer is configured, the
assembler can also replace all of them with one summary (see ``assembler.py``).
"""

from __future__ import annotations

from collections.abc import Sequence

from contextanvil.scorers.base import item_text
from contextanvil.types import Item, canonical_json


def item_turn(item: Item, default: int) -> int:
    """The item's turn index from its metadata, or ``default`` if missing."""
    turn = item.metadata.get("turn", default)
    return turn if isinstance(turn, int) else default


def recent_ids(history: Sequence[Item], keep_recent_turns: int) -> frozenset[str]:
    """Ids of history items in the last ``keep_recent_turns`` turns.

    Recent turns are split at turn boundaries (a new user message), so a tool call and its
    results always fall on the same side.

    Example:
        >>> msgs = [Item(id=f"m{t}", section="history", content="...", metadata={"turn": t})
        ...         for t in range(6)]
        >>> sorted(recent_ids(msgs, 2))  # turns 4 and 5
        ['m4', 'm5']
    """
    if keep_recent_turns <= 0 or not history:
        return frozenset()
    turns = [item_turn(item, index) for index, item in enumerate(history)]
    first_recent = max(turns) - keep_recent_turns + 1
    return frozenset(
        item.id for item, turn in zip(history, turns, strict=True) if turn >= first_recent
    )


def transcript(items: Sequence[Item]) -> str:
    """Messages as plain text, one ``role: text`` entry each, for the summarizer.

    Tool calls are written as JSON. Images and other non-text parts are left out.

    Example:
        >>> print(transcript([Item(section="history", role="user", content="Hi, I'm Ana."),
        ...                   Item(section="history", role="assistant", content="Hello Ana!")]))
        user: Hi, I'm Ana.
        assistant: Hello Ana!
    """
    lines: list[str] = []
    for item in items:
        content, role = item.content, item.role or "user"
        text = item_text(item)
        if isinstance(content, dict):
            role = str(content.get("role", role))
            calls = content.get("tool_calls")
            if calls and content.get("content"):  # item_text gives only the text of these
                text = f"{text}\n{canonical_json(calls)}"
        lines.append(f"{role}: {text}")
    return "\n".join(lines)
