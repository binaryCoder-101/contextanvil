"""Allocators choose one variant per item to maximize utility within the token budget."""

from contextanvil.allocator.base import Allocation, AllocOption, AllocUnit
from contextanvil.allocator.exact import best_utility_exact
from contextanvil.allocator.greedy import allocate_greedy

__all__ = ["AllocOption", "AllocUnit", "Allocation", "allocate_greedy", "best_utility_exact"]
