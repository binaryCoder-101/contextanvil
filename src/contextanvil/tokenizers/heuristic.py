"""Heuristic fallback tokenizer: ``ceil(chars / 3.5 * 1.1)``, i.e. ``ceil(chars * 11 / 35)``.

Used when no exact tokenizer is known for a model. The 10% margin makes it more likely to
over-count than under-count, which protects the budget guarantee.
"""

from __future__ import annotations

from contextanvil.tokenizers.base import BaseTokenizer

CHARS_PER_TOKEN = 3.5
SAFETY_MARGIN = 0.10
# chars / 3.5 * 1.1 == chars * 11 / 35. Integer maths avoids float rounding at exact multiples.
_NUMERATOR = 11
_DENOMINATOR = 35


class HeuristicTokenizer(BaseTokenizer):
    """Estimates tokens from character count.

    Example:
        >>> HeuristicTokenizer().count_text("x" * 35)
        11
    """

    @property
    def name(self) -> str:
        return "heuristic"

    @property
    def exact(self) -> bool:
        return False

    def count_text(self, text: str) -> int:
        if not text:
            return 0
        return -(-len(text) * _NUMERATOR // _DENOMINATOR)
