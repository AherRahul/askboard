"""Exports (plan 06 sections 3.12, 3.13, 4.7, 4.8 and 6.5): "Download as PDF", the tile menu's "Chart data" and
"Dataset rows", job polling, signed downloads, and the print page's two calls.

- App routes need a session: `dashboards.export.pdf` for a PDF, `charts.export.data` or `charts.export.raw` for
  a CSV (plus reading the dashboard or the chart). A job and its file are only ever served to whoever asked.
- Public routes live under /public/dashboards/{token}/exports and behave like the page's other calls (the link
  must work and be unlocked); a PDF needs the link's "Let visitors download a PDF" (403 download_not_allowed).
- Print routes (/print/dashboards/{id}) have no session: the job's render token comes in `X-Render-Token`.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy.orm import Session

from app.api.deps import Auth, client_ip, get_db, platform_db, require, workspace_auth
from app.charts import service as charts
from app.core import audit, clock, ratelimit
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, forbidden, ok, validation_error
from app.dashboards import public
from app.dashboards import service as dashboards
from app.dashboards.schemas import DashboardDataOut
from app.exports import csv_export, jobs, printing, state
from app.exports.schemas import ExportCsvIn, ExportJobOut, ExportPdfIn, ExportStarted, PrintDataIn, PrintDocumentOut
from app.governance import reach
from app.governance.policies import principal
from app.models import Dashboard
from app.plans import service as plans

router = APIRouter(tags=["exports"], responses=ERROR_RESPONSES)
public_router = APIRouter(tags=["public exports"], responses=ERROR_RESPONSES)

EXPORT_PDF = dashboards.EXPORT_PDF
CSV_DATA = "charts.export.data"
CSV_ROWS = "charts.export.raw"
CHARTS_READ = "charts.read"  # a chart outside a dashboard (the chart editor) needs reading charts
APP_DOWNLOADS = "/api/v2/exports"
DOWNLOAD_NOT_ALLOWED = "This link doesn't allow downloads."
ITEM_KEY_REQUIRED = "Say which tile on the board."
CSV_REPLIES: dict[int | str, dict[str, Any]] = {
    200: {"content": {"text/csv": {}}, "description": "The file itself, when it is small."},
    202: {"model": Envelope[ExportStarted], "description": "A large file: made in the background; poll the job."},
}


def _check_reach(db: Session, kind: str, item_id: int, created_by: int | None) -> None:
    """Outside the person's role scopes an item answers 404, like a missing one (app/governance/reach.py)."""
    if not reach.in_reach(db, kind, item_id, created_by):
        raise ApiError(404, "not_found", dashboards.NOT_FOUND if kind == "dashboard" else "Chart not found.")


def _has_cover(row: Dashboard) -> bool:
    cover = (row.settings or {}).get("cover")
    return isinstance(cover, dict) and cover.get("enabled") is True


def _pdf_options(body: ExportPdfIn, saved: dict[str, Any], version: int, cover: bool) -> dict[str, Any]:
    return {
        "paper": body.paper,
        "orientation": body.orientation,
        "colors": body.colors,
        "cover": cover,
        "filters_in_words": body.filters_in_words,
        "state": saved,
        "version": version,
    }


def _started(job: Any) -> JSONResponse:
    return ok({"job_id": job.id, "status": job.status}, status_code=202)


def _disposition(name: str) -> str:
    """An attachment header that keeps non-English names (RFC 6266), with a plain fallback for old clients."""
    fallback = name.encode("ascii", "ignore").decode().replace('"', "").strip() or "export.csv"
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(name)}"


def _file(job: Any, expires: int, sig: str) -> FileResponse:
    path = jobs.file_for(job, expires, sig)
    reply = FileResponse(path, media_type=jobs.MEDIA_TYPES[job.kind])
    reply.headers["Content-Disposition"] = _disposition(job.file_name or path.name)
    reply.headers["Cache-Control"] = "private, no-store"
    return reply


def _csv(table: csv_export.Table, name: str) -> Response:
    return Response(
        csv_export.to_bytes(table),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": _disposition(name),
            "Cache-Control": "private, no-store",
            "X-Export-Rows": str(table.count),
            "X-Export-Truncated": "true" if table.truncated else "false",
        },
    )


# --- PDF from the app (6.5) -----------------------------------------------------------------------------------------


