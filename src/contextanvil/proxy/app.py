"""The proxy: a server that takes OpenAI chat requests, makes the prompt fit, and forwards it.

An app that already talks to OpenAI only has to change its base URL. The proxy uses the
provider keys of its own environment, so whoever can reach it spends your money. Therefore:

* without a key of its own it only answers requests addressed to this computer, and only JSON
  requests, which a website open in your browser cannot send;
* it forwards a fixed list of options. Others are refused; ``api_base``, for example, would let
  a caller send your provider key to a server of their choice.
"""

from __future__ import annotations

import asyncio
import hmac
import importlib
import json
import logging
import threading
import uuid
from collections import OrderedDict
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from typing import Any, cast

from pydantic import ValidationError

from contextanvil.assembler import Assembler
from contextanvil.budget import Budget
from contextanvil.config import AssemblerConfig
from contextanvil.errors import (
    BudgetInfeasibleError,
    ContextAnvilError,
    InputError,
    MissingExtraError,
)
from contextanvil.integrations.litellm import call_arguments, keep_needed_tools, load_litellm
from contextanvil.integrations.messages import from_messages
from contextanvil.report import Report

logger = logging.getLogger(__name__)

Upstream = Callable[..., Awaitable[Any]]
"""Called with the arguments of ``litellm.acompletion``; returns its response or stream."""

REPORT_HEADER = "x-contextanvil-report-id"
MAX_REPORTS = 500
MAX_ASSEMBLERS = 32
LOCAL_HOSTS = ["localhost", "127.0.0.1"]
FORWARDED = frozenset(
    {
        "audio",
        "frequency_penalty",
        "logit_bias",
        "logprobs",
        "max_completion_tokens",
        "max_tokens",
        "modalities",
        "n",
        "parallel_tool_calls",
        "prediction",
        "presence_penalty",
        "prompt_cache_key",
        "prompt_cache_retention",
        "reasoning_effort",
        "response_format",
        "safety_identifier",
        "seed",
        "service_tier",
        "stop",
        "store",
        "stream",
        "stream_options",
        "temperature",
        "tool_choice",
        "top_logprobs",
        "top_p",
        "user",
        "verbosity",
        "web_search_options",
    }
)
"""Options of OpenAI's chat API that are passed on unchanged."""


class ReportStore:
    """Keeps the latest reports in memory, by id.

    Example:
        >>> store = ReportStore(maxlen=1)
        >>> store.get("unknown") is None
        True
    """

    def __init__(self, maxlen: int = MAX_REPORTS) -> None:
        self._maxlen = maxlen
        self._reports: OrderedDict[str, Report] = OrderedDict()
        self._lock = threading.Lock()

    def add(self, report: Report) -> str:
        report_id = uuid.uuid4().hex  # not guessable: reports quote the prompt
        with self._lock:
            self._reports[report_id] = report
            while len(self._reports) > self._maxlen:
                self._reports.popitem(last=False)
        return report_id

    def get(self, report_id: str) -> Report | None:
        with self._lock:
            return self._reports.get(report_id)


class _RequestError(Exception):
    def __init__(self, status: int, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.status, self.message, self.code = status, message, code


def _error_body(message: str, code: str | None, kind: str = "invalid_request_error") -> Any:
    """An error in the shape that OpenAI's client libraries understand."""
    return {"error": {"message": message, "type": kind, "param": None, "code": code}}


def _describe(exc: Exception) -> tuple[int, Any]:
    """The HTTP status and body for an error."""
    if isinstance(exc, _RequestError):
        return exc.status, _error_body(exc.message, exc.code)
    if isinstance(exc, BudgetInfeasibleError):
        return 400, _error_body(str(exc), "context_length_exceeded")
    if isinstance(exc, ContextAnvilError):
        return 400, _error_body(str(exc), None)
    status = getattr(exc, "status_code", None)
    if isinstance(status, int) and 400 <= status < 600:  # LiteLLM's errors have the provider's
        return status, _error_body(str(exc), None, "upstream_error")
    logger.exception("request failed", exc_info=exc)
    return 500, _error_body("the proxy failed; its log has the details", None, "server_error")


class _Assemblers:
    """One assembler per model and budget, created when it is first needed."""

    def __init__(self, config: AssemblerConfig) -> None:
        self._config = config
        self._made: OrderedDict[tuple[str, str], Assembler] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, model: str, budget: Budget | None) -> Assembler:
        key = (model, budget.model_dump_json() if budget is not None else "")
        with self._lock:
            if key not in self._made:
                self._made[key] = Assembler(model, budget, self._config)
                if len(self._made) > MAX_ASSEMBLERS:
                    self._made.popitem(last=False)
            self._made.move_to_end(key)
            return self._made[key]


def _own_options(body: Mapping[str, Any]) -> tuple[Any, Budget | None]:
    """The documents and budget from the ``contextanvil`` field."""
    raw: object = body.get("contextanvil") or {}
    if not isinstance(raw, Mapping):
        raise _RequestError(400, "'contextanvil' must be an object")
    own = cast(Mapping[str, Any], raw)
    if unknown := sorted(set(own) - {"docs", "budget"}):
        raise _RequestError(400, f"'contextanvil' has unknown fields {unknown}")
    if own.get("budget") is None:
        return own.get("docs"), None
    try:
        return own.get("docs"), Budget.model_validate(own["budget"])
    except ValidationError as exc:
        raise _RequestError(400, f"invalid budget: {exc.errors()[0]['msg']}") from exc


