"""App connectors' own endpoints (plan 13 section 6.12; the rules in 4.10 to 4.12).

The Phase 01 connection endpoints serve the five app types unchanged (types, test, create, edit, delete). Added here:

- `POST /connections/{id}/sync` "Update now" (`databases.manage`): 202 `{sync_id, status}`; 409 `sync_running`.
- `GET /connections/{id}/syncs?limit=20` the sync history (`databases.read`).
- `POST /connections/{id}/tally-program` "Get the Tally program" (`databases.manage`): a zip with a new key; the
  old key stops working.
- `POST /connectors/tally/ingest` the Tally program's upload: no session, `Authorization: Bearer <key>`; 202
  `{accepted, next_after}`, 401 `invalid_key`, 429 `too_soon` (15 minutes), 413 `too_large` (200 MB).
- `GET /connectors/oauth/{provider}/start` and `.../callback`: the "Your own account" pop-up (kept under
  /connectors so it never meets Phase 09's /oauth/* for AI clients), and `GET /connectors/oauth/grants/{id}` for the
  form's "Signed in as {email}".
"""

from __future__ import annotations

import json
import os
import secrets
import tempfile
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import Auth, client_ip, get_db, require
from app.config import get_settings
from app.connections import files, registry
from app.connections import service as connections
from app.connectors import agent, oauth, readers, sync
from app.core import audit, clock
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, not_found, ok
from app.db import new_session, platform_session
from app.governance import reach
from app.models import Connection, ConnectorAgentKey, Organization
from app.plans import service as plans
from app.schemas import UtcDatetime

router = APIRouter(tags=["connectors"], responses=ERROR_RESPONSES)

READ = "databases.read"
MANAGE = "databases.manage"
MAX_UPLOAD = 200 * 1024 * 1024  # 413 `too_large` (6.12)
NOT_APP = "Only app connections are updated this way."
PROGRAM_SENDS = "The Tally program sends this source's data on its own."
NOT_PROGRAM = "Only a TallyPrime source reached through the Tally program has one."
INVALID_KEY = "This key isn't valid. Download the Tally program again from the source's menu."


class ConnectorSyncStarted(BaseModel):
    sync_id: int
    status: str


class ConnectorSyncOut(BaseModel):
    id: int
    trigger: str
    status: str
    started_at: UtcDatetime
    finished_at: UtcDatetime | None
    tables: list[dict[str, Any]]
    rows_total: int | None
    error: str | None


class TallyIngestOut(BaseModel):
    accepted: bool
    next_after: UtcDatetime


class ConnectorGrantOut(BaseModel):
    id: int
    provider: str
    account_email: str
    mine: bool
    revoked: bool


def _get_row(db: Session, connection_id: int) -> Connection:
    """A connection in the person's reach; outside it (or another workspace's id) answers 404."""
    row = connections.get_row(db, connection_id=connection_id)
    if not reach.in_reach(db, "database", row.id, row.created_by):
        raise not_found()
    return row


def _app_row(db: Session, connection_id: int) -> Connection:
    row = _get_row(db, connection_id)
    spec = registry.get_type(row.db_type)
    if spec is None or not spec.is_app:
        raise ApiError(400, "not_an_app_connection", NOT_APP)
    return row


# --- Update now and the history --------------------------------------------------------------------------------------


