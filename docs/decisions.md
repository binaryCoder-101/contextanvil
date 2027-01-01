# Decisions

One short entry per place where the spec was ambiguous and a choice was made.
Numbers are stable ids in the order entries were recorded, so a milestone's entries are not
always consecutive (the M0 entries were written down after M2).

## M0: Scaffold

32. **src layout.** The package lives in `src/contextanvil/`, so tests import the installed
    package rather than the folder on disk, and packaging mistakes show up in tests.
33. **uv + hatchling.** uv creates the environment, resolves and locks versions (`uv.lock`)
    and runs commands, all in one fast tool; hatchling builds the package.
34. **Light core, heavy features in extras.** Core is `pydantic`, `pyyaml`, `tiktoken`,
    `numpy` (PLAN §3.1). Every heavy feature has its own extra; `all` lists them all for
    development. Extras are imported lazily so `import contextanvil` never needs them.
35. **Dev tools in a dependency group**, not an extra: groups are never published, so users
    can't install test tooling by accident.
36. **ruff for lint and format**, line length 100, rule families E, F, W, I, B, UP, SIM, RUF.
    `*.md` is excluded from formatting because ruff format rewrote code blocks in Markdown.
37. **pyright strict on `src/` only.** Strict mode leaves no untyped values in the library;
    tests are not type-checked, to keep them quick to write.
38. **CI matrix 3.11, 3.12, 3.13 with `fail-fast: false`**, so a version-specific failure is
    visible on its own instead of cancelling the other jobs.
39. **CI installs the core only.** The tests then prove the core works without extras.
    Pyright gets the `hf` extra's types with `uv run --with tokenizers pyright`, which adds
    the package for that step only. (Before this, CI failed on every push since M1: pyright
    could not resolve the lazy import in `tokenizers/hf_tok.py`.) Rejected: installing extras
    in CI (hides core-needs-extra bugs; `all` pulls in torch) and `# pyright: ignore` comments
    (switch off checking).
40. **Working documents stay local.** `PLAN.md`, `CLAUDE.md` and `STUDY.md` are in
    `.gitignore`; `REVISIT.md` is in `.git/info/exclude`.
41. **Portfolio scope.** MIT license; no code of conduct, security policy, contributing guide,
    issue or PR templates.
42. **pre-commit** runs `ruff --fix` and `ruff-format` at commit time. It is opt-in per clone
    (`uv run pre-commit install`); CI is the real gate.

## M1: Data model, tokenizers, normalization

1. **Normalization lives in `normalize.py`.** §2 has no module for it; a separate module
   keeps `assembler.py` small. `normalize_inputs()` returns a frozen `NormalizedInput`.
2. **History item content.** A plain `{"role", "content": str}` message is stored as the
   string; any other message (tool calls, multimodal parts, `name`, ...) is stored as the
   full message dict, so nothing is lost when it is rendered back.
3. **Turn index.** `turn` = number of user messages seen so far, minus one (minimum 0).
   Messages before the first user message are turn 0.
4. **Tool-call groups** are named `tool-call-<position of the assistant message>`. An
   existing `group` on an `Item` is never overwritten. Orphan `tool`/`function` results are
   kept as standalone messages and produce a warning.
5. **Ids.** Content-hash ids look like `<section>-<12 hex>`. Collisions between auto ids are
   resolved with `-2`, `-3`... suffixes in input order. Explicit ids (doc ids, tool names,
   ids set on `Item`s) must be unique across all sections, otherwise `InputError`.
6. **Normalizer metadata.** Each item gets `position` (index in its input list); history
   items also get `turn`. These override user metadata keys with the same names.
7. **Tool token counting** = compact canonical JSON of the tool + `TOKENS_PER_TOOL` (8).
   Providers' internal tool formats are usually shorter, so this tends to over-count, which
   is the safe direction for the budget guarantee.
8. **Message token counting** follows OpenAI's cookbook (3 per message, +1 for `name`).
   Non-string fields (tool calls, content parts) are counted as canonical JSON.
9. **Tokenizer fallbacks.** If tiktoken or an HF tokenizer fails to load (e.g. offline), the
   heuristic tokenizer is used and `tokenizer.warnings` explains why; the assembler copies
   these into `report.warnings` (M2). Requesting `hf:` without the `hf` extra raises
   `MissingExtraError` instead, because that is a setup error.
10. **Heuristic** uses integer maths, `ceil(chars * 11 / 35)`, to avoid float rounding.
11. **Special tokens** in user text (e.g. `<|endoftext|>`) are counted as plain text
    (`encode_ordinary`) rather than raising.
12. **Budget validation.** Section minimums that sum to more than `available` are rejected
    when the `Budget` is created, since no allocation could satisfy them.
13. **Model presets.** `preset_budget(model)` uses the model's context window as `total`
    and reserves `min(4096, window // 8)` for output. Unknown models return `None`.
14. **tiktoken data.** tiktoken downloads its public BPE files once and caches them. Tests
    need them; CI caches them in `TIKTOKEN_CACHE_DIR`. No other network access in tests.
15. **Doctests** in `src/` run as part of `make test`, so docstring examples stay correct.
43. **Frozen models, unknown keys forbidden.** `Item`, `Variant`, `Budget`, `SectionLimit` and
    the config models are immutable (`frozen=True`); "changes" are copies via `model_copy`.
    Config models use `extra="forbid"` so typos fail instead of being ignored.
44. **Hashes.** SHA-1 for content ids and cache keys (stable across runs, fast; not a
    security use). SHA-256 truncated to 16 hex digits for `config_hash`. Python's `hash()`
    is not used because it changes between processes.
45. **Error hierarchy.** Every error derives from `ContextAnvilError`; `ConfigError` and
    `InputError` are also `ValueError`s and `MissingExtraError` is also an `ImportError`, so
    existing `except` clauses for the built-in types still catch them.
46. **Token-count cache.** One process-wide, thread-safe `LRUCache` of 200,000 entries,
    keyed by `("tokens:<tokenizer name>:<text|message|tool>", sha1(payload))`. Only the outer
    `count_*` call is cached. It stays in memory with every cache backend (106).
47. **Model names → tokenizers** use an ordered prefix table (longer prefixes such as
    `gpt-4o` before `gpt-4`), after stripping provider prefixes like `openai/`. Context
    windows use the longest matching prefix. Dated model versions need no extra entries.
48. **Tokenizer design.** `Tokenizer` is a `Protocol`; `BaseTokenizer` (an ABC) implements
    message and tool counting on top of `count_text`; `CachedTokenizer` wraps any tokenizer.
    A new tokenizer only implements `name` and `count_text`.
49. **Inputs are deep-copied** during normalization, so later changes to the caller's dicts
    can't change the items.
50. **Heuristic ratio.** 3.5 characters per token plus 10% (PLAN §5.2), not the "chars/4" in
    PLAN's file-tree comment: 4 under-counts more often, which risks the budget guarantee.

## M2: Allocator, ordering, report, heuristic scorers

16. **Allocation units.** Items sharing a `group` (within one section) become one unit with
    two options: every member FULL, or every member DROPPED (no DROPPED if any member is
    pinned). Group utility = sum of member scores; group score = highest member score.
17. **No zero-value upgrades.** The allocator only applies upgrades that add utility, so an
    item with score 0 is dropped even when budget is left over. Irrelevant context is
    noise, and the report says "low relevance (0.00)".
18. **Greedy refinements.** Plain ratio-greedy reached 0.05 of optimal on some random inputs.
    Three standard refinements were added (see `allocator/greedy.py`): (A) re-plan a unit's
    smaller upgrades when its big step stops fitting; (B) re-run greedy seeded with one
    upgrade chosen first (every seed when there are ≤ 16 units, else only the most useful
    one); (C) for ≤ 16 units, a local search that moves one unit to a cheaper option and
    refills. Cost: about 2 ms for 200 units, about 3.5 ms at 16 units.
19. **Property 6 gap (reported, threshold not loosened).** Over about 8,800 random
    instances with ≤ 12 items, greedy averages 99.9% of the exact optimum and was never below
    0.87. The property test passes 1000 Hypothesis examples on 5 different seeds. A
    20,000-example search does find rare constructed cases at 0.75–0.81, e.g. two 1-token
    items that each block one of two 144-token upgrades that exactly fill the budget; fixing
    those needs exact search. The default (CI) Hypothesis profile is derandomized so CI is
    stable; `make test-props` searches randomly and may surface such a case.
20. **Recent history.** The last `keep_recent_turns` turns get a score floor of
    `history.recent_min_score` (0.9) rather than being pinned. Collapsing older turns into a
    summary group needs the LLM summarizer and is deferred to M4; until then older messages
    are separate items (partial keeps by per-message score).
