"""LLMLinguaCompressor: remove the least important words of a document (extra: ``lingua``).

LLMLingua-2 is a small model trained to mark, for every word, whether a text can do without
it. The result reads like a telegram ("Refunds issued within five business days"), but unlike
truncation it keeps information from every part of the document.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Sequence
from typing import Any

from contextanvil.cache import Cache, LRUCache
from contextanvil.compressors.base import base_variants
from contextanvil.errors import MissingExtraError
from contextanvil.tokenizers import Tokenizer
from contextanvil.types import Item, Variant, VariantKind, content_hash

TextCompressor = Callable[[str, float], str]
"""Maps ``(text, rate)`` to a shorter text with about ``rate`` of its words."""


def load_llmlingua(model_name: str) -> TextCompressor:
    """Load an LLMLingua-2 model on the CPU (downloads about 700 MB on first use)."""
    try:
        module: Any = importlib.import_module("llmlingua")
    except ImportError as exc:
        raise MissingExtraError("lingua", "LLMLingua compression") from exc
    model: Any = module.PromptCompressor(model_name, use_llmlingua2=True, device_map="cpu")

    def compress(text: str, rate: float) -> str:
        return str(model.compress_prompt([text], rate=rate)["compressed_prompt"])

    return compress


class LLMLinguaCompressor:
    """Adds ``COMPRESSED`` variants for text items (used for documents).

    The model is slow, so results are remembered by content. :meth:`prepare` does the slow part
    for many items; the assembler runs it with a time limit, and calls :meth:`variants` after.

    Example:
        >>> from contextanvil.tokenizers import HeuristicTokenizer
        >>> half = lambda text, rate: text[: int(len(text) * rate)]
        >>> doc = Item(section="docs", content="word " * 100)
        >>> compressor = LLMLinguaCompressor(half, rates=[0.5], utility_factors=[0.8])
        >>> [v.kind.value for v in compressor.variants(doc, HeuristicTokenizer())]
        ['full', 'compressed', 'dropped']
    """

    def __init__(
        self,
        compress: TextCompressor,
        rates: Sequence[float] = (0.5, 0.33),
        utility_factors: Sequence[float] = (0.8, 0.6),
        min_tokens: int = 40,
        cache: Cache | None = None,
    ) -> None:
        if len(rates) != len(utility_factors):
            raise ValueError("rates and utility_factors must have the same length")
        self._compress = compress
        self.rates = tuple(rates)
        self.utility_factors = tuple(utility_factors)
        self.min_tokens = min_tokens
        self._cache = cache if cache is not None else LRUCache(maxsize=10_000)

    def _text(self, text: str, rate: float) -> str:
        key = f"{rate}:{content_hash(text)}"
        hit = self._cache.get("llmlingua", key)
        if hit is None:
            hit = self._compress(text, rate)
            self._cache.set("llmlingua", key, hit)
        return hit

    def prepare(self, items: Sequence[Item], tokenizer: Tokenizer) -> None:
        """Compress every item now, so that :meth:`variants` only reads the results."""
        for item in items:
            self.variants(item, tokenizer)

    def variants(self, item: Item, tokenizer: Tokenizer) -> list[Variant]:
        variants = base_variants(item, tokenizer)
        full = variants[0]
        if not isinstance(item.content, str) or full.tokens < self.min_tokens:
            return variants
        extra: list[Variant] = []
        for rate, utility in zip(self.rates, self.utility_factors, strict=True):
            text = self._text(item.content, rate)
            tokens = tokenizer.count_text(text)
            if not text.strip() or tokens >= full.tokens:
                continue
            extra.append(
                Variant(
                    kind=VariantKind.COMPRESSED, content=text, tokens=tokens, utility_factor=utility
                )
            )
        return [full, *extra, *variants[1:]]