@router.post(
    "/connections/{connection_id}/sync",
    name="connectors_sync_now",
    response_model=Envelope[ConnectorSyncStarted],
    status_code=202,
)
def connectors_sync_now(
    connection_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = _app_row(db, connection_id)
    if sync.waits_for_program(row):
        raise ApiError(400, "sent_by_program", PROGRAM_SENDS)
    if plans.is_locked(db, auth.org_id):
        raise plans.locked_error(db, auth.org_id)
    started = sync.start(db, row, "manual")
    return ok({"sync_id": started.id, "status": "running"}, status_code=202)


@router.get(
    "/connections/{connection_id}/syncs",
    name="connectors_sync_history",
    response_model=Envelope[list[ConnectorSyncOut]],
)
def connectors_sync_history(
    connection_id: int,
    limit: int = Query(20, ge=1, le=100),
    _: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = _app_row(db, connection_id)
    items = [
        ConnectorSyncOut(
            id=s.id,
            trigger=s.trigger,
            status=s.status,
            started_at=s.started_at,
            finished_at=s.finished_at,
            tables=list(s.tables or []),
            rows_total=s.rows_total,
            error=s.error,
        )
        for s in sync.history(db, row.id, limit)
    ]
    return ok(items)


# --- The Tally program ------------------------------------------------------------------------------------------------


@router.post(
    "/connections/{connection_id}/tally-program",
    name="connectors_tally_program",
    response_class=Response,
    responses={200: {"content": {"application/zip": {}}, "description": "The program, its README and config"}},
)
def connectors_tally_program(
    connection_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> Response:
    row = _get_row(db, connection_id)
    if not sync.waits_for_program(row):
        raise ApiError(400, "not_a_tally_program", NOT_PROGRAM)
    cfg = connections.config_from_row(db, row)
    organization = auth.organization
    assert organization is not None
    server = f"{get_settings().workspace_url(organization.slug)}/api/v2/connectors/tally/ingest"
    key = agent.reset_key(db, row, auth.user.id)
    body = agent.program_zip(cfg, server, key, readers.tally_dates(cfg, clock.now().date()))
    return Response(
        body,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="AskboardTally.zip"', "Cache-Control": "no-store"},
    )


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    return value.strip() if scheme.lower() == "bearer" else ""


def _upload_file() -> Path:
    root = files.storage_root() / "_staging"
    root.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix="tally-", suffix=".jsonl.gz", dir=root)
    os.close(handle)
    return Path(name)


def _check_key(key: str) -> tuple[int, int, datetime | None]:
    """(key row id, connection id, last seen) for a live key; 401 `invalid_key` otherwise."""
    with platform_session() as db:
        found = agent.find_key(db, key)
        if found is None:
            raise ApiError(401, "invalid_key", INVALID_KEY)
        return found.id, found.connection_id, found.last_seen_at


def _too_soon(last_seen: datetime | None) -> None:
    if last_seen is not None and clock.now() - last_seen < agent.MIN_GAP:
        next_after = last_seen + agent.MIN_GAP
        wait = max(1, int((next_after - clock.now()).total_seconds()))
        raise ApiError(
            429,
            "too_soon",
            "The Tally program sends at most every 15 minutes.",
            {"retry_after": wait, "next_after": next_after.isoformat().replace("+00:00", "Z")},
        )


def _accept(key_id: int, ip: str | None, path: Path) -> datetime:
    """Record the upload on the key and start the sync that reads it (trigger `agent`)."""
    with platform_session() as lookup:
        key = lookup.get(ConnectorAgentKey, key_id)
        if key is None or key.revoked_at is not None:
            raise ApiError(401, "invalid_key", INVALID_KEY)
        organization_id, connection_id = key.organization_id, key.connection_id
    db = new_session()
    db.info["organization_id"] = organization_id
    try:
        row = db.get(Connection, connection_id)
        if row is None or not sync.waits_for_program(row):
            raise ApiError(401, "invalid_key", INVALID_KEY)
        if plans.is_locked(db, organization_id):
            raise plans.locked_error(db, organization_id)
        now = clock.now()
        sync.start(db, row, "agent", upload=path)  # 409 `sync_running` while one runs
        db.execute(update(ConnectorAgentKey).where(ConnectorAgentKey.id == key_id).values(last_seen_at=now, last_ip=ip))
        db.commit()
        return now + agent.MIN_GAP
    finally:
        db.close()


@router.post(
    "/connectors/tally/ingest",
    name="connectors_tally_ingest",
    response_model=Envelope[TallyIngestOut],
    status_code=202,
)
async def connectors_tally_ingest(request: Request) -> JSONResponse:
    """The program's upload: gzip-compressed JSON lines of Tally's XML replies (the server parses them, so
    the program stays small and one parser serves both ways of reaching Tally)."""
    key_id, _connection_id, last_seen = await run_in_threadpool(_check_key, _bearer(request))
    _too_soon(last_seen)
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_UPLOAD:
        raise ApiError(413, "too_large", "The upload is larger than 200 MB.")
    path = await run_in_threadpool(_upload_file)
    size = 0
    try:
        with path.open("wb") as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise ApiError(413, "too_large", "The upload is larger than 200 MB.")
                out.write(chunk)
        if size == 0:
            raise ApiError(400, "empty_upload", "The upload is empty.")
        next_after = await run_in_threadpool(_accept, key_id, audit.clean_ip(client_ip(request)), path)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return ok(TallyIngestOut(accepted=True, next_after=next_after), status_code=202)


# --- "Your own account" ----------------------------------------------------------------------------------------------


def _redirect_uri(provider: str) -> str:
    """One address per installation, registered with the provider (the pop-up comes back to the root host)."""
    return f"{get_settings().root_url()}/api/v2/connectors/oauth/{provider}/callback"


@router.get("/connectors/oauth/{provider}/start", name="connectors_oauth_start", include_in_schema=False)
def connectors_oauth_start(provider: str, auth: Auth = Depends(require(MANAGE))) -> RedirectResponse:
    url = oauth.start_url(provider, auth.org_id, auth.user.id, _redirect_uri(provider))
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})