@router.post(
    "/dashboards/{dashboard_id}/exports/pdf", name="dashboards_export_pdf", response_model=Envelope[ExportStarted],
    status_code=202,
)  # fmt: skip
def dashboards_export_pdf(
    dashboard_id: int, body: ExportPdfIn, auth: Auth = Depends(require(EXPORT_PDF)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Start a PDF of the board as this person sees it now (their version, tab and filters)."""
    if not auth.can(dashboards.READ):
        raise forbidden()
    ratelimit.hit("export", f"user:{auth.user.id}")
    can_edit = auth.can(dashboards.MANAGE)
    row = dashboards.get_row(db, dashboard_id, can_edit=can_edit)
    _check_reach(db, "dashboard", row.id, row.created_by)
    _, _, version = dashboards.shown_document(db, row, can_edit=can_edit)
    saved = state.clean(body.state.model_dump())
    job = jobs.start(
        db,
        organization_id=auth.org_id,
        kind="pdf",
        requester=jobs.Requester(user_id=auth.user.id),
        dashboard_id=row.id,
        options=_pdf_options(body, saved, version, cover=body.cover and _has_cover(row)),
        file_name=jobs.pdf_name(row.name, clock.now(), state.zone_of(db, saved)),
    )
    return _started(job)


@router.get("/exports/{job_id}", name="exports_get", response_model=Envelope[ExportJobOut])
def exports_get(job_id: int, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    """Poll a job; `download_url` is set once the file is ready."""
    job = jobs.get_for(db, job_id, jobs.Requester(user_id=auth.user.id))
    return ok(jobs.job_out(job, APP_DOWNLOADS))


@router.get("/exports/{job_id}/file", name="exports_file", response_class=FileResponse)
def exports_file(
    job_id: int,
    expires: int = Query(0),
    sig: str = Query("", max_length=128),
    auth: Auth = Depends(workspace_auth),
    db: Session = Depends(get_db),
) -> FileResponse:
    """The file: the signed link, opened in the session of the person who asked (24 hours)."""
    return _file(jobs.get_for(db, job_id, jobs.Requester(user_id=auth.user.id)), expires, sig)


# --- CSV (3.13, 4.8) ------------------------------------------------------------------------------------------------


@router.post("/charts/{chart_id}/exports/csv", name="charts_export_csv", response_class=Response, responses=CSV_REPLIES)
def charts_export_csv(
    chart_id: int, body: ExportCsvIn, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)
) -> Response:
    """ "Chart data" or "Dataset rows" of a saved chart, or of its tile on a board under the page's filters."""
    if not auth.can(CSV_DATA if body.kind == "data" else CSV_ROWS):
        raise forbidden()
    ratelimit.hit("export", f"user:{auth.user.id}")
    chart = charts.get_row(db, chart_id)
    # A tile on a dashboard in reach exports with the dashboard; a chart on its own needs its own reach.
    if body.dashboard_id is None:
        _check_reach(db, "chart", chart.id, chart.created_by)
    saved = state.clean(
        {
            "filters": body.filters,
            "cross_filters": body.cross_filters,
            "parameters": body.parameters,
            "tz": body.tz,
            "currency": body.currency,
        }
    )
    scope: csv_export.TileScope | None = None
    version: int | None = None
    title = chart.name
    if body.dashboard_id is not None:
        if not auth.can(dashboards.READ):
            raise forbidden()
        if not body.item_key:
            raise validation_error({"item_key": ITEM_KEY_REQUIRED})
        can_edit = auth.can(dashboards.MANAGE)
        row = dashboards.get_row(db, body.dashboard_id, can_edit=can_edit)
        _check_reach(db, "dashboard", row.id, row.created_by)
        document, _, version = dashboards.shown_document(db, row, can_edit=can_edit)
        title = csv_export.tile_title(csv_export.tile_spec(db, document, body.item_key, chart), chart)
        scope = csv_export.TileScope(
            document, body.item_key, saved["filters"], saved["cross_filters"], saved["parameters"],
            currency=saved["currency"],
        )  # fmt: skip
    elif not auth.can(CHARTS_READ):
        raise forbidden()

    if body.kind == "data":
        table = csv_export.chart_data(db, auth.user.id, chart, scope, saved["tz"], currency=saved["currency"])
        event, name = "export.csv_data", f"{jobs.safe_name(title, 'Chart')} - chart data.csv"
    else:
        name = f"{jobs.safe_name(title, 'Chart')} - rows.csv"
        table = csv_export.dataset_rows(db, auth.user.id, chart, scope, saved["tz"], csv_export.DIRECT_ROWS)
        if table.truncated:
            # More rows than a direct reply carries: the whole file (up to 100,000 rows) as a background job.
            job = jobs.start(
                db,
                organization_id=auth.org_id,
                kind="csv_rows",
                requester=jobs.Requester(user_id=auth.user.id),
                chart_id=chart.id,
                dashboard_id=body.dashboard_id,
                options={"kind": "rows", "item_key": body.item_key, "state": saved, "version": version},
                file_name=name,
            )
            return _started(job)
        event = "export.csv_rows"
    audit.record(
        event,
        organization_id=auth.org_id,
        actor_id=auth.user.id,
        chart_id=chart.id,
        dashboard_id=body.dashboard_id,
        row_count=table.count,
    )
    return _csv(table, name)


# --- PDF from a public page (6.5) -----------------------------------------------------------------------------------


def _public_limit(request: Request, token: str) -> None:
    ratelimit.hit("public_dashboard", f"{token}:{client_ip(request) or '-'}")
    ratelimit.hit("public_token", token[:64])


def _downloadable(db: Session, token: str, request: Request) -> public.Visit:
    """A usable, unlocked link that lets visitors download. Per-viewer embeds never do: their rows depend on a
    token from the host site, which a PDF made later couldn't carry."""
    visit = public.resolve(db, token)
    public.require_unlocked(visit, request.cookies.get(public.UNLOCK_COOKIE))
    link = visit.link
    if not link.allow_download or (link.kind == "embed" and link.viewer_rows_enabled):
        raise ApiError(403, "download_not_allowed", DOWNLOAD_NOT_ALLOWED)
    return visit


def _public_downloads(token: str) -> str:
    return f"/api/v2/public/dashboards/{token}/exports"


@public_router.post(
    "/public/dashboards/{token}/exports/pdf", name="public_dashboard_export_pdf",
    response_model=Envelope[ExportStarted], status_code=202,
)  # fmt: skip
def public_dashboard_export_pdf(
    token: str, body: ExportPdfIn, request: Request, db: Session = Depends(platform_db)
) -> JSONResponse:
    """A visitor's PDF: what the link shows (its version and filter mode), without the cover page."""
    _public_limit(request, token)
    visit = _downloadable(db, token, request)
    plans.check_feature(db, visit.link.organization_id, "service.pdf_export")  # phase 12
    ratelimit.hit("export", f"link:{visit.link.id}:{client_ip(request) or '-'}")
    saved = state.clean(body.state.model_dump())
    _, version = dashboards.public_document(db, visit.dashboard)
    job = jobs.start(
        db,
        organization_id=visit.link.organization_id,
        kind="pdf",
        requester=jobs.Requester(link_id=visit.link.id),
        dashboard_id=visit.dashboard.id,
        options=_pdf_options(body, saved, version, cover=False),
        file_name=jobs.pdf_name(visit.dashboard.name, clock.now(), state.zone_of(db, saved)),
    )
    return _started(job)


@public_router.get(
    "/public/dashboards/{token}/exports/{job_id}", name="public_dashboard_export_get",
    response_model=Envelope[ExportJobOut],
)  # fmt: skip
def public_dashboard_export_get(
    token: str, job_id: int, request: Request, db: Session = Depends(platform_db)
) -> JSONResponse:
    _public_limit(request, token)
    visit = _downloadable(db, token, request)
    job = jobs.get_for(db, job_id, jobs.Requester(link_id=visit.link.id))
    return ok(jobs.job_out(job, _public_downloads(token)))


@public_router.get(
    "/public/dashboards/{token}/exports/{job_id}/file", name="public_dashboard_export_file",
    response_class=FileResponse,
)  # fmt: skip
def public_dashboard_export_file(
    token: str,
    job_id: int,
    request: Request,
    expires: int = Query(0),
    sig: str = Query("", max_length=128),
    db: Session = Depends(platform_db),
) -> FileResponse:
    _public_limit(request, token)
    visit = _downloadable(db, token, request)
    return _file(jobs.get_for(db, job_id, jobs.Requester(link_id=visit.link.id)), expires, sig)


# --- The print page (4.7) -------------------------------------------------------------------------------------------


@public_router.get(
    "/print/dashboards/{dashboard_id}", name="print_dashboard", response_model=Envelope[PrintDocumentOut]
)
def print_dashboard(
    dashboard_id: int,
    job: int = Query(..., description="The export job being rendered."),
    render_token: str | None = Header(None, alias="X-Render-Token"),
    db: Session = Depends(platform_db),
) -> JSONResponse:
    """What the print page lays out: the board as the requester saw it, the PDF options and the page texts."""
    found = printing.job_for(db, dashboard_id, job, render_token)
    reply = ok(printing.print_document(db, found))
    reply.headers["Cache-Control"] = "no-store"
    return reply


@public_router.post(
    "/print/dashboards/{dashboard_id}/data", name="print_dashboard_data", response_model=Envelope[DashboardDataOut]
)
def print_dashboard_data(
    dashboard_id: int,
    body: PrintDataIn,
    job: int = Query(..., description="The export job being rendered."),
    render_token: str | None = Header(None, alias="X-Render-Token"),
    db: Session = Depends(platform_db),
) -> JSONResponse:
    """The tiles' rows under the job's principal and state; the page only picks which tiles."""
    found = printing.job_for(db, dashboard_id, job, render_token)
    # A visitor's PDF reads as the link's role, so its row and column rules apply (phase 07).
    with principal.for_share_link(db, found.share_link_id):
        reply = ok(printing.print_data(db, found, body.tile_keys))
    reply.headers["Cache-Control"] = "no-store"
    return reply
