"""ContextAnvil: assemble LLM prompts under a strict token budget."""

from contextanvil.assembler import Assembler, AssemblyResult
from contextanvil.budget import Budget, SectionLimit
from contextanvil.config import AssemblerConfig
from contextanvil.errors import (
    BudgetInfeasibleError,
    ConfigError,
    ContextAnvilError,
    InputError,
    MissingExtraError,
)
from contextanvil.report import ItemDecision, Report, SectionStats, StageTiming
from contextanvil.routing import Inventory, RouteDecision, Router
from contextanvil.types import Item, Section, Variant, VariantKind

__version__ = "0.0.0"

__all__ = [
    "Assembler",
    "AssemblerConfig",
    "AssemblyResult",
    "Budget",
    "BudgetInfeasibleError",
    "ConfigError",
    "ContextAnvilError",
    "InputError",
    "Inventory",
    "Item",
    "ItemDecision",
    "MissingExtraError",
    "Report",
    "RouteDecision",
    "Router",
    "Section",
    "SectionLimit",
    "SectionStats",
    "StageTiming",
    "Variant",
    "VariantKind",
    "__version__",
]
