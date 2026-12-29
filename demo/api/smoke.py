"""Check a running demo server from outside: every endpoint, and the time /assemble needs.

    python -m demo.api.smoke http://localhost:8000

It uses only the standard library and spends no money: the live endpoint is only asked with a
budget that is too small for any prompt, which has to be refused before a model is called.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from typing import Any

MAX_MS = 300.0
BUDGETS = (1100, 1700, 2300, 3300, 4700, 6100, 9000, 15000, 31000)
SWITCHES: tuple[dict[str, Any], ...] = (
    {},
    {"reranker": True},
    {"tool_retrieval": False},
    {"compression": False},
    {"history_summary": True},
    {"ordering": "relevance"},
)


def call(base: str, path: str, body: Any = None) -> tuple[int, Any, float]:
    """Status, decoded JSON and milliseconds."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(
        base + path,
        data,
        # A provider key that cannot work, so that this check never uses the server's own.
        {"Content-Type": "application/json", "X-User-Api-Key": "not-a-key"},
    )
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    return status, json.loads(raw), (time.perf_counter() - start) * 1000


def expect(ok: bool, what: str) -> None:
    if not ok:
        raise SystemExit(f"FAILED: {what}")
    print(f"ok: {what}")


def main(base: str) -> None:
    status, health, _ = call(base, "/health")
    expect(status == 200 and health["status"] == "ok", "/health")
    expect(health["models_loaded"], "the reranker is loaded")
    status, scenarios, _ = call(base, "/scenarios")
    expect(status == 200 and len(scenarios) == 4, "/scenarios lists 4 scenarios")

    times: list[float] = []
    for scenario in scenarios:
        name = scenario["id"]
        status, content, _ = call(base, f"/scenarios/{name}")
        expect(status == 200 and content["id"] == name, f"/scenarios/{name}")
        for strategy in ("full", "truncate", "topk", "contextanvil"):
            query = f"/answers?scenario_id={name}&budget=5000&strategy={strategy}"
            status, answer, _ = call(base, query)
            expect(status == 200 and answer["budget_step"] == 4000, query)
        status, answers, _ = call(base, f"/scenarios/{name}/answers")
        expect(status == 200 and len(answers) == 24, f"/scenarios/{name}/answers")
        status, swept, ms = call(base, "/assemble/sweep", {"scenario_id": name})
        reports = [build["report"] for build in swept.get("builds", [])]
        fits = all(r["tokens_after"] <= r["budget_available"] for r in reports)
        text = f"/assemble/sweep has all 101 budgets of {name} ({ms:.0f} ms)"
        expect(status == 200 and len(reports) == 101 and fits, text)
        for switches in SWITCHES:
            for budget in BUDGETS:
                body = {"scenario_id": name, "budget": budget, "toggles": switches}
                status, result, ms = call(base, "/assemble", body)
                if status != 200 or result["report"]["tokens_after"] > budget:
                    expect(False, f"/assemble {body}")
                if result["report"]["warnings"]:
                    expect(False, f"/assemble without warnings: {result['report']['warnings']}")
                times.append(ms)
    times.sort()
    middle, slowest = times[len(times) // 2], times[-1]
    text = f"{len(times)} prompts, middle {middle:.0f} ms, slowest {slowest:.0f} ms"
    expect(slowest < MAX_MS, f"/assemble answers within {MAX_MS:.0f} ms ({text})")

    custom = {
        "query": "How long do refunds take?",
        "docs": [{"id": "a", "text": "Refunds take 5 days."}],
    }
    status, result, _ = call(base, "/assemble", {"custom": custom, "budget": 200})
    expect(status == 200 and len(result["messages"]) == 2, "/assemble with custom input")
    huge = {"custom": {"query": "word " * 500}, "budget": 100}
    status, problem, _ = call(base, "/answers/live", huge)
    expect(status == 422 and "Budget too small" in problem["detail"], "/answers/live refuses")


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8000")
