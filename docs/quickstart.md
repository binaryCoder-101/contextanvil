# Quickstart

Install the library, build a prompt that fits, and read why each part is in it. Then send it to the model
of your choice.

<!-- steps -->

## Install

```bash
pip install contextanvil
```

You need Python 3.11 or newer, and no API key until you [send](#send-it) the prompt. The first build for an
OpenAI model downloads that model's word list, which is needed to count tokens. After that it works offline.

## Build a prompt

```python
from contextanvil import Assembler, Budget

long_guide = (
    "Refunds are paid within 5 business days. "
    + "Our team has built lamps, sofas and tables since 1998 and is proud of it. " * 12
    + "Refunds go back to the original card."
)

assembler = Assembler("gpt-4o-mini", Budget(total=300, reserve_output=100))
result = assembler.build(
    query="How do refunds work?",
    system="You are a support agent.",
    history=[
        {"role": "user", "content": "Hi!"},
        {"role": "assistant", "content": "Hello, how can I help?"},
    ],
    docs=[
        {"id": "refunds", "text": long_guide},
        {"id": "gift-cards", "text": "Gift cards never expire."},
    ],
)
print(result.report.summary())
```

`Budget(total=300, reserve_output=100)` means: the prompt and the answer share 300 tokens, and 100
of them are kept free for the answer. So the prompt may use 200. Real budgets are larger. This one
is small so that something has to give.

## Read the report

```text
ContextAnvil report: model gpt-4o-mini (tiktoken:o200k_base), config 0a28d92668c726ee
Budget: 200 tokens available of 300
Tokens: 316 -> 178 (saved 138, 43.7%)

Section     Before    After    Min    Max
system          10       10      -      -
history         17       17      -      -
docs           273      135      -      -
tools            0        0      -      -
query            9        9      -      -

Decisions: 4 kept, 1 compressed, 1 dropped
Item                         Section  Decision   Score        Tokens  Reason
system-a5348a1204c4          system   full        1.00        10->10  pinned
history-c0a0ad26a634         history  full        0.90          6->6  relevant (0.90)
history-52ed5f1f822c         history  full        0.90        11->11  relevant (0.90)
refunds                      docs     truncated   1.00      257->135  truncated to fit budget (1.00)
gift-cards                   docs     dropped     0.00         16->0  low relevance (0.00)
query-3557ace378c2           query    full        1.00          9->9  pinned
```

- **`refunds` was truncated.** It matters for the question, but does not fit in full. The beginning
  and the end were kept, and `[...]` marks the gap.
- **`gift-cards` was dropped.** It shares no word with the question, so its score is 0. Such items
  are left out even when there is room.
- **The system prompt and the question are pinned.** Pinned items are always kept in full.

The same facts are available in code:

```python
for decision in result.report.decisions:
    print(decision.item_id, decision.decision.value, decision.reason)
```

## Send it

`result.messages` is a list of chat messages in OpenAI's format, and `result.tools` holds the
chosen tools. This step needs the API key of your provider.

<!-- tabs -->

#### OpenAI

```python no-run
from openai import OpenAI

request = {"model": "gpt-4o-mini", "messages": result.messages, "max_tokens": 100}
if result.tools:
    request["tools"] = result.tools
answer = OpenAI().chat.completions.create(**request)
```

An empty list of tools is an error at OpenAI, so it is left out here.

#### Claude, Gemini and others

The extra `llm` adds [LiteLLM](https://docs.litellm.ai), which speaks to most providers. `completion` builds the
prompt and sends it in one step:

```python no-run
from contextanvil import Assembler, Budget
from contextanvil.integrations.litellm import completion

model = "anthropic/claude-haiku-5-5"
response, report = completion(
    model,
    query="How do refunds work?",
    docs=[{"id": "refunds", "text": "Refunds are paid within 5 business days."}],
    assembler=Assembler(model, Budget(total=4000, reserve_output=500)),
    max_tokens=500,
)
print(response.choices[0].message.content)
```

Install it with `pip install "contextanvil[llm]"`.

#### An app you don't want to change

Start the [proxy](proxy.md) and give your app a new address. It speaks OpenAI's chat API:

```python no-run
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8787/v1", api_key="unused")
```

<!-- /tabs -->

Set `max_tokens` to the amount that you reserved, because `reserve_output` keeps room for the answer but does
not limit it.

<!-- /steps -->

## What you can pass in

| Argument | Accepts |
|---|---|
| `query` | The question, as text. Always kept. |
| `system` | Text, which is always kept. Or a list of parts, see [below](#a-system-prompt-in-parts). |
| `history` | Chat messages in OpenAI's format. A tool call and its results stay together. |
| `docs` | Texts, or dicts with `text` and, if you like, `id` and `metadata`. |
| `tools` | Tool definitions in OpenAI's format, `{"type": "function", "function": {...}}`. |

> [!TIP]
> Give your documents an `id`. The report then uses your name instead of a generated one, and the
> model sees it too. An `id` can be used only once.

### A system prompt in parts

A long system prompt often has parts that matter only for some questions. Pass a list, and mark
those parts with `"required": False`:

```python
result = assembler.build(
    query="Can I get a refund for my lamp?",
    system=[
        "You are a support agent.",
        {"id": "refund-rules", "text": "A manager approves a refund over $500.", "required": False},
        {"id": "music", "text": "Suggest songs for the shop.", "required": False, "priority": 0},
    ],
)
print(result.messages[0]["content"])
```

```text
You are a support agent.

A manager approves a refund over $500.
```

`priority` goes from 0 to 1 and is 0.5 if you leave it out. It counts for half of the score, so a
part with a priority above 0 can be kept even if it does not match the question.

### Something that must stay

Pass an `Item` with `pinned=True`:

```python
from contextanvil import Item

warning = Item(section="docs", id="recall", content="The Luna lamp was recalled.", pinned=True)
result = assembler.build(query="How do refunds work?", docs=[warning])
```

## When it cannot fit

Pinned items are never cut. If they alone are larger than the budget, you get an error instead of
a broken prompt:

```python
from contextanvil import BudgetInfeasibleError

try:
    Assembler("gpt-4o-mini", Budget(total=20)).build(query="Hi", system="Be polite. " * 20)
except BudgetInfeasibleError as error:
    print(error)
```

```text
pinned items need 70 tokens but 17 are available. Pinned tokens by section: system=65, query=5
```

## Next

<!-- cards: layers, sliders-horizontal, rocket -->

- **[Concepts](concepts.md)**: How items are scored and chosen.
- **[Configuration](configuration.md)**: Every setting and its default.
- **[Examples](../examples)**: Complete programs to copy, on GitHub.
