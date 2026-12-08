from __future__ import annotations

from typing import Any

import pytest

from contextanvil import InputError, Item, Section
from contextanvil.normalize import normalize_inputs, tool_name


def _tool(name: str) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": f"{name} tool",
            "parameters": {"type": "object", "properties": {}},
        },
    }


# --- system & query ----------------------------------------------------------------------


def test_minimal_query_only() -> None:
    n = normalize_inputs(query="hi")
    assert n.system == n.history == n.docs == n.tools == ()
    assert n.query.section is Section.QUERY
    assert n.query.pinned
    assert n.query.content == "hi"
    assert n.all_items() == (n.query,)


def test_system_str_becomes_one_pinned_item() -> None:
    n = normalize_inputs(query="q", system="Be brief.")
    assert len(n.system) == 1
    assert n.system[0].pinned
    assert n.system[0].section is Section.SYSTEM
    assert n.system[0].content == "Be brief."


def test_empty_system_str_is_ignored() -> None:
    assert normalize_inputs(query="q", system="").system == ()


def test_system_items_are_used_as_given() -> None:
    items = [
        Item(section=Section.SYSTEM, content="A", pinned=True),
        Item(section=Section.SYSTEM, content="B"),
    ]
    n = normalize_inputs(query="q", system=items)
    assert [i.content for i in n.system] == ["A", "B"]
    assert [i.pinned for i in n.system] == [True, False]


def test_query_item_is_forced_pinned() -> None:
    n = normalize_inputs(query=Item(section=Section.QUERY, content="q"))
    assert n.query.pinned


@pytest.mark.parametrize(
    "kwargs",
    [
        {"query": 123},
        {"query": Item(section=Section.DOCS, content="q")},
        {"query": "q", "system": [Item(section=Section.DOCS, content="x")]},
        {"query": "q", "system": ["not an item"]},
    ],
    ids=["query-int", "query-wrong-section", "system-wrong-section", "system-str-list"],
)
def test_bad_system_or_query(kwargs: dict[str, Any]) -> None:
    with pytest.raises(InputError):
        normalize_inputs(**kwargs)


# --- history -----------------------------------------------------------------------------


def test_history_plain_messages() -> None:
    history = [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Hello!"},
        {"role": "user", "content": "Order status?"},
        {"role": "assistant", "content": "Shipped."},
    ]
    n = normalize_inputs(query="q", history=history)
    assert [i.role for i in n.history] == ["user", "assistant", "user", "assistant"]
    assert [i.content for i in n.history] == ["Hi", "Hello!", "Order status?", "Shipped."]
    assert [i.metadata["position"] for i in n.history] == [0, 1, 2, 3]
    assert [i.metadata["turn"] for i in n.history] == [0, 0, 1, 1]
    assert all(i.group is None for i in n.history)
    assert all(not i.pinned for i in n.history)


def test_history_leading_system_message_is_turn_zero() -> None:
    history = [
        {"role": "system", "content": "old system note"},
        {"role": "user", "content": "a"},
        {"role": "user", "content": "b"},
    ]
    n = normalize_inputs(query="q", history=history)
    assert [i.metadata["turn"] for i in n.history] == [0, 0, 1]


def test_history_structured_message_keeps_full_dict() -> None:
    msg = {"role": "user", "content": [{"type": "text", "text": "hi"}], "name": "alice"}
    n = normalize_inputs(query="q", history=[msg])
    assert n.history[0].content == msg
    assert n.history[0].role == "user"


def test_history_input_is_not_mutated_or_aliased() -> None:
    msg: dict[str, Any] = {"role": "user", "content": [{"type": "text", "text": "hi"}]}
    n = normalize_inputs(query="q", history=[msg])
    msg["content"][0]["text"] = "changed"
    assert n.history[0].content == {"role": "user", "content": [{"type": "text", "text": "hi"}]}


