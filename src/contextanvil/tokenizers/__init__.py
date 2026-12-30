"""Tokenizers: exact counts where possible, a safe heuristic otherwise."""

from __future__ import annotations

from contextanvil.cache import Cache
from contextanvil.errors import MissingExtraError
from contextanvil.tokenizers.base import (
    REPLY_PRIMING,
    TOKENS_PER_MESSAGE,
    TOKENS_PER_NAME,
    TOKENS_PER_TOOL,
    BaseTokenizer,
    CachedTokenizer,
    Tokenizer,
)
from contextanvil.tokenizers.heuristic import HeuristicTokenizer

__all__ = [
    "REPLY_PRIMING",
    "TOKENS_PER_MESSAGE",
    "TOKENS_PER_NAME",
    "TOKENS_PER_TOOL",
    "BaseTokenizer",
    "CachedTokenizer",
    "HeuristicTokenizer",
    "Tokenizer",
    "get_tokenizer",
]


def _fallback(model: str, reason: str) -> Tokenizer:
    warning = (
        f"Token counts for {model!r} are estimates (characters / 3.5, plus 10%), because {reason}. "
        "The real numbers can be higher, so leave some room in the budget."
    )
    return HeuristicTokenizer(warnings=(warning,))


def _resolve(model: str) -> Tokenizer:
    if model.startswith("hf:"):
        repo_id = model.removeprefix("hf:")
        from contextanvil.tokenizers.hf_tok import HFTokenizer

        try:
            return HFTokenizer(repo_id)
        except MissingExtraError:
            raise
        except Exception as exc:
            return _fallback(model, f"its tokenizer failed to load ({type(exc).__name__}: {exc})")

    from contextanvil.tokenizers.tiktoken_tok import TiktokenTokenizer, encoding_for_model

    encoding = encoding_for_model(model)
    if encoding is None:
        return _fallback(model, "no exact tokenizer is available for it")
    try:
        return TiktokenTokenizer(encoding)
    except Exception as exc:
        return _fallback(model, f"{encoding} failed to load ({type(exc).__name__}: {exc})")


def get_tokenizer(model: str, *, cache: Cache | None = None) -> Tokenizer:
    """Return a cached tokenizer for ``model``.

    * OpenAI-family names (``gpt-4o``, ``openai/gpt-4.1``, ``o3-mini``...) use tiktoken.
    * ``hf:<repo_id>`` uses a Hugging Face tokenizer (extra ``hf``).
    * Anything else uses :class:`HeuristicTokenizer`, and the returned tokenizer's
      ``warnings`` say so. The same happens if a tokenizer fails to load (e.g. offline).

    Raises:
        MissingExtraError: ``hf:`` was requested but the ``hf`` extra is not installed.

    Example:
        >>> get_tokenizer("gpt-4o-mini").name
        'tiktoken:o200k_base'
    """
    return CachedTokenizer(_resolve(model), cache=cache)
