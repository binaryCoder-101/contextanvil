# Integrations

ContextAnvil makes a prompt fit; something else has to send it to a model. These helpers do the
steps in between. Each one lives in its own module and is only loaded when you import it.

| You have | Use | Extra |
|---|---|---|
| A list of chat messages | `from_messages` | none |
| Any model, called through [LiteLLM](https://docs.litellm.ai) | `completion`, `acompletion` | `llm` |
| A [LangGraph](https://langchain-ai.github.io/langgraph/) agent | `context_node` | `langgraph` |
| An app you do not want to change | [the proxy](proxy.md) | `proxy` |

## A list of messages

`Assembler.build()` takes the question, the system prompt and the history separately.
`from_messages` splits an ordinary chat into those three:

```python
from contextanvil import Assembler, Budget
from contextanvil.integrations.messages import from_messages

assembler = Assembler("gpt-4o-mini", Budget(total=4000, reserve_output=500))
result = assembler.build(**from_messages(chat), docs=docs, tools=tools)
```

- **System messages at the start** are the system prompt. Later ones stay where they are. Neither
  is ever dropped.
- **The last user message** is the question. Everything before it is history.
- **Tool calls after the question**, and their results, stay after it. The latest step is always
  kept. Earlier steps can be dropped when the budget is too small.
- **Follow-ups work.** "Yes, please do that" matches no document and no tool. If nothing in one of
  these two groups matches the question, that group is scored again with the turn before it, and
  the report has a warning that says so.

## LiteLLM

```python
from contextanvil.integrations.litellm import completion

response, report = completion(
    "gpt-4o-mini", **from_messages(chat), tools=tools, assembler=assembler, max_tokens=500
)
```

Every other keyword argument goes to LiteLLM, including `stream=True`. `acompletion` is the async
version. Without `assembler`, the budget is the model's whole context window.

- `reserve_output` keeps room for the answer, but does not limit it. Pass `max_tokens` for that.
- Tools that were called since the question, and a tool that `tool_choice` names, are always kept.
- If no tool is left, options such as `tool_choice` are removed, because providers reject them.

**Different models for different questions.** A [routing](decisions.md) profile can have a
`model_hint`. Say what each hint means and the matching model is called:

```python
completion("gpt-4o", query="Hello!", assembler=assembler, hint_models={"small": "gpt-4o-mini"})
```

The budget has to fit every model in `hint_models`. If a model counts tokens in another way than
the assembler, the report has a warning.

Examples: [an agent with 120 tools](../examples/03_many_tools_agent.py),
[routing and streaming](../examples/06_litellm.py).

## LangGraph

`context_node` makes a node that you put in front of the node that calls the model:

```python
from contextanvil.integrations.langgraph import context_node

graph.add_node("context", context_node(assembler, system="You are ...", tools=TOOLS))
graph.add_edge("context", "model")
graph.add_edge("tools", "context")  # so that every call to the model gets a fitting prompt
```

It reads `messages` and `docs` from the state and writes `context`, a dict with `messages`, `tools`
and `report`. The state needs a `context` field, and the model node must use `context["messages"]`
and `context["tools"]`. The chat in the state is never shortened. LangChain messages, tools and
`Document` objects work as well as plain dicts; the output is always plain dicts.

Example: [a support agent](../examples/04_langgraph_agent/agent.py).

## Running the examples

The examples use scripted answers, so they are free and need no key. To use a real model, which
costs money, set `CONTEXTANVIL_EXAMPLE_MODEL` (for example `gpt-4o-mini`) and the key of its
provider.

## Limits

- A long tool result is kept whole or dropped, never shortened. If the latest one does not fit,
  `build()` raises `BudgetInfeasibleError`; shorten it before you add it to the chat.
- If a first message matches no document and no tool ("Can you help me?"), none is sent. For tools
  the model must always have, use the setting `scoring.tools_always_include`.
- `from_messages` looks one turn back, not further.
