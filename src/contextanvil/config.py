"""AssemblerConfig (Pydantic), YAML loading and the model context-window registry."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal, Self, cast

import yaml  # pyright: ignore[reportMissingModuleSource]
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from contextanvil.budget import Budget, SectionLimit
from contextanvil.errors import ConfigError
from contextanvil.types import Section, canonical_json

DEFAULT_DOC_TEMPLATE = '<document id="{id}">\n{text}\n</document>'

# Context windows (input + output tokens) read from the providers' own model pages on
# 2026-12-17 (developers.openai.com/api/docs/models, platform.claude.com/docs). Only these
# are trusted enough to reject a budget.
VERIFIED_CONTEXT_WINDOWS: dict[str, int] = {
    "gpt-3.5-turbo": 16_385,
    "gpt-4": 8_192,
    "gpt-4-0613": 8_192,
    "gpt-4-0125-preview": 128_000,
    "gpt-4-turbo": 128_000,
    "gpt-4-turbo-preview": 128_000,
    "gpt-4o": 128_000,
    "gpt-4o-mini": 128_000,
    "gpt-4.1": 1_047_576,
    "gpt-4.1-mini": 1_047_576,
    "gpt-4.1-nano": 1_047_576,
    "gpt-4.5-preview": 128_000,
    "gpt-5": 400_000,
    "gpt-5-mini": 400_000,
    "gpt-5-nano": 400_000,
    "gpt-5-pro": 400_000,
    "gpt-5-codex": 400_000,
    "gpt-5.1": 400_000,
    "gpt-5.1-codex": 400_000,
    "gpt-5.1-codex-mini": 400_000,
    "gpt-5.2": 400_000,
    "gpt-5.2-pro": 400_000,
    "gpt-5.2-codex": 400_000,
    "gpt-5.3-codex": 400_000,
    "gpt-5.4": 1_050_000,
    "gpt-5.4-pro": 1_050_000,
    "gpt-5.4-mini": 400_000,
    "gpt-5.4-nano": 400_000,
    "gpt-5.5": 1_050_000,
    "gpt-5.5-pro": 1_050_000,
    "gpt-5.6": 1_050_000,
    "gpt-5.6-sol": 1_050_000,
    "gpt-5.6-terra": 1_050_000,
    "gpt-5.6-luna": 1_050_000,
    "gpt-5.6-cyber": 400_000,
    "gpt-6-sol": 1_050_000,
    "gpt-6-luna": 1_050_000,
    "gpt-6-astra": 1_050_000,
    "gpt-6-cyber": 1_050_000,
    "gpt-6.1-sol": 1_050_000,
    "gpt-6.1-terra": 1_050_000,
    "gpt-6.2-sol": 1_050_000,
    "gpt-6.2-astra": 1_050_000,
    "gpt-6.3-astra": 1_050_000,
    "o1": 200_000,
    "o1-mini": 128_000,
    "o1-preview": 128_000,
    "o1-pro": 200_000,
    "o3": 200_000,
    "o3-mini": 200_000,
    "o3-pro": 200_000,
    "o4-mini": 200_000,
    "claude-fable-5": 1_000_000,
    "claude-fable-5-1": 1_000_000,
    "claude-fable-5-2": 1_000_000,
    "claude-mythos-5": 1_000_000,
    "claude-mythos-5-1": 1_000_000,
    "claude-mythos-5-2": 1_000_000,
    "claude-opus-4-5": 200_000,
    "claude-opus-4-6": 1_000_000,
    "claude-opus-4-7": 1_000_000,
    "claude-opus-4-8": 1_000_000,
    "claude-opus-5": 1_000_000,
    "claude-opus-5-5": 1_000_000,
    "claude-sonnet-4-6": 1_000_000,
    "claude-sonnet-5": 1_000_000,
    "claude-sonnet-5-5": 1_000_000,
    "claude-haiku-4-5": 200_000,
    "claude-haiku-5-5": 1_000_000,
}

# Best guesses for whole families, used only to pick a default budget.
_GUESSED_CONTEXT_WINDOWS: dict[str, int] = {
    "gpt-3.5-turbo-instruct": 4_096,
    "gpt-4-32k": 32_768,
    "gpt-4-1106": 128_000,
    "gpt-4-vision": 128_000,
    "gpt-4.5": 128_000,
    "gpt-5-chat": 128_000,
    "claude": 200_000,
}

# Longest matching prefix wins.
MODEL_CONTEXT_WINDOWS: dict[str, int] = {**_GUESSED_CONTEXT_WINDOWS, **VERIFIED_CONTEXT_WINDOWS}
DEFAULT_RESERVE_OUTPUT = 4_096

# Providers that serve these models under their own names with the documented windows. Behind
# other prefixes ("azure/gpt-4") the name is chosen by the user and may mean another model.
_FIRST_PARTY = frozenset({"", "openai", "anthropic"})
_SNAPSHOT_DATE = re.compile(r"[-@](\d{4}-\d{2}-\d{2}|\d{8})$")


def context_window(model: str) -> int | None:
    """Return the known or estimated context window for ``model``, ignoring provider prefixes.

    Unlisted members of a known family get the window of the longest matching name, which is
    an estimate. See :func:`verified_context_window` for the strict lookup.

    Example:
        >>> context_window("openai/gpt-4o-mini-2024-07-18")
        128000
    """
    base = model.rsplit("/", 1)[-1].lower()
    matches = [prefix for prefix in MODEL_CONTEXT_WINDOWS if base.startswith(prefix)]
    if not matches:
        return None
    return MODEL_CONTEXT_WINDOWS[max(matches, key=len)]


def verified_context_window(model: str) -> int | None:
    """Return the window only if ``model`` is exactly a verified name (or a dated snapshot).

    Example:
        >>> verified_context_window("gpt-4o-2024-08-06")
        128000
        >>> verified_context_window("gpt-4o-my-finetune") is None
        True
    """
    provider, _, base = model.lower().rpartition("/")
    if provider not in _FIRST_PARTY:
        return None
    if base in VERIFIED_CONTEXT_WINDOWS:
        return VERIFIED_CONTEXT_WINDOWS[base]
    return VERIFIED_CONTEXT_WINDOWS.get(_SNAPSHOT_DATE.sub("", base))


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
    """Which scorers to use, and their settings.

    ``lexical`` (BM25) needs no extra and no download. ``embedding`` needs the ``embed`` extra,
    ``reranker`` the ``rerank`` extra. ``auto`` picks the best one that is installed, so its
    output can differ between machines.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    docs: Literal["lexical", "embedding", "reranker", "auto"] = "lexical"
    """Also ranks the optional modules of a modular system prompt."""
    tools: Literal["lexical", "embedding", "auto"] = "lexical"
    history: Literal["lexical", "embedding", "auto"] = "lexical"
    """The similarity part of a message's score; the rest is recency."""
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_floor: float = Field(default=0.4, ge=0.0, lt=1.0)
    """Cosine similarity that counts as "unrelated" (score 0). It depends on the model."""
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    reranker_backend: Literal["auto", "onnx", "torch"] = "auto"
    """``auto``: ONNX Runtime if the model has an ONNX file, else PyTorch."""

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


