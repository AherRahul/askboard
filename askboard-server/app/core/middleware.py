"""Request context middleware (plan 6.4, items 1 and 7).

For every HTTP request: make a request id (uuid4 as 32 hex), return it in X-Request-ID, write one
access log line (request id, organization id, user id, method, path, status, duration), and turn
any exception that escapes the app into the 500 error envelope.
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.audit import audit_context_var
from app.core.context import log_fields_var, request_id_var
from app.core.envelope import error_body
from app.core.logging import get_logger

log = get_logger("dataviz.access")

INTERNAL_MESSAGE = "Something went wrong. Try again, and quote the request ID if it keeps happening."


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid.uuid4().hex
        request_id_var.set(request_id)
        fields: dict[str, Any] = {}
        log_fields_var.set(fields)
        # Who and where, for audit entries (phase 07): the actor is added once the session is read.
        client = scope.get("client")
        headers = dict(scope.get("headers") or [])
        audit_context_var.set(
            {
                "ip": client[0] if client else None,
                "user_agent": (headers.get(b"user-agent") or b"").decode("latin-1")[:500] or None,
            }
        )
        started = time.perf_counter()
        status = 500
        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status = message["status"]
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode()))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            log.exception("request.unhandled_error", method=scope["method"], path=scope["path"])
            if not response_started:
                body = json.dumps(error_body("internal_error", INTERNAL_MESSAGE)).encode()
                await send_wrapper(
                    {
                        "type": "http.response.start",
                        "status": 500,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode()),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
        finally:
            log.info(
                "request",
                method=scope["method"],
                path=scope["path"],
                status=status,
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
                organization_id=fields.get("organization_id"),
                user_id=fields.get("user_id"),
            )
