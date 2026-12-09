from __future__ import annotations

from typing import Any

from contextanvil import Item, Section, VariantKind
from contextanvil.history import item_turn, recent_ids
from contextanvil.ordering import Placed, arrange, doc_text, edges_first, render_doc, to_message


def place(item: Item, score: float = 0.5) -> Placed:
    return Placed(item, item.content, score, VariantKind.FULL)


def hist(i: int, role: str, turn: int) -> Item:
    return Item(
        id=f"h{i}",
        section=Section.HISTORY,
        content=f"msg {i}",
        role=role,
        metadata={"position": i, "turn": turn},
    )


def doc(i: int) -> Item:
    return Item(id=f"d{i}", section=Section.DOCS, content=f"doc {i}", metadata={"position": i})


def tool(name: str, position: int) -> Item:
    return Item(
        id=name, section=Section.TOOLS, content={"name": name}, metadata={"position": position}
    )


SYSTEM = Item(id="sys", section=Section.SYSTEM, content="Be brief.", pinned=True)
QUERY = Item(id="q", section=Section.QUERY, content="Question?", pinned=True)
HISTORY = [hist(0, "user", 0), hist(1, "assistant", 0), hist(2, "user", 1), hist(3, "assistant", 1)]


# --- history -------------------------------------------------------------------------------


def test_recent_ids() -> None:
    assert recent_ids(HISTORY, 1) == {"h2", "h3"}
    assert recent_ids(HISTORY, 5) == {"h0", "h1", "h2", "h3"}
    assert recent_ids(HISTORY, 0) == frozenset()
    assert recent_ids([], 3) == frozenset()


def test_item_turn_default() -> None:
    assert item_turn(Item(section=Section.HISTORY, content="x"), 7) == 7
    assert item_turn(Item(section=Section.HISTORY, content="x", metadata={"turn": "x"}), 2) == 2


# --- rendering helpers ---------------------------------------------------------------------


def test_render_doc_only_replaces_placeholders() -> None:
    assert (
        render_doc("[{id}] {text} {other}", "a", "has {id} inside") == "[a] has {id} inside {other}"
    )


def test_doc_text() -> None:
    assert doc_text("x") == "x"
    assert doc_text({"b": 1, "a": 2}) == '{"a":2,"b":1}'


def test_to_message() -> None:
    assert to_message(SYSTEM, "Be brief.") == {"role": "system", "content": "Be brief."}
    assert to_message(QUERY, "Q") == {"role": "user", "content": "Q"}
    message: dict[str, Any] = {"role": "tool", "tool_call_id": "1", "content": "ok"}
    out = to_message(Item(section=Section.HISTORY, content=message), message)
    assert out == message and out is not message


def test_edges_first() -> None:
    assert edges_first([]) == []
    assert edges_first(["a"]) == ["a"]
    assert edges_first(["a", "b"]) == ["a", "b"]
    assert edges_first(["a", "b", "c", "d"]) == ["a", "c", "d", "b"]


# --- policies ------------------------------------------------------------------------------


def contents(messages: list[dict[str, Any]]) -> list[str]:
    return [str(m["content"]) for m in messages]


def test_cache_friendly_order() -> None:
    placed = [
        place(QUERY, 1.0),
        place(doc(0), 0.2),
        place(doc(1), 0.9),
        place(doc(2), 0.5),
        *[place(h) for h in reversed(HISTORY)],
        place(SYSTEM, 1.0),
        place(tool("zeta", 0), 0.9),
        place(tool("alpha", 1), 0.1),
    ]
    messages, tools = arrange(
        placed, policy="cache_friendly", recent=frozenset({"h2", "h3"}), doc_template="{id}"
    )
    assert contents(messages) == [
        "Be brief.",
        "msg 0",
        "msg 1",
        "d1\n\nd0\n\nd2",  # best (d1) first, second best (d2) last
        "msg 2",
        "msg 3",
        "Question?",
    ]
    assert messages[3]["role"] == "user"
    assert [t["name"] for t in tools] == ["alpha", "zeta"]


def test_relevance_order() -> None:
    placed = [
        place(QUERY, 1.0),
        place(doc(0), 0.2),
        place(doc(1), 0.9),
        *[place(h) for h in HISTORY],
        place(SYSTEM, 1.0),
        place(tool("zeta", 0), 0.9),
        place(tool("alpha", 1), 0.1),
    ]
    messages, tools = arrange(
        placed,
        policy="relevance",
        recent=frozenset({"h3"}),
        doc_template="{id}",
        docs_role="system",
    )
    assert contents(messages) == [
        "Be brief.",
        "d1\n\nd0",
        "msg 0",
        "msg 1",
        "msg 2",
        "msg 3",
        "Question?",
    ]
    assert messages[1]["role"] == "system"
    assert [t["name"] for t in tools] == ["zeta", "alpha"]


def test_no_docs_no_docs_message() -> None:
    messages, tools = arrange([place(QUERY, 1.0)])
    assert messages == [{"role": "user", "content": "Question?"}]
    assert tools == []


def test_arrange_does_not_depend_on_input_order() -> None:
    placed = [place(doc(i), 0.1 * i) for i in range(6)] + [place(h) for h in HISTORY]
    first = arrange(placed)
    assert arrange(list(reversed(placed))) == first
