"""Context-window check and the recount/repair loop (PLAN §5.16)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from contextanvil import Assembler, AssemblerConfig, Budget, ConfigError, Item, Section, VariantKind
from contextanvil.config import context_window, verified_context_window
from contextanvil.scorers import CompositeScorer
from contextanvil.tokenizers import HeuristicTokenizer


@pytest.mark.parametrize(
    ("model", "window"),
    [
        ("gpt-4", 8_192),
        ("openai/gpt-4o-mini-2024-07-18", 128_000),
        ("GPT-4o", 128_000),
        ("claude-opus-5-5", 1_000_000),
        ("anthropic/claude-haiku-4-5-20251001", 200_000),
        ("claude-haiku-4-5@20251001", 200_000),
        ("gpt-4-32k", None),
        ("gpt-4-1106-preview", None),
        ("gpt-5-chat-latest", None),
        ("gpt-4o-my-finetune", None),
        ("claude-opus-9", None),
        ("azure/gpt-4", None),
        ("my-model", None),
    ],
)
def test_verified_window(model: str, window: int | None) -> None:
    assert verified_context_window(model) == window


@pytest.mark.parametrize(
    ("model", "window"),
    [
        ("gpt-4-32k", 32_768),
        ("gpt-4-1106-preview", 128_000),
        ("gpt-4-0125-preview", 128_000),
        ("gpt-4.5-preview", 128_000),
        ("o1-mini", 128_000),
        ("gpt-5-chat-latest", 128_000),
        ("gpt-5.4", 1_050_000),
        ("claude-opus-5-5", 1_000_000),
    ],
)
def test_windows_the_m2_prefix_table_got_wrong(model: str, window: int) -> None:
    assert context_window(model) == window


def test_budget_larger_than_a_verified_window_is_rejected() -> None:
    Assembler("gpt-4", Budget(total=8_192))
    with pytest.raises(ConfigError, match="8,192"):
        Assembler("gpt-4", Budget(total=8_193))
    with pytest.raises(ConfigError, match="context window"):
        Assembler.from_config({"model": "gpt-4o", "budget": {"total": 200_000}})


def test_unverified_model_only_warns() -> None:
    result = Assembler("gpt-4-32k", Budget(total=1_000_000)).build(query="q")
    assert any("not verified" in w for w in result.report.warnings)
    verified = Assembler("gpt-4o", Budget(total=1000)).build(query="q")
    assert verified.report.warnings == []


@pytest.mark.parametrize("reserve", [100, 101])
def test_reserve_must_be_less_than_total(reserve: int) -> None:
    with pytest.raises(ConfigError, match="reserve_output"):
        AssemblerConfig.from_dict({"budget": {"total": 100, "reserve_output": reserve}})
    with pytest.raises(ValidationError, match="reserve_output"):
        Budget(total=100, reserve_output=reserve)


class DriftingTokenizer(HeuristicTokenizer):
    """Counts each document 10 tokens too low when costed alone (with its separator)."""

    @property
    def name(self) -> str:
        return "drifting"

    def count_text(self, text: str) -> int:
        tokens = super().count_text(text)
        alone = text.startswith("<document") and text.endswith("\n\n")
        return max(tokens - 10, 1) if alone else tokens


class ByIdScorer:
    def __init__(self, scores: dict[str, float]) -> None:
        self.scores = scores

    def score(self, query: str, items: object) -> dict[str, float]:
        return self.scores


def test_repair_drops_the_lowest_value_per_token() -> None:
    """The big document has the higher score, but is worth less per token."""
    docs = [
        Item(id="big", section=Section.DOCS, content="word " * 80),
        Item(id="small", section=Section.DOCS, content="word " * 12),
    ]
    scorer = CompositeScorer({Section.DOCS: [(ByIdScorer({"big": 0.9, "small": 0.6}), 1.0)]})
    config = AssemblerConfig.from_dict({"compression": {"enabled": False}})

    def build(total: int) -> dict[str, tuple[VariantKind, str]]:
        asm = Assembler(
            "x", Budget(total=total), config, tokenizer=DriftingTokenizer(), scorer=scorer
        )
        result = asm.build(query="q", docs=docs)
        assert result.total_tokens <= total
        repaired = "dropped after exact recount" in [d.reason for d in result.report.decisions]
        assert repaired == any("Exact recount" in w for w in result.report.warnings)
        return {d.item_id: (d.decision, d.reason) for d in result.report.decisions}

    everything = Assembler(
        "x", Budget(total=5000), config, tokenizer=DriftingTokenizer(), scorer=scorer
    ).build(query="q", docs=docs)
    decisions = build(everything.total_tokens - 1)
    assert decisions["big"] == (VariantKind.DROPPED, "dropped after exact recount")
    assert decisions["small"][0] is VariantKind.FULL
