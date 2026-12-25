"""Hugging Face tokenizer for open models (optional extra: ``hf``).

Selected with a model string of the form ``hf:<repo_id>``, e.g. ``hf:Qwen/Qwen2.5-7B-Instruct``.
"""

from __future__ import annotations

from typing import Any, Protocol

from contextanvil._shared import shared
from contextanvil.errors import MissingExtraError
from contextanvil.tokenizers.base import BaseTokenizer


class _Encoding(Protocol):
    @property
    def ids(self) -> list[int]: ...


class HFBackend(Protocol):
    """The subset of ``tokenizers.Tokenizer`` this module uses."""

    def encode(
        self,
        sequence: Any,
        pair: Any = ...,
        is_pretokenized: bool = ...,
        add_special_tokens: bool = ...,
    ) -> _Encoding: ...


def load_hf_backend(repo_id: str) -> HFBackend:
    """Load a tokenizer from the Hugging Face Hub (downloads on first use), or reuse one."""
    try:
        from tokenizers import Tokenizer as HFTokenizerImpl
    except ImportError as exc:
        raise MissingExtraError("hf", "Hugging Face tokenizers") from exc
    return shared("tokenizer", repo_id, lambda: HFTokenizerImpl.from_pretrained(repo_id))


class HFTokenizer(BaseTokenizer):
    """Exact counts with a Hugging Face ``tokenizers`` tokenizer.

    Pass ``backend`` to inject a preloaded (or fake) tokenizer; otherwise it is loaded from
    the Hub.
    """

    def __init__(
        self,
        repo_id: str,
        *,
        backend: HFBackend | None = None,
        warnings: tuple[str, ...] = (),
    ) -> None:
        super().__init__(warnings=warnings)
        self.repo_id = repo_id
        self._backend = backend if backend is not None else load_hf_backend(repo_id)

    @property
    def name(self) -> str:
        return f"hf:{self.repo_id}"

    def count_text(self, text: str) -> int:
        if not text:
            return 0
        return len(self._backend.encode(text, add_special_tokens=False).ids)
