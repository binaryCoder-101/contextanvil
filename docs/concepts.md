# Concepts

What happens between `build()` and the finished prompt, one step after the other. You don't need to know
this to use the library, but it helps you to read a report and to choose settings.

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

<!-- figure: steps -->

![Six steps: count, score, shorten, choose, order, report.](assets/how-it-works.png)

In detail, with the two small steps that the picture leaves out:

| Step | What happens |
|---|---|
| [Normalize](#normalizing) | Your input becomes a list of items. |
| [Count](#counting) | The tokens of every item are counted. |
| [Route](#routing) | Optional, off by default. Decides what this kind of question needs. |
| [Score](#scoring) | Each item gets a score from 0 to 1: how much it helps with this question. |
| [Shorten](#shortening) | Long documents and tools get smaller versions. |
| [Choose](#choosing) | The most useful mix that fits the budget is picked. |
| [Order](#order) | The chosen items are put in order, and the result is counted again. |

## Normalizing

You can pass a document as plain text or as a dict, a system prompt as one text or as a list of parts,
and a chat message with or without tool calls. **Normalizing** means bringing all of them into one
shape, the `Item`. The later steps then only have to know that one shape. Your text is not changed.

Each item gets:

- **A section**, from the argument it came in with. What you pass as `docs` goes to `docs`.
- **An id**, the name you see in the report. A document keeps the `id` you gave it, and a tool uses its
  function name. Everything else gets one made from its content, such as `docs-8746fd78c2b9`. The same
  text always gets the same id, and a second copy in one request gets `-2` at the end. If you give
  the same id twice yourself, that is an error.
- **Its place.** For a chat message that includes the turn: a turn starts with a message from the user
  and ends before the next one. The scoring needs it to know which messages are new.
- **A group**, if it is a tool call or the result of one.

Mistakes in the input are found here, before any other work is done. The `InputError` names the exact
place, for example `docs[3] needs a string 'text'`.

## Counting

To fit things into a limit, you first have to know how big they are. This step counts the tokens of
every item, **as it will look in the finished prompt**. That is a little more than the text alone:

| Item | What is counted |
|---|---|
| Chat message | The text, the role, and 3 tokens that mark where a message begins and ends |
| Document | The text and its wrapper, `<document id="...">` and `</document>` |
| Tool | Its whole definition as JSON, and 8 tokens for the frame around it |

Some tokens belong to no item: 3 for the start of the model's answer, and a few for the message that
holds the documents. They are set aside before anything is chosen.

Here you can see the ids from the last step, and the sizes from this one:

```python
from contextanvil import Assembler

result = Assembler("gpt-4o-mini").build(
    query="When will it arrive?",
    system="You are a support agent.",
    history=[{"role": "user", "content": "Where is order 17?"}],
    docs=[
        {"id": "delivery", "text": "Orders arrive in 2 to 4 days."},
        "Gift cards never expire.",
    ],
)
for item in result.report.decisions:
    print(item.section.value, item.item_id, item.tokens_full)
```

```text
system system-a5348a1204c4 10
history history-15302ab13c99 10
docs delivery 19
docs docs-8746fd78c2b9 23
query query-ef9c3ec565cc 9
```

`tokens_full` is the size before anything is shortened. "Gift cards never expire." is only 5 tokens
long, and its wrapper with the long made-up id adds the other 18. A short `id` of your own saves tokens.

Counted sizes are remembered, so a text that comes back in the next request is not counted again. The
smaller versions of an item are counted the same way, and so is the finished prompt at the end.

### How exact are the counts?

| Model | Counting |
|---|---|
| OpenAI models up to GPT-5.x | OpenAI's own tokenizer. Exact for text, slightly high for tools. |
| `hf:<repo>`, for models on Hugging Face | The model's own tokenizer. Needs the extra `hf`. |
| All others, such as Claude and Gemini | An estimate: characters / 3.5, plus 10%. |

> [!IMPORTANT]
> The promise "never over budget" is about these counts. When they are an estimate, the report says so
> in a warning, and the real number can be higher, above all for Chinese text or long numbers. Leave
> some room in that case.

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

## Same input, same prompt

The same input with the same settings gives exactly the same prompt. Nothing is random. Three
things can break this: a small model that hits its time limit, a summary written by a language
model, and the setting `auto`, which depends on what is installed.
