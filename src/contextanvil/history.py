"""History grouping: which messages belong to the recent (high-priority) turns.

Tool calls and their results are already grouped during normalization. Collapsing older
turns into a single summarized block needs the LLM summarizer and arrives in Milestone 4;
until then, older messages stay as separate items that can be kept or dropped one by one.
"""

from __future__ import annotations

from collections.abc import Sequence

from contextanvil.types import Item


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
