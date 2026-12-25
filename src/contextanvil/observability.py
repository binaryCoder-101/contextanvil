"""Optional OpenTelemetry spans (extra: ``otel``, switched on with ``tracing: true``).

Each build becomes one span, ``contextanvil.build``, with a child span for every stage. Numbers
and settings are attached to it, never text from the prompt. This module only creates spans.
Where they are sent is up to the app, which sets up OpenTelemetry's SDK as usual; if it does
not, the spans go nowhere.
"""

from __future__ import annotations

import importlib
from collections import Counter
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from contextanvil.errors import ContextAnvilError, MissingExtraError
from contextanvil.report import Report
from contextanvil.types import VariantKind

PREFIX = "contextanvil"


def _otel() -> Any:
    try:
        return importlib.import_module("opentelemetry.trace")
    except ImportError as exc:
        raise MissingExtraError("otel", "Tracing") from exc


def load_tracer() -> Any:
    """OpenTelemetry's tracer for this library, or a :class:`MissingExtraError`.

    The app may set up the SDK later: the tracer looks for it when a span starts.
    """
    return _otel().get_tracer(PREFIX)


@contextmanager
def span(tracer: Any, name: str) -> Generator[Any]:
    """Run a block inside the span ``contextanvil.<name>``. Without a tracer, just run it.

    Example:
        >>> with span(None, "build") as current:
        ...     print(current)
        None
    """
    if tracer is None:
        yield None
        return
    # Errors are recorded here and not by OpenTelemetry, which would copy any message.
    with tracer.start_as_current_span(
        f"{PREFIX}.{name}", record_exception=False, set_status_on_exception=False
    ) as current:
        try:
            yield current
        except Exception as exc:
            # Our own messages have numbers and ids; others may quote the prompt.
            message = str(exc) if isinstance(exc, ContextAnvilError) else type(exc).__name__
            current.set_attribute("error.type", type(exc).__name__)
            current.set_status(_otel().StatusCode.ERROR, message)
            raise


def report_attributes(report: Report) -> dict[str, str | int]:
    """The numbers of a report as span attributes. Every kind of decision is listed, also at 0."""
    kinds = Counter(decision.decision for decision in report.decisions)
    values: dict[str, str | int] = {
        "model": report.model,
        "tokenizer": report.tokenizer,
        "config_hash": report.config_hash,
        "budget.available": report.budget_available,
        "budget.effective": report.budget_effective,
        "tokens.before": report.tokens_before,
        "tokens.after": report.tokens_after,
        "tokens.saved": report.tokens_saved,
        **{f"decisions.{kind.value}": kinds[kind] for kind in VariantKind},
        "warnings.count": len(report.warnings),
    }
    if report.route is not None:
        values["route.profile"] = report.route.profile
    return {f"{PREFIX}.{name}": value for name, value in values.items()}
