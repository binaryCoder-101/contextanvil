# ContextAnvil

A Python library that fits everything your LLM needs into a strict token budget. It keeps what matters
for the question, shortens or drops the rest, and tells you why.

<!-- figure: budget -->

![A prompt of 6,866 tokens is pressed to a budget of 2,000, then 4,000, then 1,000 tokens.](assets/demo.webp)

## Start here

<!-- cards: rocket, layers, sliders-horizontal, braces -->

- **[Quickstart](quickstart.md)**: Install it, build a first prompt and send it to a model.
- **[Concepts](concepts.md)**: How it scores, shortens and chooses, step by step.
- **[Configuration](configuration.md)**: Every setting, with its default and what it does.
- **[API](api.md)**: Every class and method that you can import.

## Your first prompt

<!-- steps -->

### Install it

```bash
pip install contextanvil
```

You need Python 3.11 or newer. No API key, no GPU and no model.

### Build a prompt

Hand over everything that might help, and say how many tokens there are:

```python
from contextanvil import Assembler, Budget

assembler = Assembler("gpt-4o-mini", Budget(total=1000, reserve_output=200))

result = assembler.build(
    query="My order never arrived. Can I get a refund?",
    system="You are a support agent for an online shop.",
    docs=[
        {"id": "refunds", "text": "If an order never arrives, you get a full refund in 5 days."},
        {"id": "gift-cards", "text": "Gift cards are valid for two years."},
    ],
)
for item in result.report.decisions:
    print(item.item_id, item.decision.value, item.reason, sep=" | ")
```

```text
system-7de23ff276d9 | full | pinned
refunds | full | relevant (1.00)
gift-cards | dropped | low relevance (0.00)
query-6a17118125f8 | full | pinned
```

### Send it

`result.messages` is an ordinary list of chat messages. Send it to GPT, Claude, Gemini or a model on
your own computer. The [Quickstart](quickstart.md#send-it) shows how.

<!-- /steps -->

## How it works

<!-- figure: steps -->

![Six steps: count, score, shorten, choose, order, report.](assets/how-it-works.png)

It runs on your machine and does not call a language model by default. [Concepts](concepts.md)
explains each step.

## Connect it to what you have

<!-- cards: message-square, plug-zap, workflow, server, activity, chart-column -->

- **[A list of messages](integrations.md#a-list-of-messages)**: Turn an ordinary chat into a prompt that fits.
- **[LiteLLM](integrations.md#litellm)**: Build and send in one call, to any provider.
- **[LangGraph](integrations.md#langgraph)**: A node in front of your model node.
- **[Proxy](proxy.md)**: For apps that you don't want to change. Only the address is new.
- **[Tracing](tracing.md)**: See every build in your monitoring, with OpenTelemetry.
- **[Benchmarks](benchmarks.md)**: How often the answers are right, and how much time it takes.

## Is it for you?

**It helps when** your prompts are put together from many parts and most of them do not matter for
a given question: search results, long chats, dozens of tools.

**You don't need it when** your prompts are short, or when every part is needed every time. Then
there is nothing to leave out.

> [!NOTE]
> ContextAnvil is young. The first version came out in December 2026, and names may still change.

You can also try it [in your browser](https://contextanvil.vercel.app/playground), read [what went wrong on
the way](blog/launch.md) and [why it is built this way](decisions.md), or see [how a version is
published](deploying.md).
