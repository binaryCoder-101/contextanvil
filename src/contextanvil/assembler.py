"""Assembler and AssemblyResult: the end-to-end pipeline.

``build()`` runs these stages, each timed in the report:

1. **normalize**: every input shape becomes :class:`Item` objects.
2. **count**: the token cost of each item *as it will be rendered*.
3. **route** (off by default): choose a profile for this query, which can switch sections off
   or lower limits. A profile that does not fit is replaced by the default one.
4. **score**: how useful each item is for the query (pinned items score 1.0).
5. **variants**: cheaper versions of each item (truncated docs, minified tools).
6. **allocate**: pick one variant per item (or group) within the budget.
7. **order**: arrange and render the kept items, then recount the result exactly. If the
   recount ever exceeds the budget, the items worth least per token are dropped until it fits,
   so the budget guarantee holds even if an estimate was off.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from contextanvil.allocator import AllocOption, AllocUnit, allocate_greedy
from contextanvil.budget import Budget, SectionLimit
from contextanvil.compressors import (
    DROPPED,
    Compressor,
    PassthroughCompressor,
    ToolMinifyCompressor,
    TruncateCompressor,
)
from contextanvil.config import AssemblerConfig, preset_budget, verified_context_window
from contextanvil.errors import BudgetInfeasibleError, ConfigError, InputError
from contextanvil.history import recent_ids
from contextanvil.normalize import (
    DocsInput,
    HistoryInput,
    NormalizedInput,
    QueryInput,
    SystemInput,
    ToolsInput,
    normalize_inputs,
)
from contextanvil.ordering import (
    DOCS_SEPARATOR,
    Placed,
    arrange,
    doc_text,
    render_doc,
    render_module,
    to_message,
)
from contextanvil.report import PREVIEW_CHARS, ItemDecision, Report, SectionStats, StageTiming
from contextanvil.routing import (
    Inventory,
    NoopRouter,
    RouteDecision,
    Router,
    SectionInventory,
    build_router,
    default_decision,
    run_router,
)
from contextanvil.scorers import CompositeScorer, default_scorer, item_text, resolve_scoring
from contextanvil.tokenizers import REPLY_PRIMING, Tokenizer, get_tokenizer
from contextanvil.types import Content, Item, Section, Variant, VariantKind, canonical_json

_PASSTHROUGH = PassthroughCompressor()


class AssemblyResult(BaseModel):
    """The output of :meth:`Assembler.build`.

    ``messages`` and ``tools`` are ready to send to an OpenAI-compatible chat API.
    ``total_tokens`` is the exact prompt size and is always ``<= budget.available``.
    ``route`` is the routing decision that was applied (the default profile if routing is off).
    """

    model_config = ConfigDict(frozen=True)

    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]]
    report: Report
    total_tokens: int
    route: RouteDecision


@dataclass
class _Unit:
    """The items behind one allocation unit, and how options map back to item variants."""

    members: list[Item]
    is_group: bool


@dataclass(frozen=True)
class _Prepared:
    """The inputs of one build after the normalize and count stages."""

    normalized: NormalizedInput
    items: tuple[Item, ...]
    full_cost: Mapping[str, int]
    system_overhead: int
    docs_overhead: int


@dataclass(frozen=True)
class _Plan:
    """The limits one request is held to once its route has been applied."""

    route: RouteDecision
    available: int
    limits: Mapping[Section, SectionLimit]
    disabled: frozenset[str]
    """Ids of the items the route leaves out."""
    tightened: bool
    """True if the route changed the budget or a section limit."""


class _RouteDoesNotFit(Exception):
    """The route's smaller budget leaves no room for a section minimum."""


