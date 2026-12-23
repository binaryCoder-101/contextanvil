"""Tool selection: find the right tool among many (PLAN §7.3, suite 1).

Data: BFCL v3 ``simple`` (400 questions, one function each, Apache-2.0), committed in
``benchmarks/data/``. For each question the catalog is padded with distractor tools taken from
other questions, to each size in ``sizes`` (e.g. 10, 50, 100, 200), and shuffled with a fixed
seed so the right tool is not always first.

BFCL names may contain dots (``math.factorial``), which OpenAI-style APIs reject, so dots
become underscores, in the tools and in the answers. BFCL's schema types ``dict``, ``float``
and ``tuple`` become JSON Schema's ``object``, ``number`` and ``array``; ``any`` is dropped.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from benchmarks.config import SuiteConfig
from benchmarks.suites.base import Sample, rng_for

DATA_FILE = Path(__file__).parent.parent / "data" / "bfcl_v3_simple.jsonl"

_TYPE_MAP = {"dict": "object", "float": "number", "tuple": "array"}


def sanitize_name(name: str) -> str:
    """``math.factorial`` -> ``math_factorial``."""
    return name.replace(".", "_")


def convert_schema(schema: Mapping[str, Any]) -> dict[str, Any]:
    """BFCL's parameter schema as JSON Schema. Walks the structure (``properties`` values,
    ``items``), so a parameter that happens to be *named* ``type`` is left alone.

    Example:
        >>> convert_schema({"type": "dict", "properties": {"type": {"type": "float"}}})
        {'type': 'object', 'properties': {'type': {'type': 'number'}}}
    """
    out: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "type" and isinstance(value, str):
            if value == "any":
                continue
            out[key] = _TYPE_MAP.get(value, value)
        elif key == "properties" and isinstance(value, Mapping):
            out[key] = {name: convert_schema(sub) for name, sub in value.items()}
        elif key == "items" and isinstance(value, Mapping):
            out[key] = convert_schema(value)
        else:
            out[key] = value
    return out


def to_tool(function: Mapping[str, Any]) -> dict[str, Any]:
    """A BFCL function as an OpenAI tool dict."""
    return {
        "type": "function",
        "function": {
            "name": sanitize_name(str(function["name"])),
            "description": function.get("description", ""),
            "parameters": convert_schema(function.get("parameters", {"type": "dict"})),
        },
    }


def load_records(path: Path = DATA_FILE) -> list[dict[str, Any]]:
    """One record per question: ``id``, ``question``, ``function``, ``ground_truth``."""
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def load(config: SuiteConfig, seed: int, path: Path = DATA_FILE) -> list[Sample]:
    """``config.questions`` questions x ``config.sizes`` catalog sizes."""
    records = load_records(path)
    if config.questions > len(records):
        raise ValueError(f"only {len(records)} tool questions available")
    pool: dict[str, dict[str, Any]] = {}  # the first function with each name
    for record in records:
        tool = to_tool(record["function"])
        pool.setdefault(tool["function"]["name"], tool)

    groups: list[list[Sample]] = []
    for record in records[: config.questions]:
        gold_tool = to_tool(record["function"])
        name = gold_tool["function"]["name"]
        ((gold_name, gold_args),) = record["ground_truth"].items()
        others = sorted(n for n in pool if n != name)
        samples: list[Sample] = []
        for size in config.sizes:
            if size - 1 > len(others):
                raise ValueError(f"catalog size {size} is larger than the {len(pool)} tools")
            rng = rng_for(seed, "tools", record["id"], size)
            tools = [gold_tool, *(pool[n] for n in rng.sample(others, size - 1))]
            rng.shuffle(tools)
            samples.append(
                Sample(
                    id=f"{record['id']}/{size}",
                    suite="tool_selection",
                    task="tool_call",
                    query=str(record["question"][0][0]["content"]),
                    true_profile="tools",
                    gold={"name": sanitize_name(gold_name), "arguments": gold_args},
                    size=size,
                    evidence_tools=(name,),
                    tools=tuple(tools),
                    meta={"source_id": record["id"]},
                )
            )
        groups.append(samples)
    # Question order first, then size: a --smoke cap keeps whole questions across sizes.
    return [s for g in groups for s in g]
