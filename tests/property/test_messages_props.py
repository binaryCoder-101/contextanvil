"""Any chat with a question, tool calls and tight budgets: the result is still a valid chat."""

from __future__ import annotations

from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from contextanvil import Assembler, AssemblerConfig, Budget, BudgetInfeasibleError
from contextanvil.integrations.messages import from_messages

WORDS = st.lists(st.sampled_from(["refund", "order", "ship", "yes", "lamp"]), max_size=25)
TEXT = WORDS.map(" ".join)


@st.composite
def chats(draw: st.DrawFn) -> list[dict[str, Any]]:
    """Messages with unique texts, so that each one can be found again in the output."""
    chat: list[dict[str, Any]] = []

    def add(role: str, **extra: Any) -> None:
        chat.append({"role": role, "content": f"{len(chat)} {draw(TEXT)}", **extra})

    for _ in range(draw(st.integers(0, 2))):
        add(draw(st.sampled_from(["system", "developer"])))
    kinds = ["user", "assistant", "system", "tools"]
    before = draw(st.lists(st.sampled_from(kinds), max_size=8))
    after = draw(st.lists(st.sampled_from(["assistant", "tools"]), max_size=4))
    for kind in [*before, "user", *after]:
        if kind != "tools":
            add(kind)
            continue
        ids = [f"c{len(chat)}-{n}" for n in range(draw(st.integers(1, 3)))]
        function = {"name": "refund_order", "arguments": "{}"}
        add(
            "assistant",
            tool_calls=[{"id": i, "type": "function", "function": function} for i in ids],
        )
        for call_id in ids:
            add("tool", tool_call_id=call_id)
    return chat


@given(
    chat=chats(),
    total=st.integers(20, 900),
    ordering=st.sampled_from(["cache_friendly", "relevance"]),
    recent=st.integers(0, 4),
    docs=st.lists(TEXT.filter(bool), max_size=3),
)
def test_a_shortened_chat_is_still_a_valid_chat(
    chat: list[dict[str, Any]], total: int, ordering: str, recent: int, docs: list[str]
) -> None:
    config = AssemblerConfig.from_dict(
        {"ordering": ordering, "history": {"keep_recent_turns": recent}}
    )
    asm = Assembler("gpt-4o-mini", Budget(total=total), config)
    try:
        result = asm.build(**from_messages(chat), docs=docs)
    except BudgetInfeasibleError:
        return
    assert result.total_tokens <= total
    assert result.messages == asm.build(**from_messages(chat), docs=docs).messages

    # Nothing is changed or moved: without the documents, the output is a part of the input.
    kept = [m for m in result.messages if m in chat]
    assert len(result.messages) - len(kept) <= 1
    places = [chat.index(m) for m in kept]
    assert places == sorted(places)

    # The question, all instructions and the latest step are there, and nothing comes between
    # the question and what follows it.
    question = max(i for i, m in enumerate(chat) if m["role"] == "user")
    steps = [i for i, m in enumerate(chat) if i > question and m["role"] == "assistant"]
    needed = {question, *range(steps[-1] if steps else question, len(chat))}
    needed |= {i for i, m in enumerate(chat) if m["role"] in ("system", "developer")}
    assert needed <= set(places)
    tail = result.messages[result.messages.index(chat[question]) :]
    assert all(m in chat for m in tail)

    # Every tool result follows its call, and every call has all its results.
    waiting: list[str] = []
    for m in result.messages:
        if m["role"] == "tool":
            assert m["tool_call_id"] == waiting.pop(0)
        else:
            assert waiting == []
            waiting = [call["id"] for call in m.get("tool_calls", [])]
    assert waiting == []
