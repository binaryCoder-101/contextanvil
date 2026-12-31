# API

Every class and method of the library. All of them can be imported from `contextanvil`:

```python
from contextanvil import Assembler, Budget, Item, Report
```

For chat lists, LiteLLM and LangGraph, see [integrations](integrations.md).

## `Assembler`

Builds prompts. Create it once and use it for every request.

```python no-run
Assembler(model=None, budget=None, config=None, *, tokenizer=None, scorer=None,
          router=None, doc_compressor=None, summarizer=None, cache=None)
```

| Argument | Meaning |
|---|---|
| `model` | The model's name, for example `gpt-4o-mini`. Decides how tokens are counted. |
| `budget` | A [`Budget`](#budget). Without one, the model's whole context window is used and up to 4,096 tokens are reserved for the answer. |
| `config` | An [`AssemblerConfig`](#assemblerconfig) with all other settings. |
| The others | Your own parts, see [below](#your-own-parts). |

`model` and `budget` win over the same settings in `config`. A `ConfigError` is raised if there is no
model, if there is no budget for an unknown model, or if the budget is larger than the model's
context window.

### `Assembler.from_config(source)`

Creates an assembler from a YAML file or a dict. See [configuration](configuration.md).

### `build(query, system=None, history=None, docs=None, tools=None)`

Builds one prompt and returns an [`AssemblyResult`](#assemblyresult). What each argument accepts is
in the [quickstart](quickstart.md#what-you-can-pass-in). Raises `InputError` if the input has the
wrong shape, and `BudgetInfeasibleError` if the pinned items do not fit.

### `abuild(...)`

The same as `build()`, for async code. The work runs in a thread, so your server can answer other
requests in the meantime.

## `AssemblyResult`

| Field | Meaning |
|---|---|
| `messages` | Chat messages in OpenAI's format, ready to send |
| `tools` | The chosen tools. Leave the argument out of your request if this is empty. |
| `total_tokens` | The size of the prompt, never more than the budget allows |
| `report` | The [`Report`](#report) |
| `route` | The [`RouteDecision`](#router-routedecision-and-inventory) for this request |

## `Report`

| Field | Meaning |
|---|---|
| `model`, `tokenizer` | The model, and how its tokens were counted |
| `budget_total` | The whole budget, with the part for the answer |
| `budget_available` | What the prompt may use |
| `budget_effective` | The same, after routing. Lower if a profile scaled the budget down. |
| `tokens_before`, `tokens_after`, `tokens_saved` | The size of the prompt with everything in it, the final size, and the difference |
| `tokens_overhead` | Tokens of the chat format itself, included in `tokens_after` |
| `per_section` | A `SectionStats` for each section |
| `decisions` | An `ItemDecision` for each item |
| `timings` | A `StageTiming` for each step |
| `warnings` | Things you should know, for example that tokens were estimated |
| `config_hash` | A short code for the settings. The same settings give the same code. |
| `route` | The routing decision |

| Method | Returns |
|---|---|
| `summary(max_rows=None)` | The report as readable text |
| `counts()` | How many items were `kept`, `compressed` and `dropped` |
| `to_dict()` | Plain Python data |
| `to_json(indent=None)` | JSON text |

Reports contain the first 200 characters of each item. Keep that in mind before you store them.

### `ItemDecision`

`item_id`, `section`, `decision` (a [`VariantKind`](#section-and-variantkind)), `score`,
`tokens_full`, `tokens_final`, `reason` and `preview`. The common reasons:

| Reason | Meaning |
|---|---|
| `pinned` | Always kept |
| `relevant (0.70)` | Kept in full. The number is the score. |
| `truncated to fit budget (0.70)` | A shorter version was used |
| `section minimum (0.20)` | Kept to fill the section's minimum |
| `low relevance (0.00)` | Dropped, because it does not help with this question |
| `budget exhausted` | Dropped, because there was no room left |
| `docs limit reached` | Dropped, because its section was full |
| `outranked (0.20)` | Dropped, because other items were worth more |

### `SectionStats`

`before` and `after` in tokens, and the limits `min` and `max`. For the system section, `required`
and `optional` split `after` into two parts.

### `StageTiming`

`stage` and `ms`, the time in milliseconds.

## `Budget`

`Budget(total, reserve_output=0, sections={})`. `available` is `total - reserve_output`.

### `SectionLimit`

`SectionLimit(min=0, max=None)`, in tokens. See [concepts](concepts.md#the-budget).

## `Item`

One piece of context. You only need it for things that plain texts and dicts cannot say, such as
pinning a document.

| Field | Default | Meaning |
|---|---|---|
| `section` | required | `system`, `history`, `docs`, `tools` or `query` |
| `content` | required | Text, or a dict for a message or tool |
| `id` | made from the content | A name, used only once |
| `pinned` | `False` | Always keep it in full |
| `group` | `None` | Items with the same group are kept or dropped together |
| `role` | `None` | The role of a chat message |
| `metadata` | `{}` | Your own data. Never shown to the model. |

### `Section` and `VariantKind`

`Section` has the five section names. `VariantKind` says what happened to an item: `full`,
`compressed`, `summarized`, `truncated`, `minified` or `dropped`. Both work like normal text, so
`decision.section == "docs"` is fine.

### `Variant`

One version of an item, with `kind`, `content`, `tokens` and `utility_factor` (how much it is worth
compared with the full version, from 0 to 1). You rarely need it.

## `AssemblerConfig`

All settings, listed in [configuration](configuration.md).

- `AssemblerConfig.from_yaml(path)` reads a file.
- `AssemblerConfig.from_dict(data)` reads a dict.
- `config_hash()` returns the code that is in every report.

## `Router`, `RouteDecision` and `Inventory`

A router is any object with a method `route(query, inventory)` that returns a `RouteDecision`. The
`Inventory` tells it how many `items` and `tokens` each section has (`inventory.sections`) and how
large the budget is (`inventory.budget_available`).

```python
from contextanvil import Assembler, Budget, Inventory, RouteDecision


class ShortQuestions:
    """Leaves out the documents when the question is very short."""

    def route(self, query: str, inventory: Inventory) -> RouteDecision:
        if len(query) < 10:
            return RouteDecision(
                profile="short",
                confidence=1.0,
                sections_enabled={"docs": False},
                reason="fewer than 10 characters",
            )
        return RouteDecision(profile="default", confidence=1.0, reason="normal question")


assembler = Assembler("gpt-4o-mini", Budget(total=1000), router=ShortQuestions())
result = assembler.build(query="Hi!", docs=["Refunds take 5 days."])
print(result.route.profile)
```

```text
short
```

A `RouteDecision` can also have `section_limits`, `budget_scale` (above 0, at most 1) and
`model_hint`. A decision with a `confidence` below 0.6 is ignored.

## Errors

All errors are a `ContextAnvilError`, so you can catch that one.

| Error | When |
|---|---|
| `ConfigError` | A setting is wrong. Also a `ValueError`. |
| `InputError` | The input for `build()` has the wrong shape. Also a `ValueError`. |
| `BudgetInfeasibleError` | The pinned items alone are larger than the budget |
| `MissingExtraError` | An optional package is missing. The message names the extra. Also an `ImportError`. |

## Your own parts

You can replace single steps. A scorer is any object with a method `score(query, items)` that
returns a number from 0 to 1 for each item id. A `CompositeScorer` says which scorer is used for
which section, and with what weight:

```python
from contextanvil import Assembler, Budget
from contextanvil.scorers import CompositeScorer


class NewestFirst:
    """Prefers documents with a higher year in their metadata."""

    def score(self, query, items):
        newest = max(item.metadata["year"] for item in items)
        return {item.id: 1.0 if item.metadata["year"] == newest else 0.0 for item in items}


assembler = Assembler(
    "gpt-4o-mini",
    Budget(total=1000),
    scorer=CompositeScorer({"docs": [(NewestFirst(), 1.0)]}),
)
result = assembler.build(
    query="What are the prices?",
    docs=[
        {"id": "old", "text": "Prices of 2024", "metadata": {"year": 2024}},
        {"id": "new", "text": "Prices of 2026", "metadata": {"year": 2026}},
    ],
)
print([(d.item_id, d.decision.value) for d in result.report.decisions if d.section == "docs"])
```

```text
[('old', 'dropped'), ('new', 'full')]
```

Sections that you leave out of a `CompositeScorer` get the score 1 for every item.

| Argument | What to pass |
|---|---|
| `scorer` | A `CompositeScorer`, as above |
| `router` | An object with `route(query, inventory)`, see [above](#router-routedecision-and-inventory) |
| `cache` | An object with `get(namespace, key)` and `set(namespace, key, value)` |
| `tokenizer` | An object that counts tokens, see [tokenizers](../src/contextanvil/tokenizers/base.py) |
| `doc_compressor` | An `LLMLinguaCompressor`, see [compressors](../src/contextanvil/compressors/llmlingua.py) |
| `summarizer` | A `SummarizeCompressor`, see [compressors](../src/contextanvil/compressors/summarize.py) |

## `__version__`

The installed version, as text.
