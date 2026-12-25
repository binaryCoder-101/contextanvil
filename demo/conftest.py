"""Leave the demo's docstring examples out where its dependency group is not installed."""

from __future__ import annotations

import importlib.util

if importlib.util.find_spec("fastapi") is None or importlib.util.find_spec("pyarrow") is None:
    collect_ignore_glob = ["api/*"]