CALLBACK_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Signed in</title></head>
<body style="font-family: system-ui, sans-serif; padding: 24px">
<p>{message}</p>
<script nonce="{nonce}">
(function () {{
  var reply = {payload};
  if (window.opener && reply) {{ window.opener.postMessage(reply, {origin}); window.close(); }}
}})();
</script>
</body></html>"""


def _callback_page(message: str, payload: dict[str, Any] | None, origin: str, status: int = 200) -> HTMLResponse:
    nonce = secrets.token_urlsafe(16)
    # json.dumps output inside a script: "<" is escaped so no "</script>" can close it early.
    payload_js = json.dumps(payload).replace("<", "\\u003c")
    html = CALLBACK_PAGE.format(
        message=escape(message), nonce=nonce, payload=payload_js, origin=json.dumps(origin).replace("<", "\\u003c")
    )
    return HTMLResponse(
        html,
        status_code=status,
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": f"default-src 'none'; script-src 'nonce-{nonce}'; frame-ancestors 'none'",
            "X-Frame-Options": "DENY",
        },
    )


@router.get("/connectors/oauth/{provider}/callback", name="connectors_oauth_callback", include_in_schema=False)
def connectors_oauth_callback(
    provider: str, code: str = "", state: str = "", error: str = "", db: Session = Depends(get_db)
) -> HTMLResponse:
    """No session here: the state remembers who asked. The pop-up posts `{grant_id, account_email}` to the form."""
    if error:
        return _callback_page("Sign-in was cancelled. Close this window and try again.", None, "", 400)
    try:
        grant = oauth.finish(db, provider, code, state)
    except ApiError as exc:
        return _callback_page(exc.message, None, "", exc.status)
    with platform_session() as lookup:
        slug = lookup.scalar(select(Organization.slug).where(Organization.id == grant.organization_id))
    origin = get_settings().workspace_url(slug or "")
    audit.write(
        db,
        organization_id=grant.organization_id,
        action="create",
        entity_type="oauth_grant",
        entity_id=grant.id,
        after={"provider": grant.provider, "account_email": grant.account_email},
        actor=audit.actor_for(db, grant.user_id),
    )
    db.commit()
    payload = {"type": "connector-oauth", "grant_id": grant.id, "account_email": grant.account_email}
    return _callback_page(f"Signed in as {grant.account_email}. You can close this window.", payload, origin)


@router.get(
    "/connectors/oauth/grants/{grant_id}",
    name="connectors_oauth_grant",
    response_model=Envelope[ConnectorGrantOut],
)
def connectors_oauth_grant(
    grant_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    grant = oauth.get_grant(db, grant_id)
    if grant is None:
        raise not_found()
    return ok(oauth.grant_out(grant, auth.user.id))
