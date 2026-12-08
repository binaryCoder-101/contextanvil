"""Trivial smoke test so CI has something to run in M0."""

import contextanvil


def test_package_imports() -> None:
    assert contextanvil.__version__
