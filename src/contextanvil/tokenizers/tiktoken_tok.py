"""tiktoken-backed tokenizer for OpenAI-family models."""

from __future__ import annotations

import tiktoken

from contextanvil.tokenizers.base import BaseTokenizer

# Checked in order: "gpt-4o" must match before "gpt-4".
_ENCODING_PREFIXES: tuple[tuple[str, str], ...] = (
    ("gpt-4o", "o200k_base"),
    ("chatgpt-4o", "o200k_base"),
    ("gpt-4.1", "o200k_base"),
    ("gpt-4.5", "o200k_base"),
    ("gpt-5", "o200k_base"),
    ("gpt-oss", "o200k_base"),
    ("o1", "o200k_base"),
    ("o3", "o200k_base"),
    ("o4", "o200k_base"),
    ("gpt-4", "cl100k_base"),
    ("gpt-3.5", "cl100k_base"),
    ("gpt-35", "cl100k_base"),
    ("text-embedding-3", "cl100k_base"),
    ("text-embedding-ada-002", "cl100k_base"),
)


def encoding_for_model(model: str) -> str | None:
    """Return the tiktoken encoding name for an OpenAI-family model, or ``None``.

    Provider prefixes such as ``openai/`` or ``azure/`` are ignored.

    Example:
        >>> encoding_for_model("openai/gpt-4o-mini")
        'o200k_base'
    """
    base = model.rsplit("/", 1)[-1].lower()
    for prefix, encoding in _ENCODING_PREFIXES:
        if base.startswith(prefix):
            return encoding
    return None


class TiktokenTokenizer(BaseTokenizer):
    """Exact token counts with a tiktoken encoding.

    Special-token strings such as ``<|endoftext|>`` in user content are counted as plain
    text, never rejected.
    """

    def __init__(self, encoding_name: str, *, warnings: tuple[str, ...] = ()) -> None:
        super().__init__(warnings=warnings)
        self.encoding_name = encoding_name
        self._encoding = tiktoken.get_encoding(encoding_name)

    @property
    def name(self) -> str:
        return f"tiktoken:{self.encoding_name}"

    def count_text(self, text: str) -> int:
        if not text:
            return 0
        return len(self._encoding.encode_ordinary(text))
