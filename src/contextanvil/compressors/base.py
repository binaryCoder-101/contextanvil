"""Compressor protocol and the base variants every item gets."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from contextanvil.tokenizers import Tokenizer
from contextanvil.types import Content, Item, Section, Variant, VariantKind

DROPPED = Variant(kind=VariantKind.DROPPED, content=None, tokens=0, utility_factor=0.0)


@runtime_checkable
class Compressor(Protocol):
    """Produces the ways an item can be represented.

    The result always contains a ``FULL`` variant and, unless the item is pinned, a
    ``DROPPED`` variant. Token counts here are estimates of the content alone; the assembler
    re-counts every variant as it will actually be rendered.
    """

    def variants(self, item: Item, tokenizer: Tokenizer) -> list[Variant]: ...


def content_tokens(item: Item, content: Content, tokenizer: Tokenizer) -> int:
    """Rough token count of ``content`` for ``item``'s section (before rendering)."""
    if isinstance(content, str):
        return tokenizer.count_text(content)
    if item.section is Section.TOOLS:
        return tokenizer.count_tool(content)
    return tokenizer.count_message(content)


def base_variants(item: Item, tokenizer: Tokenizer) -> list[Variant]:
    """``[FULL]`` for pinned items, ``[FULL, DROPPED]`` otherwise.

    Example:
        >>> from contextanvil.tokenizers import HeuristicTokenizer
        >>> [v.kind.value for v in base_variants(Item(section="docs", content="hi"),
        ...                                      HeuristicTokenizer())]
        ['full', 'dropped']
    """
    full = Variant(
        kind=VariantKind.FULL,
        content=item.content,
        tokens=content_tokens(item, item.content, tokenizer),
        utility_factor=1.0,
    )
    return [full] if item.pinned else [full, DROPPED]


class PassthroughCompressor:
    """No compression: keep the item whole or drop it."""

    def variants(self, item: Item, tokenizer: Tokenizer) -> list[Variant]:
        return base_variants(item, tokenizer)
