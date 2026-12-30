from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import pytest
import tiktoken

from contextanvil import MissingExtraError
from contextanvil.cache import LRUCache
from contextanvil.tokenizers import (
    TOKENS_PER_MESSAGE,
    TOKENS_PER_NAME,
    TOKENS_PER_TOOL,
    CachedTokenizer,
    HeuristicTokenizer,
    Tokenizer,
    get_tokenizer,
    tiktoken_tok,
)
from contextanvil.tokenizers.hf_tok import HFTokenizer
from contextanvil.tokenizers.tiktoken_tok import TiktokenTokenizer, encoding_for_model
from contextanvil.types import canonical_json

# --- model routing -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("model", "encoding"),
    [
        ("gpt-4o", "o200k_base"),
        ("gpt-4o-mini", "o200k_base"),
        ("openai/gpt-4o-mini", "o200k_base"),
        ("azure/gpt-4.1-nano", "o200k_base"),
        ("o3-mini", "o200k_base"),
        ("gpt-5", "o200k_base"),
        ("gpt-4", "cl100k_base"),
        ("gpt-4-turbo", "cl100k_base"),
        ("gpt-3.5-turbo", "cl100k_base"),
        ("GPT-4O", "o200k_base"),
        ("claude-sonnet-4", None),
        ("llama-3", None),
    ],
)
def test_encoding_for_model(model: str, encoding: str | None) -> None:
    assert encoding_for_model(model) == encoding


def test_get_tokenizer_openai() -> None:
    tok = get_tokenizer("gpt-4o-mini")
    assert tok.name == "tiktoken:o200k_base"
    assert tok.exact
    assert tok.warnings == ()
    assert isinstance(tok, Tokenizer)


def test_get_tokenizer_unknown_falls_back_with_warning() -> None:
    tok = get_tokenizer("some-local-model")
    assert tok.name == "heuristic"
    assert not tok.exact
    assert len(tok.warnings) == 1
    assert "some-local-model" in tok.warnings[0]


def test_a_known_model_without_tokenizer_is_not_called_unknown() -> None:
    [warning] = get_tokenizer("claude-haiku-5-5").warnings
    assert warning.startswith("Token counts for 'claude-haiku-5-5' are estimates")
    assert "unknown" not in warning


def test_get_tokenizer_falls_back_when_tiktoken_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(name: str) -> None:
        raise OSError("offline")

    monkeypatch.setattr(tiktoken_tok.tiktoken, "get_encoding", boom)
    tok = get_tokenizer("gpt-4o")
    assert tok.name == "heuristic"
    assert "offline" in tok.warnings[0]


# --- tiktoken counts match tiktoken -----------------------------------------------------


@pytest.mark.parametrize("encoding", ["o200k_base", "cl100k_base"])
def test_text_counts_match_tiktoken(encoding: str, tokenizer_fixtures: dict[str, Any]) -> None:
    enc = tiktoken.get_encoding(encoding)
    tok = TiktokenTokenizer(encoding)
    for text in tokenizer_fixtures["texts"]:
        assert tok.count_text(text) == len(enc.encode_ordinary(text)), text


def test_special_token_text_is_counted_not_rejected() -> None:
    tok = TiktokenTokenizer("o200k_base")
    assert tok.count_text("<|endoftext|>") > 1


def _expected_message_tokens(enc: tiktoken.Encoding, message: Mapping[str, Any]) -> int:
    total = TOKENS_PER_MESSAGE
    for key, value in message.items():
        if value is None:
            continue
        text = value if isinstance(value, str) else canonical_json(value)
        total += len(enc.encode_ordinary(text))
        if key == "name":
            total += TOKENS_PER_NAME
    return total


def test_message_counts(tokenizer_fixtures: dict[str, Any]) -> None:
    enc = tiktoken.get_encoding("o200k_base")
    tok = TiktokenTokenizer("o200k_base")
    for message in tokenizer_fixtures["messages"]:
        assert tok.count_message(message) == _expected_message_tokens(enc, message)


def test_simple_message_matches_openai_cookbook_formula() -> None:
    enc = tiktoken.get_encoding("o200k_base")
    tok = TiktokenTokenizer("o200k_base")
    msg = {"role": "user", "content": "Hello there"}
    assert tok.count_message(msg) == 3 + len(enc.encode("user")) + len(enc.encode("Hello there"))