21. **Lexical scoring.** BM25 with k1=1.5, b=0.75, IDF over the items scored together,
    max-normalized so the best item in a section gets 1.0. Words are lowercased, split on
    punctuation, underscores and camelCase, stripped of stopwords (including filler verbs
    such as "get", common in tool names), and plurals are stemmed. Scores are rounded to 6
    decimals so floating-point noise cannot change decisions across machines.
22. **Pinned items, system and query score 1.0.** A failing scorer gives its items 0.5 and a
    warning; timeouts arrive with the model-based scorers in M4.
23. **Docs rendering.** All kept docs go into one message (role `docs_role`, default
    `user`). `doc_template` must contain `{text}`; `{id}` and `{text}` are replaced with a
    regex, so braces inside documents are safe. Each doc is costed as its block plus the
    separator; the docs message overhead and the reply priming are reserved up front.
24. **Exact recount.** After rendering, the prompt is counted exactly. If it ever exceeds
    the budget (an estimate was off), the lowest-scored non-pinned unit is dropped and the
    prompt re-rendered until it fits, with a warning. This is the final budget guarantee.
25. **Truncation** works on characters and snaps cuts to word boundaries; a variant is only
    kept if it is strictly cheaper than FULL once rendered. Docs under 40 tokens are not
    truncated.
26. **Tool minification** drops `description`, `title` and `examples` keywords, shortens the
    tool description to its first sentence, and removes enums with more than 10 values
    entirely (rather than truncating them, which would forbid valid values).
27. **Tool order.** `cache_friendly` sorts tools by name; `relevance` sorts by score.
28. **Report additions** beyond §5.8: `tokenizer`, `tokens_overhead` (chat-format tokens),
    a typed `SectionStats` per section (all five sections always present) and `counts()`.
29. **Exact solver** returns the best utility only (enough to measure the gap), using DP
    over tokens; section minimums are hard constraints there.
30. **`abuild`** runs `build` in a worker thread for now; concurrent I/O comes in M4.
31. **Performance tests** compare the benchmark median against the target times
    `CONTEXTANVIL_PERF_FACTOR` (CI sets 3 because shared runners are slower).
51. **Objective.** The allocator maximizes the sum of `score x utility factor` over the
    chosen options: the simplest objective a knapsack solver handles directly. Known weakness:
    it ignores item size, so many short, mildly relevant items can outbid one longer, highly
    relevant item (see the open question below).
52. **Default ordering `cache_friendly`.** System, then older history, the docs message,
    recent history, the query; tools by name; docs best-at-the-edges (until 89). Stable content
    first maximizes the identical prompt prefix that providers can cache; edges-first
    counters "lost in the middle". `relevance` is available for providers without caching.
53. **Search-size cut-off.** All seeds and the local search run only for at most 16 units
    (`SEED_ALL_MAX_UNITS`); above that, only the single most useful seed. Seeding with pairs
    of upgrades was tried and removed: about 10 ms for 8 units, for little gain.
54. **Allocator data types** (`AllocOption`, `AllocUnit`, `Allocation`) are frozen dataclasses
    (`slots=True` for the first two), not Pydantic models, because they are created on the
    hot path and need no validation of user input.
55. **Deterministic tie-breaking.** Heap entries are ordered by value per token, then score,
    then unit id, then insertion sequence; fill and minimum passes sort by (score, id). Equal
    values therefore never depend on insertion details.

### Open question for the benchmarks (M3)

The objective (sum of score × utility factor) ignores item size, so many short, slightly
relevant items can outbid one long, very relevant item. In `examples/02_support_bot.py` at
900 tokens, twenty old small-talk messages (score 0.13–0.38, ~10 tokens each) beat the
`issue_refund` tool (score 1.0, 68 tokens minified) until a tools minimum was set. Options
to evaluate with benchmarks: a minimum score below which items are dropped, utility that
grows with item size, or a lower recency weight for old turns.

## M2.5: Modular system prompt, routing, overflow hardening

56. **When a system prompt is modular.** Only if the `system` list contains a string or dict.
    A list of only `Item` objects keeps its M2 output (one message per item), because merging
    them would change existing prompts. One existing test case had to change: it expected
    `system=["not an item"]` to raise `InputError`, which §5.14 makes valid. It now uses `[123]`.
57. **Module costs.** With two or more modules, each costs its text plus the separator, and the
    message itself is counted once as overhead (the same method as docs). A single module is
    costed as a whole message, so `["text"]` gives exactly the same result as `"text"`.
58. **Stable prefix.** `cache_friendly` order: required stable modules, optional stable ones,
    then the rest. Only the first group is guaranteed not to change between queries, because
    an optional module can be dropped. Rejected: promising it for every stable module, as
    §5.14 first said; it can't be kept.
59. **Optional module scores** use the route configured for docs, over the optional modules
    only. Module settings live next to the items (`NormalizedInput.modules`), not in the
    user's `metadata`. Unknown keys raise `InputError`, so a typo like `requird` can't
    silently turn an optional module into a required one.
60. **Only optional modules are truncated.** Cutting the middle out of a required instruction
    could remove the rule itself.
61. **Routing never makes a feasible request fail.** If pinned items or a section minimum don't
    fit the route's limits, the build is repeated with the default profile and a warning. A
    minimum counts as "does not fit" only if the total budget blocks it; too little content or
    a section maximum is not the route's fault. Cost: such a request is assembled twice.
62. **Limits can only get tighter.** Maximum: the smaller of configured and route. Minimum: the
    larger, but never above the maximum. Switching a section off also cancels its minimum.
    `budget_scale` must be in (0, 1].
63. **Verified context windows.** Windows were read from the providers' model pages on
    2026-12-17. Only an exact name or dated snapshot, with no provider prefix or with
    `openai/` or `anthropic/`, can raise `ConfigError`; a name like `azure/gpt-4` is chosen by
    the user and may be another model. Other names keep a longest-prefix estimate, used for
    default budgets only. Known gap: some models also limit *input* (e.g. GPT-5: 272,000 of
    400,000), and that is not checked.
64. **Router timeout.** Routers other than the built-in noop and rules run in a daemon thread;
    after `timeout_ms` the answer is ignored. Python can't stop a thread, so it finishes in
    the background. Models load, and the zero-shot model runs once, in the constructor. A
    timeout is the one exception to "same input, same output", and always adds a warning.
65. **Extra `route` = `transformers` + `torch`**, because `transformers` does not install
    `torch`. Model libraries are imported with `importlib`, so strict pyright passes in CI
    without them.
66. **Repair rule: lowest value per token.** Frees the needed tokens for the least lost value.
    The whole item is dropped, not shortened, to keep the rare repair path simple.
67. **`route` timing only if routing is on**, so a default report looks as before.
    `budget_available` stays the configured limit; the new `budget_effective` is the limit
    after `budget_scale`.
68. **Rules.** The first matching rule wins and has confidence 1.0; no match gives the default
    profile. Keywords match whole words. `default` means "no overrides" and can't be redefined.
69. **Embedding confidence** = share of the vote x mean similarity of the winning examples, with
    3 neighbours. Similarity alone is not enough: unrelated sentences still score around 0.5
    with the default model. In a trial with 7 queries, both wrong or meaningless matches got
    less than 0.6 and so would use the default profile. M3 measures this properly.
70. **`examples_file`** is merged into `examples` when the config loads, so the config hash
    covers the examples themselves. The path is relative to the working directory.

## M3: Benchmark harness

71. **Bench dependencies in a dependency group**, not an extra: they are for this repository,
    not for users of the library, and groups are never published. CI tests them in a separate
    job, because `litellm` installs `tokenizers` and the main job must keep proving that the
    core works without extras. Benchmark tests that need a bench library skip without it.
72. **Datasets are committed**, so the fake run and CI need no network: the whole BFCL v3
    `simple` set (400 questions, Apache-2.0) and the first 50 HotpotQA validation questions
    (CC BY-SA 4.0, shared under the same license), about 670 KB. `source: hub` downloads the
    full HotpotQA split at a pinned revision. `data/LICENSES.md` records sources and changes.
73. **BFCL conversions at load time.** Dots in function names become underscores (OpenAI-style
    APIs reject dots), in tools and answers. Schema types `dict`, `float`, `tuple` become
    `object`, `number`, `array`; `any` is dropped. The schema is walked structurally because
    some parameters are named `type`. Distractor tools skip every tool with the right tool's
    name (30 names occur twice in BFCL).
