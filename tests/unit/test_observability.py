"""Tracing: the spans of real builds, collected by OpenTelemetry's in-memory exporter."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Sequence
from typing import Any

import pytest

from contextanvil import (
    Assembler,
    AssemblerConfig,
    AssemblyResult,
    Budget,
    BudgetInfeasibleError,
    Item,
    MissingExtraError,
    SectionLimit,
)
from contextanvil.compressors import SummarizeCompressor
from contextanvil.routing import Inventory, RouteDecision
from contextanvil.types import Section

pytest.importorskip("opentelemetry.sdk")

from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.sdk.trace.sampling import ALWAYS_OFF

STAGES = ["normalize", "count", "score", "variants", "allocate", "order"]
INPUTS: dict[str, Any] = {
    "query": "How long do refunds take?",
    "system": "You are a support agent.",
    "history": [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello!"}],
    "docs": [
        {"id": "refunds", "text": "Refunds take 5 business days. " * 20},
        {"id": "music", "text": "We play music. " * 20},
    ],
}


@pytest.fixture
def exporter(monkeypatch: pytest.MonkeyPatch) -> InMemorySpanExporter:
    return use_provider(monkeypatch, TracerProvider())


def use_provider(monkeypatch: pytest.MonkeyPatch, provider: TracerProvider) -> InMemorySpanExporter:
    """A program can set its provider only once, so the tests hand out tracers themselves."""
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer", provider.get_tracer)
    return exporter


def make(total: int = 200, *, tracing: bool = True, **kwargs: Any) -> Assembler:
    config = AssemblerConfig.from_dict({"tracing": tracing, **kwargs.pop("config", {})})
    return Assembler("gpt-4o-mini", kwargs.pop("budget", Budget(total=total)), config, **kwargs)


def names(spans: Sequence[ReadableSpan]) -> list[str]:
    return [s.name.removeprefix("contextanvil.") for s in spans]


def only(spans: Sequence[ReadableSpan], name: str) -> ReadableSpan:
    (found,) = [s for s in spans if s.name == name]
    return found


def test_one_span_per_build_with_a_child_per_stage(exporter: InMemorySpanExporter) -> None:
    result = make().build(**INPUTS)
    spans = exporter.get_finished_spans()
    assert names(spans) == [*STAGES, "build"]
    *stages, root = spans
    assert root.parent is None
    assert root.context is not None
    for stage in stages:
        assert stage.parent is not None
        assert stage.parent.span_id == root.context.span_id
        assert (root.start_time or 0) <= (stage.start_time or 0)
        assert (stage.end_time or 0) <= (root.end_time or 0)
    assert [t.stage for t in result.report.timings] == STAGES


def test_attributes_are_the_numbers_of_the_report(exporter: InMemorySpanExporter) -> None:
    result = make().build(**INPUTS)
    report = result.report
    root = only(exporter.get_finished_spans(), "contextanvil.build")
    assert root.attributes == {
        "contextanvil.model": "gpt-4o-mini",
        "contextanvil.tokenizer": report.tokenizer,
        "contextanvil.config_hash": report.config_hash,
        "contextanvil.budget.available": 200,
        "contextanvil.budget.effective": 200,
        "contextanvil.tokens.before": report.tokens_before,
        "contextanvil.tokens.after": result.total_tokens,
        "contextanvil.tokens.saved": report.tokens_saved,
        "contextanvil.decisions.full": 4,
        "contextanvil.decisions.compressed": 0,
        "contextanvil.decisions.summarized": 0,
        "contextanvil.decisions.truncated": 1,
        "contextanvil.decisions.minified": 0,
        "contextanvil.decisions.dropped": 1,
        "contextanvil.warnings.count": 0,
        "contextanvil.route.profile": "default",
    }


def test_tracing_is_off_by_default_and_never_changes_the_prompt(
    exporter: InMemorySpanExporter,
) -> None:
    off = make(tracing=False).build(**INPUTS)
    assert exporter.get_finished_spans() == ()
    on = make().build(**INPUTS)
    assert (on.messages, on.tools) == (off.messages, off.tools)
    assert on.report.config_hash == off.report.config_hash
    assert AssemblerConfig().tracing is False


def test_a_missing_package_is_only_an_error_if_tracing_is_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "opentelemetry.trace", None)
    assert make(tracing=False).build(**INPUTS).messages
    with pytest.raises(MissingExtraError, match=r"contextanvil\[otel\]"):
        make()


def test_without_a_provider_nothing_happens() -> None:
    assert make().build(**INPUTS).messages


def test_an_unsampled_build_works(monkeypatch: pytest.MonkeyPatch) -> None:
    exporter = use_provider(monkeypatch, TracerProvider(sampler=ALWAYS_OFF))
    assert make().build(**INPUTS).messages
    assert exporter.get_finished_spans() == ()


def test_a_failed_build_is_marked_with_its_reason(exporter: InMemorySpanExporter) -> None:
    with pytest.raises(BudgetInfeasibleError) as caught:
        make(10).build(**INPUTS)
    spans = exporter.get_finished_spans()
    assert names(spans) == ["normalize", "count", "score", "variants", "allocate", "build"]
    for span in spans[-2:]:
        assert span.status.status_code is trace.StatusCode.ERROR
        assert span.status.description == str(caught.value)
        assert dict(span.attributes or {}) == {"error.type": "BudgetInfeasibleError"}
    assert all(s.status.status_code is trace.StatusCode.UNSET for s in spans[:-2])


def test_spans_never_contain_text_from_the_prompt(
    exporter: InMemorySpanExporter, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = "swordfish"
    inputs: dict[str, Any] = {
        "query": f"{secret} query",
        "system": f"{secret} system",
        "history": [{"role": "user", "content": f"{secret} history"}],
        "docs": [f"{secret} doc", f"{secret} long " * 200],
    }
    asm = make()

    def fail(*_: Any, **__: Any) -> Any:
        raise RuntimeError(f"cannot read {secret}")

    monkeypatch.setattr(asm.scorer.routes[Section.DOCS][0][0], "score", fail)
    result = asm.build(**inputs)
    assert secret in str(result.report.warnings)  # the report has the details, the span a count
    root = only(exporter.get_finished_spans(), "contextanvil.build")
    assert (root.attributes or {})["contextanvil.warnings.count"] == len(result.report.warnings)

    # An error that is not ours can quote anything, so only its type is recorded.
    monkeypatch.setattr(asm.tokenizer, "count_message", fail)
    with pytest.raises(RuntimeError, match=secret):
        asm.build(**inputs)
    spans = exporter.get_finished_spans()
    assert spans[-1].status.description == "RuntimeError"
    assert all(secret not in span.to_json() for span in spans)


def test_a_route_that_does_not_fit_shows_both_attempts(exporter: InMemorySpanExporter) -> None:
    class Tiny:
        def route(self, query: str, inventory: Inventory) -> RouteDecision:
            return RouteDecision(profile="tiny", budget_scale=0.01)

    make(400, router=Tiny()).build(**INPUTS)
    spans = exporter.get_finished_spans()
    assert names(spans) == [
        *["normalize", "count", "route"],
        *["score", "variants", "allocate"],  # with the budget of the route: too small
        *["score", "variants", "allocate", "order"],
        "build",
    ]
    assert spans[5].status.status_code is trace.StatusCode.ERROR
    root = spans[-1]
    assert root.status.status_code is trace.StatusCode.UNSET
    assert (root.attributes or {})["contextanvil.route.profile"] == "default"


def test_builds_at_the_same_time_belong_to_their_own_callers(
    exporter: InMemorySpanExporter,
) -> None:
    asm, tracer = make(), trace.get_tracer("app")

    async def request(n: int) -> None:
        with tracer.start_as_current_span(f"request {n}"):
            await asm.abuild(**{**INPUTS, "query": f"question {n}"})

    async def main() -> None:
        await asyncio.gather(*(request(n) for n in range(5)))

    asyncio.run(main())
    spans = exporter.get_finished_spans()
    parents = {s.context.span_id: s for s in spans if s.context is not None}
    roots = [s for s in spans if s.name == "contextanvil.build"]
    callers = {parents[s.parent.span_id].name for s in roots if s.parent is not None}
    assert callers == {f"request {n}" for n in range(5)}
    assert len({s.context.trace_id for s in spans if s.context is not None}) == 5


def test_the_paid_summary_call_belongs_to_the_build(exporter: InMemorySpanExporter) -> None:
    """The call runs in a thread with a time limit; its span must not start a trace of its own."""

    def complete(messages: list[dict[str, Any]], max_tokens: int) -> str:
        with trace.get_tracer("llm").start_as_current_span("llm call"):
            return "They talked about lamps."

    history = [
        Item(section=Section.HISTORY, content=f"old lamp {n} " * 30, role="user") for n in range(8)
    ]
    budget = Budget(total=150, sections={"history": SectionLimit(max=100)})
    config = {"history": {"keep_recent_turns": 0}}
    asm = make(
        budget=budget, config=config, summarizer=SummarizeCompressor(complete, "m", max_tokens=40)
    )
    result: AssemblyResult = asm.build(query="Which lamp?", history=history)
    assert "They talked about lamps." in str(result.messages)
    spans = exporter.get_finished_spans()
    call, stage = only(spans, "llm call"), only(spans, "contextanvil.summarize")
    assert call.parent is not None
    assert stage.context is not None
    assert call.parent.span_id == stage.context.span_id
