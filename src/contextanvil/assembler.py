"""Assembler and AssemblyResult: the end-to-end pipeline.

``build()`` runs six stages, each timed in the report:

1. **normalize**: every input shape becomes :class:`Item` objects.
2. **count**: the token cost of each item *as it will be rendered*.
3. **score**: how useful each item is for the query (pinned items score 1.0).
4. **variants**: cheaper versions of each item (truncated docs, minified tools).
5. **allocate**: pick one variant per item (or group) within the budget.
6. **order**: arrange and render the kept items, then recount the result exactly. If the
   recount ever exceeds the budget, the lowest-scored items are dropped until it fits, so the
   budget guarantee holds even if an estimate was off.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from contextanvil.allocator import AllocOption, AllocUnit, allocate_greedy
from contextanvil.budget import Budget
from contextanvil.compressors import (
    DROPPED,
    Compressor,
    PassthroughCompressor,
    ToolMinifyCompressor,
    TruncateCompressor,
)
from contextanvil.config import AssemblerConfig, preset_budget
from contextanvil.errors import BudgetInfeasibleError, ConfigError, InputError
from contextanvil.history import recent_ids
from contextanvil.normalize import (
    DocsInput,
    HistoryInput,
    QueryInput,
    SystemInput,
    ToolsInput,
    normalize_inputs,
)
from contextanvil.ordering import DOCS_SEPARATOR, Placed, arrange, doc_text, render_doc, to_message
from contextanvil.report import PREVIEW_CHARS, ItemDecision, Report, SectionStats, StageTiming
from contextanvil.scorers import CompositeScorer, default_scorer, item_text
from contextanvil.tokenizers import REPLY_PRIMING, Tokenizer, get_tokenizer
from contextanvil.types import Content, Item, Section, Variant, VariantKind, canonical_json

_PASSTHROUGH = PassthroughCompressor()


class AssemblyResult(BaseModel):
    """The output of :meth:`Assembler.build`.

    ``messages`` and ``tools`` are ready to send to an OpenAI-compatible chat API.
    ``total_tokens`` is the exact prompt size and is always ``<= budget.available``.
    """

    model_config = ConfigDict(frozen=True)

    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]]
    report: Report
    total_tokens: int


@dataclass
class _Unit:
    """The items behind one allocation unit, and how options map back to item variants."""

    members: list[Item]
    is_group: bool


class _Timer:
    def __init__(self) -> None:
        self.timings: list[StageTiming] = []

    @contextmanager
    def stage(self, name: str) -> Generator[None]:
        start = time.perf_counter()
        yield
        self.timings.append(
            StageTiming(stage=name, ms=round((time.perf_counter() - start) * 1e3, 3))
        )


def _preview(content: Content) -> str:
    text = content if isinstance(content, str) else canonical_json(content)
    return text[:PREVIEW_CHARS]


class Assembler:
    """Builds prompts that fit a token budget.

    Example:
        >>> asm = Assembler(model="gpt-4o-mini", budget=Budget(total=300, reserve_output=100))
        >>> result = asm.build(
        ...     query="How long do refunds take?",
        ...     system="You are a support agent.",
        ...     docs=["Refunds take 5 business days.", "We ship to 40 countries."],
        ... )
        >>> result.total_tokens <= 200
        True
        >>> [d.decision.value for d in result.report.decisions]
        ['full', 'full', 'dropped', 'full']
    """

    def __init__(
        self,
        model: str | None = None,
        budget: Budget | None = None,
        config: AssemblerConfig | None = None,
        *,
        tokenizer: Tokenizer | None = None,
        scorer: CompositeScorer | None = None,
    ) -> None:
        base = config if config is not None else AssemblerConfig()
        resolved_model = model or base.model
        if not resolved_model:
            raise ConfigError("a model name is required (pass model= or set it in the config)")
        resolved_budget = budget or base.budget or preset_budget(resolved_model)
        if resolved_budget is None:
            raise ConfigError(
                f"no budget given and no preset for model {resolved_model!r}; pass budget="
            )
        self.config = base.model_copy(update={"model": resolved_model, "budget": resolved_budget})
        self.model = resolved_model
        self.budget = resolved_budget
        self.tokenizer = tokenizer if tokenizer is not None else get_tokenizer(resolved_model)
        self.scorer = scorer if scorer is not None else default_scorer(self.config)
        compression = self.config.compression
        self.compressors: dict[Section, Compressor] = {
            Section.DOCS: TruncateCompressor(
                compression.truncate_ratios,
                compression.truncate_utility_factors,
                compression.truncate_min_tokens,
            ),
            Section.TOOLS: ToolMinifyCompressor(
                compression.minify_utility_factor, compression.minify_max_enum
            ),
        }

    @classmethod
    def from_config(cls, source: str | Path | Mapping[str, Any]) -> Assembler:
        """Create an assembler from a YAML file path or a config dict."""
        if isinstance(source, Mapping):
            return cls(config=AssemblerConfig.from_dict(source))
        return cls(config=AssemblerConfig.from_yaml(source))

    # --- token costs ---------------------------------------------------------------------

    def _cost(self, item: Item, content: Content) -> int:
        """Tokens ``content`` adds to the prompt when rendered for ``item``'s section."""
        if item.section is Section.TOOLS:
            if not isinstance(content, dict):
                raise InputError(f"tool {item.id!r} must have a dict schema as content")
            return self.tokenizer.count_tool(content)
        if item.section is Section.DOCS:
            block = render_doc(self.config.doc_template, item.id, doc_text(content))
            return self.tokenizer.count_text(block + DOCS_SEPARATOR)
        return self.tokenizer.count_message(to_message(item, content))

    def _docs_overhead(self) -> int:
        return self.tokenizer.count_message({"role": self.config.docs_role, "content": ""})

    def _variants(self, item: Item, full_tokens: int) -> list[Variant]:
        """Variants re-costed as rendered; non-FULL variants must be strictly cheaper."""
        compressor = (
            self.compressors.get(item.section, _PASSTHROUGH)
            if self.config.compression.enabled
            else _PASSTHROUGH
        )
        result: list[Variant] = []
        for variant in compressor.variants(item, self.tokenizer):
            if variant.kind is VariantKind.DROPPED or variant.content is None:
                continue
            if variant.kind is VariantKind.FULL:
                tokens = full_tokens
            else:
                tokens = self._cost(item, variant.content)
                if tokens >= full_tokens:
                    continue
            result.append(variant.model_copy(update={"tokens": tokens}))
        result.sort(key=lambda v: v.kind is not VariantKind.FULL)  # FULL first, stable
        if not item.pinned:
            result.append(DROPPED)
        return result

    # --- allocation units ------------------------------------------------------------------

    @staticmethod
    def _units(
        items: tuple[Item, ...], scores: Mapping[str, float], variants: Mapping[str, list[Variant]]
    ) -> tuple[list[AllocUnit], list[_Unit]]:
        groups: dict[tuple[Section, str], list[Item]] = {}
        member_lists: list[list[Item]] = []
        for item in items:
            if item.group is None:
                member_lists.append([item])
                continue
            key = (item.section, item.group)
            if key not in groups:
                groups[key] = []
                member_lists.append(groups[key])
            groups[key].append(item)

        alloc_units: list[AllocUnit] = []
        units: list[_Unit] = []
        for members in member_lists:
            if len(members) == 1:
                item = members[0]
                options = tuple(
                    AllocOption(v.kind, v.tokens, scores[item.id] * v.utility_factor)
                    for v in variants[item.id]
                )
                alloc_units.append(
                    AllocUnit(item.id, item.section, scores[item.id], item.pinned, options)
                )
                units.append(_Unit(members, is_group=False))
                continue
            pinned = any(m.pinned for m in members)
            full = AllocOption(
                VariantKind.FULL,
                sum(variants[m.id][0].tokens for m in members),
                sum(scores[m.id] for m in members),
            )
            options = (full,) if pinned else (full, AllocOption(VariantKind.DROPPED, 0, 0.0))
            first = members[0]
            alloc_units.append(
                AllocUnit(
                    f"group:{first.section.value}:{first.group}",
                    first.section,
                    max(scores[m.id] for m in members),
                    pinned,
                    options,
                )
            )
            units.append(_Unit(members, is_group=True))
        return alloc_units, units

    @staticmethod
    def _member_variant(
        unit: _Unit, item: Item, choice: int, variants: Mapping[str, list[Variant]]
    ) -> Variant:
        if not unit.is_group:
            return variants[item.id][choice]
        return variants[item.id][0] if choice == 0 else DROPPED

    # --- build -------------------------------------------------------------------------------

    def build(
        self,
        query: QueryInput,
        system: SystemInput = None,
        history: HistoryInput = None,
        docs: DocsInput = None,
        tools: ToolsInput = None,
    ) -> AssemblyResult:
        """Assemble a prompt that fits the budget. See the module docstring for the stages.

        Raises:
            InputError: the inputs have an unsupported shape.
            BudgetInfeasibleError: pinned items alone do not fit the budget.
        """
        timer = _Timer()
        config, budget, tokenizer = self.config, self.budget, self.tokenizer

        with timer.stage("normalize"):
            normalized = normalize_inputs(
                query=query, system=system, history=history, docs=docs, tools=tools
            )
            items = normalized.all_items()
        warnings = [*tokenizer.warnings, *normalized.warnings]

        with timer.stage("count"):
            full_cost = {item.id: self._cost(item, item.content) for item in items}
            fixed_overhead = REPLY_PRIMING + (self._docs_overhead() if normalized.docs else 0)

        with timer.stage("score"):
            raw_scores, score_warnings = self.scorer.score_all(item_text(normalized.query), items)
            warnings += score_warnings
            recent = recent_ids(normalized.history, config.history.keep_recent_turns)
            scores: dict[str, float] = {}
            for item in items:
                score = raw_scores.get(item.id, 0.0)
                if item.pinned:
                    score = 1.0
                elif item.id in recent:
                    score = max(score, config.history.recent_min_score)
                scores[item.id] = round(score, 6)

        with timer.stage("variants"):
            variants = {item.id: self._variants(item, full_cost[item.id]) for item in items}

        with timer.stage("allocate"):
            alloc_units, units = self._units(items, scores, variants)
            available = budget.available - fixed_overhead
            if available < 0:
                raise BudgetInfeasibleError(
                    f"the chat format alone needs {fixed_overhead} tokens but only "
                    f"{budget.available} are available"
                )
            allocation = allocate_greedy(alloc_units, available, budget.sections)
            warnings += allocation.warnings
            choices = list(allocation.choices)
            reasons = list(allocation.reasons)

        with timer.stage("order"):
            while True:
                placed: list[Placed] = []
                for unit, choice in zip(units, choices, strict=True):
                    for item in unit.members:
                        variant = self._member_variant(unit, item, choice, variants)
                        if variant.content is not None:
                            placed.append(
                                Placed(item, variant.content, scores[item.id], variant.kind)
                            )
                messages, tool_schemas = arrange(
                    placed,
                    policy=config.ordering,
                    recent=recent,
                    doc_template=config.doc_template,
                    docs_role=config.docs_role,
                )
                total = (
                    sum(tokenizer.count_message(m) for m in messages)
                    + sum(tokenizer.count_tool(t) for t in tool_schemas)
                    + REPLY_PRIMING
                )
                if total <= budget.available:
                    break
                droppable = [
                    i
                    for i, (au, choice) in enumerate(zip(alloc_units, choices, strict=True))
                    if not au.pinned and au.options[choice].kind is not VariantKind.DROPPED
                ]
                if not droppable:
                    raise BudgetInfeasibleError(
                        f"pinned items need {total} tokens after rendering; "
                        f"{budget.available} are available"
                    )
                worst = min(droppable, key=lambda i: (alloc_units[i].score, alloc_units[i].id))
                choices[worst] = next(
                    j
                    for j, o in enumerate(alloc_units[worst].options)
                    if o.kind is VariantKind.DROPPED
                )
                reasons[worst] = "dropped after exact recount"
                warnings.append(
                    f"Exact recount exceeded the budget; dropped {alloc_units[worst].id!r}."
                )

        report = self._report(
            items,
            units,
            choices,
            reasons,
            variants,
            scores,
            full_cost,
            fixed_overhead,
            total,
            warnings,
            timer.timings,
        )
        return AssemblyResult(
            messages=messages, tools=tool_schemas, report=report, total_tokens=total
        )

    async def abuild(
        self,
        query: QueryInput,
        system: SystemInput = None,
        history: HistoryInput = None,
        docs: DocsInput = None,
        tools: ToolsInput = None,
    ) -> AssemblyResult:
        """Async version of :meth:`build`. Runs in a worker thread so the event loop stays free.

        Model-based scorers and compressors (Milestone 4) will run their I/O concurrently.
        """
        return await asyncio.to_thread(self.build, query, system, history, docs, tools)

    def _report(
        self,
        items: tuple[Item, ...],
        units: list[_Unit],
        choices: list[int],
        reasons: list[str],
        variants: Mapping[str, list[Variant]],
        scores: Mapping[str, float],
        full_cost: Mapping[str, int],
        fixed_overhead: int,
        total: int,
        warnings: list[str],
        timings: list[StageTiming],
    ) -> Report:
        by_id: dict[str, ItemDecision] = {}
        for unit, choice, reason in zip(units, choices, reasons, strict=True):
            for item in unit.members:
                variant = self._member_variant(unit, item, choice, variants)
                why = f"{reason}; group {item.group}" if unit.is_group else reason
                by_id[item.id] = ItemDecision(
                    item_id=item.id,
                    section=item.section,
                    decision=variant.kind,
                    score=scores[item.id],
                    tokens_full=full_cost[item.id],
                    tokens_final=variant.tokens,
                    reason=why,
                    preview=_preview(
                        variant.content if variant.content is not None else item.content
                    ),
                )
        decisions = [by_id[item.id] for item in items]

        per_section: dict[Section, SectionStats] = {}
        for section in Section:
            limit = self.budget.limit_for(section)
            members = [d for d in decisions if d.section is section]
            per_section[section] = SectionStats(
                before=sum(d.tokens_full for d in members),
                after=sum(d.tokens_final for d in members),
                min=limit.min,
                max=limit.max,
            )
        tokens_before = sum(full_cost.values()) + fixed_overhead
        kept_tokens = sum(stats.after for stats in per_section.values())
        return Report(
            model=self.model,
            tokenizer=self.tokenizer.name,
            budget_total=self.budget.total,
            budget_available=self.budget.available,
            tokens_before=tokens_before,
            tokens_after=total,
            tokens_saved=tokens_before - total,
            tokens_overhead=total - kept_tokens,
            per_section=per_section,
            decisions=decisions,
            timings=timings,
            warnings=warnings,
            config_hash=self.config.config_hash(),
        )
