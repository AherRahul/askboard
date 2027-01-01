"""CORS for the AI client endpoints (plan 09 section 4.3): `/mcp`, `/oauth/*` and `/.well-known/*` allow any origin
without credentials, so browser-based clients and the MCP Inspector work. They take bearer tokens only and never
read cookies, so a page on another site gains nothing a client couldn't already do. The app's own /api/v2 is not
touched.
"""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

PATH_PREFIXES = ("/mcp", "/oauth/", "/.well-known/")
ALLOW_HEADERS = (
    "authorization, content-type, accept, mcp-protocol-version, mcp-session-id, last-event-id, mcp-method, mcp-name"
)
EXPOSE_HEADERS = "www-authenticate, mcp-session-id, mcp-protocol-version, retry-after"
ALLOW_METHODS = "GET, POST, DELETE, OPTIONS"


def applies(path: str) -> bool:
    return path == "/mcp" or path.startswith(PATH_PREFIXES)


class AiClientCorsMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not applies(scope.get("path", "")):
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        origin = headers.get(b"origin")
        if scope["method"] == "OPTIONS" and b"access-control-request-method" in headers:
            await send(
                {
                    "type": "http.response.start",
                    "status": 204,
                    "headers": [
                        (b"access-control-allow-origin", b"*"),
                        (b"access-control-allow-methods", ALLOW_METHODS.encode()),
                        (b"access-control-allow-headers", ALLOW_HEADERS.encode()),
                        (b"access-control-max-age", b"600"),
                        (b"vary", b"origin"),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": b""})
            return
        if origin is None:
            await self.app(scope, receive, send)
            return

        async def with_cors(message: Message) -> None:
            if message["type"] == "http.response.start":
                extra = [
                    (b"access-control-allow-origin", b"*"),
                    (b"access-control-expose-headers", EXPOSE_HEADERS.encode()),
                ]
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        await self.app(scope, receive, with_cors)
