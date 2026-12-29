"""Every endpoint, through a real request, without network."""

from __future__ import annotations

import gc
import json
from typing import Any

import pytest
from demo.api import main
from demo.api.export_openapi import OPENAPI_FILE, openapi_text
from demo.api.schemas import Toggles
from demo.api.sweep import SLIDER_BUDGETS

import contextanvil
from tests.demo.helpers import USER_KEY, FakeModel, custom, running

pytestmark = pytest.mark.anyio


async def test_health() -> None:
    async with running() as client:
        response = await client.get("/health")
    assert response.json() == {
        "status": "ok",
        "version": contextanvil.__version__,
        "models_loaded": True,
    }


async def test_loaded_libraries_do_not_cause_pauses() -> None:
    async with running():
        assert gc.get_freeze_count() > 0
    assert gc.get_freeze_count() == 0


async def test_scenarios_list_and_details() -> None:
    async with running() as client:
        listed = (await client.get("/scenarios")).json()
        bot = next(s for s in listed if s["id"] == "support-bot")
        assert bot["counts"] == {"history": 60, "docs": 12, "tools": 60}
        full = (await client.get("/scenarios/support-bot")).json()
        assert full["expected"]["tool_name"] == "issue_refund"
        everything = {"scenario_id": "support-bot", "budget": 50_000}
        report = (await client.post("/assemble", json=everything)).json()["report"]
        # What the list calls "everything" is close to the library's own estimate of it.
        assert abs(report["tokens_before"] - bot["tokens_full"]) < 0.02 * bot["tokens_full"]
        missing = await client.get("/scenarios/nope")
    assert missing.status_code == 404
    assert "no such scenario" in missing.json()["detail"]


@pytest.mark.parametrize(
    "scenario", ["long-chat", "many-tools-agent", "research-qa", "support-bot"]
)
@pytest.mark.parametrize("budget", [400, 1000, 6000])
async def test_assemble_keeps_the_budget(scenario: str, budget: int) -> None:
    async with running() as client:
        response = await client.post("/assemble", json={"scenario_id": scenario, "budget": budget})
    result = response.json()
    assert response.status_code == 200
    assert result["report"]["tokens_after"] <= budget
    assert result["report"]["budget_available"] == budget
    assert result["messages"][-1]["role"] == "user"


async def test_a_scenario_is_built_once_per_budget_and_switches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with running() as client:
        builds: list[int] = []
        real = main.assemble_or_422

        def counting(*args: Any) -> Any:
            builds.append(1)
            return real(*args)

        monkeypatch.setattr(main, "assemble_or_422", counting)
        body = {"scenario_id": "long-chat", "budget": 1234}
        first = await client.post("/assemble", json=body)
        again = await client.post("/assemble", json={**body, "toggles": Toggles().model_dump()})
        assert (first.content, len(builds)) == (again.content, 1)
        await client.post("/assemble", json={**body, "toggles": {"ordering": "relevance"}})
        assert len(builds) == 2


@pytest.mark.parametrize("toggles", [{}, {"reranker": True, "history_summary": True}])
@pytest.mark.parametrize("scenario", ["many-tools-agent", "support-bot"])
async def test_a_sweep_has_the_same_reports_as_single_requests(
    scenario: str, toggles: dict[str, Any]
) -> None:
    async with running() as client:
        body = {"scenario_id": scenario, "toggles": toggles}
        response = await client.post("/assemble/sweep", json=body)
        swept = response.json()
        reports = {
            b["report"]["budget_available"]: {
                **b["report"],
                "decisions": [swept["decisions"][place] for place in b["decisions"]],
            }
            for b in swept["builds"]
        }
        assert tuple(reports) == SLIDER_BUDGETS
        assert all(r["tokens_after"] <= budget for budget, r in reports.items())
        for budget in (1000, 2300, 32_000):
            single = (await client.post("/assemble", json={**body, "budget": budget})).json()
            for report in (single["report"], reports[budget]):
                report.pop("timings")
            assert single["report"] == reports[budget]
    assert len(response.content) < 1_000_000
    assert response.headers["content-encoding"] == "gzip"


async def test_the_sweep_of_a_scenario_is_built_once(monkeypatch: pytest.MonkeyPatch) -> None:
    async with running() as client:
        builds: list[int] = []
        real = main.sweep

        def counting(*args: Any) -> Any:
            builds.append(1)
            return real(*args)

        monkeypatch.setattr(main, "sweep", counting)
        for _ in range(2):
            await client.post("/assemble/sweep", json={"scenario_id": "long-chat"})
        assert len(builds) == 1
        for _ in range(2):  # nothing of a visitor's own is kept
            await client.post("/assemble/sweep", json={"custom": custom()})
        assert len(builds) == 3


