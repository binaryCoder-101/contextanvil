# Benchmarks

Does a model still answer correctly when it gets a fraction of the tokens? And how much time does the library
add? Both were measured, and you can repeat it.

## Right answers

<!-- figure: accuracy -->

![Right answers with at most 2,000 tokens per prompt, for four kinds of tasks.](assets/benchmarks.png)

"Send everything" has no budget. \* It failed on all 100 questions with 200 tools, because OpenAI accepts at most
128 per request. Its figure covers the other 300. *Top-k search* takes the newest messages, then the documents that match best, until the
budget is full. *Cut off* takes the newest messages, then the rest in its given order.

With 2,000 tokens, ContextAnvil matched or beat sending everything on all four tasks, with 40 to 83% fewer
tokens. (On the 300 tool questions where sending everything worked at all, it scored 95% against 94%.)

> [!NOTE]
> It is one run of one small model, with 80 to 400 questions per task. Differences of 1 to 3 points are
> noise. On document questions, plain top-k search is just as good: the gain is in tools, long chats and mixed prompts.
> Tool selection and document questions use the public datasets BFCL and HotpotQA. The other two tasks use generated data.

## At every budget

The same questions, with budgets from 2,000 to 32,000 tokens. The tables show the right answers and, in brackets, the
average size of the prompt in tokens.

### Tool selection

The model must call the right tool with the right arguments. There are 10, 50, 100 or 200 tools to choose from.

<!-- figure: tool_selection -->

![Tool selection: right answers at each budget. The numbers are in the table below.](../benchmarks/results/charts/tool_selection.svg)

| Budget | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 |
|---|---|---|---|---|---|
| ContextAnvil | 93% (1,418) | 94% (2,116) | 93% (2,691) | 93% (2,805) | 93% (2,805) |
| Top-k search | 38% (1,817) | 52% (3,316) | 70% (5,901) | 91%* (7,533) | 94%* (6,721) |
| Cut off | 38% (1,817) | 52% (3,316) | 70% (5,901) | 91%* (7,533) | 94%* (6,721) |

*Send everything* got 94%\* with 6,721 tokens. ContextAnvil needs few tokens here because it sends only the tools
that fit the question. The other two lines are the same, because there are no documents to rank.

