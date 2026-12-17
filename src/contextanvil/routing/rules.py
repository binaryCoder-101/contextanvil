"""RuleRouter: keyword and regular-expression rules from the config."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from contextanvil.config import ProfileConfig, RuleConfig
from contextanvil.routing.base import Inventory, RouteDecision, default_decision


class _Keyword:
    """A whole word or phrase, matched in lower case."""

    def __init__(self, keyword: str) -> None:
        self.label = f"keyword {keyword!r}"
        self._text = keyword.strip().lower()
        # Not \b: that fails next to symbols, e.g. for the keyword "c++".
        self._pattern = re.compile(rf"(?<!\w){re.escape(self._text)}(?!\w)")

    def matches(self, query: str, lowered: str) -> bool:
        # The substring test is much cheaper than the pattern and rules out most keywords.
        return self._text in lowered and self._pattern.search(lowered) is not None


class _Pattern:
    """A regular expression from the config."""

    def __init__(self, pattern: str) -> None:
        self.label = f"pattern {pattern!r}"
        self._pattern = re.compile(pattern, re.IGNORECASE)

    def matches(self, query: str, lowered: str) -> bool:
        return self._pattern.search(query) is not None


class RuleRouter:
    """Applies the profile of the first rule that matches the query.

    Keywords match whole words, so ``hi`` does not match "shipping". It does match "Hi, where
    is my refund?", so prefer an anchored pattern such as ``^(hi|hello)[!. ]*$`` for greetings.

    Example:
        >>> router = RuleRouter(
        ...     [RuleConfig(profile="action", keywords=("refund",))],
        ...     {"action": ProfileConfig(model_hint="large")})
        >>> empty = Inventory(sections={}, budget_available=1000)
        >>> router.route("Refund my order", empty).profile
        'action'
        >>> router.route("What are your hours?", empty).profile
        'default'
    """

    def __init__(self, rules: Sequence[RuleConfig], profiles: Mapping[str, ProfileConfig]) -> None:
        self.profiles = dict(profiles)
        self._rules = [
            (rule.profile, [*map(_Keyword, rule.keywords), *map(_Pattern, rule.patterns)])
            for rule in rules
        ]

    def route(self, query: str, inventory: Inventory) -> RouteDecision:
        lowered = query.lower()
        for profile, matchers in self._rules:
            for matcher in matchers:
                if matcher.matches(query, lowered):
                    return RouteDecision.from_profile(
                        profile,
                        self.profiles.get(profile),
                        confidence=1.0,
                        reason=f"matched {matcher.label}",
                    )
        return default_decision("no rule matched")
