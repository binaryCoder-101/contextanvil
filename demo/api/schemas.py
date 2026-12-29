"""Everything that enters or leaves the demo API, as Pydantic models.

The same models check the scenario files and a visitor's own input, so both follow the same
rules. Limits on the number of items are part of the models and therefore of ``openapi.json``;
the limit on tokens needs a tokenizer and is checked in ``guards.py``.
"""

from __future__ import annotations

from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from contextanvil.report import ItemDecision, Report

MAX_HISTORY = 200
MAX_DOCS = 200
MAX_TOOLS = 300
MIN_BUDGET = 100
MAX_BUDGET = 100_000

StrategyName = Literal["full", "truncate", "topk", "contextanvil"]


class _Strict(BaseModel):
    """Unknown fields are an error, so a typing mistake is not silently ignored."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Message(_Strict):
    """One chat message. Text only: images would cost an amount nobody can check in advance."""

    role: Literal["user", "assistant"]
    content: str


class Doc(_Strict):
    id: str = Field(min_length=1, max_length=200)
    text: str


class ToolFunction(_Strict):
    name: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    description: str = ""
    parameters: dict[str, Any] = Field(default_factory=dict)
    """A JSON Schema."""


class Tool(_Strict):
    """A tool in OpenAI's format."""

    type: Literal["function"] = "function"
    function: ToolFunction


class PromptInput(_Strict):
    """Everything an app could put into one prompt."""

    system: str = ""
    history: list[Message] = Field(default_factory=list[Message], max_length=MAX_HISTORY)
    docs: list[Doc] = Field(default_factory=list[Doc], max_length=MAX_DOCS)
    tools: list[Tool] = Field(default_factory=list[Tool], max_length=MAX_TOOLS)
    query: str = Field(min_length=1)

    def tool_dicts(self) -> list[dict[str, Any]]:
        return [t.model_dump() for t in self.tools]


class ExpectedCall(_Strict):
    """The right answer is a tool call.

    ``arguments`` lists the acceptable values of each parameter; ``""`` among them means that
    the parameter may be left out (the format of the BFCL benchmark).
    """

    tool_name: str
    arguments: dict[str, list[Any]]


class Scenario(PromptInput):
    """A ready-made example, loaded from ``scenarios/<id>.yaml``."""

    id: str = Field(pattern=r"^[a-z0-9-]+$")
    title: str
    description: str
    expected: str | ExpectedCall
    evidence: list[str] = Field(default_factory=list[str])
    """Texts that must be in the prompt, word for word, for the answer to be possible."""
    history_summary: str | None = None
    """A summary of the old messages, written in advance, so that trying the switch is free."""
    source: str
    """Where the content comes from, and its license."""

    @model_validator(mode="after")
    def _check_answer(self) -> Self:
        """The answer has to be possible: its tool and its evidence must exist."""
        if isinstance(self.expected, ExpectedCall):
            by_name = {t.function.name: t.function for t in self.tools}
            tool = by_name.get(self.expected.tool_name)
            if tool is None:
                raise ValueError(f"expected tool {self.expected.tool_name!r} is not in 'tools'")
            unknown = set(self.expected.arguments) - set(tool.parameters.get("properties", {}))
            if unknown:
                raise ValueError(f"expected arguments {sorted(unknown)} are not parameters")
        texts = [m.content for m in self.history] + [d.text for d in self.docs]
        for wanted in self.evidence:
            if not any(wanted in text for text in texts):
                raise ValueError(f"evidence {wanted!r} is in no message and no document")
        return self


class Counts(BaseModel):
    history: int
    docs: int
    tools: int


class ScenarioSummary(BaseModel):
    id: str
    title: str
    description: str
    counts: Counts
    tokens_full: int
    """Prompt tokens if everything is sent."""


class Toggles(_Strict):
    """The switches of the playground. The defaults are the library's own defaults."""

    reranker: bool = False
    """Rank documents with a small neural model instead of BM25 word matching."""
    tool_retrieval: bool = True
    """Rank tools by how well they match the question. Off: all tools count the same."""
    compression: bool = True
    """Allow shortened documents and tools. Off: also switches ``history_summary`` off."""
    history_summary: bool = False
    """Allow one summary in place of all old messages."""
    ordering: Literal["cache_friendly", "relevance"] = "cache_friendly"


class LiveRequest(_Strict):
    """A visitor's own input. ``budget`` is the most tokens the prompt may have."""

    custom: PromptInput
    budget: int = Field(ge=MIN_BUDGET, le=MAX_BUDGET)
    toggles: Toggles = Toggles()


class AssembleRequest(_Strict):
    """Either ``scenario_id`` or ``custom``. ``budget`` is the most tokens the prompt may have."""

    scenario_id: str | None = None
    custom: PromptInput | None = None
    budget: int = Field(ge=MIN_BUDGET, le=MAX_BUDGET)
    toggles: Toggles = Toggles()

    @model_validator(mode="after")
    def _one_input(self) -> Self:
        if (self.scenario_id is None) == (self.custom is None):
            raise ValueError("send either 'scenario_id' or 'custom'")
        return self


class SweepRequest(_Strict):
    """Either ``scenario_id`` or ``custom``, to be built for every position of the slider."""

    scenario_id: str | None = None
    custom: PromptInput | None = None
    toggles: Toggles = Toggles()

    @model_validator(mode="after")
    def _one_input(self) -> Self:
        if (self.scenario_id is None) == (self.custom is None):
            raise ValueError("send either 'scenario_id' or 'custom'")
        # For a scenario the results of both are kept. Here a model would run for each budget.
        if self.custom and (self.toggles.reranker or self.toggles.history_summary):
            raise ValueError("with 'custom', 'reranker' and 'history_summary' must be off")
        return self


class PromptMessage(BaseModel):
    role: str
    content: str


class AssembleResponse(BaseModel):
    report: Report
    messages: list[PromptMessage]
    tools: list[Tool]


class Build(BaseModel):
    """What one budget led to. ``report.budget_available`` is that budget."""

    report: Report
    """Its ``decisions`` are empty; they are in the list next to it."""
    decisions: list[int]
    """The decision for each item, as its place in :attr:`SweepResponse.decisions`."""


class SweepResponse(BaseModel):
    decisions: list[ItemDecision]
    """Every different decision, once."""
    builds: list[Build]
    """From the smallest budget to the largest, without those that are too small."""


class Answer(BaseModel):
    """A stored answer. ``budget_step`` is the budget it was computed for."""

    answer: str
    correct: bool
    prompt_tokens: int
    cost_usd: float | None
    latency_ms: float | None
    budget_step: int
    model: str
    placeholder: bool
    """True if no real model was asked: the answer only shows where a real one will appear."""


class StoredAnswer(Answer):
    strategy: StrategyName


class LiveEvent(BaseModel):
    """One event of the live stream: a piece of text, the end of an answer, or a problem."""

    strategy: StrategyName
    delta: str | None = None
    done: bool | None = None
    prompt_tokens: int | None = None
    cost_usd: float | None = None
    latency_ms: float | None = None
    error: str | None = None


class Health(BaseModel):
    status: Literal["ok"]
    version: str
    models_loaded: bool
    """False if the reranker could not be loaded; its switch then falls back to BM25."""


class Problem(BaseModel):
    """The body of every error response."""

    detail: str