74. **Simplified BFCL checker:** right function name; every given argument must be one the
    function takes and equal to one of the acceptable values (strings compared BFCL-style,
    ignoring case, spaces and `,./-_*^`; `5 == 5.0`; `True != 1`); `""` among the acceptable
    values means the argument may be left out. Only the first tool call is marked. Not
    implemented: BFCL's type-specific rules for nested structures and multiple calls.
75. **Fake model reads the answer key.** It answers correctly exactly when the evidence is in
    the prompt. This makes offline runs show something real (evidence coverage) instead of
    random answers, but its numbers are never published: they go to the ignored `_fake/`
    folder and their report carries a warning.
76. **Evidence** is text or tool names, not item ids: the supporting sentences for HotpotQA,
    the planted statement for conversations, the right tool's name for tools. A strategy
    keeps the evidence if the text is anywhere in the prompt, so a truncated paragraph counts
    only if the needed sentence survived. HotpotQA facts that point past their paragraph are
    skipped (a known quirk of the dataset).
77. **Baselines use ContextAnvil's formatting and tokenizer**: the same document template,
    module separator, message layout and token formula (`count_prompt`). Otherwise prompt-size
    differences would come from formatting, not from selection. They also check the final
    prompt exactly and drop the last pieces until it fits.
78. **`truncate` and `topk` stop at the first piece that does not fit**, like a plain
    truncation, rather than skipping it and trying smaller ones. They fill history first, then
    docs, then tools. That order only matters in the mixed-intent suite: the other suites
    have just one of these sections.
79. **Budgets are prompt budgets.** ContextAnvil gets `Budget(total=budget + max_tokens,
    reserve_output=max_tokens)`, so every strategy has the same `budget` tokens for the prompt.
80. **Two passes for a real run.** The plan pass builds every prompt to count tokens and
    cache hits; the run pass builds them again. Building is cheap and deterministic, and this
    avoids holding thousands of prompts in memory. Model calls run in a thread pool with a
    small window; prompts are built on the main thread, because an embedding model may not
    be safe to call from several threads.
81. **Cache key** = SHA-256 of model, messages, tools, temperature, seed and `max_tokens`
    (PLAN §7.1 lists the first five; `max_tokens` also changes the reply). A cached reply
    keeps its original cost and latency and is marked `cached`.
