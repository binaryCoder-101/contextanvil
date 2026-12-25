"""The chat splitter, and the LiteLLM and LangGraph helpers with a fake LiteLLM."""

from __future__ import annotations

import asyncio
import json
import sys
from types import SimpleNamespace
from typing import Any

import pytest

from contextanvil import (
    Assembler,
    AssemblerConfig,
    Budget,
    BudgetInfeasibleError,
    ConfigError,
    InputError,
    Item,
    MissingExtraError,
    Section,
    VariantKind,
)
from contextanvil.integrations.langgraph import context_node
from contextanvil.integrations.litellm import acompletion, completion
from contextanvil.integrations.messages import from_messages

MODEL = "gpt-4o-mini"


def msg(role: str, content: Any = "text", **extra: Any) -> dict[str, Any]:
    return {"role": role, "content": content, **extra}


def step(n: int, result: str = "ok") -> list[dict[str, Any]]:
    """An assistant message that calls a tool, and the tool's result."""
    call = {"id": f"c{n}", "type": "function", "function": {"name": "f", "arguments": "{}"}}
    return [msg("assistant", None, tool_calls=[call]), msg("tool", result, tool_call_id=f"c{n}")]


def tool(name: str, description: str = "Do something.") -> dict[str, Any]:
    function = {"name": name, "description": description, "parameters": {"type": "object"}}
    return {"type": "function", "function": function}


def build(chat: list[dict[str, Any]], total: int = 4000, **kwargs: Any) -> Any:
    return Assembler(MODEL, Budget(total=total)).build(**from_messages(chat), **kwargs)


# --- from_messages -----------------------------------------------------------------------------


def test_a_chat_that_fits_comes_back_unchanged() -> None:
    chat = [
        msg("system", "Be brief."),
        msg("developer", "Use metric units."),
        msg("user", "Hi", name="ana"),
        *step(1),
        msg("assistant", "Hello."),
        msg("system", "The user is now logged in."),
        msg("user", [{"type": "text", "text": "Look at my order"}]),
        *step(2),
        *step(3),
    ]
    before = json.dumps(chat)
    assert build(chat).messages == chat
    assert build(chat).messages == build(chat).messages
    assert json.dumps(chat) == before


def test_documents_go_before_the_question_and_steps_after_it() -> None:
    chat = [msg("user", "old question"), msg("assistant", "old answer"), msg("user", "q"), *step(1)]
    for ordering in ("cache_friendly", "relevance"):
        config = AssemblerConfig.from_dict({"ordering": ordering})
        asm = Assembler(MODEL, Budget(total=4000), config)
        messages = asm.build(**from_messages(chat), docs=["q is a letter"]).messages
        assert messages[-3:] == chat[-3:]
        assert "q is a letter" in str(messages[:-3])


def test_an_agent_loses_old_steps_first_and_never_the_latest() -> None:
    chat = [msg("user", "find it")]
    for n in range(6):
        chat += step(n, f"result {n} " + "word " * 60)
    result = build(chat, total=300)
    assert result.total_tokens <= 300
    assert result.messages[0] == chat[0]
    assert result.messages[-2:] == chat[-2:]
    kept = [m["tool_call_id"] for m in result.messages if m["role"] == "tool"]
    called = [m["tool_calls"][0]["id"] for m in result.messages if m["role"] == "assistant"]
    assert kept == called == sorted(kept)
    assert 1 < len(kept) < 6
    with pytest.raises(BudgetInfeasibleError):
        build(chat, total=60)  # the latest step alone is larger


def test_steps_after_the_question_are_never_summarized() -> None:
    from contextanvil.compressors import SummarizeCompressor

    chat = [msg("user", "find it")]
    for n in range(6):
        chat += step(n, f"result {n} " + "word " * 60)
    asm = Assembler(
        MODEL,
        Budget(total=300),
        AssemblerConfig.from_dict({"history": {"keep_recent_turns": 0}}),
        summarizer=SummarizeCompressor(lambda m, n: pytest.fail("paid call"), "m", max_tokens=20),
    )
    assert asm.build(**from_messages(chat)).total_tokens <= 300


