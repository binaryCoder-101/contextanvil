"""Save result rows and summarize them.

Layout under the output directory:

* ``<suite>/<timestamp>.parquet``: one row per (sample, strategy, budget), all columns.
* ``latest.json``: the run's settings, which parquet file belongs to each suite, and a summary
  per (suite, strategy, budget). ``python -m benchmarks.report`` starts from this file.
"""

from __future__ import annotations

import importlib
import json
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean
from typing import Any

from benchmarks.config import BenchConfig


def timestamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def write_parquet(rows: Sequence[Mapping[str, Any]], path: Path) -> None:
    """Rows as one parquet file (``pyarrow``, bench group)."""
    pa: Any = importlib.import_module("pyarrow")
    pq: Any = importlib.import_module("pyarrow.parquet")
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(list(rows)), str(path))


def read_parquet(path: Path) -> list[dict[str, Any]]:
    pq: Any = importlib.import_module("pyarrow.parquet")
    rows: list[dict[str, Any]] = pq.read_table(str(path)).to_pylist()
    return rows


def _budget_key(budget: int | None) -> int:
    return -1 if budget is None else budget


def summarize(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Accuracy, tokens and cost per (suite, strategy, budget), sorted.

    Rows with an ``error`` are counted in ``errors`` and left out of every average.

    Example:
        >>> rows = [{"suite": "s", "strategy": "x", "budget": 10, "correct": c, "f1": None,
        ...          "evidence_included": True, "prompt_tokens": 8, "cost_usd": None,
        ...          "repaired": False, "error": None} for c in (True, False)]
        >>> summarize(rows)[0]["accuracy"]
        0.5
    """
    groups: dict[tuple[str, str, int], list[Mapping[str, Any]]] = {}
    for row in rows:
        key = (str(row["suite"]), str(row["strategy"]), _budget_key(row["budget"]))
        groups.setdefault(key, []).append(row)
    summary: list[dict[str, Any]] = []
    for (suite, strategy, budget), group in sorted(groups.items()):
        ok = [r for r in group if r.get("error") is None]
        f1s = [float(r["f1"]) for r in ok if r.get("f1") is not None]
        costs = [float(r["cost_usd"]) for r in ok if r.get("cost_usd") is not None]
        summary.append(
            {
                "suite": suite,
                "strategy": strategy,
                "budget": None if budget < 0 else budget,
                "n": len(ok),
                "errors": len(group) - len(ok),
                "accuracy": fmean(bool(r["correct"]) for r in ok) if ok else None,
                "f1": fmean(f1s) if f1s else None,
                "evidence_rate": fmean(bool(r["evidence_included"]) for r in ok) if ok else None,
                "mean_prompt_tokens": fmean(int(r["prompt_tokens"]) for r in ok) if ok else None,
                "repair_rate": fmean(bool(r["repaired"]) for r in ok) if ok else None,
                "cost_usd": sum(costs) if costs else None,
            }
        )
    return summary


def write_latest(
    output_dir: Path,
    config: BenchConfig,
    model: str,
    fake: bool,
    files: Mapping[str, Path],
    rows: Iterable[Mapping[str, Any]],
    created: str,
    summary_cost_usd: float = 0.0,
) -> Path:
    """Write ``latest.json`` and return its path. File paths are relative to ``output_dir``."""
    payload = {
        "created": created,
        "model": model,
        "fake_llm": fake,
        "config": config.model_dump(mode="json"),
        "files": {suite: str(path.relative_to(output_dir)) for suite, path in files.items()},
        "summary": summarize(rows),
        # Paid while building prompts, so it belongs to no single row.
        "summary_cost_usd": summary_cost_usd,
    }
    path = output_dir / "latest.json"
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def load_latest(output_dir: Path) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    """``latest.json`` and the rows of each suite it names."""
    latest: dict[str, Any] = json.loads((output_dir / "latest.json").read_text(encoding="utf-8"))
    rows = {suite: read_parquet(output_dir / rel) for suite, rel in latest["files"].items()}
    return latest, rows
