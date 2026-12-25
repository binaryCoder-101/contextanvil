"""One JSON line per request, with an id that the visitor sees too.

Bodies, headers, query strings and exception texts are never logged: they can contain a
visitor's own text or API key.
"""

from __future__ import annotations

import json
import logging
import sys
import time
import traceback
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "x-request-id"
FIELDS = ("method", "path", "status", "ms", "error", "where")

logger = logging.getLogger("contextanvil.demo")
_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


class JsonFormatter(logging.Formatter):
    """A log record as one line of JSON, with only the fields named in :data:`FIELDS`."""

    def format(self, record: logging.LogRecord) -> str:
        line: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "message": record.getMessage(),
            "request_id": _request_id.get(),
        }
        line.update({f: getattr(record, f) for f in FIELDS if hasattr(record, f)})
        return json.dumps({k: v for k, v in line.items() if v is not None})


class QuietHandler(logging.StreamHandler[Any]):
    """If a line cannot be written, Python prints a report that includes the exception being
    handled at that moment, and a provider's exception can quote a key. So: no report."""

    def handleError(self, record: logging.LogRecord) -> None:
        pass


def set_up_logging() -> None:
    """Send the demo's log lines to standard output, where hosting services collect them."""
    if not logger.handlers:
        handler = QuietHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


class RequestLog:
    """ASGI middleware: gives each request an id, logs it, and turns a crash into a plain 500."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex
        token = _request_id.set(request_id)
        start = time.perf_counter()
        status = 0

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                header = (REQUEST_ID_HEADER.encode(), request_id.encode())
                message = {**message, "headers": [*message.get("headers", ()), header]}
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception as exc:
            frame = traceback.extract_tb(exc.__traceback__)[-1]
            where = f"{frame.filename}:{frame.lineno}"
            logger.error("crash", extra={"error": type(exc).__name__, "where": where})
            if status == 0:
                body = {"detail": f"Something went wrong. Request id: {request_id}"}
                await JSONResponse(body, status_code=500)(scope, receive, send_with_id)
        finally:
            logger.info(
                "request",
                extra={
                    "method": scope["method"],
                    "path": scope["path"],
                    "status": status,
                    "ms": round((time.perf_counter() - start) * 1000, 1),
                },
            )
            _request_id.reset(token)
