# Tracing

A report explains one prompt. Tracing shows many of them over time, next to the rest of your app:
how long each build took, which stage was slow, how many tokens were saved.

ContextAnvil uses [OpenTelemetry](https://opentelemetry.io), a standard that most monitoring tools
understand. It is off by default.

```python
from contextanvil import Assembler, AssemblerConfig, Budget

assembler = Assembler("gpt-4o-mini", Budget(total=4000), AssemblerConfig(tracing=True))
```

In a YAML config it is `tracing: true`. It needs the extra `otel`; without it, creating the assembler
raises `MissingExtraError`.

## What you see

One **span** (a timed step) per build, with one child per stage:

```
answer a customer                 2.02 ms    <- a span of your app, if there is one
  contextanvil.build              1.97 ms
    contextanvil.normalize        0.11 ms
    contextanvil.count            0.26 ms
    contextanvil.score            0.42 ms
    contextanvil.variants         0.44 ms
    contextanvil.allocate         0.22 ms
    contextanvil.order            0.09 ms
```

`contextanvil.route` and `contextanvil.summarize` appear if you use those features. If a route does not
fit, the stages after it run again, so they appear twice.

`contextanvil.build` has these attributes:

| Attribute (after `contextanvil.`) | Meaning |
|---|---|
| `tokens.before`, `tokens.after`, `tokens.saved` | size of everything, size of the prompt, the difference |
| `budget.available`, `budget.effective` | the limit, and the limit after routing |
| `decisions.full`, `.truncated`, `.compressed`, `.minified`, `.summarized`, `.dropped` | number of items for each decision |
| `warnings.count` | number of warnings in the report |
| `model`, `tokenizer`, `config_hash`, `route.profile` | what was used |

A failed build has the status `ERROR` and the attribute `error.type`.

> [!NOTE]
> **No text from your prompts is in a span**: no questions, documents or warnings. For errors of
> ContextAnvil itself the message is included, which has numbers and the names of items. For all others
> it is only the type.

## Where the spans go

ContextAnvil only creates spans. Your app decides where they are sent, once, when it starts:

```python
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

provider = TracerProvider()
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
trace.set_tracer_provider(provider)
```

This exporter is in the package `opentelemetry-exporter-otlp-proto-http`. If your app sets up nothing, the
spans go nowhere. The command `python -m contextanvil.proxy` sets up nothing either; to trace the
proxy, start it from your own script with `create_app(config)`.

Tracing adds about 0.2 ms to a build of 2.2 ms (50 documents, batch export, measured on a laptop).

Example, offline: [07_tracing.py](../examples/07_tracing.py).

## Langfuse

[Langfuse](https://langfuse.com) is a monitoring tool for LLM apps. There are two ways:

- **The whole report:** copy `report_to_langfuse` from [08_langfuse.py](../examples/08_langfuse.py). It adds
  the decision for every item to your trace. Texts are only included if you ask for them.
- **The spans:** turn on `tracing`. Langfuse ignores spans of libraries it does not know, so allow ours:

  ```python
  from langfuse import Langfuse
  from langfuse.span_filter import is_default_export_span

  Langfuse(
      should_export_span=lambda span: is_default_export_span(span)
      or span.instrumentation_scope.name == "contextanvil"
  )
  ```

Both were tested with `langfuse` 5.3 and a local stand-in for its server, not with a real account.