class SummaryConfig(BaseModel):
    """Settings for summarizing old chat turns with an LLM (extra: ``llm``). Off by default.

    When it is on, a build whose old turns do not all fit makes one LLM call, which costs money
    and sends those turns to the model's provider.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled: bool = False
    model: str | None = None
    """LiteLLM model name, e.g. ``gpt-4o-mini``. The API key comes from the environment."""
    max_tokens: int = Field(default=200, gt=0)
    utility_factor: float = Field(default=0.7, ge=0.0, le=1.0)
    timeout_s: float = Field(default=20.0, gt=0)
    cache_dir: str | None = None
    """Folder for summaries, stored as plain text. Default: the ``cache`` settings, except that
    summaries are kept in ``~/.cache/contextanvil`` even if that is ``memory``: they cost money."""

    @model_validator(mode="after")
    def _check_model(self) -> Self:
        if self.enabled and not self.model:
            raise ValueError("compression.summary needs a 'model' when it is enabled")
        return self


class CompressionConfig(BaseModel):
    """Settings for the compressors. Utility factors are estimates the benchmarks can tune."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled: bool = True
    """``False`` switches off every compressor, the summary included."""
    docs: Literal["truncate", "llmlingua"] = "truncate"
    """``llmlingua`` (extra ``lingua``) removes unimportant words instead of the middle."""
    truncate_ratios: tuple[float, ...] = (0.5, 0.25)
    """Fractions of a document's length to keep (head and tail)."""
    truncate_utility_factors: tuple[float, ...] = (0.6, 0.35)
    truncate_min_tokens: int = Field(default=40, ge=0)
    """Documents shorter than this are never truncated."""
    minify_utility_factor: float = Field(default=0.85, ge=0.0, le=1.0)
    minify_max_enum: int = Field(default=10, ge=0)
    """Enums with more values than this are removed from minified tool schemas."""
    lingua_model: str = "microsoft/llmlingua-2-bert-base-multilingual-cased-meetingbank"
    lingua_rates: tuple[float, ...] = (0.5, 0.33)
    """Fractions of a document's words to keep."""
    lingua_utility_factors: tuple[float, ...] = (0.8, 0.6)
    lingua_timeout_s: float = Field(default=10.0, gt=0)
    """Time limit for all documents of one build; after it they are truncated instead."""
    summary: SummaryConfig = Field(default_factory=SummaryConfig)

    @model_validator(mode="after")
    def _check_ratios(self) -> Self:
        for ratios_name, factors_name in (
            ("truncate_ratios", "truncate_utility_factors"),
            ("lingua_rates", "lingua_utility_factors"),
        ):
            ratios: tuple[float, ...] = getattr(self, ratios_name)
            factors: tuple[float, ...] = getattr(self, factors_name)
            if len(ratios) != len(factors):
                raise ValueError(f"{ratios_name} and {factors_name} must have equal length")
            if any(not 0 < r < 1 for r in ratios):
                raise ValueError(f"{ratios_name} must be between 0 and 1 (exclusive)")
            if any(not 0 <= u <= 1 for u in factors):
                raise ValueError(f"{factors_name} must be between 0 and 1")
        return self


