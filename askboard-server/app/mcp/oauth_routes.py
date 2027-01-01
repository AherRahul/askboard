"""OAuth 2.1 and discovery endpoints for AI clients (plan 09 sections 4.7 and 6.7), on the workspace host and
outside /api/v2: standard OAuth JSON, no envelope.

- GET /.well-known/oauth-protected-resource/mcp (and without /mcp): RFC 9728
- GET /.well-known/oauth-authorization-server: RFC 8414
- POST /oauth/register: dynamic client registration, RFC 7591
- GET /oauth/authorize: to the consent page `/app/connect-ai?request={id}`, or our error page
- POST /oauth/token: authorization_code (PKCE S256) and refresh_token
- POST /oauth/revoke: RFC 7009, always 200

They answer only on a workspace host (404 elsewhere), never read cookies, and allow any origin (`app/mcp/cors.py`).
The logic is in `app/mcp/oauth.py`; these handlers only read the request and shape the reply.
"""

from __future__ import annotations

from html import escape
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_db
from app.mcp import hosts, oauth
from app.mcp.hosts import WorkspaceHost

router = APIRouter(include_in_schema=False)

NOT_A_WORKSPACE = "We couldn't find a workspace at this address."
NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}

# The small page for authorize requests we can't send back to the client (4.7 step 3). Self-contained: no scripts,
# no outside requests.
ERROR_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign-in problem - Askboard</title>
<style>
body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; background: #f8fafc;
  font-family: system-ui, -apple-system, "Segoe UI", sans-serif; color: #0f172a; }}
main {{ max-width: 480px; margin: 24px; padding: 32px; background: #fff; border: 1px solid #e2e8f0;
  border-radius: 16px; box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06); }}
h1 {{ margin: 0 0 8px; font-size: 18px; }}
p {{ margin: 0; font-size: 14px; line-height: 1.5; color: #475569; }}
</style>
</head>
<body>
<main>
<h1>This sign-in can't continue</h1>
<p>{message}</p>
</main>
</body>
</html>
"""


def _workspace(db: Session, request: Request) -> WorkspaceHost | None:
    """The host's workspace; the session is then scoped to it, so every lookup stays inside this workspace."""
    host = hosts.resolve(db, request)
    if host is not None:
        db.info["organization_id"] = host.organization_id
    return host


def _json(body: dict[str, Any], status: int = 200, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers={**NO_STORE, **(headers or {})})


def _not_found() -> JSONResponse:
    return _json({"error": "not_found", "error_description": NOT_A_WORKSPACE}, 404)


def _oauth_error(db: Session, exc: oauth.OAuthError) -> JSONResponse:
    db.rollback()
    return _json(exc.body(), exc.status, exc.headers)


def _error_page(message: str, status: int = 400) -> HTMLResponse:
    return HTMLResponse(
        ERROR_PAGE.format(message=escape(message)),
        status_code=status,
        headers={
            **NO_STORE,
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
            "X-Frame-Options": "DENY",
        },
    )


async def form_body(request: Request) -> dict[str, str]:
    """The fields of a token or revoke request: `application/x-www-form-urlencoded` as OAuth asks; a JSON object is
    accepted too, for lenient clients."""
    if "application/json" in request.headers.get("content-type", ""):
        try:
            body = await request.json()
        except ValueError:
            return {}
        if not isinstance(body, dict):
            return {}
        return {str(k): str(v) for k, v in body.items() if isinstance(v, str | int)}
    try:
        form = await request.form()
    except Exception:  # a malformed body is the same as an empty one: the endpoint names what is missing
        return {}
    return {key: value for key, value in form.items() if isinstance(value, str)}


async def json_body(request: Request) -> Any:
    """A registration request's JSON, or None when it isn't JSON (the endpoint answers invalid_client_metadata)."""
    try:
        return await request.json()
    except ValueError:
        return None


# --- Discovery -------------------------------------------------------------------------------------------------------


@router.get("/.well-known/oauth-protected-resource")
@router.get("/.well-known/oauth-protected-resource/mcp")
def oauth_protected_resource(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    host = _workspace(db, request)
    if host is None:
        return _not_found()
    return JSONResponse(oauth.protected_resource(host))


@router.get("/.well-known/oauth-authorization-server")
def oauth_authorization_server(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    host = _workspace(db, request)
    if host is None:
        return _not_found()
    return JSONResponse(oauth.authorization_server(host))


# --- Registration, authorize, token, revoke --------------------------------------------------------------------------


@router.post("/oauth/register")
def oauth_register(request: Request, body: Any = Depends(json_body), db: Session = Depends(get_db)) -> JSONResponse:
    host = _workspace(db, request)
    if host is None:
        return _not_found()
    try:
        reply = oauth.register(db, host, body, client_ip(request))
    except oauth.OAuthError as exc:
        return _oauth_error(db, exc)
    return _json(reply, 201)


@router.get("/oauth/authorize")
def oauth_authorize(request: Request, db: Session = Depends(get_db)) -> Response:
    host = _workspace(db, request)
    if host is None:
        return _error_page(NOT_A_WORKSPACE, 404)
    outcome = oauth.authorize(db, host, dict(request.query_params))
    if outcome.redirect is None:
        return _error_page(outcome.page_error or oauth.UNKNOWN_CLIENT)
    return RedirectResponse(outcome.redirect, status_code=302, headers=NO_STORE)


@router.post("/oauth/token")
def oauth_token(
    request: Request, form: dict[str, str] = Depends(form_body), db: Session = Depends(get_db)
) -> JSONResponse:
    host = _workspace(db, request)
    if host is None:
        return _not_found()
    try:
        reply = oauth.token(db, host, form, request.headers.get("authorization"))
    except oauth.OAuthError as exc:
        return _oauth_error(db, exc)
    return _json(reply)


@router.post("/oauth/revoke")
def oauth_revoke(
    request: Request, form: dict[str, str] = Depends(form_body), db: Session = Depends(get_db)
) -> JSONResponse:
    host = _workspace(db, request)
    if host is None:
        return _not_found()
    oauth.revoke(db, host, form, request.headers.get("authorization"))
    return _json({})
