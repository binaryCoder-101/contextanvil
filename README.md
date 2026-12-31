# ContextAnvil ⚒️ — The right context, within token budget

<p align="center">
  <img src="https://raw.githubusercontent.com/binaryCoder-101/contextanvil/main/docs/assets/banner.png" alt="ContextAnvil: your context, hammered to fit" width="100%">
</p>

<p align="center">
  <a href="https://github.com/binaryCoder-101/contextanvil/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/binaryCoder-101/contextanvil/ci.yml?branch=main&style=flat-square&label=tests" alt="Tests"></a>
  <a href="https://pypi.org/project/contextanvil/"><img src="https://img.shields.io/pypi/v/contextanvil?style=flat-square&color=ff8a3d" alt="Version on PyPI"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-ff8a3d?style=flat-square" alt="Python 3.11 or newer">
  <a href="https://github.com/binaryCoder-101/contextanvil/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-ff8a3d?style=flat-square" alt="MIT license"></a>
  <a href="https://binarycoder-101.github.io/contextanvil/"><img src="https://img.shields.io/badge/docs-online-ff8a3d?style=flat-square" alt="Documentation"></a>
  <img src="https://img.shields.io/badge/status-alpha-9aa5b1?style=flat-square" alt="Status: alpha">
</p>

ContextAnvil is an open-source Python library that builds the prompt for your LLM app. You hand it everything that might help: the system prompt, the chat so far, documents and tools. It keeps what this question needs, shortens or drops the rest, and never goes over the token budget you set.

**No black box.** Every build comes with a report that lists each item, its score, and why it was kept, cut or dropped. It runs on your own computer and calls no language model by default. You send the finished prompt to any model you like: GPT, Claude, Gemini or one on your own computer.