def test_later_system_messages_are_kept() -> None:
    chat = [msg("user", "a " * 200), msg("system", "Never share data."), msg("user", "q")]
    assert build(chat, total=60).messages == chat[1:]


def test_a_follow_up_uses_the_turn_before_it() -> None:
    tools = [tool("issue_refund", "Refund an order."), tool("play_music", "Play a song.")]
    docs = [{"id": "refunds", "text": "Refund rules."}, {"id": "songs", "text": "Song list."}]

    def kept(*chat: dict[str, Any]) -> tuple[set[str], str]:
        report = build(list(chat), tools=tools, docs=docs).report
        ids = {
            d.item_id
            for d in report.decisions
            if d.section.value in ("docs", "tools") and d.decision is not VariantKind.DROPPED
        }
        return ids, str(report.warnings)

    offer = [msg("user", "I want a refund"), msg("assistant", "Shall I?")]
    names, warnings = kept(*offer, msg("user", "Yes, please do it"))
    assert names == {"issue_refund", "refunds"}
    assert "previous turn" in warnings
    # A question that matches something itself does not need the previous turn.
    names, warnings = kept(*offer, msg("user", "Play a song"))
    assert names == {"play_music", "songs"}
    assert "previous turn" not in warnings
    # Only one turn back, and nothing is made up for a first message.
    assert kept(*offer, msg("user", "No"), msg("assistant", "OK."), msg("user", "Hm"))[0] == set()
    assert kept(msg("user", "Hello"))[0] == set()
    # The name of a tool that was used counts too, but not what it returned.
    used = {"id": "c", "type": "function", "function": {"name": "play_music", "arguments": "{}"}}
    turn = [
        msg("user", "Go"),
        msg("assistant", None, tool_calls=[used]),
        msg("tool", "refund", tool_call_id="c"),
    ]
    assert kept(*turn, msg("user", "Again"))[0] == {"play_music"}


@pytest.mark.parametrize(
    "chat", [[], [msg("system")], [msg("assistant")], ["hi"], [{"content": 1}]]
)
def test_a_chat_without_a_question_is_rejected(chat: list[Any]) -> None:
    with pytest.raises(InputError):
        from_messages(chat)