\* Without the prompts that OpenAI refused, see [failed calls](#failed-calls).

### Document questions

The answer needs facts from two paragraphs. They are hidden among 20, 50 or 100 paragraphs from Wikipedia.

<!-- figure: doc_qa -->

![Document questions: right answers at each budget. The numbers are in the table below.](../benchmarks/results/charts/doc_qa.svg)

| Budget | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 |
|---|---|---|---|---|---|
| ContextAnvil | 64% (1,888) | 64% (2,848) | 64% (3,422) | 64% (3,496) | 64% (3,496) |
| Top-k search | 63% (1,902) | 64% (3,595) | 63% (5,988) | 63% (8,045) | 63% (8,046) |
| Cut off | 38% (1,906) | 46% (3,601) | 49% (5,985) | 53% (8,045) | 53% (8,046) |

*Send everything* got 53% with 8,046 tokens. Two things stand out:

- **More text did not help.** With everything in the prompt, both paragraphs are always there, and the model still
  answers fewer questions than with a quarter of the text.
- **The order counts.** At 32,000 tokens *Top-k search* and *Cut off* send exactly the same paragraphs. With the best
  ones first it is 63%, in the given order 53%.

### Long conversation

Early in a chat of 20, 40 or 60 turns, the user mentions a fact. At the end they ask for it.

<!-- figure: long_conversation -->

![Long conversation: right answers at each budget. The numbers are in the table below.](../benchmarks/results/charts/long_conversation.svg)

| Budget | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 |
|---|---|---|---|---|---|
| ContextAnvil | 100% (1,872) | 100% (2,915) | 100% (3,135) | 100% (3,135) | 100% (3,135) |
| Top-k search | 33% (1,856) | 82% (2,914) | 100% (3,135) | 100% (3,135) | 100% (3,135) |
| Cut off | 33% (1,856) | 82% (2,914) | 100% (3,135) | 100% (3,135) | 100% (3,135) |

*Send everything* got 100% with 3,135 tokens. The other two keep the newest messages, so with a small budget the old fact
is gone.

### Mixed questions

One app with tools, documents and a chat. Each question needs one of them, or none: some are only small talk.

<!-- figure: mixed_intent -->

![Mixed questions: right answers at each budget. The numbers are in the table below.](../benchmarks/results/charts/mixed_intent.svg)

| Budget | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 |
|---|---|---|---|---|---|
| ContextAnvil | 88% (1,753) | 88% (2,617) | 88% (2,813) | 88% (2,813) | 88% (2,813) |
| Top-k search | 66% (1,919) | 65% (3,894) | 79% (7,932) | 84% (10,128) | 84% (10,128) |
| Cut off | 60% (1,907) | 65% (3,894) | 79% (7,932) | 84% (10,128) | 84% (10,128) |

*Send everything* got 84% with 10,128 tokens.

## Was the needed information in the prompt?

A model can only use what it gets. This table shows how often the prompt contained what the answer needs: the right
tool, both paragraphs, or the message with the fact.

| Task | Method | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 |
|---|---|---|---|---|---|---|
| Tool selection | ContextAnvil | 99% | 99% | 99% | 99% | 99% |
| Tool selection | Top-k search | 40% | 54% | 74% | 97% | 100% |
| Tool selection | Cut off | 40% | 54% | 74% | 97% | 100% |
| Document questions | ContextAnvil | 97% | 99% | 99% | 99% | 99% |
| Document questions | Top-k search | 96% | 99% | 100% | 100% | 100% |
| Document questions | Cut off | 19% | 45% | 77% | 100% | 100% |
| Long conversation | ContextAnvil | 100% | 100% | 100% | 100% | 100% |
| Long conversation | Top-k search | 33% | 82% | 100% | 100% | 100% |
| Long conversation | Cut off | 33% | 82% | 100% | 100% | 100% |
| Mixed questions | ContextAnvil | 95% | 99% | 99% | 99% | 99% |
| Mixed questions | Top-k search | 69% | 75% | 95% | 100% | 100% |
| Mixed questions | Cut off | 54% | 71% | 95% | 100% | 100% |

If this number is high and the right answers are not, as with the document questions, the model had what it needed and
still got it wrong.

## What each part adds

In a second run, one thing was changed at a time. It has 100 questions per task, all of them hard: 100 tools, 100
paragraphs, or 60 turns. Differences of a few points are chance.

| What was changed | Tools, 1,000 | 2,000 | 4,000 | Documents, 1,000 | 2,000 | 4,000 |
|---|---|---|---|---|---|---|
| **Default** | 92% | 94% | 94% | 59% | 62% | 65% |
| Nothing is shortened, only kept or dropped | 93% | 93% | 92% | 58% | 62% | 62% |
| Tools are not scored | 18% | 29% | 51% | 59% | 62% | 65% |
| Scores from embeddings | 85% | 89% | 91% | 58% | 59% | 57% |
| Embeddings, and a reranker for documents | 85% | 89% | 91% | 56% | 61% | 59% |
| LLMLingua-2 shortens documents | 92% | 94% | 94% | 56% | 61% | 64% |
| Old messages can become a summary | 92% | 94% | 94% | 59% | 62% | 65% |
| For comparison: Top-k search | 8% | 19% | 31% | 54% | 65% | 63% |

- **Scoring the tools matters most.** Without it, right answers at 2,000 tokens fall from 94% to 29%.
- **The extra models did not beat the default.** That is why they are off unless you
  [turn them on](configuration.md#scoring).
- **Long conversation** is not in the table: every variant got 100%, except summaries at 1,000 tokens (86%).
  *Top-k search* got 0%, 0% and 47%.

[Routing](concepts.md#routing) was tried with the mixed questions. At 2,000 tokens it made the prompts 10% smaller, with
the same 88% right answers. It was careful: for 58 of the 80 questions it was not sure enough and changed nothing. It
never chose a wrong profile.

## How it was measured

| Task | Questions | From | A right answer |
|---|---|---|---|
| Tool selection | 400 | BFCL, a public dataset | the right tool, with arguments that BFCL accepts |
| Document questions | 300 | HotpotQA, a public dataset | the exact words of the answer key, apart from capital letters, punctuation and articles |
| Long conversation | 300 | generated from templates | the reply contains the fact |
| Mixed questions | 80 | the three above, plus small talk | as in the task it comes from; for small talk, no tool call |

- **Model:** `gpt-4o-mini`, temperature 0, at most 256 tokens per answer. The run is from December 25, 2026.
- **Budget:** what the prompt may use. The tokens for the answer come on top.
- **Same start for all:** every method gets the same material in the same shuffled order, and writes it in the same format.
- **The budget held.** ContextAnvil built 27,900 prompts in the two runs, and none was too large, neither by its own
  count nor by OpenAI's.
- **Tokens are the library's count.** OpenAI counts tools as fewer tokens, so the sizes with tools are on the high side,
  for every method.

### Failed calls

442 of the 33,480 calls in the main run failed, all for one reason: OpenAI accepts at most 128 tools per request. They are
left out of the averages. With 200 tools, *Send everything* failed on all 100 questions. *Top-k search* and *Cut off*
failed on 71 of them at 16,000 tokens and on all 100 at 32,000. ContextAnvil had no failed call.

### Limits

- It is one run with one small model. Other models may behave differently.
- The exact words are a strict test. A correct document answer in other words counts as wrong, for every method.
- Two of the four tasks are generated. Real chats are messier.
- With a large enough budget, every method sends nearly everything, and there is little left to win.

## Added latency per feature

How long one `build()` takes, for a request with 50 documents, 80 tools and 40 chat messages (18,245
tokens) that must fit 8,000 tokens. Measured on a laptop processor (Intel i7-13700HX, 24 threads),
**without a GPU**, with every time limit switched off.

| Setting | Load once (s) | New texts (ms) | Added | Known texts (ms) | Added |
|---|---|---|---|---|---|
| `default` | 0.1 | 19 | | 9 | |
| `routing: rules` | 0.1 | 20 | +1 | 9 | 0 |
| `routing: embedding` | 4.5 | 35 | +16 | 22 | +14 |
| `routing: zeroshot` | 4.0 | 50 | +31 | 37 | +28 |
| `scoring: embedding` (documents, tools and history) | 4.6 | 1,886 | +1,867 | 24 | +15 |
| `scoring: embedding`, `cache: disk` | 4.9 | 1,953 | +1,934 | 39 | +30 |
| `scoring.docs: reranker` | 1.4 | 501 | +482 | 488 | +480 |
| `compression.docs: llmlingua` | 4.9 | 756 | +737 | 146 | +137 |
| `compression.summary` | – | about 2,900 | | same as `default` | |

- **Load once:** creating the first `Assembler` of a program, with the model already downloaded.
  Later assemblers share the loaded model.
- **New texts:** the first build with these documents, tools and messages (median of 3).
- **Known texts:** a new question about the same documents, tools and chat (median of 5). For
  `cache: disk` this is the first build after a restart (median of 3).
- **`compression.summary`** was not measured by this script, because it calls a paid model. 2.9 s is
  the median build in the paid benchmark run that used it (`gpt-4o-mini`). A summary that is already
  stored adds no call.

What the numbers mean:

- **The default needs no model** and adds 9 to 19 ms.
- **Embeddings are slow once per text.** Afterwards only the question is new. The 1.9 s is the total
  for three scorers, and the time limit (`scorer_timeout_s`, 2 s) applies to each of them. On a
  slower machine the first build can pass the limit: it then uses BM25 and says so in
  `report.warnings`, while the model finishes in the background and fills the cache. To avoid
  that, run one build when your app starts, use `cache: disk` or `redis` so that results survive a
  restart, or raise the limit.
- **The reranker is slow for every question**, because it reads the question together with each
  document. Nothing can be prepared ahead.
- **LLMLingua takes about 70 ms for each short paragraph it has not seen**, so its time depends on
  how many documents match the question: between 0 and 20 new ones here.
- **A GPU helps embeddings and routing** (853 ms instead of 1,886 for new texts, on a laptop RTX
  4060). It does not change the reranker or LLMLingua, which run on the processor.

Measure your own machine (free, about a minute; downloads the models the first time):

```bash
uv run --all-extras --group bench python -m benchmarks.latency        # processor only
uv run --all-extras --group bench python -m benchmarks.latency --gpu  # with a GPU
```

## Raw data and code

Everything behind this page is in the repository:

- [Every single answer](../benchmarks/results), one file per task, and the
  [report with all tables](../benchmarks/results/REPORT.md)
- [The code, and how to run it yourself](../benchmarks/README.md) with the model of your choice
