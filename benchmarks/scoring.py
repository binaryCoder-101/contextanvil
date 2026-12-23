"""Mark replies right or wrong, and check whether the evidence reached the prompt.

* ``qa``: exact match and F1 after SQuAD/HotpotQA answer normalization.
* ``contains``: the normalized answer appears in the normalized reply.
* ``tool_call``: a simplified BFCL AST check: the right function, and every argument equal to
  one of the acceptable values (``""`` in the list means the argument may be left out).
* ``chitchat``: any reply without a tool call.
"""

from __future__ import annotations

import re
import string
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from benchmarks.llm import LLMResponse, ToolCall
    from benchmarks.suites.base import Sample


@dataclass(frozen=True)
class Score:
    """The marks for one reply. ``f1`` and ``function_correct`` are ``None`` where unused."""

    correct: bool
    f1: float | None = None
    function_correct: bool | None = None


def prompt_text(messages: Sequence[Mapping[str, Any]]) -> str:
    """All string contents of the messages, one per line."""
    return "\n".join(m["content"] for m in messages if isinstance(m.get("content"), str))


def tool_name(tool: Mapping[str, Any]) -> str:
    """The function name of an OpenAI tool dict or a bare function dict."""
    function = tool.get("function", tool)
    return str(function.get("name", "")) if isinstance(function, Mapping) else ""


def evidence_included(
    sample: Sample, messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]]
) -> bool:
    """True if every evidence string is in the prompt and every evidence tool is offered."""
    text = prompt_text(messages)
    names = {tool_name(t) for t in tools}
    return all(e in text for e in sample.evidence_text) and all(
        n in names for n in sample.evidence_tools
    )


_ARTICLES = re.compile(r"\b(a|an|the)\b")
_PUNCTUATION = frozenset(string.punctuation)


def normalize_answer(text: str) -> str:
    """Lowercase, drop punctuation and the articles a/an/the, squeeze whitespace.

    Example:
        >>> normalize_answer("  The Eiffel-Tower! ")
        'eiffeltower'
    """
    text = "".join(ch for ch in text.lower() if ch not in _PUNCTUATION)
    return " ".join(_ARTICLES.sub(" ", text).split())


def exact_match(prediction: str, gold: str) -> bool:
    return normalize_answer(prediction) == normalize_answer(gold)


def f1_score(prediction: str, gold: str) -> float:
    """Word-overlap F1 between the normalized texts (HotpotQA's official definition).

    Example:
        >>> round(f1_score("Paris, France", "Paris"), 2)
        0.67
        >>> f1_score("yes", "no")
        0.0
    """
    pred, true = normalize_answer(prediction), normalize_answer(gold)
    # As in the official script, yes/no/noanswer only count as an exact match.
    if {pred, true} & {"yes", "no", "noanswer"} and pred != true:
        return 0.0
    pred_words, true_words = pred.split(), true.split()
    common = sum((Counter(pred_words) & Counter(true_words)).values())
    if common == 0:
        return 0.0
    precision, recall = common / len(pred_words), common / len(true_words)
    return 2 * precision * recall / (precision + recall)


def contains_answer(reply: str, gold: str) -> bool:
    """True if the normalized answer appears as whole words in the normalized reply."""
    needle = normalize_answer(gold)
    return bool(needle) and f" {needle} " in f" {normalize_answer(reply)} "


_BFCL_STRIP = re.compile(r"[ ,./\-_*^]")


def _standardize(value: str) -> str:
    """BFCL's string comparison: no spaces or ``,./-_*^``, lowercase, ' as "."""
    return _BFCL_STRIP.sub("", value).lower().replace("'", '"')


_MISSING = object()


def values_match(value: Any, acceptable: Any) -> bool:
    """Compare one argument value with one acceptable value, as BFCL does (simplified).

    Example:
        >>> values_match(5, 5.0), values_match("New York", "new york"), values_match(True, 1)
        (True, True, False)
    """
    if isinstance(acceptable, bool) or isinstance(value, bool):
        return type(value) is type(acceptable) and value == acceptable
    if isinstance(acceptable, int | float) and isinstance(value, int | float):
        return float(value) == float(acceptable)
    if isinstance(acceptable, str) and isinstance(value, str):
        return _standardize(value) == _standardize(acceptable)
    if isinstance(acceptable, list) and isinstance(value, list | tuple):
        return len(acceptable) == len(value) and all(map(values_match, value, acceptable))
    if isinstance(acceptable, dict) and isinstance(value, dict):
        return set(value) <= set(acceptable) and all(
            arg_matches(value.get(k, _MISSING), options) for k, options in acceptable.items()
        )
    return value == acceptable


def arg_matches(value: Any, options: Any) -> bool:
    """``options`` is a list of acceptable values; ``""`` among them allows leaving it out."""
    choices = options if isinstance(options, list) else [options]
    if value is _MISSING:
        return "" in choices
    return any(values_match(value, c) for c in choices if c != "")


def check_tool_call(call: ToolCall | None, gold: Mapping[str, Any]) -> tuple[bool, bool]:
    """(right function, right function and arguments) for the reply's first tool call."""
    if call is None or call.name != gold["name"]:
        return False, False
    if call.arguments is None:
        return True, False
    expected: Mapping[str, Any] = gold["arguments"]
    if set(call.arguments) - set(expected):
        return True, False  # an argument the function does not take
    args_ok = all(arg_matches(call.arguments.get(k, _MISSING), v) for k, v in expected.items())
    return True, args_ok


def score(sample: Sample, response: LLMResponse) -> Score:
    """Mark one reply according to the sample's task."""
    if sample.task == "tool_call":
        call = response.tool_calls[0] if response.tool_calls else None
        function_ok, all_ok = check_tool_call(call, sample.gold)
        return Score(correct=all_ok, function_correct=function_ok)
    if sample.task == "chitchat":
        return Score(correct=not response.tool_calls and bool(response.text.strip()))
    answer = str(sample.gold["answer"])
    if sample.task == "qa":
        return Score(correct=exact_match(response.text, answer), f1=f1_score(response.text, answer))
    return Score(correct=contains_answer(response.text, answer))
