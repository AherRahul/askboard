"""The print page's calls (plan 06 section 4.7): what headless Chromium reads while it makes a PDF.

The page (/print/dashboards/{id}?job={job}#token={token}) has no session. It sends the job's render token in
`X-Render-Token`; the token is good for 5 minutes and only while that job runs, and it carries nothing but
the job: the principal (the person who asked, or the public link and its role), the version, the tab and the
filter state all come from the job. The page only says which tiles it wants, so nothing in a request can
widen what the file shows.

- A person's PDF runs their tiles as they ran on screen (their version, their filters and cross-filters).
- A public link's PDF runs as the link does on its page: the published version, the link's filter mode
  (locked and fixed values win over what was sent), and the dashboard owner's rules, as the public data call
  does. Per-viewer embeds never make PDFs (the export endpoint refuses them).
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import clock
from app.core.envelope import ApiError
from app.core.security import sha256
from app.dashboards import data, public
from app.dashboards import service as dashboards
from app.exports import jobs, state, words
from app.models import Dashboard, ExportJob, ShareLink

TOKEN_REFUSED = "This print page has expired. Make the PDF again."  # noqa: S105 (a message, not a password)
MAX_PAGES = 50  # plan 06, 4.10


def print_url(job: ExportJob, token: str) -> str:
    """Where Chromium opens the page. The token rides after `#`, so it never reaches a server log."""
    base = get_settings().print_base_url.rstrip("/")
    return f"{base}/print/dashboards/{job.dashboard_id}?job={job.id}#token={token}"


def refused() -> ApiError:
    return ApiError(401, "render_token_invalid", TOKEN_REFUSED)


def job_for(db: Session, dashboard_id: int, job_id: int | None, token: str | None) -> ExportJob:
    """The running PDF job this token belongs to; the session is then scoped to the job's workspace."""
    if not token or not job_id or len(token) > 128:
        raise refused()
    job = db.scalar(select(ExportJob).where(ExportJob.id == job_id))
    if job is None or job.kind != "pdf" or job.dashboard_id != dashboard_id or job.status != "running":
        raise refused()
    if job.render_token_hash is None or job.started_at is None:
        raise refused()
    if not hmac.compare_digest(job.render_token_hash, sha256(token)):
        raise refused()
    if job.started_at + jobs.RENDER_TOKEN_TTL <= clock.now():
        raise refused()
    db.info.pop("platform", None)
    db.info["organization_id"] = job.organization_id
    return job


# --- Who the tiles run as -------------------------------------------------------------------------------------------


@dataclass
class Principal:
    dashboard: Dashboard
    user_id: int  # whose row and column rules the queries run under
    document: dict[str, Any]
    version: int
    values: dict[str, Any]
    cross_filters: list[dict[str, Any]]
    parameters: dict[str, Any]  # what-if values on screen (plan 05 4.12)
    tz: str | None
    detail: bool  # signed-in people see their tiles' run summary; public links don't
    currency: str | None = None  # the currency switcher's choice (None: the board's default)


def principal(db: Session, job: ExportJob) -> Principal:
    row = db.get(Dashboard, job.dashboard_id) if job.dashboard_id is not None else None
    if row is None or row.deleted_at is not None:
        raise refused()
    saved = state.clean((job.options or {}).get("state"))
    if job.share_link_id is not None:
        link = db.get(ShareLink, job.share_link_id)
        if link is None or not link.is_enabled or not link.allow_download or row.is_archived:
            raise refused()
        document, version = dashboards.public_document(db, row)
        visit = public.Visit(link, row)
        return Principal(
            dashboard=row,
            user_id=row.created_by or 0,
            document=document,
            version=version,
            values=public.effective_values(visit, saved["filters"]),
            cross_filters=saved["cross_filters"],
            parameters=saved["parameters"],
            tz=saved["tz"],
            detail=False,
            currency=saved["currency"],
        )
    version = int((job.options or {}).get("version") or row.version)
    return Principal(
        dashboard=row,
        user_id=job.requested_by or 0,
        document=state.document_at(db, row, version),
        version=version,
        values=saved["filters"],
        cross_filters=saved["cross_filters"],
        parameters=saved["parameters"],
        tz=saved["tz"],
        detail=True,
        currency=saved["currency"],
    )


# --- The two calls --------------------------------------------------------------------------------------------------


def print_document(db: Session, job: ExportJob) -> dict[str, Any]:
    """Everything the page lays out: the dashboard, its tiles, the options, and the header and footer texts."""
    who = principal(db, job)
    options = job.options or {}
    specs = dashboards.tile_specs(db, who.document)
    tiles = [dashboards.tile_out(s) for s in specs]
    titles = {str(t["key"]): str(t["title"]) for t in tiles if t.get("title")}
    saved = state.clean(options.get("state"))
    zone = state.zone_of(db, saved)
    locale, currency = public.formats(db)
    return {
        "job_id": job.id,
        "dashboard": dashboards.view_info(who.document, who.version),
        "tiles": tiles,
        "options": {
            "paper": options.get("paper", "a4"),
            "orientation": options.get("orientation", "landscape"),
            "colors": options.get("colors", "theme"),
            "cover": bool(options.get("cover")),
            "filters_in_words": options.get("filters_in_words", True) is not False,
        },
        "tab": saved["tab"],
        "filters_text": words.sentence(who.document.get("filters") or [], who.values, who.cross_filters, titles),
        "made": words.made_line(job.started_at or clock.now(), zone),
        "locale": locale,
        "currency": currency,
        "max_pages": MAX_PAGES,
    }


def print_data(db: Session, job: ExportJob, tile_keys: list[str] | None) -> dict[str, Any]:
    """The tiles' rows, run exactly as the requester's tiles ran (the batch data call's reply shape)."""
    who = principal(db, job)
    return data.run_tiles(
        db,
        who.user_id,
        who.document,
        values=who.values,
        cross_filters=who.cross_filters,
        tile_keys=tile_keys,
        force_refresh=False,
        tz=who.tz,
        detail=who.detail,
        parameters=who.parameters,
        currency=who.currency,
    )
