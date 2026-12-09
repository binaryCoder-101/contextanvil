"""AssemblerConfig (Pydantic), YAML loading and model presets.

Milestone 1 covers budget, history, ordering, doc template and timeout settings. Scorer and
compressor settings are added with those components in later milestones.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal, Self, cast

import yaml  # pyright: ignore[reportMissingModuleSource]
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from contextanvil.budget import Budget
from contextanvil.errors import ConfigError
from contextanvil.types import canonical_json

DEFAULT_DOC_TEMPLATE = '<document id="{id}">\n{text}\n</document>'

# Context window sizes (input + output tokens). Longest matching prefix wins.
MODEL_CONTEXT_WINDOWS: dict[str, int] = {
    "gpt-3.5-turbo": 16_385,
    "gpt-4": 8_192,
    "gpt-4-turbo": 128_000,
    "gpt-4o": 128_000,
    "gpt-4o-mini": 128_000,
    "gpt-4.1": 1_047_576,
    "gpt-5": 400_000,
    "o1": 200_000,
    "o3": 200_000,
    "o4-mini": 200_000,
    "claude": 200_000,
}
DEFAULT_RESERVE_OUTPUT = 4_096


def context_window(model: str) -> int | None:
    """Return the known context window for ``model``, ignoring provider prefixes.

    Example:
        >>> context_window("openai/gpt-4o-mini-2024-07-18")
        128000
    """
    base = model.rsplit("/", 1)[-1].lower()
    matches = [prefix for prefix in MODEL_CONTEXT_WINDOWS if base.startswith(prefix)]
    if not matches:
        return None
    return MODEL_CONTEXT_WINDOWS[max(matches, key=len)]


def preset_budget(model: str) -> Budget | None:
    """Return a default :class:`Budget` for a known model, or ``None`` if unknown.

    The whole context window is the total; ``reserve_output`` is 4096 tokens, or an eighth
    of the window for small models.

    Example:
        >>> preset_budget("gpt-4").reserve_output
        1024
    """
    window = context_window(model)
    if window is None:
        return None
    return Budget(total=window, reserve_output=min(DEFAULT_RESERVE_OUTPUT, window // 8))


class HistoryConfig(BaseModel):
    """Settings for chat-history handling."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    keep_recent_turns: int = Field(default=4, ge=0)
    """The last N turns are high-priority items."""
    recent_min_score: float = Field(default=0.9, ge=0.0, le=1.0)
    """Score floor applied to messages in the recent turns."""


class ScoringConfig(BaseModel):
    """Settings for the heuristic scorers."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    half_life_turns: float = Field(default=6.0, gt=0)
    """Recency score halves every this many turns."""
    history_recency_weight: float = Field(default=0.6, ge=0)
    history_similarity_weight: float = Field(default=0.4, ge=0)
    tools_always_include: tuple[str, ...] = ()
    """Tool names that always get score 1.0."""

    @model_validator(mode="after")
    def _check_weights(self) -> Self:
        if self.history_recency_weight + self.history_similarity_weight <= 0:
            raise ValueError("history weights must not both be zero")
        return self


class CompressionConfig(BaseModel):
    """Settings for the compressors. Utility factors are estimates the benchmarks can tune."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled: bool = True
    truncate_ratios: tuple[float, ...] = (0.5, 0.25)
    """Fractions of a document's length to keep (head and tail)."""
    truncate_utility_factors: tuple[float, ...] = (0.6, 0.35)
    truncate_min_tokens: int = Field(default=40, ge=0)
    """Documents shorter than this are never truncated."""
    minify_utility_factor: float = Field(default=0.85, ge=0.0, le=1.0)
    minify_max_enum: int = Field(default=10, ge=0)
    """Enums with more values than this are removed from minified tool schemas."""

    @model_validator(mode="after")
    def _check_truncation(self) -> Self:
        if len(self.truncate_ratios) != len(self.truncate_utility_factors):
            raise ValueError("truncate_ratios and truncate_utility_factors must have equal length")
        if any(not 0 < r < 1 for r in self.truncate_ratios):
            raise ValueError("truncate_ratios must be between 0 and 1 (exclusive)")
        if any(not 0 <= u <= 1 for u in self.truncate_utility_factors):
            raise ValueError("truncate_utility_factors must be between 0 and 1")
        return self


class AssemblerConfig(BaseModel):
    """All settings for an :class:`Assembler`. Unknown keys are rejected.

    Example:
        >>> cfg = AssemblerConfig.from_dict({"budget": {"total": 8000, "reserve_output": 1000}})
        >>> cfg.budget.available
        7000
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    model: str | None = None
    budget: Budget | None = None
    history: HistoryConfig = Field(default_factory=HistoryConfig)
    scoring: ScoringConfig = Field(default_factory=ScoringConfig)
    compression: CompressionConfig = Field(default_factory=CompressionConfig)
    ordering: Literal["cache_friendly", "relevance"] = "cache_friendly"
    doc_template: str = DEFAULT_DOC_TEMPLATE
    """Template for one document. ``{id}`` and ``{text}`` are replaced."""
    docs_role: Literal["system", "user"] = "user"
    """Role of the single message that carries all selected documents."""
    scorer_timeout_s: float = Field(default=2.0, gt=0)

    @field_validator("doc_template")
    @classmethod
    def _check_template(cls, value: str) -> str:
        if "{text}" not in value:
            raise ValueError("doc_template must contain {text}")
        return value

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> AssemblerConfig:
        """Build a config from a plain dict. Raises :class:`ConfigError` if invalid."""
        try:
            return cls.model_validate(dict(data))
        except ValidationError as exc:
            raise ConfigError(f"invalid contextanvil config:\n{exc}") from exc

    @classmethod
    def from_yaml(cls, path: str | Path) -> AssemblerConfig:
        """Load a config from a YAML file. Raises :class:`ConfigError` if invalid."""
        try:
            raw: object = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise ConfigError(f"cannot read config file {path}: {exc}") from exc
        if raw is None:
            raw = {}
        if not isinstance(raw, dict):
            raise ConfigError(f"config file {path} must contain a mapping at the top level")
        return cls.from_dict(cast(dict[str, Any], raw))

    def config_hash(self) -> str:
        """Stable 16-hex-digit hash of the resolved config, recorded in reports."""
        payload = canonical_json(self.model_dump(mode="json"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
