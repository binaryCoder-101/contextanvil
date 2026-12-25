# Benchmarks

These benchmarks measure how often a model answers correctly when its prompt is built by
ContextAnvil, compared with simpler ways of fitting the same material into the same token
budget.

Each **sample** is a question plus far more context than it needs. Each **strategy** builds a
prompt from it under a **budget** (prompt tokens; the reply's tokens are reserved on top). A
model answers, and the answer is marked right or wrong.

## Running

Install the benchmark dependencies once: `uv sync --all-extras --group bench` (or `make sync`).

| Command | What it does | Cost |
|---|---|---|
| `make bench-fake` | Smoke suite with the **fake model**, then the report, into `benchmarks/results/_fake/` | free, offline |
| `make bench-smoke` | Smoke suite (≤ 20 samples per suite, 2 budgets) with the real model | paid: asks first |
| `make bench` | Full suite (`configs/full.yaml`) | paid: asks first |
| `configs/ablations.yaml` (command inside the file) | The Milestone 4 features one by one, into `results/ablations/` | paid: asks first |
| `make bench-report` | `REPORT.md` and charts for `benchmarks/results/` | free |

Without `make`: `uv run --group bench python -m benchmarks.run --config <file> [--smoke]
[--fake-llm] [--yes] [--output-dir DIR]`, then `uv run --group bench python -m
benchmarks.report --results-dir DIR`.

**Before a paid run:** put the provider's key in `.env` (for example `OPENAI_API_KEY=...`; it
is never committed), and set `answer_model` in the config to a
[LiteLLM model name](https://docs.litellm.ai/docs/providers). The run then builds every prompt,
prints the number of calls and an estimated cost range from LiteLLM's price list, and waits
for `y`. `--yes` skips the question. Every reply is cached in `benchmarks/.llm_cache/`, so
running the same config again only pays for calls it has not made before.

The time each feature adds to a build is measured separately, free of charge:
`uv run --all-extras --group bench python -m benchmarks.latency`. Results and explanation:
[docs/benchmarks.md](../docs/benchmarks.md).

## The fake model

`--fake-llm` replaces the model with a few lines of code that read the answer key: it answers
correctly exactly when the evidence the answer needs (the supporting sentences, the right
tool, the planted fact) is in the prompt, and wrongly otherwise. It exists to test the
harness offline and for free (CI runs it on every push).

Its numbers show only whether each strategy kept the needed context. They do not show how a
real model behaves (it may ignore context that is there, get distracted, or know the answer
anyway), so **fake results are never published**; they go to `results/_fake/`, which git
ignores, and their report says so at the top.

## Suites

| Suite | Data | Sizes | Correct means |
|---|---|---|---|
| `tool_selection` | BFCL v3 `simple`: 400 questions, one function each | catalog of 10, 50, 100 or 200 tools (the right one plus tools from other questions) | the right function with arguments BFCL accepts (`function_correct` records the function alone) |
| `doc_qa` | HotpotQA distractor, validation split | 20, 50 or 100 paragraphs (the question's 10, of which 2 hold the answer, plus paragraphs from other questions) | exact match after normalization; `f1` is also recorded |
| `long_conversation` | generated from templates, no model involved | 20, 40 or 60 turns, 1–3 facts planted in the first 30% | the reply contains the planted value |
| `mixed_intent` | samples from the three suites plus small talk, each with every section present | 50 tools, 20 paragraphs, 10–20 turns | as in its source suite; small talk: any reply without a tool call |

Tools and documents are shuffled with a fixed seed so the right one is not always first.
`questions` in a config is the number of base questions; each becomes one sample per size.

**Data sources and licenses** (details in [data/LICENSES.md](data/LICENSES.md)):

- BFCL: [gorilla-llm/Berkeley-Function-Calling-Leaderboard](https://huggingface.co/datasets/gorilla-llm/Berkeley-Function-Calling-Leaderboard),
  revision `61fc0608cfd831fcfbbaa676ebdfef0ed963eeda`, Apache-2.0. The whole `simple` set is
  committed in `data/bfcl_v3_simple.jsonl`.
- HotpotQA: [hotpotqa/hotpot_qa](https://huggingface.co/datasets/hotpotqa/hotpot_qa), config
  `distractor`, split `validation`, revision `1908d6afbbead072334abe2965f91bd2709910ab`,
  CC BY-SA 4.0. The first 50 questions are committed in
  `data/hotpot_dev_distractor_sample.jsonl` (same license); `source: hub` in a config
  downloads the whole split instead.

`uv run --group bench python -m benchmarks.data.prepare` rebuilds both files from the sources.

## Strategies

| Strategy | What it does |
|---|---|
| `full` | Sends everything, ignoring the budget. Runs once per sample (`budget` is empty). |
| `truncate` | System prompt and question, then history newest-first, documents and tools in the given order, stopping at the first piece that does not fit. |
| `topk` | Like `truncate`, but documents ranked by BM25 (the same scorer ContextAnvil uses). |
| `contextanvil` | The default pipeline. |
| `contextanvil-routed` | The pipeline with the embedding router and four profiles (`routing.py`). |
| `contextanvil-relevance-order` | Ablation: `ordering="relevance"` instead of `cache_friendly`. |
| `contextanvil-all-modules` | Ablation: every optional system-prompt module kept instead of scored. |
| `contextanvil-no-compression` | Ablation: pieces are kept whole or dropped, never shortened. |
| `contextanvil-no-tools-retrieval` | Ablation: every tool scores the same, so tools are not picked by the question. |
| `contextanvil-embedding` | Documents, tools and history scored by embeddings instead of BM25. |
| `contextanvil-reranker` | Like `-embedding`, but documents scored by a cross-encoder. |
| `contextanvil-llmlingua` | Documents compressed with LLMLingua-2 instead of truncated. |
| `contextanvil-summary` | Old chat turns can be replaced by a summary written by the answer model. |

The last four switch a feature **on**, because all of them are off by default. They run local
models with no time limit, so results do not depend on the computer's speed (`assemble_ms` does).
`contextanvil-summary` makes paid calls while it builds prompts. Building prompts for the cost
estimate never makes such a call: a placeholder of the maximum length stands in, and the summaries
are listed in the estimate. Their cost is `summary_cost_usd` in `latest.json`, not part of any row.

The committed results in `results/` were made before Milestone 4 changed the default document order
to best-first.

All strategies format documents, tools and the system prompt the same way and count tokens
with the same tokenizer, so prompt sizes are comparable. Every sample uses a modular system
prompt with two required and four optional modules (`suites/base.py`).

## Config fields

| Field | Meaning |
|---|---|
| `answer_model` | LiteLLM model name. ContextAnvil counts tokens for the name without its provider prefix. |
| `budgets` | Prompt budgets in tokens. |
| `strategies` | Names from the table above. |
| `suites` | `name`, `questions`, `sizes`, and for `doc_qa` `source: bundled` or `hub`. |
| `seed` | Seeds every random choice and is sent to the model. |
| `max_tokens` | Reply limit, also reserved in every budget. |
| `temperature` | `0.0` by default; `null` sends none (for models that reject it). |
| `concurrency` | Model calls at once. |
| `router_encoder` | `sentence-transformers` (needs the `embed` extra; downloads `embedding_model` once) or `hashing` (offline; `--fake-llm` always uses it). |
| `router_min_confidence` | Below this, the routed strategy uses the default profile. |
| `cache_dir`, `output_dir` | Where replies and results go. |

## Results

A run writes `<output_dir>/<suite>/<timestamp>.parquet` (one row per sample × strategy ×
budget) and `<output_dir>/latest.json` (settings, file names and a summary). The report adds
`REPORT.md` and `charts/<suite>.svg`/`.png`.

| Column | Meaning |
|---|---|
| `correct`, `f1`, `function_correct` | The marks (see Suites). |
| `evidence_included` | Whether the needed evidence was in the prompt. |
| `prompt_tokens` | ContextAnvil's count of the prompt; `api_prompt_tokens` is the provider's. |
| `completion_tokens`, `cost_usd`, `llm_latency_ms` | From the provider (cost from LiteLLM's prices). A cached reply keeps the values of the original call, and `cached` is true. |
| `assemble_ms` | Time to build the prompt. |
| `items_kept`, `items_compressed`, `items_dropped` | What the strategy did with each piece. |
| `true_profile`, `route_profile` | The sample's label and the routed strategy's choice. |
| `repaired` | ContextAnvil's final exact recount had to drop something. |
| `warnings`, `error`, `reply`, `tool_called` | For debugging. A row with an `error` is left out of every average. |

The report shows accuracy against budget per suite, how many tokens ContextAnvil needs to
match `full`, the ablations, routing quality on the mixed suite, and the repair rate.
