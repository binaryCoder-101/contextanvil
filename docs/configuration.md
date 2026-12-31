# Configuration

Every setting has a default, so you only write down what you want to change. The only thing you must
give is a model name.

Use a YAML file:

```yaml
model: gpt-4o-mini
budget:
  total: 8000
  reserve_output: 1000
  sections:
    docs: {min: 2000}
    history: {max: 1500}
history:
  keep_recent_turns: 2
scoring:
  tools_always_include: [search]
```

```python no-run
from contextanvil import Assembler

assembler = Assembler.from_config("contextanvil.yaml")
```

`from_config` also accepts a dict with the same names. An unknown name is an error, so a typo cannot
go unnoticed. Settings cannot be changed after the assembler was created. Create a new one instead.

> [!WARNING]
> Never put an API key in this file. Keys are read from environment variables.

## Top level

| Setting | Default | Meaning |
|---|---|---|
| `model` | `null` | The model's name. Decides how tokens are counted. Use `hf:<repo>` for a model on Hugging Face. |
| `budget` | `null` | See [below](#budget). Without one, the model's whole context window is used. |
| `ordering` | `cache_friendly` | `cache_friendly` or `relevance`, see [concepts](concepts.md#order) |
| `docs_role` | `user` | The role of the message with the documents: `user` or `system` |
| `doc_template` | `<document id="{id}">\n{text}\n</document>` | How a document is written into the prompt. Must contain `{text}`. |
| `scorer_timeout_s` | `2.0` | Seconds a scoring model may take before BM25 is used instead |
| `tracing` | `false` | Report every build to [OpenTelemetry](tracing.md). Extra: `otel`. |

## `budget`

| Setting | Default | Meaning |
|---|---|---|
| `total` | required | Tokens for the prompt and the answer together |
| `reserve_output` | `0` | Tokens kept free for the answer |
| `sections` | `{}` | A `min` and a `max` for `system`, `history`, `docs`, `tools` or `query` |

If you give no budget, the size of the model's context window is the total, and 4,096 tokens (or an
eighth of a small window) are reserved. That works, but saves you nothing. Set a budget.

## `history`

| Setting | Default | Meaning |
|---|---|---|
| `keep_recent_turns` | `4` | This many turns at the end of the chat count as important |
| `recent_min_score` | `0.9` | The lowest score that a message in those turns can get |

## `scoring`

| Setting | Default | Meaning |
|---|---|---|
| `docs` | `lexical` | `lexical`, `embedding`, `reranker` or `auto`. Also used for optional parts of the system prompt. |
| `tools` | `lexical` | `lexical`, `embedding` or `auto` |
| `history` | `lexical` | `lexical`, `embedding` or `auto` |
| `tools_always_include` | `[]` | Names of tools that always get the score 1 |
| `half_life_turns` | `6.0` | After this many turns, the recency of a message is worth half |
| `history_recency_weight` | `0.6` | How much recency counts for a message |
| `history_similarity_weight` | `0.4` | How much the match with the question counts |
| `embedding_model` | `BAAI/bge-small-en-v1.5` | The model for `embedding`. Works for English. |
| `embedding_floor` | `0.4` | Similarity that counts as "unrelated" and gives the score 0. Depends on the model. |
| `reranker_model` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | The model for `reranker` |
| `reranker_backend` | `auto` | `onnx`, `torch`, or `auto` to use ONNX if the model has such a file |

`lexical` means BM25. `embedding` needs the extra `embed`, and `reranker` needs `rerank`. `auto` takes
the best one that is installed, so the prompt can differ from computer to computer.

## `compression`

| Setting | Default | Meaning |
|---|---|---|
| `enabled` | `true` | `false` switches off all shortening, summaries included |
| `docs` | `truncate` | `truncate` cuts out the middle. `llmlingua` removes unimportant words. Extra: `lingua`. |
| `truncate_ratios` | `[0.5, 0.25]` | The parts of a document that the shorter versions keep |
| `truncate_utility_factors` | `[0.6, 0.35]` | What those versions are worth compared with the full text |
| `truncate_min_tokens` | `40` | Shorter documents are never cut |
| `minify_utility_factor` | `0.85` | What a shortened tool is worth |
| `minify_max_enum` | `10` | A shortened tool loses lists of allowed values that are longer than this |
| `lingua_model` | `microsoft/llmlingua-2-bert-base-multilingual-cased-meetingbank` | The model for `llmlingua` |
| `lingua_rates` | `[0.5, 0.33]` | The parts of the words that the shorter versions keep |
| `lingua_utility_factors` | `[0.8, 0.6]` | What those versions are worth |
| `lingua_timeout_s` | `10.0` | Seconds for all documents of one build. After that they are cut instead. |

### `compression.summary`

Replaces old chat turns that do not fit with a summary. Extra: `llm`. **This calls a language
model.** It costs money and sends those turns to the model's provider.

| Setting | Default | Meaning |
|---|---|---|
| `enabled` | `false` | Switch it on |
| `model` | `null` | The model that writes the summary, for example `gpt-4o-mini`. Required when switched on. |
| `max_tokens` | `200` | The longest summary |
| `utility_factor` | `0.7` | What a summary is worth compared with the full turns |
| `timeout_s` | `20.0` | Seconds to wait for the summary |
| `cache_dir` | `null` | Folder for finished summaries. They are stored as plain text, in `~/.cache/contextanvil` if you set nothing. |

## `system`

Only for a [system prompt in parts](quickstart.md#a-system-prompt-in-parts).

| Setting | Default | Meaning |
|---|---|---|
| `separator` | `\n\n` | The text between two parts |
| `module_headers` | `false` | Write `## <id>` above each part that has an id |
| `priority_weight` | `0.5` | How much your `priority` counts, compared with the match with the question |

## `routing`

See [concepts](concepts.md#routing) for the idea and an example.

| Setting | Default | Meaning |
|---|---|---|
| `router` | `noop` | `noop` (off), `rules`, `embedding` or `zeroshot` |
| `min_confidence` | `0.6` | A router that is less sure than this is ignored |
| `timeout_ms` | `200.0` | Milliseconds for one decision |
| `profiles` | `{}` | Your profiles by name, see below |
| `rules` | `[]` | For `rules`, see below |
| `examples` | `{}` | For `embedding`: a list of example questions for each profile |
| `examples_file` | `null` | A YAML file with more examples |
| `neighbors` | `3` | For `embedding`: this many of the closest examples vote |
| `embedding_model` | `BAAI/bge-small-en-v1.5` | For `embedding` |
| `zeroshot_model` | `typeform/distilbert-base-uncased-mnli` | For `zeroshot`, which compares the question with your descriptions |

`embedding` needs the extra `embed`, and `zeroshot` needs `route`.

### `routing.profiles.<name>`

The name `default` is taken. It means "change nothing".

| Setting | Default | Meaning |
|---|---|---|
| `sections_enabled` | `{}` | `false` leaves a section out, except for pinned items |
| `section_limits` | `{}` | A `min` and a `max` for a section, as in `budget` |
| `budget_scale` | `1.0` | Part of the budget to use, above 0 and at most 1 |
| `model_hint` | `null` | A suggestion for your code. The library itself does not switch models. |
| `description` | `""` | What the profile is for. Used by `zeroshot`. |

### `routing.rules[]`

The first rule that matches wins. A rule needs at least one keyword or pattern.

| Setting | Default | Meaning |
|---|---|---|
| `profile` | required | The profile to use |
| `keywords` | `[]` | Whole words or phrases. Capital letters don't matter. |
| `patterns` | `[]` | Regular expressions. Capital letters don't matter. |

## `cache`

Keeps slow results: embeddings, shortened documents and summaries. It makes builds faster, but does
not change the prompt.

| Setting | Default | Meaning |
|---|---|---|
| `backend` | `memory` | `memory`, `disk` (extra `llm`) or `redis` (needs the package `redis`) |
| `dir` | `null` | Folder for `disk`. `~/.cache/contextanvil` if you set nothing. |
| `redis_url_env` | `REDIS_URL` | The *name* of the environment variable with the server's address |
| `redis_ttl_days` | `30.0` | Results on the server are deleted after this many days |

`disk` and `redis` store texts from your prompts without encryption.
