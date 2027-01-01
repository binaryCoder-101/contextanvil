# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- A documentation website, built from `docs/` with MkDocs Material and published on GitHub Pages. It has a
  figure to try budgets with, a search, light and dark colors, and every page as Markdown for AI assistants
  (`llms.txt`).
- The documentation explains the benchmarks in full: every budget, what each part adds, failed calls, how it was
  measured, and its limits. A test compares the tables with the stored results.
- A [launch post](https://binarycoder-101.github.io/contextanvil/blog/launch/): the problem, how the library
  chooses, what the benchmarks say, and what went wrong on the way.
- The README has a section on what was learned, and a roadmap.

### Changed
- The README, the links on PyPI and the main website lead to the documentation website. It is also in the
  menu at the top of the main website.
- The main website shows the install command on its first screen and links to PyPI.
- The README's example for sending a prompt leaves out an empty list of tools, which OpenAI refuses.
- The warning about estimated token counts, for example for Claude, no longer calls the model unknown. It
  says that the numbers are estimates and to leave some room in the budget.
- The website and the README say that the library works with any model. The playground names `gpt-4o-mini` as
  the model that its answers were recorded with.

### Fixed
- Room reserved for a section (`min`) could be given away again in prompts with up to 16 items, if the section
  never reached its minimum. A tool could be left out although room was reserved for it.
- The warning about a minimum that is not met shows the tokens that are really used.

## [0.1.0] - 2026-12-30

The first version on PyPI.

### Added
- Milestone 0: repository scaffold, packaging, tooling and CI.
- Milestone 1: data model (`Item`, `Section`, `Variant`, `VariantKind`), `Budget` and
  `SectionLimit`, error types, basic `AssemblerConfig` with YAML/dict loading, config
  hashing and model presets.
- Tokenizers: tiktoken (OpenAI models), Hugging Face (`hf:<repo>`, extra `hf`) and a
  heuristic fallback, with a shared LRU cache and documented overhead constants.
- Input normalization for every input shape, including tool-call/result pairing.
- Milestone 2: `Assembler.build()` / `abuild()` / `from_config()` end to end, returning
  OpenAI-format messages, selected tools and a `Report` (`to_dict`, `to_json`, `summary`).
- Heuristic scorers: `RecencyScorer`, BM25 `LexicalScorer`, lexical `ToolScorer` with
  `always_include`, and `CompositeScorer` with per-section weights and failure fallbacks.
- Compressors: head-and-tail `TruncateCompressor` for docs and `ToolMinifyCompressor`.
- Greedy allocator (hull steps, re-planning, seeding, local search) and an exact DP solver.
- Ordering policies `cache_friendly` (lost-in-the-middle doc placement) and `relevance`.
- Exact recount after rendering, so the prompt never exceeds the budget.
- Property tests (Hypothesis) and performance tests (pytest-benchmark).
- Examples `01_quickstart.py` and `02_support_bot.py` (offline).
- Milestone 2.5: modular system prompts. `system` also accepts a list of strings and dicts
  (`id`, `text`, `required`, `priority`, `stable`). Optional modules are scored per query and
  can be shortened or dropped; required stable modules form an unchanging prefix.
- Pre-flight routing (off by default): `NoopRouter`, `RuleRouter`, `EmbeddingRouter` (extra
  `embed`) and `ZeroShotRouter` (new extra `route`), configured under `routing:` with
  profiles that switch sections off, tighten limits, scale the budget or give a model hint.
  New `router=` argument, `result.route`, `report.route` and `report.budget_effective`.
- Report: `per_section["system"]` splits its tokens into `required` and `optional`.
- Context windows for current OpenAI and Claude models, checked against the providers' docs.
- Example `05_routing.py` (offline).
- Milestone 3: benchmark harness in `benchmarks/` (`python -m benchmarks.run`,
  `python -m benchmarks.report`). Suites: tool selection (BFCL v3 simple, 10–200 tools),
  document QA (HotpotQA distractor, 20–100 paragraphs), long conversation (generated, 20–60
  turns) and mixed intent (routing). Strategies `full`, `truncate`, `topk`, `contextanvil`,
  `contextanvil-routed` and two ablations. Disk cache for model replies, each distinct request sent once per run, a cost estimate with
  confirmation before paid calls, `--smoke`, and an offline `--fake-llm` mode. Reports with
  accuracy-vs-budget charts and tables for tokens saved, ablations, routing, repair rate and
  failed calls.
- First real smoke results (`gpt-4o-mini`, 988 calls) in `benchmarks/results/`.
- Full benchmark results (`gpt-4o-mini`, 33,480 jobs, 6,966 calls sent) in `benchmarks/results/` and a results table in the README. The report compares ContextAnvil with `full` only on the questions where `full` ran.
- Results of the Milestone 4 runs (`gpt-4o-mini`): the main benchmark with the new document order, and
  `benchmarks/results/ablations/`. No model-based option beat the BM25 default.
- Committed dataset files with their licenses (`benchmarks/data/`) and a script to rebuild them.
- A `bench` dependency group (`litellm`, `diskcache`, `huggingface-hub`, `matplotlib`,
  `pyarrow`), a CI job for the harness, and `make bench-fake` / `bench-report`.
- Milestone 4: model-based scorers, off by default and chosen under `scoring:`.
  `EmbeddingScorer` (extra `embed`) for documents, tools and history, and `RerankerScorer`
  (extra `rerank`), a cross-encoder that runs on ONNX Runtime or PyTorch. `auto` picks the best
  one installed. Each has a time limit (`scorer_timeout_s`) and falls back to BM25 with a warning.
- The `rerank` extra lists `tokenizers` and `huggingface_hub`, which its ONNX path uses, instead of
  `optimum`.
- `LLMLinguaCompressor` (extra `lingua`, `compression.docs: llmlingua`) and `SummarizeCompressor`
  (extra `llm`, `compression.summary`), which replaces old chat turns with one LLM-written summary
  and asks for it only when it would be used. Summaries are kept on disk (`DiskCache`).
- `Assembler` accepts `doc_compressor=` and `summarizer=`, to share loaded models or use your own.
- Benchmark strategies for each of these features, `contextanvil-no-compression`,
  `contextanvil-no-tools-retrieval`, and `configs/ablations.yaml`. The cost estimate includes the
  summaries a run would pay for.
- Milestone 5: cache backends under `cache:`: `memory` (default), `disk` (extra `llm`) and `redis`
  (needs the `redis` package). They keep embeddings, LLMLingua texts and summaries. A cache that
  fails never changes or stops a build; the report has a warning. New `cache=` argument on
  `Assembler` for your own cache.
- `python -m benchmarks.latency` measures the time each feature adds; results in
  `docs/benchmarks.md`.
- Milestone 6: `integrations.messages.from_messages` turns a chat into the inputs of `build()`,
  including agent chats that end with tool calls.
- `integrations.litellm.completion` / `acompletion` (extra `llm`): assemble and call a model in one
  step. `hint_models` lets the router's `model_hint` choose the model.
- `integrations.langgraph.context_node` (extra `langgraph`).
- An OpenAI-compatible proxy (extra `proxy`), `python -m contextanvil.proxy`, with streaming and
  stored reports. It only answers this computer unless `CONTEXTANVIL_PROXY_KEY` is set.
- Examples `03_many_tools_agent.py`, `04_langgraph_agent/` and `06_litellm.py`, with scripted
  answers by default, and a CI job for the integrations and the proxy.
- History items with `metadata={"after_query": True}` are placed after the query. A query with
  `metadata={"background": "..."}` is scored with that text if no document or no tool matches it.
- Milestone 7: `tracing: true` (extra `otel`) creates an OpenTelemetry span for each build, with a
  child span for each stage. It has token totals and counts, never text from the prompt.
- Examples `07_tracing.py` and `08_langfuse.py`, which has a `report_to_langfuse` helper to copy.
- Work with a time limit, such as the call that writes a summary, sees the caller's context
  variables, so its own spans belong to the right trace.
- Milestone 8: the backend of the demo ([demo/api](demo/api/README.md)), a FastAPI server with four
  scenarios, stored and live answers, limits on size, rate and spending, and a Docker image. The
  stored answers come from `gpt-4o-mini`.
- Milestone 9: the website of the demo ([demo/web](demo/web/README.md)), built with Next.js: a start page
  with a token budget to drag, a playground where cards move between "Kept", "Compressed" and "Dropped",
  the benchmark charts, and an explanation of the six steps. The start page also has a moving diagram of
  what goes in and what comes out, the report with a reason for each item, and a list of known limits.
- A new README with a moving demo, a tested quickstart, charts, integrations, design decisions and limits.
  Two scripts in `demo/web/scripts/` draw its pictures again when the website or the results change.

- A release workflow: pushing a tag such as `v0.1.0` tests, builds, checks and publishes the package to
  PyPI. The steps are in [docs/deploying.md](docs/deploying.md).

### Changed
- The package needs `pydantic` 2.10, `tiktoken` 0.8, `numpy` 1.26 and `pyyaml` 6.0.1 or newer. Before, it
  allowed `pydantic` 2.0, with which it could not even be imported.
- Documentation pages: [quickstart](docs/quickstart.md), [concepts](docs/concepts.md),
  [configuration](docs/configuration.md) and [API](docs/api.md). Tests run their code and compare the tables with the
  settings.
- The demo website is in motion. The start page opens with a whole prompt that a press brings down to its
  budget, with the left-out parts falling out of it. Behind its first section lie small hexagons that
  fade out around the headline. Rows of them light up in the colors of the parts of a prompt, a hot
  trail follows the pointer, and a click sends out a ring and sparks. On all pages, patches of the same
  hexagons lie at the sides, and a spark runs down a thin line beside the content while you scroll and
  lights up each section it reaches. Sections come in when they are scrolled to, bars fill, numbers
  count up and demos tilt into place. One button pauses what moves around the budget, and visitors who
  ask for less motion get the finished page at once. Also new: brighter section colors, numbered section labels, demos in window
  frames and a footer with links to the docs.
- The playground of the demo website uses its space better: the kept, compressed and dropped items stand below
  each other in full rows, long lists can be closed again, and the budget, the input and the answers stay in
  view while you scroll. The buttons that filter the cards have the icon and color of their section.
- The playground follows the budget slider at once: numbers, context window, cards and answers change while it
  moves, without waiting for the server. The slider and the context window are one large panel over the whole
  width. For this, the demo API has two new addresses, `POST /assemble/sweep` (the reports for all
  positions of the slider) and `GET /scenarios/{id}/answers`, and compresses its responses.
- The playground has a finer look: a slim slider and context window, flat panels, lists in one frame, aligned
  numbers, and a header as wide as the page. Pointing at a part of the context window marks it, and
  the room that is left in it is hatched. Documents are purple now, on all pages. The budget is a
  framed field to type in, and the numbers beside it have two clear sizes.
- The demo website needs no server any more. The results for its examples are computed in advance for every
  position of the budget slider and every combination of options, and are part of the site. Pasting a prompt of
  your own and live answers appear when the site is built with the address of the demo API
  (`NEXT_PUBLIC_API_BASE_URL`). `make demo-examples` writes the stored results again.
- The demo website is online: <https://contextanvil.vercel.app>. Links to it show a preview picture.
- The start page of the website scrolls about twice as fast on a slow computer, needs about half of the work at rest,
  and looks the same.
- The button to GitHub in the header of the website shows the number of stars.
- Fixed: on the page "How it works", the steps opened to an empty strip instead of their text.
- Loaded models are shared by all assemblers of a program.
- Faster: a repeated default build (14.7 to 8.4 ms), LLMLingua (41 documents in 4.1 s instead of
  19.4 s, same texts) and the ONNX reranker (50 documents in 445 ms instead of 900 ms).
- Embeddings are computed one text at a time, so a score never depends on which other texts were
  in the same call. On a GPU this is slower the first time.
- **Default output:** the `cache_friendly` order now puts the best document first in the docs
  block, instead of the best ones at the start and end. Best-first scored 64% against 59% on
  document QA at 4,000 tokens.
- Real benchmark results in `benchmarks/results/` are no longer git-ignored (they are meant
  to be committed); fake-model results in `benchmarks/results/_fake/` are.
- A budget larger than a verified model's context window now raises `ConfigError`. For other
  models the check is skipped and the report has a warning.
- If the exact recount exceeds the budget, the item with the lowest value per token is
  dropped (before: the lowest score).
- `system=["text"]` is now a modular prompt; before, it raised `InputError`.

### Fixed
- The reranker no longer contacts Hugging Face once its model is downloaded. On a bad connection,
  loading it could hang for over a minute.
- Default budgets used wrong context windows for several models, e.g. `gpt-4-32k`,
  `gpt-4-1106-preview` and `gpt-4-0125-preview` (were 8,192), `o1-mini`, `gpt-5-chat-latest`,
  `gpt-5.4` and current Claude models.
