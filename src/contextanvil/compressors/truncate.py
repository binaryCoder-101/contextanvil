"""TruncateCompressor: head-and-tail truncation of documents."""

from __future__ import annotations

from collections.abc import Sequence

from contextanvil.compressors.base import base_variants
from contextanvil.tokenizers import Tokenizer
from contextanvil.types import Item, Variant, VariantKind

MARKER = "\n[...]\n"


def head_and_tail(text: str, ratio: float, marker: str = MARKER) -> str:
    """Keep about ``ratio`` of ``text``: half from the start, half from the end.

    Cuts are moved to the nearest whitespace when one is close, so words stay whole.

    Example:
        >>> head_and_tail("one two three four five six seven eight", 0.5)
        'one two\\n[...]\\neight'
    """
    keep = int(len(text) * ratio)
    if keep <= 0:
        return marker.strip()
    head_len = (keep + 1) // 2
    tail_len = keep - head_len

    head = text[:head_len]
    space = head.rfind(" ")
    if space > head_len * 0.6:
        head = head[:space]

    tail = text[len(text) - tail_len :] if tail_len else ""
    space = tail.find(" ")
    if 0 <= space < tail_len * 0.4:
        tail = tail[space + 1 :]

    return head.rstrip() + marker + tail.lstrip()


class TruncateCompressor:
    """Adds head-and-tail truncated variants for text items (used for documents).

    A truncated variant is only added if it is strictly cheaper than the full text, and
    items shorter than ``min_tokens`` are never truncated.
    """

    def __init__(
        self,
        ratios: Sequence[float] = (0.5, 0.25),
        utility_factors: Sequence[float] = (0.6, 0.35),
        min_tokens: int = 40,
    ) -> None:
        if len(ratios) != len(utility_factors):
            raise ValueError("ratios and utility_factors must have the same length")
        self.ratios = tuple(ratios)
        self.utility_factors = tuple(utility_factors)
        self.min_tokens = min_tokens

    def variants(self, item: Item, tokenizer: Tokenizer) -> list[Variant]:
        variants = base_variants(item, tokenizer)
        full = variants[0]
        if not isinstance(item.content, str) or full.tokens < self.min_tokens:
            return variants
        extra: list[Variant] = []
        seen: set[str] = set()
        for ratio, utility in zip(self.ratios, self.utility_factors, strict=True):
            text = head_and_tail(item.content, ratio)
            tokens = tokenizer.count_text(text)
            if tokens >= full.tokens or text in seen:
                continue
            seen.add(text)
            extra.append(
                Variant(
                    kind=VariantKind.TRUNCATED, content=text, tokens=tokens, utility_factor=utility
                )
            )
        return [full, *extra, *variants[1:]]