class _Timer:
    """Adds up the time per stage. A stage that runs twice is reported once, as the sum."""

    def __init__(self) -> None:
        self._seconds: dict[str, float] = {}

    @contextmanager
    def stage(self, name: str) -> Generator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            elapsed = time.perf_counter() - start
            self._seconds[name] = self._seconds.get(name, 0.0) + elapsed

    @property
    def timings(self) -> list[StageTiming]:
        return [StageTiming(stage=n, ms=round(s * 1e3, 3)) for n, s in self._seconds.items()]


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
        router: Router | None = None,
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
        window = verified_context_window(resolved_model)
        if window is not None and resolved_budget.total > window:
            raise ConfigError(
                f"budget total ({resolved_budget.total:,}) is larger than the context window of "
                f"{resolved_model!r} ({window:,} tokens)"
            )
        self._model_warnings = (
            ()
            if window is not None
            else (
                f"The context window of {resolved_model!r} is not verified, so the budget was "
                "not checked against it.",
            )
        )
        self.config = base.model_copy(
            update={
                "model": resolved_model,
                "budget": resolved_budget,
                "scoring": resolve_scoring(base.scoring),
            }
        )
        self.model = resolved_model
        self.budget = resolved_budget
        self.tokenizer = tokenizer if tokenizer is not None else get_tokenizer(resolved_model)
        self.scorer = scorer if scorer is not None else default_scorer(self.config)
        # Model-based routers load their model here, outside the routing timeout.
        self.router = router if router is not None else build_router(self.config.routing)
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

    def _cost(self, item: Item, content: Content, normalized: NormalizedInput) -> int:
        """Tokens ``content`` adds to the prompt when rendered for ``item``'s section."""
        module = normalized.modules.get(item.id)
        if module is not None:
            text = render_module(item, doc_text(content), module, self.config.system)
            if len(normalized.modules) == 1:  # the module is the whole system message
                return self.tokenizer.count_message({"role": "system", "content": text})
            return self.tokenizer.count_text(text + self.config.system.separator)
        if item.section is Section.TOOLS:
            if not isinstance(content, dict):
                raise InputError(f"tool {item.id!r} must have a dict schema as content")
            return self.tokenizer.count_tool(content)
        if item.section is Section.DOCS:
            block = render_doc(self.config.doc_template, item.id, doc_text(content))
            return self.tokenizer.count_text(block + DOCS_SEPARATOR)
        return self.tokenizer.count_message(to_message(item, content))

    def _empty_message(self, role: str) -> int:
        """Tokens of the message that several docs or system modules share."""
        return self.tokenizer.count_message({"role": role, "content": ""})

    def _compressor(self, item: Item, normalized: NormalizedInput) -> Compressor:
        if not self.config.compression.enabled:
            return _PASSTHROUGH
        if item.id in normalized.modules:
            # Optional modules are shortened like documents; required ones never are.
            return _PASSTHROUGH if item.pinned else self.compressors[Section.DOCS]
        return self.compressors.get(item.section, _PASSTHROUGH)

    def _variants(self, item: Item, full_tokens: int, normalized: NormalizedInput) -> list[Variant]:
        """Variants re-costed as rendered; non-FULL variants must be strictly cheaper."""
        compressor = self._compressor(item, normalized)
        result: list[Variant] = []
        for variant in compressor.variants(item, self.tokenizer):
            if variant.kind is VariantKind.DROPPED or variant.content is None:
                continue
            if variant.kind is VariantKind.FULL:
                tokens = full_tokens
            else:
                tokens = self._cost(item, variant.content, normalized)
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
        items: tuple[Item, ...],
        scores: Mapping[str, float],
        variants: Mapping[str, list[Variant]],
        disabled: frozenset[str],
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
            dropped = AllocOption(VariantKind.DROPPED, 0, 0.0)
            if members[0].id in disabled:
                options = (dropped,)  # variants hold only DROPPED for these members
            else:
                options = (full,) if pinned else (full, dropped)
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

    # --- scoring ---------------------------------------------------------------------------

    def _scores(
        self, normalized: NormalizedInput, items: Sequence[Item], recent: frozenset[str]
    ) -> tuple[dict[str, float], list[str]]:
        """Final scores: pinned items get 1.0 and recent history a floor."""
        query = item_text(normalized.query)
        modules = normalized.modules
        optional = [i for i in items if i.id in modules and not i.pinned]
        optional_ids = {i.id for i in optional}
        raw, warnings = self.scorer.score_all(query, [i for i in items if i.id not in optional_ids])
        if optional:
            relevance, more = self.scorer.score_as(Section.DOCS, query, optional)
            warnings += more
            weight = self.config.system.priority_weight
            for item_id, value in relevance.items():
                raw[item_id] = modules[item_id].priority * weight + value * (1 - weight)

        scores: dict[str, float] = {}
        for item in items:
            score = raw.get(item.id, 0.0)
            if item.pinned:
                score = 1.0
            elif item.id in recent:
                score = max(score, self.config.history.recent_min_score)
            scores[item.id] = round(score, 6)
        return scores, warnings

    # --- routing ---------------------------------------------------------------------------

    def _inventory(self, prepared: _Prepared) -> Inventory:
        sections: dict[Section, SectionInventory] = {}
        for section in Section:
            costs = [prepared.full_cost[i.id] for i in prepared.items if i.section is section]
            sections[section] = SectionInventory(items=len(costs), tokens=sum(costs))
        return Inventory(sections=sections, budget_available=self.budget.available)

    def _plan(self, route: RouteDecision, items: Sequence[Item]) -> _Plan:
        """Combine the route with the configured budget. Every limit can only get tighter."""
        off = {section for section in Section if not route.is_enabled(section)}
        pinned_groups = {(i.section, i.group) for i in items if i.pinned and i.group is not None}
        disabled = frozenset(
            i.id
            for i in items
            if i.section in off and not i.pinned and (i.section, i.group) not in pinned_groups
        )
        limits = dict(self.budget.sections)
        for section, extra in route.section_limits.items():
            base = self.budget.limit_for(section)
            maximums = [m for m in (base.max, extra.max) if m is not None]
            maximum = min(maximums) if maximums else None
            minimum = max(base.min, extra.min)
            if maximum is not None:
                minimum = min(minimum, maximum)
            limits[section] = SectionLimit(min=minimum, max=maximum)
        for section in off & set(limits):
            limits[section] = SectionLimit(min=0, max=limits[section].max)
        return _Plan(
            route=route,
            available=int(self.budget.available * route.budget_scale),
            limits=limits,
            disabled=disabled,
            tightened=route.budget_scale < 1 or bool(route.section_limits),
        )

    @staticmethod
    def _check_minimums(
        plan: _Plan, units: Sequence[AllocUnit], choices: Sequence[int], available: int
    ) -> None:
        """Raise if a minimum is unmet because the total budget is too small.

        A minimum can also be unmet because there is too little content, or because the next
        option would break the section maximum. Dropping the route would not help then.
        """
        chosen = [u.options[c] for u, c in zip(units, choices, strict=True)]
        room = available - sum(option.tokens for option in chosen)
        for section, limit in plan.limits.items():
            members = [
                (u, now) for u, now in zip(units, chosen, strict=True) if u.section is section
            ]
            used = sum(now.tokens for _, now in members)
            if used >= limit.min:
                continue
            section_room = float("inf") if limit.max is None else limit.max - used
            upgrades = [o.tokens - now.tokens for u, now in members for o in u.options]
            if any(room < extra <= section_room for extra in upgrades):
                raise _RouteDoesNotFit(
                    f"the {section.value} minimum of {limit.min} tokens does not fit in {available}"
                )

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
        with timer.stage("normalize"):
            normalized = normalize_inputs(
                query=query, system=system, history=history, docs=docs, tools=tools
            )
            items = normalized.all_items()

        with timer.stage("count"):
            prepared = _Prepared(
                normalized=normalized,
                items=items,
                full_cost={i.id: self._cost(i, i.content, normalized) for i in items},
                system_overhead=(
                    self._empty_message("system") if len(normalized.modules) > 1 else 0
                ),
                docs_overhead=(
                    self._empty_message(self.config.docs_role) if normalized.docs else 0
                ),
            )
        warnings = [*self.tokenizer.warnings, *self._model_warnings, *normalized.warnings]

        if isinstance(self.router, NoopRouter):
            route = default_decision("routing is off")
        else:
            with timer.stage("route"):
                route, route_warnings = run_router(
                    self.router,
                    item_text(normalized.query),
                    self._inventory(prepared),
                    self.config.routing,
                )
            warnings += route_warnings

        plan = self._plan(route, items)
        try:
            return self._assemble(prepared, plan, warnings, timer)
        except (BudgetInfeasibleError, _RouteDoesNotFit) as exc:
            if not plan.tightened:
                raise
            problem = f"profile {route.profile!r} does not fit ({exc})"
        # Routing must never make a request fail that fits the configured budget.
        warnings.append(f"Routing used the default profile: {problem}.")
        plan = self._plan(default_decision(f"fallback: {problem}"), items)
        return self._assemble(prepared, plan, warnings, timer)

    def _assemble(
        self, prepared: _Prepared, plan: _Plan, warnings: Sequence[str], timer: _Timer
    ) -> AssemblyResult:
        """The stages after routing: score, variants, allocate and order."""
        config, tokenizer = self.config, self.tokenizer
        normalized, items = prepared.normalized, prepared.items
        warnings = list(warnings)
        active = [item for item in items if item.id not in plan.disabled]

        with timer.stage("score"):
            recent = recent_ids(normalized.history, config.history.keep_recent_turns)
            scores, score_warnings = self._scores(normalized, active, recent)
            scores.update(dict.fromkeys(plan.disabled, 0.0))
            warnings += score_warnings

        with timer.stage("variants"):
            variants = {
                i.id: self._variants(i, prepared.full_cost[i.id], normalized) for i in active
            }
            variants.update({item_id: [DROPPED] for item_id in plan.disabled})

        with timer.stage("allocate"):
            alloc_units, units = self._units(items, scores, variants, plan.disabled)
            uses_docs = any(item.section is Section.DOCS for item in active)
            overhead = (
                REPLY_PRIMING
                + prepared.system_overhead
                + (prepared.docs_overhead if uses_docs else 0)
            )
            available = plan.available - overhead
            if available < 0:
                raise BudgetInfeasibleError(
                    f"the chat format alone needs {overhead} tokens but only "
                    f"{plan.available} are available"
                )
            allocation = allocate_greedy(alloc_units, available, plan.limits)
            if plan.tightened:
                self._check_minimums(plan, alloc_units, allocation.choices, available)
            warnings += allocation.warnings
            choices = list(allocation.choices)
            reasons = [
                f"disabled by route {plan.route.profile!r}"
                if unit.members[0].id in plan.disabled
                else reason
                for unit, reason in zip(units, allocation.reasons, strict=True)
            ]

        def value_per_token(i: int) -> tuple[float, str]:
            option = alloc_units[i].options[choices[i]]
            return option.utility / max(option.tokens, 1), alloc_units[i].id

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
                    modules=normalized.modules,
                    system_config=config.system,
                )
                total = (
                    sum(tokenizer.count_message(m) for m in messages)
                    + sum(tokenizer.count_tool(t) for t in tool_schemas)
                    + REPLY_PRIMING
                )
                if total <= plan.available:
                    break
                droppable = [
                    i
                    for i, (au, choice) in enumerate(zip(alloc_units, choices, strict=True))
                    if not au.pinned and au.options[choice].kind is not VariantKind.DROPPED
                ]
                if not droppable:
                    raise BudgetInfeasibleError(
                        f"pinned items need {total} tokens after rendering; "
                        f"{plan.available} are available"
                    )

                worst = min(droppable, key=value_per_token)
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
            prepared, plan, units, choices, reasons, variants, scores, total, warnings, timer
        )
        return AssemblyResult(
            messages=messages,
            tools=tool_schemas,
            report=report,
            total_tokens=total,
            route=plan.route,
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
        prepared: _Prepared,
        plan: _Plan,
        units: list[_Unit],
        choices: list[int],
        reasons: list[str],
        variants: Mapping[str, list[Variant]],
        scores: Mapping[str, float],
        total: int,
        warnings: list[str],
        timer: _Timer,
    ) -> Report:
        items, full_cost = prepared.items, prepared.full_cost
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
            limit = plan.limits.get(section, SectionLimit())
            members = [d for d in decisions if d.section is section]
            after = sum(d.tokens_final for d in members)
            required: int | None = None
            if section is Section.SYSTEM:
                pinned = {item.id for item in items if item.pinned}
                required = sum(d.tokens_final for d in members if d.item_id in pinned)
            per_section[section] = SectionStats(
                before=sum(d.tokens_full for d in members),
                after=after,
                min=limit.min,
                max=limit.max,
                required=required,
                optional=None if required is None else after - required,
            )
        tokens_before = (
            sum(full_cost.values())
            + REPLY_PRIMING
            + prepared.system_overhead
            + prepared.docs_overhead
        )
        kept_tokens = sum(stats.after for stats in per_section.values())
        return Report(
            model=self.model,
            tokenizer=self.tokenizer.name,
            budget_total=self.budget.total,
            budget_available=self.budget.available,
            budget_effective=plan.available,
            tokens_before=tokens_before,
            tokens_after=total,
            tokens_saved=tokens_before - total,
            tokens_overhead=total - kept_tokens,
            per_section=per_section,
            decisions=decisions,
            timings=timer.timings,
            warnings=warnings,
            config_hash=self.config.config_hash(),
            route=plan.route,
        )