82. **Cost estimate is a range**: prompt tokens (ContextAnvil's count) times the input price,
    up to `max_tokens` per new call times the output price, from LiteLLM's price list. An
    unknown price is shown as unknown, and the run still asks before calling.
83. **Failed calls become error rows** (after LiteLLM's 3 retries) instead of stopping the
    run; reports leave them out of averages and count them.
84. **Long conversations are longer than the plan's minimum suggests.** With 3 sentences per
    reply, 60 turns were about 3,400 tokens, so every strategy fitted everything from a 4,000
    budget up. Replies now have 5 sentences: about 4,700 tokens for 60 turns.
85. **Router examples avoid the test facts.** Two hand-written examples ("my sister's
    name", "my manager") were replaced, so the router is not shown near-copies of test
    questions.
86. **Mixed-intent samples carry every section** (50 tools, 20 paragraphs, 10 filler turns,
    plus the sample's own), as a real app would send them; only the needed section differs.
    Small talk is "correct" when the reply has no tool call.
87. **`router_min_confidence`** is a config field (default 0.6, as in the library). The offline
    hashing encoder gives confidences around 0.1, so with the default the routed strategy
    always falls back in fake runs; tests use 0 to exercise the routing path.
88. **Each distinct request is sent once per run.** Many jobs build byte-identical requests:
    the ContextAnvil variants when their choices agree, and every strategy at budgets where
    everything fits. The disk cache caught these only after the first reply had arrived, so
    concurrent duplicates were paid for twice and could get different replies, and the cost
    estimate counted every duplicate. Now `run_jobs` sends each cache key once and reuses the
    reply (marked `cached`), and the estimate counts repeats separately. For `full.yaml` this
    cut the estimate from $17.65–22.56 to $4.85–5.95 (26,017 of 33,480 calls are repeats),
    without changing what any prompt contains.

### Found by the first fake run (not changed in M3)

- **Zero-score items are never kept, even with budget to spare.** In a two-hop question the
  second paragraph can share no words with the question (e.g. "Shirley Temple" for a
  question about who played Corliss Archer), so BM25 scores it 0 and the allocator drops it
  (decision 17: no zero-value upgrades), even though at a 4,000 budget it used only about
  2,860 tokens on average. `topk` keeps filling and includes it by luck. On
  the fake smoke run, ContextAnvil kept the evidence for 83% of doc-QA samples and `topk` for
  89%. *Corrected 2026-12-24:* this is rare. In the full run it affects 1 of the 100 questions;
  the smoke run has only 6, and that question is one of them.
- **The optional-modules ablation shows no difference at 2,000–4,000 tokens**: all six modules
  are short and score well enough to be kept even at 1,000. It matters only at very small
  budgets.

### Found by the first real smoke run (`gpt-4o-mini`, 2026-12-23)

The smoke run has only 5–6 questions per suite and size, so one question moves a cell by
5–6 points. These are observations, not results.

- **OpenAI accepts at most 128 tools per request.** `full` failed on every 200-tool question.
  The report now lists failed calls under each suite, because the tables leave them out of
  every average and `full` was shown at 100% on the questions that worked.
- **Token counts match OpenAI's exactly for text** (documents, history). For tools ours are
  higher, by 30 to about 4,500 tokens per prompt, because OpenAI formats tool schemas more
  compactly than our estimate. That is the safe direction (never over budget) but leaves room
  unused when there are many tools.
- **The same prompt can get a different reply at temperature 0.** `contextanvil` and
  `contextanvil-routed` (which fell back to the default profile) sent byte-identical prompts
  at the same time, so neither hit the cache, and got "Greenwich Village." and "Greenwich
  Village, New York City.". Differences of one question between variants are noise at this
  size.
- **Sending everything can hurt.** On document QA `full` (all paragraphs, 8,282 tokens) scored
  44%, below `topk` and ContextAnvil (72–78% in under 2,000 tokens): with up to 100
  paragraphs the model picked wrong answers it could see the right evidence for.
- **The embedding router fell back to the default for every docs and history question**
  (confidence below 0.6) and routed only chitchat reliably, so routing saved 14% of tokens at
  2,000 but mostly through chitchat.

### Found by the full run (`gpt-4o-mini`, 2026-12-23)

33,480 jobs, 6,966 calls sent ($3.59), no prompt over budget by our count or OpenAI's, no
final-recount repairs.

- **OpenAI's 128-tool limit also hits the baselines.** `truncate` and `topk` packed more than
  128 of the 200 tools at 16,000 and 32,000 tokens and failed (442 failed calls in all,
  every one this error). ContextAnvil never sent more than 128.
- **The report's headline now compares on the same questions.** `full`'s average left out
  its 100 failed 200-tool questions while ContextAnvil's included them, so the report said
  ContextAnvil "does not reach `full`". On the 300 questions where `full` ran, ContextAnvil
  scores 95% at 2,000 tokens against `full`'s 94%.
- **Paragraph order explains the document QA gap.** *(Corrected 2026-12-24; this first blamed
  zero-score paragraphs.)* From 4,000 tokens up ContextAnvil scores 59% and `topk` 63–64%. At
  4,000, `topk` is right and ContextAnvil wrong on 19 questions, and ContextAnvil's prompt had
  the evidence in all 19. The default `cache_friendly` order puts the best documents at the
  start *and end* of the docs block; `relevance` puts the best first. On this suite the two
  send the same system prompt and the same paragraphs, only reordered, and best-first scores
  64%: it fixes 18 answers and breaks 3 at 4,000 tokens (11 and 1 at 2,000). Measured on one
  model and one dataset. Best-first within the docs block is planned for M4.
- **Routing:** the embedding router never routed a docs or history question (all fell back);
  it saved 6–10% of tokens through small talk and some tool questions, without changing
  accuracy.


## M4: Model-based scorers and compressors

89. **Best document first.** `cache_friendly` now orders the docs block best-first instead of
    best-at-the-edges (replaces part of 52). Evidence: "Paragraph order explains the document
    QA gap" above (64% against 59%, one model, one dataset). Two of the 19 golden snapshots
    changed, only in the order of their documents; the file was regenerated and renamed
    `golden.json`. Rejected: keeping the old order as a setting nobody has a reason to choose.
90. **BM25 stays the default scorer; models are chosen in the config.** The plan said "docs:
    reranker if installed, else embedding, else lexical". That would make the same input and
    config give different output on two machines, and installing a package would start model
    downloads. So the default is `lexical`, and the plan's rule is available as `auto`. `auto`
    is resolved when the assembler is created, so `config_hash` names the scorers really used.
    *Confirmed 2026-12-25* by the ablation run: no model beat BM25 (see the end of this file).
91. **The fallback is always BM25**, not the next model down. It needs microseconds and cannot
    fail; trying a second model could cost another full timeout.
92. **Loading is not part of the time limit.** Models load, and run once, when the assembler is
    created. A missing extra raises (a setup mistake); any other loading problem gives a
    warning in every build and uses the fallback.
93. **One late call at a time.** Python cannot stop a thread, so a call that ran out of time
    keeps running. Until it ends, further calls fail at once (`TimeLimit`), instead of piling up
    threads on a model that is already too slow.
94. **Similarity floor.** `bge-small` gives unrelated texts a cosine of about 0.4 (median on
    HotpotQA paragraphs; needed ones about 0.7). Used directly, short irrelevant paragraphs beat
    long relevant ones in value per token. `embedding_floor` (0.4) becomes 0 and the rest is
    stretched to 0..1. On 20 bundled questions with 50 paragraphs at a 1,000-token budget, the
    needed paragraphs were kept for 65% without a floor and 90% with it (BM25 85%). The sample
    is small, and another embedding model needs its own floor.
95. **ONNX without `optimum`.** sentence-transformers' ONNX backend needs the separate package
    `optimum-onnx`. The model's own `onnx/model.onnx` runs directly on `onnxruntime` in a few
    lines; its scores match PyTorch's to 0.001. `auto` falls back to PyTorch for models
    without an ONNX file. The `rerank` extra therefore lists
    `tokenizers` and `huggingface_hub` instead of `optimum`.
96. **Reranker scores keep six digits.** Its sigmoid scores can be tiny even for the best
    document (0.00004). Four digits turned them into 0, and items that score 0 are dropped.
97. **Embeddings are cached per text**, which also covers the plan's "once per tool set": an
    unchanged tool is never encoded again, even if another tool is added.
98. **Summary or messages is decided outside the allocator.** The allocator picks one option per
    unit, but a summary replaces many units. So the assembler allocates twice, with the old
    messages and with one summary unit, and keeps the higher total utility. A summary is worth
    0.7 of the summed scores of the messages it covers. The allocator and its properties are
    unchanged. Pinned messages, and recent turns, are never summarized.
99. **A summary is paid for only when it will be used.** No call is made if every old message
    fits, if they are shorter than the summary limit, or if a summary of the maximum length
    would not win. This is why the call is not started early, in parallel with scoring (30).
100. **Summaries have the `user` role**, never `system`: they repeat what users and tools said,
     and text from there must not gain the authority of instructions. The summarizing prompt
     also says that the transcript is data.
101. **Summaries are stored as JSON on disk** (`~/.cache/contextanvil` unless set). diskcache's
     default format, pickle, can run code when a tampered file is read. The files hold chat
     content as plain text. Since M5 they can also be kept in Redis (107).
102. **LLMLingua is skipped when it cannot matter**: if everything fits, and for documents that
     score 0. Optional system modules are still truncated, because instructions with words
     missing are risky. On a timeout every document of that build is truncated.
103. **New keyword arguments** `doc_compressor=` and `summarizer=` on `Assembler`, like the
     existing `scorer=` and `router=`: several assemblers can share one loaded model, and tests
     need none.
104. **Benchmark: planning cannot pay.** The harness builds every prompt to estimate the cost,
     and building a prompt with a summary is a paid call. The paid model object is therefore
     created only after the user agrees; until then a placeholder of the maximum length is used
     and the call is added to the estimate.

### Known limitations

- The old part of a chat grows with every turn, so once it no longer fits, each turn needs a new
  summary: one extra LLM call per request.
- The reranker reads at most 512 tokens of question and document together.
- A timeout depends on the machine's speed, so with models a build is only repeatable while no
  model runs out of time. The report has a warning whenever that happens.

### Found by the M4 runs (`gpt-4o-mini`, 2026-12-25)

**Main run repeated with the new default order** (33,480 jobs, $0.04; the same 442 calls over
OpenAI's 128-tool limit failed). Document QA went from 61% to 64% at 2,000 tokens and from 59%
to 64% at 4,000; `topk` scores 63% and 64%. The new default builds the same prompts as the old
`contextanvil-relevance-order` variant, so all 1,500 answers came from the cache: this updates
the table but does not confirm the gain independently.

**Ablations** (`configs/ablations.yaml`: 7,200 jobs, none failed, $0.78 including $0.07 for 100
summaries). 100 questions per suite at the largest size. Accuracy at 1,000 / 2,000 / 4,000:

| Variant | Document QA | Tool selection | Long conversation |
|---|---|---|---|
| default (BM25) | 59 / 62 / 65% | 92 / 94 / 94% | 100 / 100 / 100% |
| no compression | 58 / 62 / 62% | 93 / 93 / 92% | 100 / 100 / 100% |
| tools not picked by the question | same | 18 / 29 / 51% | 100 / 100 / 100% |
| embeddings | 58 / 59 / 57% | 85 / 89 / 91% | 100 / 100 / 100% |
| reranker for documents | 56 / 61 / 59% | as embeddings | 100 / 100 / 100% |
| LLMLingua for documents | 56 / 61 / 64% | same | 100 / 100 / 100% |
| chat summary | same | same | 86 / 100 / 100% |

- **Picking tools by the question matters most.** Without it, the right tool is in the prompt for
  19% of questions at 1,000 tokens instead of 99%.
- **No model beat BM25.** At 1,000 tokens embeddings kept the needed paragraphs more often (81%
  against 69%), but answers did not improve (58% against 59%). At 4,000 tokens embeddings and the
  reranker were worse on document QA (2 answers fixed and 10 broken; 0 and 6). With this
  many comparisons, one or two of that size can be chance. HotpotQA questions share many words with their
  paragraphs, which suits BM25; questions phrased differently from the documents are not tested.
- **Shortening documents made no clear difference** (59 against 58, 62 against 62, 65 against 62).
- **A summary can lose the fact that is asked for.** At 1,000 tokens the summary replaced the old
  turns and 14 of 100 answers were lost, for 36% fewer tokens (634 against 996). At larger
  budgets it was not used. The allocator's value for a summary is an assumption, and here it was
  too high.
- **Build times from this run are not the models' speed:** their scores were already computed
  while the prompts were being planned.

## Milestone 5: Latency, caching, determinism hardening

105. **Memory first, then the store.** `cache.backend` is `memory` (default), `disk` or `redis`.
     Disk and Redis always sit behind a memory cache that the whole program shares, and are asked
     for many entries in one trip. A store that fails counts as "not found": it is left alone for
     30 seconds, the report gets a warning, and the prompt stays the same. An unusable folder or a
     missing package is a `ConfigError` or `MissingExtraError` at the start instead, because that
     is a mistake in the setup.
106. **What is stored:** embeddings, LLMLingua texts and summaries. Token counts are not:
     counting a text is faster than asking a disk or a server. Reranker scores are not either,
     since they belong to one question.
107. **Summaries are never kept in memory only**, because each costs money. With the default
     backend they go to disk as before; with `disk` or `redis` they go there too, unless
     `summary.cache_dir` is set.
108. **Only JSON values.** Vectors are stored as base64 of their exact bytes. Pickle would be
     shorter to write, but reading a tampered pickle can run code, and a Redis server is often
     shared. A damaged entry is computed again.
109. **No extra for Redis**: PLAN §5.10 says "only if `redis` is installed". The config holds the
     *name* of the environment variable with the address (`redis_url_env`), not the address, which
     often contains a password. Entries expire after 30 days, since a Redis server's memory is
     limited.
110. **The cache settings are not in the config hash.** They cannot change a prompt, so two reports
     that differ only in the cache stay comparable. A property test compares an empty, a full and a
     failing cache.
111. **New keyword argument** `cache=` on `Assembler`, like `scorer=` and `router=`: any object with
     `get` and `set` works.
112. **Models are loaded once per program**, with one lock per model, so ten assemblers do not need
     ten copies in memory. A failed load is tried again next time.
113. **One text at a time in the encoder.** In a batch, a text's vector depends slightly on its
     neighbours (up to 1.8e-7), because shorter texts are padded. Then a score would depend on what
     was cached already. One by one, the same text always gives the same vector. On the processor
     it is also as fast or faster (50 documents: 1.0 s against 1.8 s in one batch); on a GPU it is
     slower (268 against 150 ms).
114. **"Batch scoring" means one trip to the cache**, not one big model call. Encoding all sections
     together saved 7% on the GPU (362 against 389 ms), too little for the extra code. The ONNX
     reranker uses batches of 8 instead of 32 (445 against 900 ms, same scores).
115. **LLMLingua: less work instead of batches.** Batches were slower (18 against 11 s) and changed
     the text. Instead the padding is cut off before the model runs, and one run serves both rates.
     41 documents take 4.1 s instead of 19.4 s, with identical texts; an integration test compares
     them with the original.
116. **BM25 word counts and shortened tools are remembered**, which takes a repeated default build
     from 14.7 to 8.4 ms. Tools are looked up by their exact text, key order included: otherwise a
     prompt could depend on which of two equal tools was seen first.
117. **Latency is measured without a GPU by default** (`benchmarks/latency.py`), because most servers
     have none, and each setting runs in a new process, because models stay loaded. A setting whose
     model fell back to BM25 stops the script: a fallback is fast and would look like a good result.

### Known limitations

- The first build with embeddings can pass the 2-second limit on a slow machine and then uses BM25
  ([docs/benchmarks.md](benchmarks.md) has three ways to avoid it).
- Several processes that start together with an empty cache each compute the same embeddings.
- The disk cache grows up to diskcache's own limit of 1 GB; entries do not expire.

## Milestone 6: Integrations and proxy

118. **One function reads chats** (`from_messages`), shared by the LiteLLM calls, the LangGraph node
     and the proxy. It returns the arguments of `build()`, so `build()` keeps its signature.
119. **Messages after the query.** In an agent's chat, tool calls and results follow the question,
     but `build()` always put the question last. Such history items now carry
     `metadata={"after_query": True}` and are placed after it, in both orders. LLM summaries never
     cover them. *Rejected:* treating the last tool result as the query, because tools and documents
     would then be scored against raw data.
120. **The latest step is pinned, earlier ones are not.** Providers reject a tool result without its
     call, and the model needs what it just asked for. Older steps compete like other history.
121. **Follow-ups borrow the turn before.** "Yes, please do it" matches nothing, and items that score
     0 are never kept, so every tool was lost. If a whole section (documents or tools) scores 0, it
     is scored again with the previous turn and a warning is added. Pinned items take part, because
     the best match always gets 1.0: without them, a weak match would look like a perfect one. A
     question that matches something is scored as before, so the benchmark results still hold. *Rejected:* always adding the previous
     turn, which would change every score and pull in the old topic after a change of subject.
122. **Tools in use are kept:** those called since the question, and the one `tool_choice` names.
     Some providers refuse tool calls in a request without tools. If no tool is left, `tool_choice`
     and `parallel_tool_calls` are removed.
123. **`hint_models` is the caller's map** from a router's hint to a model; the library never picks a
     model by itself. The budget must fit every model in the map. If one counts tokens differently,
     there is only a warning: the guarantee holds for the assembler's tokenizer.
124. **The LangGraph node writes plain dicts** to one `context` field, so any checkpointer can save it
     and any client can send it. It never changes the chat in the state.
125. **The proxy was built, not deferred.** It is a thin layer over `from_messages` and the LiteLLM
     helpers.
126. **The proxy is closed by default,** because it spends the owner's money: only this computer, only
     JSON requests (a website cannot send those without permission), a secret for anything else, and a
     fixed list of options. `api_base` would send the provider key to any server. Unknown options are
     refused instead of ignored, so nobody believes they had an effect.
127. **Report ids are random,** not counted, because reports quote the prompt.
128. **Plain routes and `StreamingResponse`.** The body has OpenAI's fields, which are passed on rather
     than modelled, and server-sent events are one line each. `sse-starlette` stays in the `proxy`
     extra as planned, but only the demo API (M8) will need it.
129. **Examples are scripted by default** with LiteLLM's own mock options, so they run the real code
     without a key. A key alone never causes a paid call; `CONTEXTANVIL_EXAMPLE_MODEL` must be set.
130. **A CI job of its own for the extras.** The main job has none, to prove the core works alone, so
     it skips these tests. The new job first imports the extras, or it could pass by skipping too.

### Known limitations

- Tool results are kept whole or dropped, never shortened. If the latest one is larger than the
  budget, `BudgetInfeasibleError` is raised.
- A first message that matches no document and no tool gets none, and only one turn back is used.
- The benchmarks contain no follow-up questions and no agent steps, so the effect of 119 to 122 on
  answers is tested by unit and property tests, not measured with a model.
- The proxy has no `/v1/models`, no rate or spending limit, and keeps its reports in memory.

## Milestone 7: Observability

131. **`tracing: true` in the config, off by default.** If it is on and OpenTelemetry is missing, creating
     the assembler raises `MissingExtraError`, like every other option that needs an extra. *Rejected:*
     silently creating no spans, because you would only notice when you need them. Like `cache`, the
     setting is not in the config hash.
132. **The library creates spans; the app exports them.** It uses only OpenTelemetry's API and never
     sets a provider, because a program can have only one and it belongs to the app.
133. **No prompt text in spans.** Monitoring data is often kept longer and seen by more people than
     the prompts. Warnings can quote an error, so only their number is attached. OpenTelemetry would copy
     every exception message, so errors are recorded here instead: the message for our own errors, which
     have numbers and item names, and only the type for all others.
134. **One child span per run of a stage.** The short check after "allocate" is no longer timed, or that
     stage would appear twice in every trace. If a route does not fit, the stages do run twice and are
     shown twice. The report still adds them up.
135. **Threads with a time limit get the caller's context.** Otherwise the paid call that writes a
     summary would appear as a trace of its own.
136. **`report_to_langfuse` is an example, not part of the library,** as planned. Langfuse changes its API
     often (5.3 now), and the helper is short enough to copy. It leaves out previews unless asked.

### Known limitations

- There are only traces, no metrics. Most tools can compute them from the attributes.
- `python -m contextanvil.proxy` does not set up an exporter.
- Langfuse was tested with its real package and a fake server, not with an account.

## Milestone 8: Demo API

137. **The switches start at the library's own defaults,** so the reranker is off: in the benchmarks it was not
     better than BM25. The stored answers use the same defaults.
138. **Baselines, scoring and the reply cache come from `benchmarks/`,** and the Docker image contains that
     code. *Rejected:* writing `truncate` and `full` again, because the two versions would drift apart.
139. **Messages are text only,** without images or old tool calls. The price of an image is hard to know in
     advance, and `truncate` could separate a tool call from its result, which providers refuse.
140. **Everything about scenarios is free.** Their history summaries are written by hand in the YAML files, and the
     reranker's scores are computed once at startup. The summary of a visitor's own chat needs a model, so
     only that part of `/assemble` counts as spending.
141. **No tuning for the scenarios.** They run with the default settings and no section minimums. At 1,000 tokens
     the support bot therefore loses something it needs, and the demo shows that.
142. **Two questions come from benchmark items the model answered correctly with the whole context,** so a wrong
     answer says something about the prompt and not about the question.
143. **Our own rate limiter instead of `slowapi`.** The limit depends on the body (own input or scenario), which
     `slowapi`'s decorators cannot see. It is 30 lines and counts in memory, which fits one container.
     Scenarios get a generous 600 per minute, because the slider sends many requests.
144. **Reserve first, then correct.** The highest possible price is added to the day's total before the model is
     called. *Rejected:* checking first and adding afterwards, because requests that arrive together would all
     pass. If a call fails or the visitor leaves, the reserved amount stays counted.
145. **If Redis is unreachable, the server's key is not used** (503). Without the counter, nobody knows what was
     spent. If Redis is not configured at all, the counter is in memory, for local use.
146. **Only the last `TRUSTED_PROXIES` entries of `X-Forwarded-For` are believed.** Visitors can write the
     others themselves and would get a new limit with every request. IPv6 addresses are counted per /64 block.
147. **Provider errors are passed on by kind, never by text,** because they quote parts of the API key. For the
     same reason a crash is logged without its message, and a log line that cannot be written causes no
     report: Python's would contain the exception.
148. **LiteLLM runs in `PRODUCTION` mode in the demo.** In its default mode it reads `.env` when it is
     imported, so a server started for a quick look could have spent money.
149. **`pyarrow` reads the answers,** not pandas or DuckDB: the benchmark already writes with it, and 96 rows need
     no query engine.
150. **Budget steps snap by ratio,** because they double: 5,000 goes to 4,000 and 6,000 to 8,000.
151. **The image has no PyTorch.** The reranker runs with ONNX Runtime. Tool search uses BM25, because embeddings
     would need PyTorch and were not better in the benchmarks.
152. **A reranker that was downloaded once is used without asking Hugging Face for a newer one.** The demo
     server once hung for over a minute on that question. It also keeps the scores the same. To get a newer
     version, delete the model from the Hugging Face cache.
153. **The demo server calls `gc.freeze()` when it is ready.** Python's garbage collector regularly checks every
     object, and the loaded model libraries have very many. That stopped the server for 100 ms, once for 550,
     and the result shown to visitors said "assembled in 553 ms". Afterwards a full check takes under 1 ms.

### Known limitations

- Each stored answer was asked for once. The scenarios are examples, not measurements.
- The rate limits start again at every restart and would not be shared between several containers.
- Live prices ignore the provider's discount for cached prompts, so they can be slightly too high.
- With more than 128 tools, `full` gets an error instead of an answer, because OpenAI refuses the request.
- With `compression` off, `history_summary` has no effect.

## Milestone 9: Demo website

154. **The start page shows real runs,** not the sample figures of the plan: the support example at 56 budgets, and
     the stored answers. `scripts/make-hero.mjs` writes them, and the end-to-end test compares all of them with the API.
155. **The install command points to GitHub** until the package is on PyPI. (It is since version 0.1.0.) It is one constant in `lib/links.ts`.
156. **No Cache Components.** The project template switches this Next.js mode on. It is for pages that mix fixed
155. **The install command is one constant,** in `lib/links.ts`. It pointed to GitHub until version 0.1.0 was on PyPI.
157. **Theme switch, toasts and diff are small files of our own,** instead of adding packages that
     the plan does not name. The toasts use Radix, which shadcn/ui already brings. shadcn/ui also brings
     `class-variance-authority`, `tw-animate-css` and `cn` (its own replacement for `clsx`).
158. **The slider steps through 101 fixed budgets,** 20 for every doubling. With a plain log scale, rounding made
     neighbouring positions the same budget, so an arrow key could do nothing.
159. **On a small screen the slider stays above the tabs.** Inside the "Input" tab, as planned, the cards would
     be hidden while the budget changes.
160. **A column shows 24 cards at first,** the best scores on top. The rest appears with "Show more". There is no
     scrolling inside a column, because it would cut off cards on their way to another one.
161. **The history summary is switched off for a visitor's own chat.** A model would have to write it, and every
     move of the slider would cost money.
162. **The answers say when they do not match the options.** They were computed with the default options, so a
     badge appears as soon as one is changed.
163. **Prices are shown per 1,000 requests.** A single prompt costs about 0.0003 dollars, which nobody can compare.
164. **The end-to-end test uses the real API without a key,** not a pretend one, so it also notices when the two
     no longer fit together. The API is started with an empty key, so no test can spend money.
165. **On the start page, the prompt is a bar and the budget a press to drag.** Its first version, a grid of small
     squares, showed one result and not what the budget does. The runs are part of the page, so it works while the
     API is asleep. Below 2,000 tokens our own answer is wrong, and the page shows that as well.
166. **The press is drawn on a canvas.** A hundred page elements that move at once are slow on a phone and count as
     layout shifts. Because a canvas can't be read aloud, the slider on top of it is a real one, with the numbers as
     text. The slider only knows steps of 100 tokens, so while it is dragged, the press follows the pointer itself.
167. **The site is dark until a visitor chooses light.** Before, it followed the system.
168. **What moves by itself can be stopped.** The press and the six steps play on their own, but only while they are
     on the screen. They stop for good when a visitor touches them, have a pause button, and never start for people
     who asked their system for less motion.
169. **Nothing fades in while scrolling.** Panels that rise into view looked nice, but fading large panels was most of
     the work of scrolling, and the wait felt like a slow page. Now the whole page is there at once, and works the
     same without JavaScript. *Reversed by 178.*
170. **The pictures of the start page show a real run.** All pieces, sizes, scores and their order come from it.
     `BlockCanvas` moves the pieces of the six steps; `PressCanvas` draws the bar.
171. **Half of each headline is a fine italic (Newsreader), and the colors are muted.** The first try, heavy narrow
     letters and bright colors, looked cheap. The five section colors still pass the check for color blindness.
172. **The start page has a section with the limits.** It says that sizes are estimates for models without a public
     tokenizer, so the budget can be exceeded there, and that the default scoring can't read Chinese. The headline
     no longer says "never". Its numbers come from the result files, but the texts must change once this is fixed.
173. **The report on the start page has the library's own words.** `make-hero.mjs` stores the decision and reason of
     each document and tool, and the end-to-end test compares them with the API.
174. **What moves on the start page moves only finished layers** (`transform` and `opacity`), or draws a small canvas.
     On a simulated slow computer (6 times slower, sharp screen) the page went from 10 to 60 frames per second at
     rest and from 17 to 59 while scrolling. So the background was an image file (until 177), the pieces of the
     diagram know their way in advance, and blur, tilt, sparks and a light at the pointer are gone (*they are back,
     see 177 to 179; the rule about layers stays*). One test checks
     that the page asks for no frames when nothing happens, another that the handle stays under the pointer.
175. **A prompt is drawn as separate round sticks of equal width.** In the bar, each stick stands for the same number
     of tokens (about 70, on a phone 156), rounded down so that none passes the budget; every section gets at least
     one. One piece per item, as wide as its tokens, looked like a barcode, and one block per section looked dull.
     The price: pointing at the bar shows a section, no longer a single item. The playground shows the items.
176. **The look borrows the devices of developer-tool sites, not their colors.** Numbered mono labels over the
     sections, demos in window frames and a framed install section make the site look finished. The ember and steel
     colors stay, because they are the project's own. On dark, the five section colors are brighter than in 171;
     they still pass the check for color blindness, by a larger margin than before. The window titles name real
     things (`assembler.build()`, `report.summary()`, `ablations.json`) or plain words, and the line at the top
     takes its count of questions and its model from the result file.
177. **The background was a wall of tokens that stood beside the content, never behind it** (*replaced by 181*). First
     it filled the whole page, and its flashes fought with the text. Light with floating embers, and light alone,
     were tried instead and turned down. Then the wall left the content free, with covers where the content is wider.
     What stays from it: sparks fly away from the headline, not through it (`lib/burst.ts`), the blows of the tour do
     not shake the background, and a test looks behind every line of text.
178. **Sections come in while scrolling** (reverses 169). The page looked dead without it. Each part rises and gets
     sharp once, within about a second (`reveal.tsx`). Nothing waits for a visitor without JavaScript or with
     reduced motion, and a jump to the end leaves nothing hidden above. Tests check all three.
179. **The budget bar opens with its own story.** The whole prompt of 6,866 tokens stands there, the press comes down
     to 2,000, and what no longer fits falls out. The big number shows the real run at each place of the press. The
     bar has to be on the first screen at 1440×900 for this, so the headline is smaller, and the customer's question
     stands with the answers. A test checks that the number is on the first screen.
180. **What goes on forever is never drawn by the page.** Rows of cells, embers, the light on the sticks and the glow are
     small elements that the browser fades and moves on its own (`opacity`, `transform`). An earlier background was
     drawn on canvases and reached 16 frames per second at rest on the simulated slow computer (6 times slower, sharp
     screen, no graphics card). With the hexagons of 181 it is 55 there. What answers to the pointer and to a click is
     drawn on a canvas, but only while something is hot, and the canvas is only as big as what is lit. A first version
     was as big as the section, and cost half of the frames even when it was empty. While something is drawn, the slow
     computer reaches 16 to 23 frames per second (30 to 50 without hexagons), and a normal one 60. The pause button of
     the budget also stops the background and all other endless motion except the diagram and the six steps, which have
     their own buttons.
181. **Small hexagons behind the first section of the start page, and no light behind text** (replaces 177; for the
     other sections see 182). The structure follows the page that was given as a model (pageserve-phi.vercel.app),
     with hexagons instead of its squares: 17 pixels wide, 5 pixels of ground between them, hardly brighter than the
     ground, and fading out to all sides in a soft oval around the headline, so that nothing is left before the
     section ends. Three things light up (`components/honeycomb.tsx`): rows of 3 to 9 cells by themselves, in the
     colors of the five parts of a prompt; a hot trail behind the pointer; and a ring around a blow. They do so
     everywhere, also behind the headline. At first a zone around the text stayed dark, and that looked like an
     invisible box. So the rule about light behind text is about light that stays, not about what lights up for a
     moment. Versions that came before: a honeycomb of lines, which had a plain patch behind the text that looked like
     a shadow, and then larger lines that ended where a grid of dots began. The dots are gone from all pages. The
     orange lights are gone, too: behind the headlines, behind the demo, in the last panel, under the pointer on
     cards, around the assembler in the diagram and behind the chosen card of the playground. On dark, panels cast no
     shadow, because it only dimmed the pattern around them. Tests make all letters invisible and read every pixel
     behind them (none may be warm or much brighter than the ground while the page is at rest), and check that the
     hexagons fade without an edge and that nothing is left where the section ends (`e2e/background.spec.ts`). Another
     test moves the pointer across the headline and fails if any place stays dark. The rule is about light, not about
     small labels with a background of their own.
182. **Guide lines with a spark, and patches of hexagons at the sides, behind the rest of the website.** Plain ground
     looked unfinished next to the first section. Four ideas were laid over the real page and shown as pictures: guide
     lines, patches of hexagons, large rings, and a cool light at the sides. The first two were chosen together. Two
     thin lines stand beside the content of every page (`components/guide.tsx`). While the page is scrolled, a spark
     runs down the left one, each section begins with a line across that lights up when the spark passes it, and on
     the start page the spark hits the last panel like a hammer. The patches are the component of the first section
     with another mask, on the right and on the left in turn. So that the two patterns do not lie over each other, a
     patch on the right has its own ground and the line fades out where the hexagons come in, and a patch on the left
     ends before the line on which the spark runs. The spark is moved by our code, because it follows the scrolling,
     but only until it has caught up; then nothing asks for frames (180). Below 76rem (narrow pages 52rem, the
     playground 100rem) there is no room beside the content, so there are only patches. With reduced motion the lines
     are there, but nothing lights up. Tests check that no line runs through text or a panel, that patches have no
     hard edge, that they stay clear of the spark, and that the hot line ends at the spark. On the simulated slow
     computer, scrolling reaches 24 to 27 frames per second (31 to 34 without both), and the pointer over a patch 25
     to 27, as in the first section; a normal one stays at 60. *Rejected:* a scroll-driven CSS animation for the
     spark: not all browsers have it, and it could not light up the marks or strike the panel.
183. **In the playground, "Kept", "Compressed" and "Dropped" stand below each other, and what is beside them stays in
     view.** They were three columns side by side. But the three are almost never alike: in the four examples,
     "Compressed" is empty at most budgets, and there are cases such as 102 kept and 0 dropped, or 5 and 109. So one
     column always ended early, and with all cards shown the page had about 3,000 empty pixels at the sides. Now each
     list uses the whole width, with 2 to 4 cards in a row, and shows 12 cards at first instead of 24, so that the
     page ends about where the panels beside it end. An empty list is a dashed box as high as one row, so nothing
     jumps when the first card arrives. On wide windows the slider, the input and the answers stay in view while a
     long list is scrolled, so the budget can be moved while you look at any card. The input shows the description of
     the chosen example only. *Rejected:* columns that scroll
     by themselves: they would cut off the cards on their way from one list to another, which is the point of the
     page. The price: "Dropped" is further down, so on a low window you scroll a little to see all three lists at
     once.
184. **In the playground, the slider and the context window are one panel over the prompts and the cards.** The
     slider was 19rem wide in the left corner and the bar that it changes stood somewhere else. Now the bar lies
     right below the slider, with the same width, and both stay below the header while the page is scrolled. The input
     and the answers scroll until their end is in view, so no part of the page has a scroll bar of its own. Cards go
     under the panel and stay hidden in the gap between it and the header. On a phone the panel has only the slider,
     the bar and the total; the numbers of the sections stand above the cards. *The price:* the panel takes 213 pixels
     of the window.
185. **The playground loads the reports for all 101 positions of the slider at once.** Before, it asked the API for
     one budget after the slider had rested for 120 ms, so nothing changed while it moved. `POST /assemble/sweep`
     builds a prompt at every position (0.2 to 1.2 seconds for the examples, then it is kept) and sends every different
     decision only once: 140 to 230 KB, and 12 to 27 KB compressed, instead of up to 4.7 MB. The stored answers
     of an example come in one response too. Until the sweep is there, for a typed budget between two positions, and if
     the sweep is refused, the page works as before. An own prompt has a limit of 5 sweeps a minute, because the
     largest one allowed takes about 4 seconds of work, and no sweep runs a model for a visitor. The text of a shortened
     item is still asked for when somebody opens it. *Rejected:* one request per position while the slider moves: on a
     server far away, each answer would come too late. Translating the allocator to JavaScript: the page should show
     what the library does, and a second version has to be kept the same by hand.
186. **While the slider is dragged, cards change their place at once; after a single change they still fly.** Two
     changes within 200 ms count as dragging. Only cards whose decision changed are drawn again. Measured on a computer
     slowed down four times, dragging for 3 seconds: with flights 16 to 24 frames per second and 13 changes of the
     lists, without them 36 and 29. On a normal one it is 60 and 69. *Rejected:* React's `useDeferredValue` for the
     cards: every step of the slider started their drawing again before it was finished, so on the slow computer they
     changed once in 3 seconds.
187. **The playground looks like a measuring instrument: thin lines, flat panels, one accent color.** The first
     version of decision 184 had a bar 40 pixels high and a slider handle of 28, which looked heavy. Now the bar has
     12 pixels and the handle 14, with a larger invisible area to grab. Small labels and numbers use the monospaced
     font, so that digits stand below each other. The score of a card is a line on its lower edge. The examples and
     the options are lists in one frame. Only the slider, the switches and the chosen example have the orange of the
     brand. On this page the header and the footer are as wide as the content, so that all edges meet. The budget is a
     text field with the role of a number field, because a number field cannot show "2,000"; the arrow keys and wrong
     input are handled by the page. *Rejected:* the glossy light on top of the panels, which the other pages keep: it
     is good for a few large panels, but not for thirty small ones. A new font as on the page that served as a model:
     the website already has three.
188. **The slider and the context window are as wide as the whole playground.** In decision 184 they ended where the
     answers began. Now all three columns start below them. The answers scroll until their end is in view, like the
     input, instead of standing beside the panel. Each list shows 18 cards at first instead of 12, so that at 1440
     pixels the cards still end where the answers end. *The price:* on a low window the first answers go under the
     panel while a long list is scrolled.
189. **The context window follows the page that served as a model.** It is one flat strip of 14 pixels with real gaps
     between the parts, and the room that is left is hatched, so that a large budget looks unused and not broken.
     Names and numbers stand in one line below it, in columns that are wide enough for the longest numbers, so nothing
     moves sideways while the slider moves. Documents are purple instead of green on the whole website, and the other
     four section colors moved a little: next to each other they are easier to tell apart for color-blind visitors (the
     smallest distance in the dark theme is 14.6 instead of 11.2). The result stands in the middle of the panel, with
     "tokens" and the saving to its right. *Rejected:* purple in the playground only: a color has to mean the same on
     every page.
190. **The numbers in the panel have two sizes.** Large (28 pixels, 22 on a phone) is for what counts: the budget, the
     tokens after and the saving. Small (16, or 14) is for what goes with it: the tokens before, the unit and the build
     time. Before, 28, 22 and 16 pixels stood side by side, and sizes that are almost equal look like a mistake. The
     legend has 12 pixels, and the labels and marks have 11. The budget stands in a framed field instead of over a
     dashed line, so that it is clear that you can type there. The whole field can be clicked, also its unit.

### Known limitations

- The section limits (minimum and maximum) are shown as text if there are any. The demo's settings have none.
- With your own prompt, each change of an option loads all positions of the slider again. After 5 times in a
  minute, or with the reranker on, the page asks for single budgets when the slider rests, at most 20 a minute.
- The charts can be read with a mouse only. The same numbers are in a table under each chart.

## README and launch pictures

191. **The demo in the README is a WebP, not a GIF.** The plan said GIF. The same recording is 1.9 MB as a WebP with
     1,600 pixels, 25 pictures a second and all colors. As a GIF it is 2.0 MB with 1,040 pixels, 12.5 pictures a second
     and 200 colors. *Rejected:* a video, because GitHub only plays videos that were uploaded through its website; a
     second recording for the light theme, because the website itself starts dark.
192. **Scripts make the pictures.** `readme-images.mjs` draws the header, the steps, the chart and the card for social
     media. The chart reads its numbers from `benchmarks/results/latest.json`, so nobody types them in.
     `record-demo.mjs` plays the start page with a clock that it moves by hand, one picture at a time, so the
     recording is smooth even on a slow computer. The website will keep changing, and a picture made by hand
     would soon be out of date.
193. **The README's code is tested.** `tests/unit/test_readme.py` runs the quickstart, checks that the lines of the
     report shown there are really printed, loads the example config, and follows every link to a file or heading.
194. **The docs pages are written by hand and checked by tests.** The plan was to generate the configuration page
     from the Pydantic models where possible, and the API page with mkdocstrings. Pages like that stay empty on GitHub, where most people
     read them now. `tests/unit/test_docs.py` runs the code of the pages, compares every setting and default with the
     models, and checks that each public name is on the API page. *Rejected:* generating the tables with a script,
     because the test finds the same mistakes and the descriptions can be written for readers.

## The website without a server

195. **The website shows stored results, and the demo API is optional.** The plan was an API on a free Hugging Face Space, but
     since 2026 a Docker Space needs a paid plan, and other free servers have too little memory or need a payment card.
     The examples never change, so all their results can be computed in advance: 4 examples, 24 combinations of options
     and 101 budgets are 1.5 MB in the repository, and a visitor loads about 20 KB for one combination. The site then costs nothing, and many visitors at
     once are no problem. *Rejected:* Google Cloud Run (needs a card; about $0 to $1 a month, but up to $70 if somebody
     floods it); running the library in the browser with Pyodide, which gave identical prompts in a test, but loads 14 MB
     first and has no reranker. It is a good way to bring back pasting without a server.
196. **One setting switches pasting and live answers on.** They need a server, so they appear only if
     `NEXT_PUBLIC_API_BASE_URL` is set when the site is built. Their code and tests stay as they were, and the browser tests
     run against both versions of the site. *Rejected:* removing them, or keeping them on a branch, where nobody would
     notice when they break.
197. **A typed budget jumps to the nearest position of the slider,** because only those are stored. The arrow keys in the
     field move by one position instead of 50 tokens; above 2,000, 50 more would jump back to where it was. With the API,
     any budget can be typed.
198. **The stored results are checked, not trusted.** A test builds every combination without the reranker again at 5 budgets
     and compares decisions, sizes and shortened texts. CI does the same with the reranker inside the API's image. Scores
     are not compared, because their last digits can depend on the processor. The build times in the files are the ones
     measured when they were written; the script leaves a file alone if nothing else changed.
199. **The start page works only for what can be seen.** While scrolling it reached 20 frames per second on the simulated
     slow computer (4 times slower, no graphics card), and lost frames on a fast one too. Now it reaches 38 to 41 there,
     loses none on the fast one, and needs about half of the work at rest. The picture is the same: of 32 screenshots 28
     are equal to the last pixel, and four differ by one step of color in one to three pixels, as two shots of the old
     version do. Four things cost the time. Endless animations also ran off the screen; now they rest there
     (`lib/use-away.ts`). The light on the headline can only be moved by drawing, and the browser did so also in the six
     seconds between two lights; now it is one short animation that starts again. `:has()` in rules for the whole page
     (the width of the header, the end of the guide lines) made the browser check up to 1,680 elements after a small
     change; now these are attributes. The spark of the guide lines measured the page in every frame, and so did all
     hexagons at every move of the pointer; now the spark reads the position once, and hexagons off the screen do
     nothing. *Rejected:* `content-visibility`, which does part of this alone: it cuts off shadows, and the height of
     the page would change while you scroll. Fewer or simpler animations: the look should stay.
200. **The button to GitHub shows the number of stars, and the website's server asks for it.** It stands in the header,
     because that is on every page, and nowhere else: the same number three times would look pushy. The server asks
     GitHub at most once an hour and writes the number into the page. So no visitor waits for GitHub or is seen by it,
     and GitHub's limit of 60 questions per hour is never reached. Without an answer the button has no number, for up to
     an hour. The number is hidden on windows where the button would touch its neighbours. *Rejected:* a badge as a
     picture from another service: it looks foreign, and loads something from there for each visitor. Showing the number
     only from 25 stars on: the owner prefers to show it from the start. The button is a quiet pill
     with a fine edge, and only the star and its number are gold. As a solid white pill it was the brightest thing on the
     page, brighter than "Try the playground", which matters more.

## Releases

201. **The source archive has a list of what goes in.** By default the build tool takes every file that `.gitignore` does not
     name. Here that was 86 MB with private notes, and what is on PyPI can't be taken back from those who
     downloaded it. Now it is the library, the README, the changelog and the license: 87 KB. `scripts/check_dist.py` stops
     a release that has anything else. *Rejected:* a list of what stays out, which the next new file would not be on.
202. **Trusted publishing instead of a stored token.** PyPI accepts files only from `release.yml` in this repository. So there
     is no password that could leak. Only the job that uploads has this right, it runs no code of the project, and the
     action it uses is fixed to one commit. A GitHub environment lets a person approve each release.
203. **The README has full addresses.** PyPI shows the same text but has no other files, so short links and pictures would be
     broken there. A test turns the addresses back into files and checks that they exist. *Rejected:* a plugin that rewrites
     the README during the build, one more dependency for something plain text can do.
204. **The version is written in one place,** `__version__` in the package. The build reads it from there, and a release stops if
     the tag says something else.
205. **The oldest allowed versions are ones that were tried.** The unit tests ran with `pydantic` 2.10.0, `tiktoken` 0.8.0, `numpy`
     1.26.0 and `pyyaml` 6.0.1. Only six tests of the documentation failed, because of how they read defaults, not because of the
     library. With `pydantic` 2.0 it could not be imported, and before 2.10 it printed a warning. The extras have no lower limits yet.

## Documentation website

206. **One set of pages for two places.** The website is built with MkDocs Material from the same files that GitHub shows. A
     small script, `scripts/docs_hooks.py`, changes the two things that only GitHub understands: the mark `no-run` on code
     that the tests skip, and links to files outside `docs/`. What only the website has, such as cards, numbered steps and
     tabs, is marked with HTML comments, which GitHub doesn't show. So a page is an ordinary list or picture there. A
     broken link or a page missing from the menu stops the build. *Rejected:* separate pages for the website, which would
     soon say something else, and the theme's own signs for tabs and cards, which GitHub shows as stray characters.
207. **MkDocs Material, although it reaches its end on May 5, 2027.** The plan named it, it is finished and stable, and what it
     makes are plain files, so nothing of it runs on a server. Its successor, Zensical, is made by the same people and
     says that it reads the same `mkdocs.yml`. *Rejected for now:* starting with Zensical, a new dependency without a benefit for these pages.
208. **The demo API will not be put online by this project.** The plan was a workflow that deploys it to a Hugging Face Space. That
     needs a paid plan now, and the website works without it (decision 195). The API stays tested, and anyone can run its
     Docker image. If visitors should paste prompts of their own, the library in the browser (Pyodide) is the first choice:
     no server, no bill, and the prompt stays on their computer. *Rejected:* Google Cloud Run, which needs a payment card.
209. **The figures of the website are drawn from data in the repository.** `scripts/docs_figures.py` reads the 56 recorded
     prompts of the start page of contextanvil.vercel.app and the committed benchmark results. A new benchmark run changes
     the figure without anyone typing numbers. Without JavaScript the figure stays at 2,000 tokens. *Rejected:* pictures,
     which have one color scheme and small text on phones.
210. **The look comes from one style sheet on top of the theme,** `docs/assets/site.css`, with the colors of the main
     website. Search, menus and keyboard use stay the theme's. *Rejected:* a documentation site in the Next.js app, which would
     need its own search, and a hosted service, which needs an account and could change its price.

## Launch texts

211. **The README keeps its own order.** The plan put the installation before the reasons. Here the animation and "Why"
     come first, because most people who open the page don't know yet whether they need the library. All parts from the plan
     are there. The animation is a recording (decision 191), not a placeholder.
212. **"What I learned" says what did not work,** with the numbers of the benchmark runs: the extra models, the order of
     documents, the first greedy method, and a wrong explanation. Tests compare the table and these numbers with the
     stored results, so a new run can't leave old numbers behind. *Rejected:* a list of strengths only, which
     nobody could learn from or check.
213. **The launch post is a page of the documentation,** `docs/blog/launch.md`, in the menu under "About the project".
     *Rejected:* the blog plugin of MkDocs Material, which adds an overview, dates and authors for a single post.

## After 0.1.0

214. **Reserved room is never given away, met or not.** The local search (decision 18, step C) only protected a section
     minimum that had been reached. With 60 tokens reserved and a single tool of 43, it never was, so the tool could be taken
     out for two documents worth more together. Now this step never takes anything out of a section
     if that leaves it below its minimum. The total score can be a little lower, which is what a reservation means. The warning about an unmet minimum
     is written after the last step, because an earlier number can be out of date. A property test found it. *Rejected:*
     lowering the minimum to what the section has, which would hide that the setting is too high.
