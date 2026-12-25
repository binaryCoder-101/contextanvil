"""Estimate what a run will cost before any paid call is made (PLAN §7.1).

The estimate covers only calls that are not cached yet. Prompt tokens are contextanvil's own
counts, so for models it has no exact tokenizer for they are approximate. Output is unknown
before the call, so the estimate is a range: from no output tokens to ``max_tokens`` per call.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Prices:
    """US dollars per token."""

    input: float
    output: float


def lookup_prices(model: str) -> Prices | None:
    """The model's prices from LiteLLM's price list, or ``None`` if it is not listed."""
    try:
        litellm: Any = importlib.import_module("litellm")
        info: Any = litellm.get_model_info(model)
        return Prices(float(info["input_cost_per_token"]), float(info["output_cost_per_token"]))
    except Exception:  # not installed, unknown model, or missing price fields
        return None


@dataclass(frozen=True)
class PlannedSummaries:
    """The summary calls a run needs while it builds prompts (``contextanvil-summary``)."""

    calls: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    """The most tokens the summaries can have."""


@dataclass(frozen=True)
class Estimate:
    """The planned calls and their cost range in US dollars (``None`` if prices are unknown)."""

    calls: int
    cached_calls: int
    prompt_tokens: int
    max_tokens: int
    prices: Prices | None
    repeated_calls: int = 0
    """Calls whose request is the same as an earlier call in this run: they reuse its reply."""
    summaries: PlannedSummaries = PlannedSummaries()

    @property
    def new_calls(self) -> int:
        return self.calls - self.cached_calls - self.repeated_calls

    @property
    def low_usd(self) -> float | None:
        if self.prices is None:
            return None
        return (self.prompt_tokens + self.summaries.prompt_tokens) * self.prices.input

    @property
    def high_usd(self) -> float | None:
        low = self.low_usd
        if self.prices is None or low is None:
            return None
        output = self.new_calls * self.max_tokens + self.summaries.output_tokens
        return low + output * self.prices.output

    @property
    def paid_calls(self) -> int:
        """Every call that will cost money, summaries included."""
        return self.new_calls + self.summaries.calls

    def describe(self, model: str) -> str:
        """A short summary for the terminal.

        Example:
            >>> print(Estimate(10, 4, 6000, 100, Prices(1e-6, 2e-6), 1).describe("m"))
            Model: m
            Calls: 10 planned, 4 already cached, 1 repeat a request of this run, 5 new
            New prompt tokens: 6,000 (contextanvil's count; the API's may differ slightly)
            Estimated cost: $0.0060 to $0.0070 (no output to 100 output tokens per call)
        """
        lines = [
            f"Model: {model}",
            f"Calls: {self.calls:,} planned, {self.cached_calls:,} already cached, "
            f"{self.repeated_calls:,} repeat a request of this run, {self.new_calls:,} new",
            f"New prompt tokens: {self.prompt_tokens:,} (contextanvil's count; the API's may "
            "differ slightly)",
        ]
        if self.summaries.calls:
            lines.append(
                f"Summaries: {self.summaries.calls:,} more new calls, "
                f"{self.summaries.prompt_tokens:,} prompt tokens"
            )
        if self.low_usd is None or self.high_usd is None:
            lines.append("Estimated cost: unknown (the model is not in LiteLLM's price list)")
        else:
            lines.append(
                f"Estimated cost: ${self.low_usd:.4f} to ${self.high_usd:.4f} "
                f"(no output to {self.max_tokens} output tokens per call)"
            )
        return "\n".join(lines)
