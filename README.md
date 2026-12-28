# ContextAnvil ⚒️

**Hammer your LLM context down to size, without losing what matters.**

LLM apps usually have more to send than fits: long chat histories, dozens of retrieved documents and hundreds of tool schemas. Most apps either send everything (slow, expensive and distracting for the model) or cut off whatever overflows (and lose the important parts).

ContextAnvil sits between your app and the model. For every request it scores each piece of context for relevance, keeps the important parts whole, compresses the middling ones, drops the rest, and guarantees the result never exceeds your token budget. Every decision is recorded in a report, so you can see exactly what the model was given and why.

- **Hard budget guarantee:** the assembled prompt never exceeds your limit.
- **Smart selection:** scores documents, tools and chat history against the question, and shortens what doesn't fit whole.
- **Optional models:** rank by meaning with embeddings or a reranker, compress documents with LLMLingua, or summarize old chat turns with an LLM. All are off by default, have a time limit, and fall back to the simple method if they fail.
- **Routing:** small questions can get a small prompt (optional, off by default).
- **Fast:** the default setup needs no model and adds 9 to 19 ms for 50 documents, 80 tools and 40 messages ([time per feature](docs/benchmarks.md)). Slow results can be kept in memory, on disk or in Redis.
- **Explainable:** a per-item report shows what was kept, compressed or dropped. With [tracing](docs/tracing.md) on, every build also shows up in your monitoring tool.
- **Works with what you have:** call any model through LiteLLM, add a node to a LangGraph agent ([integrations](docs/integrations.md)), or put the OpenAI-compatible [proxy](docs/proxy.md) in front of an existing app.

The library is in early development and not on PyPI yet.

## Benchmark results

Accuracy at a 2,000-token prompt budget, with the mean prompt size in brackets. Model `gpt-4o-mini`, one run (seed 0, temperature 0). `full` sends everything with no budget; `truncate` keeps context in its original order until the budget is full; `topk` keeps the documents with the best BM25 scores. Bold marks the best of the strategies that keep to the budget.

| Suite | ContextAnvil | `full` | `truncate` | `topk` |
|---|---|---|---|---|
| Tool selection: pick the right tool and arguments from 10–200 tools (BFCL, 400) | **93%** (1,418) | 94% (6,721)* | 38% (1,817) | 38% (1,817) |
| Document QA: two-hop questions among 20–100 paragraphs (HotpotQA, 300) | **64%** (1,888) | 53% (8,046) | 38% (1,906) | 63% (1,902) |
| Long conversation: recall a fact from early in 20–60 turns (generated, 300) | **100%** (1,872) | 100% (3,135) | 33% (1,856) | 33% (1,856) |
| Mixed intent: tools, documents, history or small talk (generated, 80) | **88%** (1,753) | 84% (10,128) | 60% (1,907) | 66% (1,919) |

\* `full` failed on all 100 questions with 200 tools, because OpenAI accepts at most 128 tools per request; its figure covers the other 300. On those same 300, ContextAnvil scores 95% with 1,267 tokens on average.

What this shows, and what it doesn't:

- At 2,000 tokens ContextAnvil matches or beats sending everything on all four suites, with 40–83% fewer prompt tokens.
- On document QA ContextAnvil and `topk` are level: the one-point difference is noise. ContextAnvil used to score 61% there; putting the best documents first, now the default, made the difference ([details](docs/decisions.md#L340)). Those answers were reused from the earlier run that tested this order, so they are not a second, independent confirmation.
- Routing (optional) saved 6–10% of tokens on the mixed suite with no change in accuracy, but its embedding router was rarely confident: every document and history question fell back to the default profile.
- The optional models did not beat the BM25 default. In a separate run (100 questions per suite, the largest sizes, budgets of 1,000 to 4,000), embeddings, the reranker, LLMLingua and chat summaries were level with it or worse, so they stay off by default ([results](benchmarks/results/ablations/REPORT.md)).
- These are one run of one small model. Sample sizes are 80–400 questions per suite, so differences of 1–3 points are within noise.

Full tables for budgets 2,000–32,000, charts, ablations and routing are in [benchmarks/results/REPORT.md](benchmarks/results/REPORT.md); how to rerun them is in [benchmarks/README.md](benchmarks/README.md).

## Demo

A playground shows the library at work: pick an example or paste your own input, move the token budget, and watch which messages, documents and tools are kept, shortened or dropped, and whether the model still answers correctly. It is not online yet; to run it on your computer (Python 3.11+, [uv](https://docs.astral.sh/uv/) and Node 22+):

```bash
make demo-api                     # the backend, on port 8000
cd demo/web && npm ci && cd ../..
make demo-web                     # the website, in a second terminal, on http://localhost:3000
```

More about the [backend](demo/api/README.md) and the [website](demo/web/README.md).
