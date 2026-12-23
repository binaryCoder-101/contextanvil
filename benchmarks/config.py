"""Benchmark run settings, loaded from a YAML file in ``benchmarks/configs/``."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

SuiteName = Literal["tool_selection", "doc_qa", "long_conversation", "mixed_intent"]

SMOKE_MAX_SAMPLES = 20
"""``--smoke`` keeps at most this many samples per suite (PLAN M3)."""
SMOKE_MAX_BUDGETS = 2
"""``--smoke`` keeps at most this many budgets (the first ones listed)."""


class SuiteConfig(BaseModel):
    """One suite in a run.

    ``questions`` is the number of base questions. Each is turned into one sample per entry in
    ``sizes``: tool catalog sizes, candidate document counts, or conversation lengths in turns.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: SuiteName
    questions: int = Field(gt=0)
    sizes: tuple[int, ...] = ()
    source: Literal["bundled", "hub"] = "bundled"
    """``doc_qa`` only: the committed sample file, or the full split from Hugging Face."""


class BenchConfig(BaseModel):
    """Everything one run needs. See ``benchmarks/README.md`` for each field."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    suites: tuple[SuiteConfig, ...] = Field(min_length=1)
    budgets: tuple[int, ...] = Field(min_length=1)
    strategies: tuple[str, ...] = Field(min_length=1)
    answer_model: str
    seed: int = 0
    max_tokens: int = Field(default=256, gt=0)
    temperature: float | None = 0.0
    """``None`` sends no temperature, for models that reject the parameter."""
    concurrency: int = Field(default=4, ge=1)
    router_encoder: Literal["sentence-transformers", "hashing"] = "sentence-transformers"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    router_min_confidence: float = Field(default=0.6, ge=0.0, le=1.0)
    """Below this confidence the routed strategy uses the default profile (library default)."""
    cache_dir: str = "benchmarks/.llm_cache"
    output_dir: str = "benchmarks/results"

    @model_validator(mode="after")
    def _check(self) -> BenchConfig:
        if any(b <= 0 for b in self.budgets):
            raise ValueError("budgets must be positive")
        names = [s.name for s in self.suites]
        if len(set(names)) != len(names):
            raise ValueError(f"each suite may appear once, got {names}")
        return self

    @property
    def assembler_model(self) -> str:
        """The model name contextanvil uses for its tokenizer: the provider prefix removed.

        Example:
            >>> BenchConfig(suites=[SuiteConfig(name="doc_qa", questions=1)], budgets=[100],
            ...             strategies=["full"], answer_model="openai/gpt-4o-mini").assembler_model
            'gpt-4o-mini'
        """
        return self.answer_model.split("/")[-1]

    def smoked(self) -> BenchConfig:
        """The ``--smoke`` version: at most two budgets. Samples are capped by the runner."""
        return self.model_copy(update={"budgets": self.budgets[:SMOKE_MAX_BUDGETS]})

    @classmethod
    def from_yaml(cls, path: str | Path) -> BenchConfig:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        return cls.model_validate(data)
