# Concepts

This page explains what happens between `build()` and the finished prompt.

## Items and sections

Everything you pass in is split into **items**: one document, one tool, one chat message. Each item
belongs to one of five **sections**: `system`, `history`, `docs`, `tools` or `query`.

Some items cannot be separated. A tool call in the chat and its results form a **group**, which is
kept or dropped as a whole, because a model rejects one without the other.

**Pinned** items are always kept in full: the question, a system prompt given as text, the required
parts of a system prompt in parts, and every `Item` that you mark with `pinned=True`.

## The budget

A **token** is a piece of text as a model reads it, often a short word or a part of a longer one.
Models limit how many tokens fit into one request, and providers charge by the token.

`Budget(total, reserve_output)` sets the limit. The prompt may use `total - reserve_output`, and the
rest stays free for the answer. The finished prompt is counted once more at the end. If it were too
large, more items would be dropped.

You can also set limits for a section:

```python
from contextanvil import Budget, SectionLimit

budget = Budget(
    total=8000,
    reserve_output=1000,
    sections={"docs": SectionLimit(min=2000), "history": SectionLimit(max=1500)},
)
```

`max` is never exceeded. `min` sets tokens aside for a section, so that others cannot take
everything. A section with too little useful content stays below its minimum.

## The steps of a build

| Step | What happens |
|---|---|
| Normalize | Your input becomes a list of items. |
| Count | The tokens of every item are counted. |
| Route | Optional, off by default. Decides what this kind of question needs. |
| Score | Each item gets a score from 0 to 1: how much it helps with this question. |
| Shorten | Long documents and tools get smaller versions. |
| Choose | The most useful mix that fits the budget is picked. |
| Order | The chosen items are put in order, and the result is counted again. |

## Scoring

By default the score comes from **BM25**, a method that search engines have used for decades. It
looks for the words of the question in each item. Rare words count more than common ones. The best
item of a section gets 1. An item that shares no word with the question gets 0.

- **Documents** are scored by their text.
- **Tools** are scored by their name, description and parameter names.
- **Chat messages** also count as more useful the newer they are. That part is 60% of the score and
  halves every 6 turns. The last 4 turns score at least 0.9.
- **Optional parts of the system prompt** mix their score with the priority you gave, half and half.

BM25 is fast and needs no model, but it only knows words. It does not see that "money back" means
"refund", and it does not work for languages without spaces, such as Chinese. Two other scorers
compare meaning. Both run a small model on your machine:

| Scorer | How it works | Extra |
|---|---|---|
| `embedding` | Turns texts into numbers and compares their meaning | `embed` |
| `reranker` | Reads the question together with each document. Slower. | `rerank` |

If one of them fails or takes too long, BM25 is used instead and the report has a warning.

## Shortening

Dropping a useful document because it is a little too long would be a waste. So long items also get
smaller versions, each worth a bit less than the original:

- **Documents** of 40 tokens or more can be cut to about 50% or 25%. The beginning and the end stay,
  and `[...]` marks the gap. With the extra `lingua`, a small model can remove unimportant words
  from the whole text instead.
- **Tools** can lose everything but their name, the first sentence of the description, and the
  names and types of their parameters.
- **Old chat turns** can be replaced by a summary. This is off by default, because it calls a
  language model, which costs money.

## Choosing

Now every item has a few versions, each with a size and a value. The value is the score, reduced for
shortened versions. The task is to pick at most one version of each item so that the total value is
as high as possible and the total size fits the budget. This is known as the **knapsack problem**.

Finding the perfect answer can take long, so ContextAnvil uses a **greedy** method: it starts with
the versions that give the most value per token, and then tries to improve the result by swapping.
Compared with the perfect answer on about 8,800 small cases, it reached 99.9% of the value on
average and never less than 87%. In rare cases that were built to trick it, it reached 75 to 81%.

Items with a score of 0 are dropped **even when there is room**. Text that does not help costs money
and can distract the model.

## Order

With `ordering: cache_friendly`, the default, the prompt is ordered like this:

1. System prompt
2. Older chat messages
3. Documents
4. Recent chat messages
5. The question

Many providers charge less for the beginning of a prompt if it is the same as last time. So the
parts that rarely change come first, and tools are sorted by name.

`ordering: relevance` puts the documents before the whole chat and sorts tools by score. With both,
the best document comes first and the chat stays in the order it happened.

## Routing

"Hi!" needs no documents. A **router** looks at the question before the scoring and picks a
**profile**, which can switch off sections, lower the budget and suggest a model:

```python
from contextanvil import Assembler

assembler = Assembler.from_config(
    {
        "model": "gpt-4o-mini",
        "budget": {"total": 8000, "reserve_output": 1000},
        "routing": {
            "router": "rules",
            "profiles": {"smalltalk": {"sections_enabled": {"docs": False, "tools": False}}},
            "rules": [{"profile": "smalltalk", "keywords": ["hi", "hello", "thanks"]}],
        },
    }
)
result = assembler.build(query="Hi!", docs=["Refunds take 5 days."])
print(result.route.profile, result.report.per_section["docs"].after)
```

```text
smalltalk 0
```

Routing is off by default, because a wrong guess removes something the model needed. A router that
is unsure, slow or broken changes nothing: the default profile is used. All kinds of routers are
listed under [`routing`](configuration.md#routing).

## How exact are the token counts?

| Model | Counting |
|---|---|
| OpenAI models up to GPT-5.x | OpenAI's own tokenizer. Exact for text, slightly high for tools. |
| `hf:<repo>`, for models on Hugging Face | The model's own tokenizer. Needs the extra `hf`. |
| All others, such as Claude and Gemini | An estimate: characters / 3.5, plus 10%. |

The promise "never over budget" is about these counts. When they are an estimate, the report says so
in a warning, and the real number can be higher, above all for Chinese text or long numbers. Leave
some room in that case.

## Same input, same prompt

The same input with the same settings gives exactly the same prompt. Nothing is random. Three
things can break this: a small model that hits its time limit, a summary written by a language
model, and the setting `auto`, which depends on what is installed.
