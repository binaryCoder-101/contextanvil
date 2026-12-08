"""Exception types raised by contextanvil.

All library errors derive from :class:`ContextAnvilError`, so callers can catch one type.
"""

from __future__ import annotations


class ContextAnvilError(Exception):
    """Base class for every error raised by contextanvil."""


class ConfigError(ContextAnvilError, ValueError):
    """A configuration file, dict or value is invalid."""


class InputError(ContextAnvilError, ValueError):
    """The inputs passed to ``build()`` have an unsupported shape or conflict with each other."""


class BudgetInfeasibleError(ContextAnvilError):
    """Pinned items alone exceed the available token budget."""


class MissingExtraError(ContextAnvilError, ImportError):
    """An optional dependency is needed but not installed.

    The message always names the extra to install, e.g. ``pip install contextanvil[hf]``.
    """

    def __init__(self, extra: str, feature: str) -> None:
        self.extra = extra
        self.feature = feature
        super().__init__(f"{feature} requires an optional extra: pip install contextanvil[{extra}]")
