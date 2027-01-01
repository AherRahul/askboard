"""The /mcp endpoint (plan 09 sections 4.3, 4.8, 4.13 and 6.8): Streamable HTTP on each workspace's host, bearer keys
and tokens only.

Every request is checked on its own, before the MCP SDK sees it:

1. the host names a workspace (the root host gets 404);
2. `Authorization: Bearer` holds a live personal key (`aidv_pat_`) or OAuth access token (`aidv_oat_`) of that
   workspace; anything else is 401 with `WWW-Authenticate` pointing at the protected-resource document, so OAuth
   clients discover sign-in;
3. the workspace isn't suspended, AI connectors are on, the module isn't switched off, and the member still belongs
   and holds Connect AI Clients (403 with OAuth-style JSON otherwise);
4. at most 120 requests a minute and 4 at once per connection (429 with Retry-After).

Then a fresh stateless `StreamableHTTPSessionManager` serves the one request (no server session, no lifespan
hook needed); the handlers in `app/mcp/server.py` read who is calling from `request.state.mcp`. Cookies are never
read here. `last_used_at` and `last_ip` are written at most once a minute.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

import anyio
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import select
from starlette.requests import HTTPConnection, Request
from starlette.responses import JSONResponse, Response
from starlette.types import Message, Receive, Scope, Send

from app.ai.tools.base import Caller
from app.core import audit, clock
from app.core.logging import get_logger
from app.core.redis import get_redis
from app.db import new_session
from app.governance import access
from app.mcp import connections, gate, hosts, policy, secrets
from app.models import McpConnection
from app.plans import service as plans

log = get_logger("dataviz.mcp")

STATE_KEY = "mcp"
PER_MINUTE = 120
AT_ONCE = 4
WAIT_FOR_SLOT = 10.0  # seconds a fifth call waits before 429
MAX_BODY = 4 * 1024 * 1024

NO_TOKEN = "Send a personal API key or sign in to use this workspace's AI connectors."  # noqa: S105 - a message
REVOKED = "This key or sign-in was revoked or has expired."
KEY_EXPIRED = "This key has expired. Create a new one."
SUSPENDED = "This workspace is suspended. Contact your admin."
API_KEYS = "service.api_keys"  # the plan feature personal keys need (phase 12)
MODULE_OFF = "AI connectors are switched off for this workspace."
NO_RIGHT = "Your role doesn't include Connect AI Clients."
TOO_MANY = "Too many requests from this connection. Wait a moment and try again."
BUSY = "This connection is already running 4 calls. Wait for one to finish."
NOT_HERE = "There's no AI connector at this address. Use your workspace's address."


@dataclass(frozen=True)
class McpIdentity:
    """Who is calling, set on the request for the MCP handlers."""

    organization_id: int
    user_id: int
    connection_id: int
    client_label: str
    workspace: hosts.WorkspaceHost

    def caller(self) -> Caller:
        return Caller(
            organization_id=self.organization_id,
            user_id=self.user_id,
            through="mcp",
            connection_id=self.connection_id,
            client_label=self.client_label,
        )


# --- Replies --------------------------------------------------------------------------------------------------


def _oauth_error(status: int, error: str, description: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"error": error, "error_description": description}, status_code=status, headers=headers)


def unauthorized(base_url: str, description: str, token_sent: bool) -> JSONResponse:
    """401 that tells OAuth clients where sign-in starts (RFC 9728)."""
    challenge = f'Bearer resource_metadata="{base_url}/.well-known/oauth-protected-resource/mcp"'
    if token_sent:
        challenge += f', error="invalid_token", error_description="{description}"'
    error = "invalid_token" if token_sent else "invalid_request"
    return _oauth_error(401, error, description, {"WWW-Authenticate": challenge})


# --- Who is calling -------------------------------------------------------------------------------------------


def _bearer(conn: HTTPConnection) -> str | None:
    header = conn.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return None
    return value.strip()


def _client_ip(conn: HTTPConnection) -> str | None:
    """The peer address as the server sees it (behind a trusted proxy, uvicorn's proxy headers set it); a raw
    X-Forwarded-For isn't trusted here. None when it isn't an IP address."""
    return audit.clean_ip(conn.client.host if conn.client else None)


def _find_connection(db: Any, organization_id: int, token: str) -> McpConnection | None:
    if secrets.looks_like(token, secrets.PAT_PREFIX):
        return db.scalar(
            select(McpConnection).where(
                McpConnection.organization_id == organization_id,
                McpConnection.key_hash == secrets.fingerprint(token),
            )
        )
    if secrets.looks_like(token, secrets.ACCESS_PREFIX):
        from app.mcp import oauth  # the sign-in server (agent-built module); loaded when used

        found: McpConnection | None = oauth.connection_for_access_token(db, organization_id, token)
        return found
    return None


def _touch(db: Any, row: McpConnection, ip: str | None) -> None:
    """`last_used_at` and `last_ip`, at most once a minute per connection."""
    try:
        fresh = get_redis().set(f"mcp:seen:{row.id}", "1", nx=True, ex=60)
    except Exception:  # Redis down: skip the write rather than fail the call
        return
    if fresh:
        row.last_used_at = clock.now()
        if ip:
            row.last_ip = ip
        db.commit()


def authenticate(conn: HTTPConnection) -> McpIdentity | Response:
    """The checks of 4.3, in order. Sync: run it in a worker thread."""
    db = new_session()
    try:
        db.info["platform"] = True  # the host lookup reads organizations before the workspace is known
        found = hosts.resolve(db, conn)
        if found is None:
            return _oauth_error(404, "not_found", NOT_HERE)
        db.info.pop("platform", None)
        db.info["organization_id"] = found.organization_id
        token = _bearer(conn)
        if token is None:
            return unauthorized(found.base_url, NO_TOKEN, token_sent=False)
        row = _find_connection(db, found.organization_id, token)
        if row is None:
            return unauthorized(found.base_url, REVOKED, token_sent=True)
        if not gate.live(row):
            expired = row.ended_at is None and row.kind == "personal_key"
            return unauthorized(found.base_url, KEY_EXPIRED if expired else REVOKED, token_sent=True)
        if found.is_suspended:
            return _oauth_error(403, "workspace_suspended", SUSPENDED)
        if plans.is_locked(db, found.organization_id):  # phase 12: a suspension says so first
            return _oauth_error(403, "workspace_locked", plans.LOCKED)
        if row.kind == "personal_key" and not plans.feature_enabled(db, found.organization_id, API_KEYS):
            return _oauth_error(403, "plan_feature", plans.feature_error(API_KEYS).message)
        if not policy.read(db, found.organization_id).enabled:
            return _oauth_error(403, "connectors_off", gate.CONNECTORS_OFF)
        if "mcp.mcp" in access.switched_off(db, found.organization_id):
            return _oauth_error(403, "feature_disabled", MODULE_OFF)
        identity = McpIdentity(found.organization_id, row.user_id, row.id, connections.label(db, row), found)
        from app.ai.tools.runner import build_auth  # imported late: the runner imports the API dependencies

        auth, why = build_auth(db, identity.caller())
        if auth is None:
            return unauthorized(found.base_url, why or REVOKED, token_sent=True)
        if not auth.can("mcp.execute"):
            return _oauth_error(403, "insufficient_scope", NO_RIGHT)
        _touch(db, row, _client_ip(conn))
        db.commit()  # the policy row is made on its first read
        return identity
    finally:
        db.close()


# --- Limits ---------------------------------------------------------------------------------------------------


def _over_rate(connection_id: int) -> int | None:
    """Seconds until the next minute when this connection used its 120 requests, else None."""
    now = time.time()
    minute = int(now // 60)
    key = f"mcp:rl:{connection_id}:{minute}"
    try:
        client = get_redis()
        count = int(client.incr(key))
        if count == 1:
            client.expire(key, 120)
    except Exception:
        return None
    if count > PER_MINUTE:
        return max(1, int((minute + 1) * 60 - now))
    return None


def _take_slot(connection_id: int) -> bool:
    key = f"mcp:busy:{connection_id}"
    client = get_redis()
    count = int(client.incr(key))
    client.expire(key, 300)  # a crashed worker can't hold a slot for ever
    if count > AT_ONCE:
        client.decr(key)
        return False
    return True


def _free_slot(connection_id: int) -> None:
    try:
        get_redis().decr(f"mcp:busy:{connection_id}")
    except Exception:
        log.warning("mcp.slot_not_freed", connection_id=connection_id)


async def _wait_for_slot(connection_id: int) -> bool | None:
    """True when a slot was taken, False after waiting 10 s, None when Redis is down (no limit then)."""
    deadline = time.monotonic() + WAIT_FOR_SLOT
    while True:
        try:
            if await anyio.to_thread.run_sync(_take_slot, connection_id):
                return True
        except Exception:
            return None
        if time.monotonic() >= deadline:
            return False
        await anyio.sleep(0.25)


# --- The body ---------------------------------------------------------------------------------------------------


async def _read_body(receive: Receive) -> bytes | None:
    """The whole request body (None when it is larger than MAX_BODY)."""
    chunks: list[bytes] = []
    size = 0
    while True:
        message = await receive()
        if message["type"] != "http.request":
            break
        chunk = message.get("body", b"")
        size += len(chunk)
        if size > MAX_BODY:
            return None
        chunks.append(chunk)
        if not message.get("more_body", False):
            break
    return b"".join(chunks)


def _replay(body: bytes, receive: Receive) -> Receive:
    """A `receive` that hands the body over once, then passes through (disconnects)."""
    sent = False

    async def replay() -> Message:
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return await receive()

    return replay


def _note_client(body: bytes, connection_id: int) -> str | None:
    """On `initialize`, remember the client's name (AI Activity's "Claude Code · Laptop"). Returns the method."""
    try:
        message = json.loads(body)
    except ValueError:
        return None
    if not isinstance(message, dict):
        return "batch" if isinstance(message, list) else None
    method = message.get("method")
    if method == "initialize":
        info = (message.get("params") or {}).get("clientInfo") or {}
        name = info.get("title") or info.get("name")
        if isinstance(name, str) and name.strip():
            try:
                connections.remember_client(connection_id, name.strip()[:80])
            except Exception:
                log.warning("mcp.client_not_noted", connection_id=connection_id)
    return method if isinstance(method, str) else None


# --- The endpoint ------------------------------------------------------------------------------------------------


class McpEndpoint:
    """An ASGI app mounted at exactly /mcp (a Route, not a Mount, so POST /mcp isn't redirected to /mcp/)."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        conn = HTTPConnection(scope)
        found = await anyio.to_thread.run_sync(authenticate, conn)
        if isinstance(found, Response):
            await found(scope, receive, send)
            return
        if scope["method"] != "POST":
            await Response(status_code=405, headers={"Allow": "POST"})(scope, receive, send)
            return
        wait = await anyio.to_thread.run_sync(_over_rate, found.connection_id)
        if wait is not None:
            await _oauth_error(429, "rate_limited", TOO_MANY, {"Retry-After": str(wait)})(scope, receive, send)
            return
        body = await _read_body(receive)
        if body is None:
            await _oauth_error(413, "too_large", "That request is too large.")(scope, receive, send)
            return
        method = await anyio.to_thread.run_sync(_note_client, body, found.connection_id)
        slot = await _wait_for_slot(found.connection_id)
        if slot is False:
            await _oauth_error(429, "too_many_at_once", BUSY, {"Retry-After": "5"})(scope, receive, send)
            return
        scope.setdefault("state", {})[STATE_KEY] = found
        started = time.monotonic()
        try:
            manager = StreamableHTTPSessionManager(
                server_app(),
                json_response=True,
                stateless=True,
                # Hosts and origins are checked above (workspace host, bearer tokens only, any origin by design).
                security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=False),
            )
            async with manager.run():
                await manager.handle_request(scope, _replay(body, receive), send)
        finally:
            if slot:
                await anyio.to_thread.run_sync(_free_slot, found.connection_id)
            log.info(
                "mcp.request",
                organization_id=found.organization_id,
                connection_id=found.connection_id,
                method=method,
                duration_ms=int((time.monotonic() - started) * 1000),
            )


def server_app() -> Any:
    from app.mcp.server import SERVER  # the handlers import the tool registry; load them on first use

    return SERVER


def identity_of(request: Request | None) -> McpIdentity:
    """The caller the endpoint put on the request (the handlers' way in)."""
    if request is None:
        raise RuntimeError("MCP handler called without its HTTP request")
    found = request.scope.get("state", {}).get(STATE_KEY)
    if not isinstance(found, McpIdentity):
        raise RuntimeError("MCP handler called without an authenticated caller")
    return found


endpoint = McpEndpoint()