def test_tool_calls_are_grouped_with_their_results() -> None:
    history = [
        {"role": "user", "content": "Weather in Paris and Rome?"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "w", "arguments": "{}"}},
                {"id": "c2", "type": "function", "function": {"name": "w", "arguments": "{}"}},
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "sunny"},
        {"role": "tool", "tool_call_id": "c2", "content": "rainy"},
        {"role": "assistant", "content": "Paris is sunny, Rome is rainy."},
    ]
    n = normalize_inputs(query="q", history=history)
    groups = [i.group for i in n.history]
    assert groups == [None, "tool-call-1", "tool-call-1", "tool-call-1", None]
    assert n.warnings == ()


def test_separate_tool_calls_get_separate_groups() -> None:
    def call(call_id: str) -> dict[str, Any]:
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"id": call_id, "type": "function", "function": {"name": "f"}}],
        }

    history = [
        call("a"),
        {"role": "tool", "tool_call_id": "a", "content": "1"},
        call("b"),
        {"role": "tool", "tool_call_id": "b", "content": "2"},
    ]
    n = normalize_inputs(query="q", history=history)
    assert [i.group for i in n.history] == [
        "tool-call-0",
        "tool-call-0",
        "tool-call-2",
        "tool-call-2",
    ]


def test_orphan_tool_result_warns() -> None:
    history = [{"role": "tool", "tool_call_id": "missing", "content": "x"}]
    n = normalize_inputs(query="q", history=history)
    assert n.history[0].group is None
    assert len(n.warnings) == 1
    assert "missing" in n.warnings[0]


def test_legacy_function_call_pairing() -> None:
    history = [
        {"role": "assistant", "content": None, "function_call": {"name": "f", "arguments": "{}"}},
        {"role": "function", "name": "f", "content": "result"},
        {"role": "function", "name": "f", "content": "orphan"},
    ]
    n = normalize_inputs(query="q", history=history)
    assert [i.group for i in n.history] == ["tool-call-0", "tool-call-0", None]
    assert len(n.warnings) == 1


def test_history_items_pass_through_and_pair() -> None:
    call_msg = {
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": "x", "type": "function", "function": {"name": "f"}}],
    }
    history = [
        Item(section=Section.HISTORY, content="hello", role="user", pinned=True),
        Item(section=Section.HISTORY, content=call_msg, role="assistant"),
        {"role": "tool", "tool_call_id": "x", "content": "done"},
    ]
    n = normalize_inputs(query="q", history=history)
    assert n.history[0].pinned
    assert n.history[0].metadata == {"position": 0, "turn": 0}
    assert n.history[1].group == n.history[2].group == "tool-call-1"


def test_existing_item_group_is_not_overwritten() -> None:
    call_msg = {
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": "x", "type": "function", "function": {"name": "f"}}],
    }
    history = [Item(section=Section.HISTORY, content=call_msg, role="assistant", group="mine")]
    assert normalize_inputs(query="q", history=history).history[0].group == "mine"


def test_duplicate_history_messages_get_unique_ids() -> None:
    history = [{"role": "user", "content": "ok"}] * 3
    n = normalize_inputs(query="q", history=history)
    ids = [i.id for i in n.history]
    assert len(set(ids)) == 3
    assert ids[1] == f"{ids[0]}-2"
    assert ids[2] == f"{ids[0]}-3"


@pytest.mark.parametrize(
    "history",
    [
        "not a list",
        {"role": "user"},
        [{"content": "no role"}],
        [42],
        [Item(section=Section.DOCS, content="x")],
    ],
    ids=["str", "dict", "no-role", "int", "wrong-section"],
)
def test_bad_history(history: Any) -> None:
    with pytest.raises(InputError):
        normalize_inputs(query="q", history=history)


# --- docs --------------------------------------------------------------------------------


def test_docs_strings() -> None:
    n = normalize_inputs(query="q", docs=["Doc A", "Doc B"])
    assert [d.content for d in n.docs] == ["Doc A", "Doc B"]
    assert [d.metadata["position"] for d in n.docs] == [0, 1]
    assert all(d.section is Section.DOCS and not d.pinned for d in n.docs)


def test_docs_dicts() -> None:
    docs = [
        {"id": "faq-1", "text": "Refunds take 5 days.", "metadata": {"source": "faq"}},
        {"text": "No id here."},
    ]
    n = normalize_inputs(query="q", docs=docs)
    assert n.docs[0].id == "faq-1"
    assert n.docs[0].metadata == {"source": "faq", "position": 0}
    assert n.docs[1].id.startswith("docs-")