class CacheConfig(BaseModel):
    """Where slow results are kept: embeddings, compressed documents and summaries.

    ``memory`` lasts until the program ends. ``disk`` (extra ``llm``) and ``redis`` (needs the
    ``redis`` package) also help after a restart, and store texts from your prompts unencrypted.
    The cache changes how fast a prompt is built, not the prompt, so it is not part of the
    config hash.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    backend: Literal["memory", "disk", "redis"] = "memory"
    dir: str | None = None
    """Folder for ``disk``; default ``~/.cache/contextanvil``."""
    redis_url_env: str = "REDIS_URL"
    """*Name* of the environment variable with the server's address, which may hold a password."""
    redis_ttl_days: float = Field(default=30.0, gt=0)
    """Entries on the server expire after this many days."""


class SystemConfig(BaseModel):
    """Settings for a modular system prompt (``system=[...]`` with strings or dicts)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    separator: str = "\n\n"
    """Text placed between modules in the single system message."""
    module_headers: bool = False
    """Render ``## <id>`` above each module that was given an explicit id."""
    priority_weight: float = Field(default=0.5, ge=0.0, le=1.0)
    """``w`` in an optional module's score: ``priority * w + relevance * (1 - w)``."""


DEFAULT_PROFILE = "default"
"""The routing profile without overrides. It always exists and cannot be redefined."""


class ProfileConfig(BaseModel):
    """What a routing profile changes for one request. It can only narrow the context."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    sections_enabled: dict[Section, bool] = Field(default_factory=dict[Section, bool])
    """Sections set to ``False`` are left out, except for their pinned items."""
    section_limits: dict[Section, SectionLimit] = Field(default_factory=dict[Section, SectionLimit])
    budget_scale: float = Field(default=1.0, gt=0.0, le=1.0)
    model_hint: str | None = None
    """Advice for the caller (e.g. ``"small"``). The library never calls a model itself."""
    description: str = ""
    """What this profile is for, in plain words. Used by the zero-shot router."""


class RuleConfig(BaseModel):
    """One rule of the rule router: any keyword or pattern that matches selects ``profile``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    profile: str
    keywords: tuple[str, ...] = ()
    """Whole words or phrases, matched case-insensitively."""
    patterns: tuple[str, ...] = ()
    """Regular expressions, searched case-insensitively."""

    @model_validator(mode="after")
    def _check_rule(self) -> Self:
        if not self.keywords and not self.patterns:
            raise ValueError("a rule needs at least one keyword or pattern")
        if any(not k.strip() for k in self.keywords):
            raise ValueError("keywords must not be blank")
        for pattern in self.patterns:
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"invalid pattern {pattern!r}: {exc}") from exc
        return self


