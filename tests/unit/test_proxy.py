"""The proxy, with a fake upstream. Needs the extra ``proxy``; nothing leaves this computer."""

from __future__ import annotations

import json
from typing import Any

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from contextanvil import Assembler, AssemblerConfig, Budget
from contextanvil.proxy import app as proxy
from contextanvil.proxy.__main__ import main

URL = "/v1/chat/completions"
QUESTION = {"role": "user", "content": "How long do refunds take?"}


class Reply:
    """Looks like LiteLLM's response object."""

    def __init__(self, **data: Any) -> None:
        self.data = data

    def model_dump(self, mode: str, exclude_none: bool) -> dict[str, Any]:
        return json.loads(json.dumps(self.data))


class Upstream:
    def __init__(self, error: Exception | None = None, broken_stream: bool = False) -> None:
        self.calls: list[dict[str, Any]] = []
        self.error, self.broken_stream = error, broken_stream

    async def __call__(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        if kwargs.get("stream"):
            return self.chunks()
        return Reply(id="r", choices=[{"index": 0, "message": {"role": "assistant"}}])

    async def chunks(self) -> Any:
        for word in ("Five", " days", "é"):
            yield Reply(id="r", choices=[{"index": 0, "delta": {"content": word}}])
        if self.broken_stream:
            raise RuntimeError("secret detail")


def client(upstream: Upstream, **kwargs: Any) -> TestClient:
    config = AssemblerConfig.from_dict({"model": "gpt-4o-mini", "budget": {"total": 300}})
    app = proxy.create_app(config, upstream=upstream, **kwargs)
    return TestClient(app, base_url="http://localhost:8787")


def test_a_request_is_shortened_forwarded_and_explained() -> None:
    upstream = Upstream()
    http = client(upstream)
    docs = ["Refunds take 5 business days."] + [f"Refunds topic {i}. " * 30 for i in range(9)]
    body = {
        "model": "gpt-4o",
        "messages": [{"role": "system", "content": "Be brief."}, QUESTION],
        "temperature": 0,
        "contextanvil": {"docs": docs, "budget": {"total": 200, "reserve_output": 50}},
    }
    response = http.post(URL, json=body)
    assert response.status_code == 200
    message = response.json()["choices"][0]
    assert message == {
        "index": 0,
        "message": {"role": "assistant", "content": None},
        "finish_reason": None,
    }
    (sent,) = upstream.calls
    assert (sent["model"], sent["temperature"]) == ("gpt-4o", 0)
    assert set(sent) == {"model", "messages", "temperature"}
    assert (sent["messages"][0]["content"], sent["messages"][-1]) == ("Be brief.", QUESTION)

    report = http.get(f"/v1/contextanvil/reports/{response.headers[proxy.REPORT_HEADER]}").json()
    assert report["model"] == "gpt-4o"
    assert report["tokens_after"] <= report["budget_available"] == 150
    assert sum(d["decision"] == "dropped" for d in report["decisions"]) > 0
    assert http.get("/v1/contextanvil/reports/unknown").status_code == 404


def test_the_config_gives_the_default_model_and_budget() -> None:
    upstream = Upstream()
    http = client(upstream)
    response = http.post(URL, json={"messages": [QUESTION]})
    assert upstream.calls[0]["model"] == "gpt-4o-mini"
    report = http.get(f"/v1/contextanvil/reports/{response.headers[proxy.REPORT_HEADER]}").json()
    assert report["budget_total"] == 300


def test_agent_steps_stay_after_the_question() -> None:
    call = {"id": "c", "type": "function", "function": {"name": "f", "arguments": "{}"}}
    steps = [
        {"role": "assistant", "content": None, "tool_calls": [call]},
        {"role": "tool", "tool_call_id": "c", "content": "5 days"},
    ]
    tool = {"type": "function", "function": {"name": "f", "parameters": {"type": "object"}}}
    upstream = Upstream()
    client(upstream).post(URL, json={"messages": [QUESTION, *steps], "tools": [tool]})
    assert upstream.calls[0]["messages"] == [QUESTION, *steps]


def test_streaming() -> None:
    http = client(Upstream())
    response = http.post(URL, json={"messages": [QUESTION], "stream": True})
    assert response.headers["content-type"].startswith("text/event-stream")
    assert proxy.REPORT_HEADER in response.headers
    events = response.text.strip().split("\n\n")
    assert events[-1] == "data: [DONE]"
    chunks = [json.loads(e.removeprefix("data: ")) for e in events[:-1]]
    assert "".join(c["choices"][0]["delta"]["content"] for c in chunks) == "Five daysé"


def test_an_error_in_the_middle_of_a_stream_is_sent_as_an_event() -> None:
    http = client(Upstream(broken_stream=True))
    text = http.post(URL, json={"messages": [QUESTION], "stream": True}).text
    assert '"type": "server_error"' in text
    assert "[DONE]" not in text
    assert "secret detail" not in text


@pytest.mark.parametrize(
    ("change", "status", "expected"),
    [
        ({"messages": None}, 400, "must be a list"),
        ({"messages": [{"role": "system", "content": "x"}]}, 400, "no user message"),
        ({"messages": ["hi"]}, 400, "messages[0]"),
        ({"tools": [1], "tool_choice": {"function": {"name": "f"}}}, 400, "'f'"),
        ({"tools": "f"}, 400, "tools must be a list"),
        ({"model": 5}, 400, "'model'"),
        ({"model": "my-model", "contextanvil": {"budget": {"total": 0}}}, 400, "invalid budget"),
        ({"contextanvil": []}, 200, ""),
        ({"contextanvil": "x"}, 400, "must be an object"),
        ({"contextanvil": {"doc": []}}, 400, "['doc']"),
        ({"contextanvil": {"docs": [5]}}, 400, "docs[0]"),
        ({"contextanvil": {"budget": {"total": 5}}}, 400, "context_length_exceeded"),
        ({"model": "gpt-4", "contextanvil": {"budget": {"total": 9000}}}, 400, "context window"),
        ({"api_base": "http://evil.example"}, 400, "['api_base']"),
        ({"api_key": "x", "mock_response": "x"}, 400, "unsupported_field"),
        ({"functions": []}, 400, "['functions']"),
    ],
)
def test_bad_requests_are_explained(change: dict[str, Any], status: int, expected: str) -> None:
    upstream = Upstream()
    response = client(upstream).post(URL, json={"messages": [QUESTION], **change})
    assert response.status_code == status
    assert expected in response.text
    assert len(upstream.calls) == (status == 200)
    if status != 200:
        assert set(response.json()["error"]) == {"message", "type", "param", "code"}


def test_only_json_objects_are_read() -> None:
    http = client(Upstream())
    text = json.dumps({"messages": [QUESTION]})
    # A website can send text/plain to this computer without asking the browser first.
    assert http.post(URL, content=text, headers={"content-type": "text/plain"}).status_code == 415
    headers = {"content-type": "application/json; charset=utf-8"}
    assert http.post(URL, content=text, headers=headers).status_code == 200
    assert http.post(URL, content="{", headers=headers).status_code == 400
    assert http.post(URL, content="[]", headers=headers).status_code == 400


def test_other_host_names_are_refused_without_a_key() -> None:
    http = client(Upstream())
    body = {"messages": [QUESTION]}
    assert http.post(URL, json=body, headers={"host": "evil.example"}).status_code == 400


def test_a_key_protects_both_routes() -> None:
    upstream = Upstream()
    http = client(upstream, api_key="s3cret")
    body = {"messages": [QUESTION]}
    for headers in ({}, {"authorization": "Bearer wrong"}, {"authorization": "s3cret"}):
        assert http.post(URL, json=body, headers=headers).status_code == 401
        assert http.get("/v1/contextanvil/reports/x", headers=headers).status_code == 401
    assert upstream.calls == []
    good = {"authorization": "Bearer s3cret", "host": "proxy.example"}
    assert http.post(URL, json=body, headers=good).status_code == 200


def test_upstream_errors_keep_their_status() -> None:
    error = RuntimeError("slow down")
    error.status_code = 429  # type: ignore[attr-defined]
    response = client(Upstream(error)).post(URL, json={"messages": [QUESTION]})
    assert (response.status_code, response.json()["error"]["message"]) == (429, "slow down")
    assert proxy.REPORT_HEADER in response.headers
    response = client(Upstream(RuntimeError("secret detail"))).post(
        URL, json={"messages": [QUESTION]}
    )
    assert response.status_code == 500
    assert "secret detail" not in response.text


def test_reports_and_assemblers_are_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    store = proxy.ReportStore(maxlen=2)
    report = Assembler("gpt-4o-mini", Budget(total=50)).build("q").report
    ids = [store.add(report) for _ in range(3)]
    assert [store.get(i) is None for i in ids] == [True, False, False]

    monkeypatch.setattr(proxy, "MAX_ASSEMBLERS", 2)
    made = proxy._Assemblers(AssemblerConfig())
    first = made.get("gpt-4o", Budget(total=100))
    assert made.get("gpt-4o", Budget(total=100)) is first
    made.get("gpt-4o", Budget(total=101))
    made.get("gpt-4o-mini", Budget(total=100))
    assert made.get("gpt-4o", Budget(total=100)) is not first


def test_real_litellm_replies_have_openai_format(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    litellm = pytest.importorskip("litellm")

    async def mocked(**kwargs: Any) -> Any:
        return await litellm.acompletion(**kwargs, mock_response="Five days.")

    http = TestClient(proxy.create_app(upstream=mocked), base_url="http://127.0.0.1")
    body = {"model": "gpt-4o-mini", "messages": [QUESTION]}
    reply = http.post(URL, json=body).json()
    assert reply["object"] == "chat.completion"
    assert reply["choices"][0]["message"]["content"] == "Five days."
    text = http.post(URL, json={**body, "stream": True}).text
    chunks = [json.loads(e[6:]) for e in text.strip().split("\n\n")[:-1]]
    assert "".join(c["choices"][0]["delta"].get("content") or "" for c in chunks) == "Five days."
    assert chunks[-1]["choices"][0]["finish_reason"] == "stop"


def test_command_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Any
) -> None:
    uvicorn = pytest.importorskip("uvicorn")
    pytest.importorskip("litellm")
    started: list[dict[str, Any]] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kwargs: started.append(kwargs))
    monkeypatch.delenv("CONTEXTANVIL_PROXY_KEY", raising=False)
    config = tmp_path / "c.yaml"
    config.write_text("model: gpt-4o-mini\n")
    assert main(["--config", str(config), "--port", "9000"]) == 0
    for bad in (["--host", "0.0.0.0"], ["--config", str(tmp_path / "missing.yaml")]):
        with pytest.raises(SystemExit):
            main(bad)
    assert "CONTEXTANVIL_PROXY_KEY" in capsys.readouterr().err
    monkeypatch.setenv("CONTEXTANVIL_PROXY_KEY", "s3cret")
    assert main(["--host", "0.0.0.0"]) == 0
    assert started == [{"host": "127.0.0.1", "port": 9000}, {"host": "0.0.0.0", "port": 8787}]
