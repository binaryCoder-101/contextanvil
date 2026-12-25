"""LLMLinguaCompressor: remove the least important words of a document (extra: ``lingua``).

LLMLingua-2 is a small model trained to mark, for every word, whether a text can do without
it. The result reads like a telegram ("Refunds issued within five business days"), but unlike
truncation it keeps information from every part of the document.
"""

from __future__ import annotations

import importlib
import threading
from collections.abc import Callable, Sequence
from types import SimpleNamespace
from typing import Any

from contextanvil._shared import shared
from contextanvil.cache import Cache, LRUCache, get_many
from contextanvil.compressors.base import base_variants
from contextanvil.errors import MissingExtraError
from contextanvil.tokenizers import Tokenizer
from contextanvil.types import Item, Variant, VariantKind, content_hash

TextCompressor = Callable[[str, float], str]
"""Maps ``(text, rate)`` to a shorter text with about ``rate`` of its words."""


class _QuickForward:
    """Runs LLMLingua's model without two kinds of wasted work. The results are the same.

    llmlingua pads every text to 512 tokens, although the model ignores padding: this cuts it
    off. And it runs the model again for every rate, although only the threshold differs: this
    keeps the last output. Together that is several times faster.
    """

    def __init__(self, model: Any, torch: Any) -> None:
        self._model = model
        self._torch = torch
        self._last: tuple[Any, Any] | None = None  # (input ids, output) of the last call

    def __getattr__(self, name: str) -> Any:
        return getattr(self._model, name)

    def __call__(self, input_ids: Any, attention_mask: Any) -> Any:
        length = int(attention_mask.any(dim=0).nonzero().max()) + 1  # last column with a token
        ids = input_ids[:, :length]
        if self._last is None or not self._torch.equal(self._last[0], ids):
            output = self._model(input_ids=ids, attention_mask=attention_mask[:, :length])
            self._last = (ids, output.logits)
        logits = self._last[1]
        full = logits.new_zeros(*input_ids.shape, logits.shape[-1])  # the shape llmlingua expects
        full[:, :length] = logits
        return SimpleNamespace(loss=None, logits=full)


def load_llmlingua(model_name: str) -> TextCompressor:
    """Load an LLMLingua-2 model on the CPU (about 700 MB on first use), or reuse a loaded one."""
    try:
        module: Any = importlib.import_module("llmlingua")
    except ImportError as exc:
        raise MissingExtraError("lingua", "LLMLingua compression") from exc

    def load() -> TextCompressor:
        model: Any = module.PromptCompressor(model_name, use_llmlingua2=True, device_map="cpu")
        model.model = _QuickForward(model.model, importlib.import_module("torch"))
        one_at_a_time = threading.Lock()

        def compress(text: str, rate: float) -> str:
            with one_at_a_time:
                return str(model.compress_prompt([text], rate=rate)["compressed_prompt"])

        return compress

    return shared("llmlingua", model_name, load)


class LLMLinguaCompressor:
    """Adds ``COMPRESSED`` variants for text items (used for documents).

    The model is slow, so results are remembered by content. :meth:`prepare` does the slow part
    for many items; the assembler runs it with a time limit, and calls :meth:`variants` after.
    With a ``cache`` that is shared or kept between runs, also give ``model``, the model's name.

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
        model: str = "",
    ) -> None:
        if len(rates) != len(utility_factors):
            raise ValueError("rates and utility_factors must have the same length")
        self._compress = compress
        self.rates = tuple(rates)
        self.utility_factors = tuple(utility_factors)
        self.min_tokens = min_tokens
        self._cache = cache if cache is not None else LRUCache(maxsize=10_000)
        self._namespace = f"llmlingua:{model}"

    @staticmethod
    def _key(text: str, rate: float) -> str:
        return f"{rate}:{content_hash(text)}"

    def _text(self, text: str, rate: float) -> str:
        key = self._key(text, rate)
        hit = self._cache.get(self._namespace, key)
        if hit is None:
            hit = self._compress(text, rate)
            self._cache.set(self._namespace, key, hit)
        return hit

    def prepare(self, items: Sequence[Item], tokenizer: Tokenizer) -> None:
        """Compress every item now, so that :meth:`variants` only reads the results."""
        texts = [item.content for item in items if isinstance(item.content, str)]
        # Read what is stored in one go: a cache on disk or a server then has it in memory.
        get_many(self._cache, self._namespace, [self._key(t, r) for t in texts for r in self.rates])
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
