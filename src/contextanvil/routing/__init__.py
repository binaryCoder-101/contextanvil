"""Pre-flight routing: choose how much context a request needs before scoring it."""

from contextanvil.routing.base import (
    Inventory,
    NoopRouter,
    RouteDecision,
    Router,
    SectionInventory,
    default_decision,
)
from contextanvil.routing.embedding import EmbeddingRouter
from contextanvil.routing.factory import build_router, run_router
from contextanvil.routing.rules import RuleRouter
from contextanvil.routing.zeroshot import ZeroShotRouter

__all__ = [
    "EmbeddingRouter",
    "Inventory",
    "NoopRouter",
    "RouteDecision",
    "Router",
    "RuleRouter",
    "SectionInventory",
    "ZeroShotRouter",
    "build_router",
    "default_decision",
    "run_router",
]