def test_tool_counts(tokenizer_fixtures: dict[str, Any]) -> None:
    enc = tiktoken.get_encoding("o200k_base")
    tok = TiktokenTokenizer("o200k_base")
    for tool in tokenizer_fixtures["tools"]:
        expected = TOKENS_PER_TOOL + len(enc.encode_ordinary(canonical_json(tool)))
        assert tok.count_tool(tool) == expected


def test_tool_count_ignores_key_order() -> None:
    tok = TiktokenTokenizer("o200k_base")
    a = {"type": "function", "function": {"name": "f", "description": "d"}}
    b = {"function": {"description": "d", "name": "f"}, "type": "function"}
    assert tok.count_tool(a) == tok.count_tool(b)


# --- heuristic ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("chars", "tokens"), [(0, 0), (1, 1), (7, 3), (35, 11), (36, 12), (350, 110)]
)
def test_heuristic_formula(chars: int, tokens: int) -> None:
    # ceil(chars / 3.5 * 1.1)
    assert HeuristicTokenizer().count_text("x" * chars) == tokens


def test_heuristic_overcounts_english_vs_tiktoken(tokenizer_fixtures: dict[str, Any]) -> None:
    enc = tiktoken.get_encoding("o200k_base")
    heuristic = HeuristicTokenizer()
    english = tokenizer_fixtures["texts"][-1]
    assert heuristic.count_text(english) >= len(enc.encode_ordinary(english))


# --- caching -----------------------------------------------------------------------------


class CountingTokenizer(HeuristicTokenizer):
    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    @property
    def name(self) -> str:
        return "counting"

    def count_text(self, text: str) -> int:
        self.calls += 1
        return super().count_text(text)


def test_cached_tokenizer_caches_text_messages_and_tools() -> None:
    inner = CountingTokenizer()
    tok = CachedTokenizer(inner, cache=LRUCache())

    assert tok.count_text("hello") == tok.count_text("hello")
    assert inner.calls == 1

    msg = {"role": "user", "content": "hi"}
    first = tok.count_message(msg)
    calls = inner.calls
    assert tok.count_message({"content": "hi", "role": "user"}) == first
    assert inner.calls == calls

    tool = {"name": "f"}
    tok.count_tool(tool)
    calls = inner.calls
    tok.count_tool(tool)
    assert inner.calls == calls


def test_cache_is_keyed_by_tokenizer_name() -> None:
    cache = LRUCache()
    heuristic = CachedTokenizer(HeuristicTokenizer(), cache=cache)
    exact = CachedTokenizer(TiktokenTokenizer("o200k_base"), cache=cache)
    text = "x" * 100
    assert heuristic.count_text(text) != exact.count_text(text)


def test_cached_tokenizer_passes_through_properties() -> None:
    tok = CachedTokenizer(HeuristicTokenizer(warnings=("w",)))
    assert tok.name == "heuristic"
    assert not tok.exact
    assert tok.warnings == ("w",)


# --- Hugging Face ------------------------------------------------------------------------


@dataclass
class _FakeEncoding:
    ids: list[int]


class _FakeHFBackend:
    def __init__(self) -> None:
        self.special_flags: list[bool] = []

    def encode(
        self,
        sequence: Any,
        pair: Any = None,
        is_pretokenized: bool = False,
        add_special_tokens: bool = True,
    ) -> _FakeEncoding:
        self.special_flags.append(add_special_tokens)
        return _FakeEncoding(ids=list(range(len(str(sequence).split()))))


def test_hf_tokenizer_with_injected_backend() -> None:
    backend = _FakeHFBackend()
    tok = HFTokenizer("org/model", backend=backend)
    assert tok.name == "hf:org/model"
    assert tok.exact
    assert tok.count_text("one two three") == 3
    assert tok.count_text("") == 0
    assert backend.special_flags == [False]
    assert tok.count_message({"role": "user", "content": "a b"}) == TOKENS_PER_MESSAGE + 1 + 2


def test_hf_missing_extra_raises_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "tokenizers", None)
    with pytest.raises(MissingExtraError, match=r"contextanvil\[hf\]"):
        get_tokenizer("hf:org/model")


def test_hf_load_failure_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    from contextanvil.tokenizers import hf_tok

    def boom(repo_id: str) -> None:
        raise OSError("no network")

    monkeypatch.setattr(hf_tok, "load_hf_backend", boom)
    tok = get_tokenizer("hf:org/model")
    assert tok.name == "heuristic"
    assert "no network" in tok.warnings[0]


def test_fixture_file_is_valid_json(tokenizer_fixtures: dict[str, Any]) -> None:
    assert json.dumps(tokenizer_fixtures)