async def test_a_sweep_leaves_out_budgets_that_are_too_small() -> None:
    async with running() as client:
        body = {"custom": custom(query="word " * 1500)}
        swept = (await client.post("/assemble/sweep", json=body)).json()
    budgets = [b["report"]["budget_available"] for b in swept["builds"]]
    assert 1000 < budgets[0] < 1700
    assert budgets == [b for b in SLIDER_BUDGETS if b >= budgets[0]]


async def test_a_sweep_never_runs_a_model_for_a_visitor() -> None:
    model = FakeModel()
    async with running(model=model) as client:
        for switch in ("reranker", "history_summary"):
            body = {"custom": custom(), "toggles": {switch: True}}
            response = await client.post("/assemble/sweep", json=body)
            assert response.status_code == 422
            assert "must be off" in response.json()["detail"]
        for body, status in (({}, 422), ({"scenario_id": "x"}, 404)):
            assert (await client.post("/assemble/sweep", json=body)).status_code == status
    assert model.calls == []


def test_the_oldest_response_is_forgotten_first() -> None:
    kept = main.KeptResponses(maxsize=2)
    a, b, c = (("s", budget, Toggles()) for budget in (1, 2, 3))
    kept.set(a, b"a")
    kept.set(b, b"b")
    assert kept.get(a) == b"a"  # now b is the oldest
    kept.set(c, b"c")
    assert (kept.get(a), kept.get(b), kept.get(c)) == (b"a", None, b"c")


async def test_each_switch_changes_the_prompt() -> None:
    def kinds(result: dict[str, Any], section: str) -> set[str]:
        return {d["decision"] for d in result["report"]["decisions"] if d["section"] == section}

    async with running() as client:

        async def build(scenario: str, budget: int, **toggles: Any) -> dict[str, Any]:
            body = {"scenario_id": scenario, "budget": budget, "toggles": toggles}
            response = await client.post("/assemble", json=body)
            assert response.status_code == 200, response.text
            return response.json()

        found = await build("many-tools-agent", 1000)
        blind = await build("many-tools-agent", 1000, tool_retrieval=False)
        name = "geo_distance_calculate"
        assert name in [t["function"]["name"] for t in found["tools"]]
        assert name not in [t["function"]["name"] for t in blind["tools"]]

        assert "truncated" in kinds(await build("research-qa", 1500), "docs")
        whole = await build("research-qa", 1500, compression=False)
        assert kinds(whole, "docs") == {"full", "dropped"}

        summary = await build("long-chat", 700, history_summary=True)
        assert "KTR-4482" in json.dumps(summary["messages"])
        assert "summarized" in kinds(summary, "history")
        assert "summarized" not in kinds(await build("long-chat", 700), "history")

        # The stand-in for the reranker likes nothing here, so every score is the same.
        ranked = await build("research-qa", 1500, reranker=True)
        scores = {d["score"] for d in ranked["report"]["decisions"] if d["section"] == "docs"}
        assert scores == {0.017986}


async def test_without_a_reranker_the_demo_still_works() -> None:
    async with running(reranker=None) as client:
        assert (await client.get("/health")).json()["models_loaded"] is False
        body = {"scenario_id": "research-qa", "budget": 1500, "toggles": {"reranker": True}}
        report = (await client.post("/assemble", json=body)).json()["report"]
    assert "could not be loaded" in " ".join(report["warnings"])
    rovelli = next(d for d in report["decisions"] if d["item_id"] == "Carlo Rovelli")
    assert rovelli["score"] > 0.3  # BM25 stepped in


