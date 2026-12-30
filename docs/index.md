# ContextAnvil

ContextAnvil is a Python library that fits a prompt into a token budget. You give it the question
and everything that might help to answer it: the system prompt, the chat so far, documents and
tools. It keeps what matters for this question, shortens or drops the rest, and tells you why.
The result is never larger than your budget.

It runs on your machine and does not call a language model by default. You send the finished
prompt to any model you like.

## Where to start

| You want to | Read |
|---|---|
| Install it and build a first prompt | [Quickstart](quickstart.md) |
| Understand how it chooses | [Concepts](concepts.md) |
| Change a setting | [Configuration](configuration.md) |
| Look up a class or a method | [API](api.md) |
| Use it with LiteLLM or LangGraph | [Integrations](integrations.md) |
| Use it without changing your app | [Proxy](proxy.md) |
| See every build in your monitoring | [Tracing](tracing.md) |
| Know how well it works | [Benchmarks](benchmarks.md) |
| Know why it is built this way | [Decisions](decisions.md) |
| Publish a version or the website | [Deploying](deploying.md) |

## Is it for you?

**It helps when** your prompts are put together from many parts and most of them do not matter for
a given question: search results, long chats, dozens of tools.

**You don't need it when** your prompts are short, or when every part is needed every time. Then
there is nothing to leave out.

**It is young.** The version is 0.0.0, it is not on PyPI yet, and names may still change.
