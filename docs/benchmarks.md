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

The [full report](../benchmarks/results/REPORT.md) covers budgets from 2,000 to 32,000 tokens. How to run the
benchmarks yourself is in the [guide to the harness](../benchmarks/README.md).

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