async def test_custom_input() -> None:
    async with running() as client:
        response = await client.post("/assemble", json={"custom": custom(), "budget": 500})
    result = response.json()
    assert [m["content"] for m in result["messages"]] == [
        "Be brief.",
        '<document id="refunds">\nRefunds take 5 days.\n</document>',
        "Hi, I am Ana.",
        "Hello Ana!",
        "How long do refunds take?",
    ]
    assert result["tools"][0]["function"]["name"] == "issue_refund"


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"budget": 500}, "either 'scenario_id' or 'custom'"),
        ({"budget": 500, "scenario_id": "x", "custom": custom()}, "either"),
        ({"budget": 5, "scenario_id": "long-chat"}, "budget: Input should be greater"),
        ({"budget": 500, "custom": {"query": ""}}, "custom.query"),
        ({"budget": 100, "custom": custom(query="word " * 300)}, "Budget too small"),
        ({"budget": 500, "custom": custom(docs=[{"id": "a", "text": "x"}] * 2)}, "'a'"),
        ({"budget": 500, "custom": custom(typo=1)}, "custom.typo"),
        (
            {
                "budget": 500,
                "custom": custom(
                    history=[{"role": "user", "content": [{"type": "image_url", "image_url": "x"}]}]
                ),
            },
            "custom.history.0.content",
        ),
    ],
)
async def test_bad_input_gets_a_readable_answer(body: dict[str, Any], message: str) -> None:
    async with running() as client:
        response = await client.post("/assemble", json=body)
    assert response.status_code == 422
    assert message in response.json()["detail"]


async def test_an_error_does_not_repeat_the_input() -> None:
    async with running() as client:
        body = {"budget": 500, "custom": custom(docs=[{"id": "a", "text": 5, "note": "private"}])}
        response = await client.post("/assemble", json=body)
    assert response.status_code == 422
    assert "private" not in response.text


async def test_answers_snap_to_the_nearest_step() -> None:
    async with running() as client:
        params = {"scenario_id": "support-bot", "budget": 5000, "strategy": "truncate"}
        answer = (await client.get("/answers", params=params)).json()
        assert answer["budget_step"] == 4000
        assert set(answer) >= {"answer", "correct", "prompt_tokens", "cost_usd", "latency_ms"}
        for wrong, status in (({"strategy": "magic"}, 422), ({"scenario_id": "x"}, 404)):
            assert (await client.get("/answers", params={**params, **wrong})).status_code == status


async def test_all_answers_of_a_scenario() -> None:
    async with running() as client:
        answers = (await client.get("/scenarios/support-bot/answers")).json()
        assert len({(a["strategy"], a["budget_step"]) for a in answers}) == len(answers) == 24
        for answer in answers[::5]:
            strategy = answer.pop("strategy")
            params = {
                "scenario_id": "support-bot",
                "budget": answer["budget_step"],
                "strategy": strategy,
            }
            assert (await client.get("/answers", params=params)).json() == answer
        assert (await client.get("/scenarios/x/answers")).status_code == 404


async def test_only_listed_websites_may_call_the_api() -> None:
    async with running({"allowed_origins": ("https://good.example",)}) as client:
        good = await client.get("/health", headers={"Origin": "https://good.example"})
        bad = await client.get("/health", headers={"Origin": "https://bad.example"})
        asks = {
            "Origin": "https://good.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-user-api-key,content-type",
        }
        preflight = await client.options("/answers/live", headers=asks)
    assert good.headers["access-control-allow-origin"] == "https://good.example"
    assert "access-control-allow-origin" not in bad.headers
    assert preflight.status_code == 200


async def test_logs_have_an_id_but_nothing_a_visitor_wrote(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main.logger.handlers.clear()  # a handler from an earlier test writes to its own output
    async with running() as client:
        capsys.readouterr()
        body = {"budget": 500, "custom": custom(query="my private question", system="private too")}
        response = await client.post(
            "/assemble?note=private", json=body, headers={"X-User-Api-Key": USER_KEY}
        )
        bad = await client.post("/assemble", json={**body, "budget": "private"})
        output = capsys.readouterr().out
    assert (response.status_code, bad.status_code) == (200, 422)
    lines = [json.loads(line) for line in output.splitlines()]
    assert [(line["path"], line["status"]) for line in lines] == [
        ("/assemble", 200),
        ("/assemble", 422),
    ]
    assert lines[0]["request_id"] == response.headers["x-request-id"]
    assert "private" not in output
    assert USER_KEY not in output


async def test_a_crash_is_logged_without_its_message(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def crash(*args: Any) -> Any:
        raise RuntimeError("private text")

    main.logger.handlers.clear()
    async with running() as client:
        monkeypatch.setattr(main, "response_body", crash)
        response = await client.post("/assemble", json={"custom": custom(), "budget": 500})
    output = capsys.readouterr().out
    assert response.status_code == 500
    assert response.headers["x-request-id"] in response.json()["detail"]
    assert '"error": "RuntimeError"' in output and "test_api.py:" in output
    assert "private text" not in output + response.text


def test_the_api_description_is_up_to_date() -> None:
    """If this fails: ``uv run --group demo python -m demo.api.export_openapi``."""
    assert OPENAPI_FILE.read_text(encoding="utf-8") == openapi_text()
