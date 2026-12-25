"""See what a build does, and how long each step takes, with OpenTelemetry.

OpenTelemetry is a standard that most monitoring tools understand. ContextAnvil creates the
spans (timed steps); your app decides where they go. This example keeps them in memory and prints
them. Offline and free. Needs the ``otel`` extra:

    uv run python examples/07_tracing.py

To send them to a monitoring tool, replace the exporter, for example with ``OTLPSpanExporter``
from the package ``opentelemetry-exporter-otlp-proto-http``, and use ``BatchSpanProcessor``.
"""

from __future__ import annotations

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from contextanvil import Assembler, AssemblerConfig, Budget

exporter = InMemorySpanExporter()
provider = TracerProvider()
provider.add_span_processor(SimpleSpanProcessor(exporter))
trace.set_tracer_provider(provider)  # once, when your app starts

assembler = Assembler("gpt-4o-mini", Budget(total=300), AssemblerConfig(tracing=True))
docs = [
    {"id": "refunds", "text": "Refunds take 5 business days. " * 20},
    {"id": "shipping", "text": "Standard shipping takes 3 to 7 business days. " * 20},
    {"id": "gift-cards", "text": "Gift cards never expire. " * 20},
]

# A span of your own. Everything that happens inside it is shown below it.
with trace.get_tracer("my-shop").start_as_current_span("answer a customer"):
    assembler.build(query="How long do refunds take?", docs=docs)

spans = exporter.get_finished_spans()


def show(parent_id: int | None, depth: int) -> None:
    children = [s for s in spans if (s.parent.span_id if s.parent else None) == parent_id]
    for span in sorted(children, key=lambda s: s.start_time):
        ms = (span.end_time - span.start_time) / 1e6
        print(f"{'  ' * depth + span.name:<30} {ms:7.2f} ms")
        show(span.context.span_id, depth + 1)


show(None, 0)
print("\nNumbers attached to contextanvil.build:")
build = next(s for s in spans if s.name == "contextanvil.build")
for name, value in build.attributes.items():
    print(f"  {name:<34} {value}")