[Try it live](https://contextanvil.vercel.app/playground) · [Quickstart](#quickstart) · [Docs](https://binarycoder-101.github.io/contextanvil/) · [How it works](#how-it-works) · [Benchmarks](#benchmarks) · [Integrations](#integrations) · [Design decisions](https://binarycoder-101.github.io/contextanvil/decisions/)

<p><img src="https://raw.githubusercontent.com/binaryCoder-101/contextanvil/main/docs/assets/demo.webp" alt="A prompt of 6,866 tokens is pressed to a budget of 2,000, then 4,000, then 1,000 tokens. Below, the model's answers with ContextAnvil, top-k search and cutting off." width="100%"></p>

<p align="center"><sub>One support request with 60 messages, 12 documents and 60 tools: 6,866 tokens. With 2,000 tokens, only ContextAnvil's prompt got the right refund call out of gpt-4o-mini. With 4,000 all three methods did, with 1,000 none. The answers were recorded from the real model.</sub></p>

## Why

LLM apps have more to send than they should: long chats, retrieved documents, hundreds of tool schemas. The usual ways out both hurt.

- **Send everything**, and you pay for every token while the model misses the line that matters. In the document benchmark, all paragraphs together gave 53% right answers. Less than a quarter of the tokens, well chosen, gave 64%.
- **Cut off what doesn't fit**, and you may cut the one thing the model needed. In the tool benchmark, that gave 38% right answers. Choosing the tools by the question gave 93%, with fewer tokens.

ContextAnvil sits between your app and the model. For every request it scores each message, document and tool against the question. It keeps the important ones whole, shortens others, drops the rest, and tells you why.

## Install

```bash
pip install contextanvil
```

Python 3.11 or newer. No GPU, no API key and no model needed.

## Quickstart

```python
from contextanvil import Assembler, Budget

# 230 tokens in total, 100 of them kept free for the answer
assembler = Assembler(model="gpt-4o-mini", budget=Budget(total=230, reserve_output=100))

result = assembler.build(
    query="My order never arrived. Can I get a refund?",
    system="You are a support agent for an online shop.",
    history=[
        {"role": "user", "content": "Hi, I ordered a lamp two weeks ago."},
        {"role": "assistant", "content": "Thanks for reaching out. How can I help?"},
    ],
    docs=[
        {"id": "refunds", "text": "If an order never arrives, you get a full refund in 5 days."},
        {"id": "gift-cards", "text": "Gift cards never expire. You can use them in any shop."},
    ],
    tools=[
        {"type": "function", "function": {"name": "issue_refund", "description": "Refund an order."}},
        {"type": "function", "function": {"name": "play_music", "description": "Play a song."}},
    ],
)

print(result.report.summary())
```

The report says what happened to every item (shortened here):

```text
Budget: 130 tokens available of 230
Tokens: 169 -> 118 (saved 51, 30.2%)

Item                         Section  Decision   Score        Tokens  Reason
refunds                      docs     full        1.00        26->26  relevant (1.00)
gift-cards                   docs     dropped     0.12         24->0  budget exhausted
issue_refund                 tools    full        1.00        28->28  relevant (1.00)
play_music                   tools    dropped     0.00         27->0  low relevance (0.00)
```

Then send it with the client you already use. `result.messages` and `result.tools` are in OpenAI's chat format:

```python
request = {"model": "gpt-4o-mini", "messages": result.messages}
if result.tools:  # OpenAI refuses an empty list
    request["tools"] = result.tools
client.chat.completions.create(**request)
```

The model is only an example. For Claude, Gemini, local models and others, the [LiteLLM helper](#integrations) builds the prompt and sends it in one step.

More in [examples/](https://github.com/binaryCoder-101/contextanvil/tree/main/examples): a [support bot](https://github.com/binaryCoder-101/contextanvil/blob/main/examples/02_support_bot.py), an [agent with 120 tools](https://github.com/binaryCoder-101/contextanvil/blob/main/examples/03_many_tools_agent.py), [routing](https://github.com/binaryCoder-101/contextanvil/blob/main/examples/05_routing.py). They all run offline.

## What you get

- **A budget that holds.** The finished prompt is counted as a whole. It stays within your number, or you get a clear error. (For Claude and GPT-6 the count is an estimate, see [limits](#limits).)
- **A reason for every item.** Kept, shortened or dropped, with its score, its size and why.
- **Same input, same prompt.** Identical to the last byte, so tests stay stable.
- **Fast without a model.** The default setup adds [9 to 19 ms](https://binarycoder-101.github.io/contextanvil/benchmarks/) for 50 documents, 80 tools and 40 messages.
- **Kind to prompt caches.** Parts that rarely change come first, so providers can reuse them.
- **Upgrades when you want them.** Embeddings, a reranker, LLMLingua and chat summaries are off by default, have a time limit, and fall back to the simple method if they fail. Optional [routing](https://github.com/binaryCoder-101/contextanvil/blob/main/examples/05_routing.py) gives small questions a small prompt.

## How it works

<p><img src="https://raw.githubusercontent.com/binaryCoder-101/contextanvil/main/docs/assets/how-it-works.png" alt="Six steps. Count: the tokens of every item. Score: 0 to 1, how much it helps with this question. Shorten: smaller versions of long documents and tools. Choose: the most useful mix that fits the budget. Order: parts that rarely change first. Report: every decision with its score and reason." width="100%"></p>

The heart is step 4, a version of the [knapsack problem](https://en.wikipedia.org/wiki/Knapsack_problem): every item has a size and a value, some come in several sizes, and the best mix has to fit. The system prompt and the question are always in.

## Benchmarks

<p><img src="https://raw.githubusercontent.com/binaryCoder-101/contextanvil/main/docs/assets/benchmarks.png" alt="Right answers with at most 2,000 tokens per prompt, for four kinds of tasks. The same numbers are in the table below." width="100%"></p>

With 2,000 tokens, ContextAnvil matched or beat sending everything on all four tasks, with 40 to 83% fewer tokens. (On the 300 tool questions where sending everything worked at all, it scored 95% against 94%.)

What to keep in mind:

- It is one run of one small model, with 80 to 400 questions per task. Differences of 1 to 3 points are noise.
- On document questions, plain top-k search is just as good. The gain is in tools, long chats and mixed prompts.
- Two of the four tasks, long conversation and mixed questions, use generated data. The other two use the public datasets BFCL and HotpotQA.

<details>
<summary><b>The numbers as a table</b></summary>
<br>

Right answers, with the average prompt size in tokens in brackets.

| Task | ContextAnvil | Send everything | Top-k search | Cut off |
|---|---|---|---|---|
| Tool selection (BFCL, 400 questions, 10–200 tools) | **93%** (1,418) | 94% (6,721)* | 38% (1,817) | 38% (1,817) |
| Document questions (HotpotQA, 300, 20–100 paragraphs) | **64%** (1,888) | 53% (8,046) | 63% (1,902) | 38% (1,906) |
| Long conversation (generated, 300, 20–60 turns) | **100%** (1,872) | 100% (3,135) | 33% (1,856) | 33% (1,856) |
| Mixed questions (generated, 80) | **88%** (1,753) | 84% (10,128) | 66% (1,919) | 60% (1,907) |

\* Failed on all 100 questions with 200 tools, because OpenAI accepts at most 128 per request. The figure covers the other 300.

*Send everything* has no budget. *Top-k search* takes the newest messages, then the documents that match best, until the budget is full. *Cut off* takes the newest messages, then the rest in its given order.

</details>

[All results explained](https://binarycoder-101.github.io/contextanvil/benchmarks/): budgets from 2,000 to 32,000 tokens, what each part adds, and how it was measured. Every single answer is [stored here](https://github.com/binaryCoder-101/contextanvil/tree/main/benchmarks/results). You can [run it all yourself](https://github.com/binaryCoder-101/contextanvil/blob/main/benchmarks/README.md).

## Integrations

**Any model, through [LiteLLM](https://docs.litellm.ai)** (extra `llm`):

```python
from contextanvil.integrations.litellm import completion
from contextanvil.integrations.messages import from_messages

response, report = completion("gpt-4o-mini", **from_messages(chat), tools=tools, assembler=assembler)
```

**A [LangGraph](https://langchain-ai.github.io/langgraph/) agent** (extra `langgraph`), as a node in front of the model:

```python
from contextanvil.integrations.langgraph import context_node

graph.add_node("context", context_node(assembler, system="You are ...", tools=tools))
```

**An app you don't want to change** (extra `proxy`). Start the proxy and point your OpenAI client at it:

```bash
python -m contextanvil.proxy --config contextanvil.yaml --port 8787
```

**Your monitoring** (extra `otel`): every build as an [OpenTelemetry trace](https://binarycoder-101.github.io/contextanvil/tracing/), for example in Langfuse.

Extras go in square brackets: `pip install "contextanvil[llm]"`. The details are in [integrations](https://binarycoder-101.github.io/contextanvil/integrations/) and [proxy](https://binarycoder-101.github.io/contextanvil/proxy/).

## Configuration

Everything can be set in Python or in a YAML file, read with `Assembler.from_config("contextanvil.yaml")`:

```yaml
model: gpt-4o-mini
budget:
  total: 8000
  reserve_output: 1000              # room for the answer
  sections:
    tools: {max: 2000}              # never more than this
    docs: {min: 1000, max: 5000}    # at least 1,000 set aside, if there is that much
history:
  keep_recent_turns: 4              # the newest turns count as important
scoring:
  docs: lexical                     # or embedding, reranker (extras: embed, rerank)
  tools_always_include: [search_help]
```

All settings with their defaults are in [configuration](https://binarycoder-101.github.io/contextanvil/configuration/). The other pages, from a longer quickstart to the API, are listed in the [documentation](https://binarycoder-101.github.io/contextanvil/).

## Playground

**[Open the playground](https://contextanvil.vercel.app/playground)**, pick a prompt, move the budget, and watch what stays and whether the model still answers correctly. To run it on your own computer you need Node 22 or newer:

```bash
git clone https://github.com/binaryCoder-101/contextanvil && cd contextanvil
(cd demo/web && npm ci)    # once: installs the website's packages
make demo-web              # the website, on http://localhost:3000 (or: cd demo/web && npm run dev)
```

It needs no server and no API key, because the results for the built-in prompts are stored. To paste a prompt of your own and ask a model live, run its [backend](https://github.com/binaryCoder-101/contextanvil/blob/main/demo/api/README.md) too; the [website's page](https://github.com/binaryCoder-101/contextanvil/blob/main/demo/web/README.md#with-the-demo-api) says how.

## Design decisions and what I learned

- **Greedy instead of perfect.** Finding the very best mix gets slow for large prompts, so ContextAnvil takes the best value per token first. My first version of that could go badly wrong: on some random prompts it reached only 5% of the best value. With three corrections it reaches 99.9% on average, compared with an exact solver on about 8,800 random small prompts, and never less than 87%. A targeted search still finds rare cases at 75%.
- **Choosing the tools matters most.** I switched off one part at a time. Without scores for the tools, right answers on the tool questions fell from 94% to 29%.
- **The extra models didn't help here.** I added embeddings, a reranker, LLMLingua and chat summaries. None beat plain word matching (BM25), and all of them are slower. So they are off by default.
- **Shortening made no clear difference.** With and without it, the scores are at most 3 points apart, which is noise.
- **A summary can lose the one fact you need.** With 1,000 tokens per prompt, chat summaries cost 14 of 100 right answers.
- **The best document goes first.** I had put the best ones at the start and the end, because models are said to overlook the middle. Best-first got 64% instead of 59%, with the same documents and 4,000 tokens.
- **Look at the prompt before blaming the method.** I first explained those lost answers with documents that were left out. They were all in the prompt, only in a worse order.

All of this is one small model on a few hundred questions. The [benchmark page](https://binarycoder-101.github.io/contextanvil/benchmarks/#what-each-part-adds) has the numbers, the [launch post](https://binarycoder-101.github.io/contextanvil/blog/launch/) tells the whole story, and [design decisions](https://binarycoder-101.github.io/contextanvil/decisions/) lists every choice with the alternatives that lost.

## Limits

- **Alpha.** Names and defaults can still change.
- **Exact counts only where the tokenizer is public**: OpenAI's models up to GPT-5, and Hugging Face models (`hf:<name>`, extra `hf`). For Claude, GPT-6 and others the size is estimated from the length of the text. The estimate can be too low, above all for Chinese or long numbers, so leave some room. The report warns you.
- **The default scoring compares words.** It doesn't work for languages without spaces, such as Chinese. Use embeddings with a model for that language there.
- **Many small things can push out one big one.** The value of an item doesn't depend on its size, so a crowd of short, slightly useful messages can win against one long, very useful tool. If your app can't do without its tools, set a minimum for them (`tools: {min: 500}`).
- **Tool results are kept whole or dropped**, never shortened.
- **A very small budget is still too small**, as the 1,000-token round in the demo shows.

## Roadmap

Ideas for later versions, in no fixed order:

- A fairer choice between many small items and one big one
- Shorter versions of long tool results
- Benchmarks with a second model, follow-up questions and agents that work in several steps
- Your own prompt in the playground, with the library running inside your browser

If something else would help you more, [open an issue](https://github.com/binaryCoder-101/contextanvil/issues).

## Development

```bash
uv sync --all-extras --group bench --group demo
make lint          # ruff and pyright
make test          # all tests, offline and free
make bench-fake    # the whole benchmark with a stand-in model, free
make bench         # the real one: calls a paid model, shows the price and asks first
```

No `make` on your computer? The commands behind these names are in the [Makefile](https://github.com/binaryCoder-101/contextanvil/blob/main/Makefile).

Issues and PRs welcome.

## License

[MIT](https://github.com/binaryCoder-101/contextanvil/blob/main/LICENSE)
