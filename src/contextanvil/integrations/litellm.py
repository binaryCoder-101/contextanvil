"""Assemble a prompt and send it with LiteLLM in one call (extra: ``llm``).

LiteLLM calls many providers through one function. ``completion`` here takes the pieces of a
prompt instead of finished messages, and also returns the report.
"""

from __future__ import annotations

import importlib
from collections.abc import Mapping
from functools import lru_cache
from typing import Any, cast

from contextanvil.assembler import Assembler, AssemblyResult
from contextanvil.config import verified_context_window
from contextanvil.errors import ConfigError, InputError, MissingExtraError
from contextanvil.integrations.messages import pin_tools, tools_in_use
from contextanvil.normalize import DocsInput, HistoryInput, QueryInput, SystemInput, ToolsInput
from contextanvil.normalize import tool_name as name_of
from contextanvil.report import Report
from contextanvil.tokenizers import get_tokenizer
from contextanvil.types import Item


def load_litellm() -> Any:
    """The ``litellm`` module, or a :class:`MissingExtraError` that says what to install."""
    try:
        return importlib.import_module("litellm")
    except ImportError as exc:
        raise MissingExtraError("llm", "The LiteLLM integration") from exc


@lru_cache(maxsize=32)
def _default_assembler(model: str) -> Assembler:
    try:
        return Assembler(model)
    except ConfigError as exc:
        raise ConfigError(
            f"the context window of {model!r} is not known; pass "
            "assembler=Assembler(model, Budget(total=...))"
        ) from exc


def _resolve(model: str, assembler: Assembler | None, hints: Mapping[str, str] | None) -> Assembler:
    """The assembler to use, after checking that its budget fits every model that may be called."""
    chosen = assembler if assembler is not None else _default_assembler(model)
    for name in (model, *(hints or {}).values()):
        window = verified_context_window(name)
        if window is not None and chosen.budget.total > window:
            raise ConfigError(
                f"budget total ({chosen.budget.total:,}) is larger than the context window of "
                f"{name!r} ({window:,} tokens)"
            )
    return chosen


def keep_needed_tools(tools: ToolsInput, tool_choice: object, history: HistoryInput) -> ToolsInput:
    """Pin the tool that ``tool_choice`` names, and those an agent has called since the query.

    Providers refuse a request that forces a missing tool, and some of them also one that
    contains tool calls but no tools.
    """
    names = tools_in_use(history)
    name = (
        name_of(cast(Mapping[str, Any], tool_choice)) if isinstance(tool_choice, Mapping) else None
    )
    if name is not None:
        names.add(name)
    pinned = pin_tools(tools, names)
    if name is not None and not any(isinstance(t, Item) and t.id == name for t in pinned or []):
        raise InputError(f"tool_choice names {name!r}, which is not one of the tools")
    return pinned


def call_arguments(
    result: AssemblyResult, options: Mapping[str, Any]
) -> tuple[dict[str, Any], Report]:
    """The arguments for LiteLLM: ``options`` plus the assembled messages and tools.

    If no tool is left, options about tools are removed, because providers reject them.
    """
    arguments: dict[str, Any] = {**options, "messages": result.messages}
    report = result.report
    if result.tools:
        # build() also accepts bare function dicts; providers do not.
        arguments["tools"] = [
            tool
            if "function" in tool or "name" not in tool
            else {"type": "function", "function": tool}
            for tool in result.tools
        ]
        return arguments, report
    arguments.pop("parallel_tool_calls", None)
    choice = arguments.pop("tool_choice", None)
    if choice not in (None, "auto", "none"):
        report = _with_warning(report, f"No tool was kept, so tool_choice={choice!r} was not sent.")
    return arguments, report


def _with_warning(report: Report, warning: str) -> Report:
    return report.model_copy(update={"warnings": [*report.warnings, warning]})


def _request(
    model: str,
    assembler: Assembler,
    result: AssemblyResult,
    hints: Mapping[str, str] | None,
    options: Mapping[str, Any],
) -> tuple[dict[str, Any], Report]:
    arguments, report = call_arguments(result, options)
    hinted = (hints or {}).get(result.route.model_hint or "", model)
    if hinted != model:
        counted, used = assembler.tokenizer.name, get_tokenizer(hinted).name
        if counted != used:
            report = _with_warning(
                report,
                f"Tokens were counted with {counted}, but {hinted!r} uses {used}; the prompt may "
                "be slightly longer or shorter for it.",
            )
    return {"model": hinted, **arguments}, report


def completion(
    model: str,
    *,
    query: QueryInput,
    system: SystemInput = None,
    history: HistoryInput = None,
    docs: DocsInput = None,
    tools: ToolsInput = None,
    assembler: Assembler | None = None,
    hint_models: Mapping[str, str] | None = None,
    **litellm_kwargs: Any,
) -> tuple[Any, Report]:
    """Assemble a prompt, send it with ``litellm.completion``, and return ``(response, report)``.

    Without ``assembler``, the model's whole context window is the budget. For a normal chat,
    pass ``**from_messages(messages)``. With ``stream=True`` the response is LiteLLM's stream.

    ``hint_models`` maps the router's model hints to model names, for example
    ``{"small": "gpt-4o-mini"}``. A hint that is not in it is ignored and ``model`` is used.

    Other keyword arguments go to LiteLLM. The answer's length is not limited by the budget's
    ``reserve_output``; pass ``max_tokens`` for that.

    Example:
        >>> from contextanvil import Budget
        >>> asm = Assembler("gpt-4o-mini", Budget(total=1000, reserve_output=200))
        >>> response, report = completion(  # doctest: +SKIP
        ...     "gpt-4o-mini", query="How long do refunds take?",
        ...     docs=["Refunds take 5 business days."], assembler=asm, max_tokens=200)
    """
    litellm = load_litellm()
    asm = _resolve(model, assembler, hint_models)
    tools = keep_needed_tools(tools, litellm_kwargs.get("tool_choice"), history)
    result = asm.build(query=query, system=system, history=history, docs=docs, tools=tools)
    arguments, report = _request(model, asm, result, hint_models, litellm_kwargs)
    return litellm.completion(**arguments), report


async def acompletion(
    model: str,
    *,
    query: QueryInput,
    system: SystemInput = None,
    history: HistoryInput = None,
    docs: DocsInput = None,
    tools: ToolsInput = None,
    assembler: Assembler | None = None,
    hint_models: Mapping[str, str] | None = None,
    **litellm_kwargs: Any,
) -> tuple[Any, Report]:
    """Async version of :func:`completion`, with ``litellm.acompletion``."""
    litellm = load_litellm()
    asm = _resolve(model, assembler, hint_models)
    tools = keep_needed_tools(tools, litellm_kwargs.get("tool_choice"), history)
    result = await asm.abuild(query=query, system=system, history=history, docs=docs, tools=tools)
    arguments, report = _request(model, asm, result, hint_models, litellm_kwargs)
    return await litellm.acompletion(**arguments), report
