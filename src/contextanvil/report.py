"""Report, ItemDecision, SectionStats and StageTiming: what was kept, compressed or dropped."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from contextanvil.routing.base import RouteDecision
from contextanvil.types import Section, VariantKind

PREVIEW_CHARS = 200


class ItemDecision(BaseModel):
    """The decision made for one item."""

    model_config = ConfigDict(frozen=True)

    item_id: str
    section: Section
    decision: VariantKind
    score: float
    tokens_full: int
    tokens_final: int
    reason: str
    preview: str = Field(description="First 200 chars of the final (or, if dropped, original) text")


class SectionStats(BaseModel):
    """Token totals for one section, before and after assembly, with its limits.

    For the system section, ``required`` and ``optional`` split ``after`` into pinned and
    optional parts. They are ``None`` for the other sections.
    """

    model_config = ConfigDict(frozen=True)

    before: int
    after: int
    min: int = 0
    max: int | None = None
    required: int | None = None
    optional: int | None = None


class StageTiming(BaseModel):
    """Wall-clock time spent in one pipeline stage."""

    model_config = ConfigDict(frozen=True)

    stage: str
    ms: float


class Report(BaseModel):
    """A structured, JSON-serializable record of one assembly.

    ``tokens_after == sum(per_section[*].after) + tokens_overhead``, where the overhead is
    the per-message and reply-priming tokens of the chat format.

    ``budget_available`` is the configured limit. ``budget_effective`` is the limit this
    request was held to; it is lower if routing scaled the budget down. Section limits are the
    ones in force for this request.
    """

    model_config = ConfigDict(frozen=True)

    model: str
    tokenizer: str
    budget_total: int
    budget_available: int
    budget_effective: int
    tokens_before: int
    tokens_after: int
    tokens_saved: int
    tokens_overhead: int
    per_section: dict[Section, SectionStats]
    decisions: list[ItemDecision]
    timings: list[StageTiming]
    warnings: list[str]
    config_hash: str
    route: RouteDecision | None = None

    def to_dict(self) -> dict[str, Any]:
        """The report as plain JSON-compatible Python data."""
        return self.model_dump(mode="json")

    def to_json(self, *, indent: int | None = None) -> str:
        """The report as a JSON string."""
        return self.model_dump_json(indent=indent)

    def counts(self) -> dict[str, int]:
        """Number of items kept in full, compressed in any way, and dropped."""
        kept = sum(d.decision is VariantKind.FULL for d in self.decisions)
        dropped = sum(d.decision is VariantKind.DROPPED for d in self.decisions)
        return {
            "kept": kept,
            "compressed": len(self.decisions) - kept - dropped,
            "dropped": dropped,
        }

    def summary(self, *, max_rows: int | None = None) -> str:
        """A human-readable text summary with a per-section and a per-item table."""
        saved_pct = 100.0 * self.tokens_saved / self.tokens_before if self.tokens_before else 0.0
        lines = [
            f"ContextAnvil report: model {self.model} ({self.tokenizer}), "
            f"config {self.config_hash}",
            f"Budget: {self.budget_available:,} tokens available of {self.budget_total:,}",
            f"Tokens: {self.tokens_before:,} -> {self.tokens_after:,} "
            f"(saved {self.tokens_saved:,}, {saved_pct:.1f}%)",
        ]
        if self.route is not None and any(t.stage == "route" for t in self.timings):
            hint = f", model hint {self.route.model_hint}" if self.route.model_hint else ""
            lines.append(
                f"Route: {self.route.profile} ({self.route.confidence:.2f}; {self.route.reason}), "
                f"limit {self.budget_effective:,} tokens{hint}"
            )
        lines += ["", f"{'Section':<9} {'Before':>8} {'After':>8} {'Min':>6} {'Max':>6}"]
        for section, stats in self.per_section.items():
            maximum = "-" if stats.max is None else str(stats.max)
            minimum = str(stats.min) if stats.min else "-"
            lines.append(
                f"{section.value:<9} {stats.before:>8,} {stats.after:>8,} {minimum:>6} {maximum:>6}"
            )
        counts = self.counts()
        lines += [
            "",
            f"Decisions: {counts['kept']} kept, {counts['compressed']} compressed, "
            f"{counts['dropped']} dropped",
            f"{'Item':<28} {'Section':<8} {'Decision':<10} {'Score':>5} {'Tokens':>13}  Reason",
        ]
        rows = self.decisions if max_rows is None else self.decisions[:max_rows]
        for d in rows:
            item = d.item_id if len(d.item_id) <= 28 else d.item_id[:25] + "..."
            tokens = f"{d.tokens_full}->{d.tokens_final}"
            lines.append(
                f"{item:<28} {d.section.value:<8} {d.decision.value:<10} {d.score:>5.2f} "
                f"{tokens:>13}  {d.reason}"
            )
        if max_rows is not None and len(self.decisions) > max_rows:
            lines.append(f"... {len(self.decisions) - max_rows} more")
        if self.timings:
            total_ms = sum(t.ms for t in self.timings)
            stages = ", ".join(f"{t.stage} {t.ms:.1f}" for t in self.timings)
            lines += ["", f"Timings (ms): {stages} (total {total_ms:.1f})"]
        if self.warnings:
            lines += ["", "Warnings:", *(f"  - {w}" for w in self.warnings)]
        return "\n".join(lines)
