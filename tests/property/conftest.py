"""Hypothesis profiles.

* ``default`` (``make test`` and CI): 100 examples per property, derandomized, so every run
  checks the same examples and CI never flakes.
* ``thorough`` (``make test-props``): 1000 random examples per property, a fresh search each
  run. A failure here is a real finding: report it, don't loosen the test.

Pick one with ``pytest --hypothesis-profile=thorough``.
"""

from __future__ import annotations

from hypothesis import HealthCheck, settings

settings.register_profile(
    "default",
    max_examples=100,
    deadline=None,
    derandomize=True,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.register_profile(
    "thorough", max_examples=1000, deadline=None, suppress_health_check=[HealthCheck.too_slow]
)
settings.load_profile("default")