# --- LiteLLM -----------------------------------------------------------------------------------


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replaces LiteLLM and records what would have been sent."""
    sent: list[dict[str, Any]] = []

    async def fake_async(**kwargs: Any) -> str:
        sent.append(kwargs)
        return "async reply"

    fake = SimpleNamespace(
        completion=lambda **kwargs: sent.append(kwargs) or "reply", acompletion=fake_async
    )
    monkeypatch.setitem(sys.modules, "litellm", fake)
    return sent


def test_completion_sends_the_assembled_prompt(calls: list[dict[str, Any]]) -> None:
    asm = Assembler(MODEL, Budget(total=200, reserve_output=50))
    inputs: dict[str, Any] = {
        "query": "refund?",
        "docs": ["refund rules", "other " * 300],
        "tools": [{"name": "refund", "description": "Refund an order."}],  # a bare function
        "assembler": asm,
        "max_tokens": 50,
    }
    response, report = completion("openai/gpt-4o-mini", **inputs)
    assert response == "reply"
    assert report.tokens_after <= 150
    sent = calls[0]
    assert (sent["model"], sent["max_tokens"]) == ("openai/gpt-4o-mini", 50)
    assert sent["tools"][0]["type"] == "function"
    assert sent["tools"][0]["function"]["name"] == "refund"
    assert "refund rules" in str(sent["messages"])
    assert set(sent) == {"model", "messages", "tools", "max_tokens"}
    assert asyncio.run(acompletion("openai/gpt-4o-mini", **inputs))[0] == "async reply"
    assert calls[1] == sent


def test_the_forced_tool_is_kept(calls: list[dict[str, Any]]) -> None:
    tools = [tool(f"refund_{i}", "Refund an order now.") for i in range(20)] + [tool("music")]
    choice = {"type": "function", "function": {"name": "music"}}
    asm = Assembler(MODEL, Budget(total=150))
    completion(MODEL, query="refund", tools=tools, assembler=asm)
    assert "music" not in str(calls[0]["tools"])
    completion(MODEL, query="refund", tools=tools, assembler=asm, tool_choice=choice)
    assert "music" in str(calls[1]["tools"])
    with pytest.raises(InputError, match="'music'"):
        completion(MODEL, query="refund", tools=tools[:3], assembler=asm, tool_choice=choice)


def test_a_pinned_match_is_compared_with_too() -> None:
    """The previous turn is about refunds. That tool is pinned, and "order" is all that the other
    one shares with it, so the other one is a weak match and not the best."""
    parameters = {"type": "object", "properties": {"order_id": {"type": "string"}}}
    refund = Item(id="refund", section=Section.TOOLS, content=tool("refund"), pinned=True)
    music = tool("play_music", "Play a song.")
    music["function"]["parameters"] = parameters
    offer = [msg("user", "I want a refund for my order"), msg("assistant", "Shall I?")]

    def score(question: str) -> tuple[float, bool]:
        report = build([*offer, msg("user", question)], tools=[refund, music]).report
        found = {d.item_id: d.score for d in report.decisions}
        return found["play_music"], "previous turn" in str(report.warnings)

    value, borrowed = score("Yes, please")
    assert borrowed
    assert 0 < value < 1
    # The question matches the pinned tool, so it does not need the previous turn.
    assert score("Refund it") == (0.0, False)


def test_tools_in_use_are_kept(calls: list[dict[str, Any]]) -> None:
    tools = [tool(f"refund_{i}", "Refund an order now.") for i in range(20)] + [tool("f")]
    asm = Assembler(MODEL, Budget(total=200))
    question = msg("user", "refund an order")
    completion(MODEL, **from_messages([question]), tools=tools, assembler=asm)
    completion(MODEL, **from_messages([question, *step(1)]), tools=tools, assembler=asm)
    assert [tool("f") in sent["tools"] for sent in calls] == [False, True]


def test_options_about_tools_are_left_out_without_tools(calls: list[dict[str, Any]]) -> None:
    asm = Assembler(MODEL, Budget(total=100))
    options: dict[str, Any] = {"assembler": asm, "parallel_tool_calls": False}
    _, report = completion(MODEL, query="q", tool_choice="auto", **options)
    assert not any("tool_choice" in w for w in report.warnings)
    _, report = completion(MODEL, query="q", tool_choice="required", **options)
    assert any("tool_choice='required' was not sent" in w for w in report.warnings)
    assert all(set(sent) == {"model", "messages"} for sent in calls)


def test_the_router_can_choose_the_model(calls: list[dict[str, Any]]) -> None:
    routing = {
        "router": "rules",
        "profiles": {"chitchat": {"model_hint": "small"}, "hard": {"model_hint": "large"}},
        "rules": [
            {"profile": "chitchat", "keywords": ["hello"]},
            {"profile": "hard", "keywords": ["prove"]},
        ],
    }
    config = AssemblerConfig.from_dict({"routing": routing})
    asm = Assembler("gpt-4o", Budget(total=8000), config)
    hints = {"small": "gpt-4", "other": "gpt-4o-mini"}
    reports = [
        completion("gpt-4o", query=q, assembler=asm, hint_models=hints)[1]
        for q in ("hello", "prove it", "what?")
    ]
    assert [sent["model"] for sent in calls] == ["gpt-4", "gpt-4o", "gpt-4o"]
    # gpt-4 has another tokenizer than the one the prompt was counted with.
    assert ["cl100k_base" in str(r.warnings) for r in reports] == [True, False, False]
    with pytest.raises(ConfigError, match="'gpt-4'"):  # its window is 8,192
        big = Assembler("gpt-4o", Budget(total=9000), config)
        completion("gpt-4o", query="what?", assembler=big, hint_models=hints)


def test_the_model_window_is_the_default_budget(calls: list[dict[str, Any]]) -> None:
    _, report = completion(MODEL, query="q")
    assert report.budget_total == 128_000
    with pytest.raises(ConfigError, match="assembler="):
        completion("my-own-model", query="q")


def test_missing_litellm_says_what_to_install(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "litellm", None)
    with pytest.raises(MissingExtraError, match=r"contextanvil\[llm\]"):
        completion(MODEL, query="q")


def test_real_litellm_accepts_the_call(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")  # no download at import
    pytest.importorskip("litellm")
    chat = [msg("user", "q"), *step(1)]
    response, _ = completion(
        MODEL, **from_messages(chat), tools=[tool("f")], mock_response="An answer."
    )
    assert response.choices[0].message.content == "An answer."


# --- LangGraph ---------------------------------------------------------------------------------


def test_context_node_reads_the_state_and_leaves_it_alone() -> None:
    chat = [msg("system", "Extra rule."), msg("user", "refund?"), *step(1)]
    state = {"messages": chat, "docs": [{"id": "d", "text": "refund rules"}]}
    before = json.dumps(state)
    asm = Assembler(MODEL, Budget(total=500))
    node = context_node(asm, system="Be brief.", tools=[tool("f")])
    context = node(state)["context"]
    assert [m["content"] for m in context["messages"][:2]] == ["Be brief.", "Extra rule."]
    assert context["messages"][-3:] == chat[1:]
    assert context["tools"] == [tool("f")]
    assert context["report"]["tokens_after"] <= 500
    assert json.dumps(state) == before
    json.dumps(context)  # plain data, for checkpoints


@pytest.mark.parametrize(
    "system",
    [
        ["Be brief.", {"id": "x", "text": "Say please."}],
        [Item(section="system", content="Be brief.\n\nSay please.", pinned=True)],
        None,
    ],
)
def test_context_node_joins_system_prompts(system: Any) -> None:
    state = SimpleNamespace(chat=[msg("system", "Extra."), msg("user", "q")])
    node = context_node(
        Assembler(MODEL, Budget(total=500)), system=system, messages_key="chat", output_key="out"
    )
    texts = [m["content"] for m in node(state)["out"]["messages"]]
    assert "\n\n".join(texts) == ("Be brief.\n\nSay please.\n\n" if system else "") + "Extra.\n\nq"


def test_context_node_accepts_langchain_objects() -> None:
    documents = pytest.importorskip("langchain_core.documents")
    lc = pytest.importorskip("langchain_core.messages")
    tools = pytest.importorskip("langchain_core.tools")

    @tools.tool
    def lookup_order(order_id: str) -> str:
        """Look up an order."""
        return order_id

    call = {"name": "lookup_order", "args": {"order_id": "7"}, "id": "c1"}
    state = {
        "messages": [
            lc.HumanMessage("Where is order 7?"),
            lc.AIMessage("", tool_calls=[call]),
            lc.ToolMessage("in transit", tool_call_id="c1"),
        ],
        "docs": [
            documents.Document("Orders take 5 days.", id="faq", metadata={"page": 1}),
            documents.Document("An order can be changed."),
        ],
    }
    node = context_node(Assembler(MODEL, Budget(total=500)), tools=[lookup_order])
    context = node(state)["context"]
    assert [m["role"] for m in context["messages"]] == ["user", "user", "assistant", "tool"]
    assert 'id="faq"' in context["messages"][0]["content"]
    assert context["tools"][0]["function"]["name"] == "lookup_order"
    kinds = {d["item_id"]: d["decision"] for d in context["report"]["decisions"]}
    assert kinds["faq"] == VariantKind.FULL.value
    # LangChain models read the result as it is.
    assert [type(m) for m in lc.convert_to_messages(context["messages"][1:])] == [
        lc.HumanMessage,
        lc.AIMessage,
        lc.ToolMessage,
    ]