def _read_examples(path: str) -> dict[str, Any]:
    try:
        raw: object = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"cannot read examples_file {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError(f"examples_file {path} must map profile names to lists of queries")
    return cast(dict[str, Any], raw)


class RoutingConfig(BaseModel):
    """Settings for pre-flight routing. The default, ``noop``, changes nothing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    router: Literal["noop", "rules", "embedding", "zeroshot"] = "noop"
    min_confidence: float = Field(default=0.6, ge=0.0, le=1.0)
    """Decisions below this confidence are replaced by the default profile."""
    timeout_ms: float = Field(default=200.0, gt=0)
    """Time limit for one routing decision. Loading a model is not included."""
    profiles: dict[str, ProfileConfig] = Field(default_factory=dict[str, ProfileConfig])
    rules: tuple[RuleConfig, ...] = ()
    """For ``router: rules``. The first rule that matches wins."""
    examples: dict[str, tuple[str, ...]] = Field(default_factory=dict[str, tuple[str, ...]])
    """For ``router: embedding``: example queries for each profile."""
    examples_file: str | None = None
    """YAML file with more ``examples``, relative to the working directory.

    It is read once and merged into ``examples``; afterwards this field is ``None``, so the
    config hash depends on the examples themselves and not on where the file is."""
    neighbors: int = Field(default=3, ge=1)
    """For ``router: embedding``: how many nearest examples vote."""
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    zeroshot_model: str = "typeform/distilbert-base-uncased-mnli"

    @model_validator(mode="before")
    @classmethod
    def _load_examples_file(cls, data: Any) -> Any:
        if not isinstance(data, Mapping):
            return data
        values = dict(cast(Mapping[str, Any], data))
        path: object = values.get("examples_file")
        if not isinstance(path, str):
            return values
        inline: object = values.get("examples") or {}
        if not isinstance(inline, Mapping):
            return values  # the field's own validation reports this
        merged = dict(cast(Mapping[str, Any], inline))
        for profile, queries in _read_examples(path).items():
            if not isinstance(queries, list):
                raise ValueError(f"examples_file {path}: {profile!r} must be a list of queries")
            merged[profile] = [*merged.get(profile, ()), *cast(list[Any], queries)]
        return {**values, "examples": merged, "examples_file": None}

    @model_validator(mode="after")
    def _check_routing(self) -> Self:
        if DEFAULT_PROFILE in self.profiles:
            raise ValueError("the 'default' profile means 'no overrides' and cannot be redefined")
        known = {DEFAULT_PROFILE, *self.profiles}
        unknown = sorted({*(r.profile for r in self.rules), *self.examples} - known)
        if unknown:
            raise ValueError(f"unknown routing profiles {unknown}; defined: {sorted(known)}")
        if self.router == "rules" and not self.rules:
            raise ValueError("router 'rules' needs at least one entry in 'rules'")
        if self.router == "embedding" and not any(self.examples.values()):
            raise ValueError("router 'embedding' needs 'examples' or 'examples_file'")
        if self.router == "zeroshot" and not self.profiles:
            raise ValueError("router 'zeroshot' needs at least one entry in 'profiles'")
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
    system: SystemConfig = Field(default_factory=SystemConfig)
    routing: RoutingConfig = Field(default_factory=RoutingConfig)
    cache: CacheConfig = Field(default_factory=CacheConfig)
    tracing: bool = False
    """Create OpenTelemetry spans for each build. Needs the extra ``otel``."""
    ordering: Literal["cache_friendly", "relevance"] = "cache_friendly"
    doc_template: str = DEFAULT_DOC_TEMPLATE
    """Template for one document. ``{id}`` and ``{text}`` are replaced."""
    docs_role: Literal["system", "user"] = "user"
    """Role of the single message that carries all selected documents."""
    scorer_timeout_s: float = Field(default=2.0, gt=0)
    """Time limit for each model-based scorer; after it, BM25 is used. Loading is not included."""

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
        """Stable 16-hex-digit hash of the resolved config, recorded in reports.

        ``cache`` and ``tracing`` are left out: they cannot change a prompt.
        """
        payload = canonical_json(self.model_dump(mode="json", exclude={"cache", "tracing"}))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
