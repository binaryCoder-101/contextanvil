# ContextAnvil ⚒️

**Hammer your LLM context down to size, without losing what matters.**

LLM apps usually have more to send than fits: long chat histories, dozens of retrieved documents and hundreds of tool schemas. Most apps either send everything (slow, expensive and distracting for the model) or cut off whatever overflows (and lose the important parts).

ContextAnvil sits between your app and the model. For every request it scores each piece of context for relevance, keeps the important parts whole, compresses the middling ones, drops the rest, and guarantees the result never exceeds your token budget. Every decision is recorded in a report, so you can see exactly what the model was given and why.

- **Hard budget guarantee:** the assembled prompt never exceeds your limit.
- **Smart selection:** scores documents, tools and chat history against the question, and shortens what doesn't fit whole.
- **Routing:** small questions can get a small prompt (optional, off by default).
- **Explainable:** a per-item report shows what was kept, compressed or dropped.

**Benchmarks:** a harness that measures answer accuracy against token budget, comparing ContextAnvil with sending everything, plain truncation and top-k selection, is built (see [benchmarks/README.md](benchmarks/README.md)). Results with a real model are not published yet.

**Planned, not built yet:** model-based reranking, summaries of old history, and LiteLLM and LangGraph integrations. The library is in early development and not on PyPI yet.