def test_docs_items_and_mixed_shapes() -> None:
    docs = [Item(id="pinned-doc", section=Section.DOCS, content="Must keep", pinned=True), "plain"]
    n = normalize_inputs(query="q", docs=docs)
    assert n.docs[0].pinned and n.docs[0].id == "pinned-doc"
    assert n.docs[1].content == "plain"


def test_duplicate_doc_strings_get_unique_ids() -> None:
    n = normalize_inputs(query="q", docs=["same", "same"])
    assert n.docs[0].id != n.docs[1].id


def test_identical_items_without_ids_are_not_rejected() -> None:
    docs = [Item(section=Section.DOCS, content="same"), Item(section=Section.DOCS, content="same")]
    n = normalize_inputs(query="q", docs=docs)
    assert n.docs[0].id != n.docs[1].id


@pytest.mark.parametrize(
    "docs",
    [
        [{"id": "a", "text": "x"}, {"id": "a", "text": "y"}],
        [{"text": 1}],
        [{"id": "", "text": "x"}],
        [{"text": "x", "metadata": "nope"}],
        [{"text": "x", "body": "typo"}],
        [3.14],
        "a single string",
    ],
    ids=["dup-id", "non-str-text", "empty-id", "bad-meta", "unknown-key", "float", "str"],
)
def test_bad_docs(docs: Any) -> None:
    with pytest.raises(InputError):
        normalize_inputs(query="q", docs=docs)


# --- tools -------------------------------------------------------------------------------


def test_tools_openai_format() -> None:
    n = normalize_inputs(query="q", tools=[_tool("get_weather"), _tool("lookup_order")])
    assert [t.id for t in n.tools] == ["get_weather", "lookup_order"]
    assert n.tools[0].content == _tool("get_weather")
    assert [t.metadata["position"] for t in n.tools] == [0, 1]


def test_tools_bare_function_format() -> None:
    n = normalize_inputs(query="q", tools=[{"name": "legacy", "parameters": {}}])
    assert n.tools[0].id == "legacy"


def test_tool_name_helper() -> None:
    assert tool_name(_tool("x")) == "x"
    assert tool_name({"name": "y"}) == "y"
    assert tool_name({"type": "function"}) is None


@pytest.mark.parametrize(
    "tools",
    [
        [_tool("dup"), _tool("dup")],
        [{"type": "function", "function": {"description": "no name"}}],
        ["not a dict"],
    ],
    ids=["duplicate", "no-name", "str"],
)
def test_bad_tools(tools: Any) -> None:
    with pytest.raises(InputError):
        normalize_inputs(query="q", tools=tools)


# --- whole input -------------------------------------------------------------------------


def test_explicit_id_collision_across_sections_is_rejected() -> None:
    with pytest.raises(InputError, match="duplicate"):
        normalize_inputs(query="q", docs=[{"id": "search", "text": "x"}], tools=[_tool("search")])


def test_auto_id_that_collides_with_explicit_id_is_suffixed() -> None:
    auto = Item(section=Section.DOCS, content="x").id
    n = normalize_inputs(query="q", docs=["x", {"id": auto, "text": "other"}])
    assert n.docs[1].id == auto
    assert n.docs[0].id == f"{auto}-2"


def test_normalization_is_deterministic() -> None:
    kwargs: dict[str, Any] = {
        "query": "q",
        "system": "s",
        "history": [{"role": "user", "content": "ok"}] * 2,
        "docs": ["a", "a", {"text": "b"}],
        "tools": [_tool("t")],
    }
    assert normalize_inputs(**kwargs) == normalize_inputs(**kwargs)


def test_all_items_order() -> None:
    n = normalize_inputs(
        query="q",
        system="s",
        history=[{"role": "user", "content": "h"}],
        docs=["d"],
        tools=[_tool("t")],
    )
    sections = [i.section.value for i in n.all_items()]
    assert sections == ["system", "history", "docs", "tools", "query"]