def _dump(response: Any) -> dict[str, Any]:
    """LiteLLM's response or stream chunk as JSON data, without its many empty extra fields."""
    data: dict[str, Any] = response.model_dump(mode="json", exclude_none=True)
    for choice in data.get("choices", []):
        choice.setdefault("finish_reason", None)  # these two may be null but must be present
        if "message" in choice:
            choice["message"].setdefault("content", None)
    return data


async def _events(stream: Any) -> AsyncIterator[str]:
    """LiteLLM's stream as server-sent events, in OpenAI's format."""
    try:
        async for chunk in stream:
            yield f"data: {json.dumps(_dump(chunk), ensure_ascii=False)}\n\n"
    except Exception as exc:  # the status 200 is already sent, so the error goes into the stream
        yield f"data: {json.dumps(_describe(exc)[1], ensure_ascii=False)}\n\n"
        return
    yield "data: [DONE]\n\n"


def create_app(
    config: AssemblerConfig | None = None,
    *,
    upstream: Upstream | None = None,
    api_key: str | None = None,
) -> Any:
    """The proxy as a FastAPI app.

    ``config`` is used for every request; the request's ``model`` and ``contextanvil.budget``
    replace the ones in it. ``upstream`` stands in for ``litellm.acompletion``, for tests. With
    ``api_key``, callers must send it as ``Authorization: Bearer <key>``.
    """
    try:
        fastapi: Any = importlib.import_module("fastapi")
        responses: Any = importlib.import_module("fastapi.responses")
        trusted: Any = importlib.import_module("fastapi.middleware.trustedhost")
    except ImportError as exc:
        raise MissingExtraError("proxy", "The proxy") from exc
    send: Upstream = upstream if upstream is not None else load_litellm().acompletion
    base = config if config is not None else AssemblerConfig()
    assemblers, reports = _Assemblers(base), ReportStore()

    def authorize(request: Any) -> None:
        if api_key is None:
            return
        given = str(request.headers.get("authorization", ""))
        if not hmac.compare_digest(given.encode(), f"Bearer {api_key}".encode()):
            raise _RequestError(401, "wrong or missing proxy key", "invalid_api_key")

    async def read(request: Any) -> dict[str, Any]:
        kind = str(request.headers.get("content-type", "")).partition(";")[0].strip().lower()
        if kind != "application/json":  # a browser asks for permission first, and gets none
            raise _RequestError(415, "send the request as application/json")
        try:
            body: object = await request.json()
        except ValueError as exc:
            raise _RequestError(400, "the request body is not valid JSON") from exc
        if not isinstance(body, dict):
            raise _RequestError(400, "the request body must be a JSON object")
        fields = cast(dict[str, Any], body)
        known = FORWARDED | {"model", "messages", "tools", "contextanvil"}
        if unknown := sorted(set(fields) - known):
            raise _RequestError(400, f"unsupported fields {unknown}", "unsupported_field")
        return fields

    async def complete(request: Any) -> Any:
        headers: dict[str, str] = {}
        try:
            authorize(request)
            body = await read(request)
            model = body.get("model") or base.model
            if not isinstance(model, str):
                raise _RequestError(400, "'model' is missing")
            messages: object = body.get("messages")
            if not isinstance(messages, list):
                raise InputError("'messages' must be a list")
            docs, budget = _own_options(body)
            options = {key: value for key, value in body.items() if key in FORWARDED}
            # In a thread, because the first use of a config may load a model.
            assembler = await asyncio.to_thread(assemblers.get, model, budget)
            chat = from_messages(cast(list[Any], messages))
            tools = keep_needed_tools(
                body.get("tools"), options.get("tool_choice"), chat["history"]
            )
            result = await assembler.abuild(**chat, docs=docs, tools=tools)
            arguments, report = call_arguments(result, options)
            headers[REPORT_HEADER] = reports.add(report)
            response = await send(model=model, **arguments)
            if options.get("stream"):
                return responses.StreamingResponse(
                    _events(response),
                    media_type="text/event-stream",
                    headers={**headers, "cache-control": "no-cache"},
                )
            return responses.JSONResponse(_dump(response), headers=headers)
        except Exception as exc:
            status, error = _describe(exc)
            return responses.JSONResponse(error, status_code=status, headers=headers)

    async def report_by_id(request: Any) -> Any:
        try:
            authorize(request)
            report = reports.get(request.path_params["report_id"])
            if report is None:
                raise _RequestError(404, "no such report; only the latest ones are kept")
            return responses.JSONResponse(report.to_dict())
        except _RequestError as exc:
            status, error = _describe(exc)
            return responses.JSONResponse(error, status_code=status)

    app = fastapi.FastAPI(title="ContextAnvil proxy", openapi_url=None)
    if api_key is None:
        app.add_middleware(trusted.TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
    # Plain routes: the request is checked above, because its fields are OpenAI's, not ours.
    app.add_route("/v1/chat/completions", complete, methods=["POST"])
    app.add_route("/v1/contextanvil/reports/{report_id}", report_by_id, methods=["GET"])
    return app
