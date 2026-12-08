from __future__ import annotations

import pytest
from pydantic import ValidationError

from contextanvil import Item, Section, Variant, VariantKind
from contextanvil.types import auto_id, content_hash


def test_section_accepts_strings() -> None:
    item = Item(section="docs", content="x")  # type: ignore[arg-type]
    assert item.section is Section.DOCS


def test_auto_id_is_stable_and_content_based() -> None:
    a = Item(section=Section.DOCS, content="Refunds take 5 days.")
    b = Item(section=Section.DOCS, content="Refunds take 5 days.")
    c = Item(section=Section.DOCS, content="Something else.")
    assert a.id == b.id
    assert a.id != c.id
    assert a.id.startswith("docs-")
    assert a.has_auto_id


def test_explicit_id_is_kept() -> None:
    item = Item(id="faq-1", section=Section.DOCS, content="x")
    assert item.id == "faq-1"
    assert not item.has_auto_id


def test_dict_content_hash_ignores_key_order() -> None:
    assert content_hash({"a": 1, "b": 2}) == content_hash({"b": 2, "a": 1})
    assert auto_id(Section.TOOLS, {"a": 1, "b": 2}) == auto_id(Section.TOOLS, {"b": 2, "a": 1})


def test_same_content_in_different_sections_gets_different_ids() -> None:
    assert Item(section=Section.DOCS, content="x").id != Item(section=Section.QUERY, content="x").id


def test_item_is_frozen() -> None:
    item = Item(section=Section.DOCS, content="x")
    with pytest.raises(ValidationError):
        item.pinned = True  # type: ignore[misc]


def test_metadata_default_is_not_shared() -> None:
    a = Item(section=Section.DOCS, content="a")
    b = Item(section=Section.DOCS, content="b")
    a.metadata["k"] = 1
    assert b.metadata == {}


def test_variant_full() -> None:
    v = Variant(kind=VariantKind.FULL, content="hello", tokens=1, utility_factor=1.0)
    assert v.tokens == 1


def test_variant_dropped_must_be_empty() -> None:
    Variant(kind=VariantKind.DROPPED, content=None, tokens=0, utility_factor=0.0)
    with pytest.raises(ValidationError):
        Variant(kind=VariantKind.DROPPED, content="x", tokens=0, utility_factor=0.0)
    with pytest.raises(ValidationError):
        Variant(kind=VariantKind.DROPPED, content=None, tokens=3, utility_factor=0.0)


@pytest.mark.parametrize(
    ("tokens", "utility"), [(-1, 0.5), (1, -0.1), (1, 1.5)], ids=["neg-tokens", "neg-u", "u>1"]
)
def test_variant_rejects_out_of_range(tokens: int, utility: float) -> None:
    with pytest.raises(ValidationError):
        Variant(kind=VariantKind.TRUNCATED, content="x", tokens=tokens, utility_factor=utility)


def test_non_dropped_variant_needs_content() -> None:
    with pytest.raises(ValidationError):
        Variant(kind=VariantKind.FULL, content=None, tokens=1, utility_factor=1.0)
