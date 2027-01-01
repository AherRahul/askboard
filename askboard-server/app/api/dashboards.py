"""Dashboards (plan 05 section 6). Read, open and refresh with `dashboards.read`; everything that changes a
dashboard with `dashboards.manage`. Readers never see a dashboard that was never published (404, not 403).

The public routes (`/public/dashboards/{token}`) need no session: they serve the view-only page that public
links and the example dashboards use, rate limited per token and address.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from app.api.deps import Auth, client_ip, get_db, platform_db, require
from app.core import ratelimit
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, PagedEnvelope, ok, validation_error
from app.dashboards import data, public, refresh, service, transfer
from app.dashboards.schemas import (
    DashboardCreateIn,
    DashboardDataIn,
    DashboardDataOut,
    DashboardDeleted,
    DashboardDependencies,
    DashboardDocumentIn,
    DashboardDocumentOut,
    DashboardDuplicateIn,
    DashboardFavoriteOut,
    DashboardFilterOptionsIn,
    DashboardFilterOptionsOut,
    DashboardListItem,
    DashboardOut,
    DashboardPatchIn,
    DashboardRefreshOut,
    DashboardRestoreIn,
    DashboardScheduleIn,
    DashboardVersionDetail,
    DashboardVersionItem,
    DashboardViewOut,
    PublicDashboardOut,
    PublicFramePolicyOut,
    PublicOpenIn,
    PublicOpenOut,
    PublicUnlockIn,
    PublicUnlockOut,
    SavedViewIn,
    SavedViewOut,
    SavedViewPatch,
)
from app.governance import reach
from app.governance.policies import principal
from app.models import Dashboard

router = APIRouter(tags=["dashboards"], responses=ERROR_RESPONSES)
public_router = APIRouter(tags=["public dashboards"], responses=ERROR_RESPONSES)

READ = service.READ
MANAGE = service.MANAGE


def _get_row(db: Session, dashboard_id: int, *, can_edit: bool = True) -> Dashboard:
    """A dashboard in the person's reach (its own scope, or shared with them by name or role): outside it the
    answer is 404, like a missing one."""
    return _in_reach(db, service.get_row(db, dashboard_id=dashboard_id, can_edit=can_edit))


def _in_reach(db: Session, row: Dashboard) -> Dashboard:
    if not reach.in_reach(db, "dashboard", row.id, row.created_by):
        raise ApiError(404, "not_found", service.NOT_FOUND)
    return row


def _row(db: Session, auth: Auth, dashboard_id: int) -> Any:
    return _get_row(db, dashboard_id, can_edit=auth.can(MANAGE))


def _out(db: Session, row: Any) -> dict[str, Any]:
    return service.dashboard_out(row, service.people(db, [row.created_by]))


# --- List and create ---------------------------------------------------------------------------------------------


@router.get("/dashboards", name="dashboards_list", response_model=PagedEnvelope[DashboardListItem])
def dashboards_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(8, ge=1, le=100),
    sort: str = "-updated_at",
    q: str = "",
    favorites: bool = False,
    archived: bool = False,
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    if sort not in service.SORTS:
        raise validation_error({"sort": f"Sort by one of: {', '.join(service.SORTS)}."})
    rows, total = service.list_rows(
        db,
        auth.user.id,
        can_edit=auth.can(MANAGE),
        q=q,
        sort=sort,
        favorites=favorites,
        archived=archived,
        page=page,
        page_size=page_size,
        limit=reach.limit(db, "dashboard"),
    )
    return ok(rows, meta={"page": page, "page_size": page_size, "total": total})


@router.post("/dashboards", name="dashboards_create", response_model=Envelope[DashboardOut], status_code=201)
def dashboards_create(
    body: DashboardCreateIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = service.create(db, auth.org_id, auth.user.id, body.model_dump())
    return ok(_out(db, row), status_code=201)


@router.post("/dashboards/import", name="dashboards_import", response_model=Envelope[DashboardOut], status_code=201)
async def dashboards_import(
    file: UploadFile = File(...),
    name: str = Form(""),
    dataset_map: str = Form("{}", description='JSON: dataset index in the file -> dataset id here, e.g. {"0": 12}.'),
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    try:
        mapping = json.loads(dataset_map or "{}")
    except json.JSONDecodeError:
        raise validation_error({"dataset_map": "Send the dataset choices as JSON."}) from None
    if not isinstance(mapping, dict):
        raise validation_error({"dataset_map": "Send the dataset choices as JSON."})
    raw = await file.read(transfer.MAX_FILE_BYTES + 1)
    row = transfer.import_file(db, auth.org_id, auth.user.id, raw, name, mapping)
    return ok(_out(db, row), status_code=201)


# --- The document (editor) ---------------------------------------------------------------------------------------


@router.get(
    "/dashboards/by-slug/{slug}/document", name="dashboards_document_by_slug",
    response_model=Envelope[DashboardDocumentOut],
)  # fmt: skip
def dashboards_document_by_slug(
    slug: str, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = _in_reach(db, service.get_by_slug(db, slug))
    return ok(service.document_out(db, row, auth.user.id, auth.can))


@router.get(
    "/dashboards/{dashboard_id}/document", name="dashboards_document", response_model=Envelope[DashboardDocumentOut]
)
def dashboards_document(
    dashboard_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = _get_row(db, dashboard_id)
    return ok(service.document_out(db, row, auth.user.id, auth.can))


@router.put(
    "/dashboards/{dashboard_id}/document", name="dashboards_save", response_model=Envelope[DashboardDocumentOut]
)
def dashboards_save(
    dashboard_id: int, body: DashboardDocumentIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    _get_row(db, dashboard_id)  # 404 outside the person's reach
    row, warnings = service.save(db, dashboard_id, auth.user.id, body.model_dump())
    return ok(service.document_out(db, row, auth.user.id, auth.can), meta={"warnings": warnings})


# --- Reading -----------------------------------------------------------------------------------------------------


@router.get(
    "/dashboards/by-slug/{slug}/view", name="dashboards_view_by_slug", response_model=Envelope[DashboardViewOut]
)
def dashboards_view_by_slug(
    slug: str,
    draft: bool | None = Query(None, description="Editors: false shows the published version."),
    version: int | None = Query(None, description="Editors: an older version, read-only."),
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = _in_reach(db, service.get_by_slug(db, slug, can_edit=auth.can(MANAGE)))
    return ok(service.view_out(db, row, auth.user.id, auth.can, draft=draft, version=version))


@router.get("/dashboards/{dashboard_id}/view", name="dashboards_view", response_model=Envelope[DashboardViewOut])
def dashboards_view(
    dashboard_id: int,
    draft: bool | None = None,
    version: int | None = None,
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = _row(db, auth, dashboard_id)
    return ok(service.view_out(db, row, auth.user.id, auth.can, draft=draft, version=version))


@router.post("/dashboards/{dashboard_id}/data", name="dashboards_data", response_model=Envelope[DashboardDataOut])
def dashboards_data(
    dashboard_id: int, body: DashboardDataIn, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = _row(db, auth, dashboard_id)
    if body.document is not None and auth.can(MANAGE):
        document = service.preview_document(body.document)  # the editor's unsaved tiles
    else:
        document, _, _ = service.shown_document(
            db, row, can_edit=auth.can(MANAGE), draft=body.draft, version=body.version
        )
    reply = data.run_tiles(
        db,
        auth.user.id,
        document,
        values=body.filters,
        cross_filters=body.cross_filters,
        tile_keys=body.tile_keys,
        force_refresh=body.force_refresh,
        tz=body.tz,
        detail=True,
        parameters=body.parameters,
        currency=body.currency,
    )
    return ok(reply)


@router.post(
    "/dashboards/{dashboard_id}/filters/{key}/options", name="dashboards_filter_options",
    response_model=Envelope[DashboardFilterOptionsOut],
)  # fmt: skip
def dashboards_filter_options(
    dashboard_id: int,
    key: str,
    body: DashboardFilterOptionsIn,
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = _row(db, auth, dashboard_id)
    if body.document is not None and auth.can(MANAGE):
        document = service.preview_document(body.document)
    else:
        document, _, _ = service.shown_document(db, row, can_edit=auth.can(MANAGE))
    return ok(data.filter_options(db, auth.user.id, document, key, body.model_dump()))


@router.get(
    "/dashboards/{dashboard_id}/dependencies", name="dashboards_dependencies",
    response_model=Envelope[DashboardDependencies],
)  # fmt: skip
def dashboards_dependencies(
    dashboard_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = _row(db, auth, dashboard_id)
    return ok(service.dependencies(db, row, can_edit=auth.can(MANAGE)))


@router.get("/dashboards/{dashboard_id}/export", name="dashboards_export")
def dashboards_export(
    dashboard_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> Response:
    """The definition file that "Import board" accepts (a download, not the usual reply envelope)."""
    row = _row(db, auth, dashboard_id)
    body = json.dumps(transfer.export(db, row, can_edit=auth.can(MANAGE)), indent=2, default=str)
    return Response(
        body,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{row.slug}.dashboard.json"'},
    )


# --- Lifecycle ---------------------------------------------------------------------------------------------------


@router.patch("/dashboards/{dashboard_id}", name="dashboards_patch", response_model=Envelope[DashboardOut])
def dashboards_patch(
    dashboard_id: int, body: DashboardPatchIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    _get_row(db, dashboard_id)  # 404 outside the person's reach
    row = service.patch(db, dashboard_id, auth.user.id, body.model_dump(exclude_unset=True))
    return ok(_out(db, row))


@router.delete("/dashboards/{dashboard_id}", name="dashboards_delete", response_model=Envelope[DashboardDeleted])
def dashboards_delete(
    dashboard_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    service.delete_row(db, _get_row(db, dashboard_id))
    return ok({"id": dashboard_id, "deleted": True})


@router.put(
    "/dashboards/{dashboard_id}/favorite", name="dashboards_favorite", response_model=Envelope[DashboardFavoriteOut]
)
def dashboards_favorite(
    dashboard_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok({"is_favorite": service.set_favorite(db, _row(db, auth, dashboard_id), auth.user.id, True)})


@router.delete(
    "/dashboards/{dashboard_id}/favorite", name="dashboards_unfavorite", response_model=Envelope[DashboardFavoriteOut]
)
def dashboards_unfavorite(
    dashboard_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok({"is_favorite": service.set_favorite(db, _row(db, auth, dashboard_id), auth.user.id, False)})


@router.post(
    "/dashboards/{dashboard_id}/duplicate", name="dashboards_duplicate", response_model=Envelope[DashboardOut],
    status_code=201,
)  # fmt: skip
def dashboards_duplicate(
    dashboard_id: int,
    body: DashboardDuplicateIn | None = None,
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    wish = body or DashboardDuplicateIn()
    row = transfer.duplicate(db, _get_row(db, dashboard_id), auth.user.id, wish.name, wish.copy_charts)
    return ok(_out(db, row), status_code=201)


# --- Refresh -----------------------------------------------------------------------------------------------------


@router.post(
    "/dashboards/{dashboard_id}/refresh", name="dashboards_refresh", response_model=Envelope[DashboardRefreshOut]
)
def dashboards_refresh(
    dashboard_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    run = refresh.start_refresh(db, _row(db, auth, dashboard_id), auth.user.id)
    return ok({"status": run.status, "started_at": run.started_at, "job_ids": run.job_ids})


@router.put(
    "/dashboards/{dashboard_id}/refresh-schedule", name="dashboards_refresh_schedule",
    response_model=Envelope[DashboardOut],
)  # fmt: skip
def dashboards_refresh_schedule(
    dashboard_id: int, body: DashboardScheduleIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = refresh.set_schedule(db, _get_row(db, dashboard_id), auth.user.id, body.model_dump())
    return ok(_out(db, row))


# --- Versions ----------------------------------------------------------------------------------------------------


@router.get(
    "/dashboards/{dashboard_id}/versions", name="dashboards_versions",
    response_model=PagedEnvelope[DashboardVersionItem],
)  # fmt: skip
def dashboards_versions(
    dashboard_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    rows, total = service.versions(db, _get_row(db, dashboard_id), page, page_size)
    return ok(rows, meta={"page": page, "page_size": page_size, "total": total})


@router.get(
    "/dashboards/{dashboard_id}/versions/{version}", name="dashboards_version",
    response_model=Envelope[DashboardVersionDetail],
)  # fmt: skip
def dashboards_version(
    dashboard_id: int, version: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.version_detail(db, _get_row(db, dashboard_id), version))


@router.post(
    "/dashboards/{dashboard_id}/versions/{version}/restore", name="dashboards_restore",
    response_model=Envelope[DashboardOut],
)  # fmt: skip
def dashboards_restore(
    dashboard_id: int,
    version: int,
    body: DashboardRestoreIn,
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    _get_row(db, dashboard_id)  # 404 outside the person's reach
    row = service.restore(db, dashboard_id, auth.user.id, version, body.base_version)
    return ok(_out(db, row))


# --- Saved views -------------------------------------------------------------------------------------------------


@router.get(
    "/dashboards/{dashboard_id}/saved-views", name="dashboards_saved_views", response_model=Envelope[list[SavedViewOut]]
)
def dashboards_saved_views(
    dashboard_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.saved_views(db, _row(db, auth, dashboard_id)))


@router.post(
    "/dashboards/{dashboard_id}/saved-views", name="dashboards_saved_view_create",
    response_model=Envelope[SavedViewOut], status_code=201,
)  # fmt: skip
def dashboards_saved_view_create(
    dashboard_id: int, body: SavedViewIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    view = service.create_view(db, _get_row(db, dashboard_id), auth.user.id, body.model_dump())
    return ok(view, status_code=201)


@router.patch(
    "/dashboards/{dashboard_id}/saved-views/{view_id}", name="dashboards_saved_view_update",
    response_model=Envelope[SavedViewOut],
)  # fmt: skip
def dashboards_saved_view_update(
    dashboard_id: int,
    view_id: int,
    body: SavedViewPatch,
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = _get_row(db, dashboard_id)
    return ok(service.update_view(db, row, view_id, auth.user.id, body.model_dump(exclude_unset=True)))


@router.delete(
    "/dashboards/{dashboard_id}/saved-views/{view_id}", name="dashboards_saved_view_delete",
    response_model=Envelope[DashboardDeleted],
)  # fmt: skip
def dashboards_saved_view_delete(
    dashboard_id: int, view_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    service.delete_view(db, _get_row(db, dashboard_id), view_id)
    return ok({"id": view_id, "deleted": True})


# --- Public link and embed pages (plan 05, 6.8 and 6.9; plan 06, 6.4) ---------------------------------------------


def _public_limit(request: Request, token: str) -> None:
    ratelimit.hit("public_dashboard", f"{token}:{client_ip(request) or '-'}")
    ratelimit.hit("public_token", token[:64])


def _visit(db: Session, token: str, request: Request, viewer_token: str | None) -> public.Visit:
    """A usable, unlocked link (and its viewer, for per-viewer embeds) for the data calls."""
    visit = public.resolve(db, token)
    public.require_unlocked(visit, request.cookies.get(public.UNLOCK_COOKIE))
    public.check_viewer(db, visit, viewer_token)
    return visit


@public_router.get("/public/dashboards/{token}", name="public_dashboard", response_model=Envelope[PublicDashboardOut])
def public_dashboard(
    token: str,
    request: Request,
    viewer_token: str | None = Header(None, alias="X-Viewer-Token"),
    db: Session = Depends(platform_db),
) -> JSONResponse:
    _public_limit(request, token)
    visit = public.resolve(db, token)
    if not public.unlocked(visit.link, request.cookies.get(public.UNLOCK_COOKIE)):
        return ok(public.locked_out(db, visit))
    public.check_viewer(db, visit, viewer_token)
    reply = ok(public.public_out(db, visit))
    reply.headers["Content-Security-Policy"] = public.frame_policy(visit.link)
    return reply


@public_router.post(
    "/public/dashboards/{token}/unlock", name="public_dashboard_unlock", response_model=Envelope[PublicUnlockOut]
)
def public_dashboard_unlock(
    token: str, body: PublicUnlockIn, request: Request, db: Session = Depends(platform_db)
) -> JSONResponse:
    _public_limit(request, token)
    visit = public.resolve(db, token)
    reply = ok({"unlocked": True})
    public.unlock(visit, body.password, client_ip(request), token, reply)
    return reply


@public_router.post(
    "/public/dashboards/{token}/opens", name="public_dashboard_open", response_model=Envelope[PublicOpenOut]
)
def public_dashboard_open(
    token: str, body: PublicOpenIn, request: Request, db: Session = Depends(platform_db)
) -> JSONResponse:
    _public_limit(request, token)
    visit = public.resolve(db, token)
    if not public.unlocked(visit.link, request.cookies.get(public.UNLOCK_COOKIE)):
        return ok({"counted": False})
    return ok({"counted": public.count_open(db, visit, body.visitor_id, body.tab_key)})


@public_router.post(
    "/public/dashboards/{token}/data", name="public_dashboard_data", response_model=Envelope[DashboardDataOut]
)
def public_dashboard_data(
    token: str,
    body: DashboardDataIn,
    request: Request,
    viewer_token: str | None = Header(None, alias="X-Viewer-Token"),
    db: Session = Depends(platform_db),
) -> JSONResponse:
    _public_limit(request, token)
    visit = _visit(db, token, request, viewer_token)
    document, _ = service.public_document(db, visit.dashboard)
    # Row and column rules apply as the link's role, not as the dashboard's creator (phase 07).
    with principal.seeing_as_role(visit.link.role_id):
        reply = data.run_tiles(
            db,
            visit.dashboard.created_by or 0,
            document,
            values=public.effective_values(visit, body.filters),
            cross_filters=body.cross_filters,
            tile_keys=body.tile_keys,
            force_refresh=False,  # a public page never skips the cache
            tz=body.tz,
            detail=False,
            viewer_rows=public.viewer_rows(visit),
            parameters=body.parameters,  # what-if values are the visitor's to change (plan 05 4.12)
            currency=body.currency,  # so is the currency switcher
        )
    return ok(reply)


@public_router.post(
    "/public/dashboards/{token}/filters/{key}/options", name="public_dashboard_filter_options",
    response_model=Envelope[DashboardFilterOptionsOut],
)  # fmt: skip
def public_dashboard_filter_options(
    token: str,
    key: str,
    body: DashboardFilterOptionsIn,
    request: Request,
    viewer_token: str | None = Header(None, alias="X-Viewer-Token"),
    db: Session = Depends(platform_db),
) -> JSONResponse:
    _public_limit(request, token)
    visit = _visit(db, token, request, viewer_token)
    document, _ = service.public_document(db, visit.dashboard)
    wish = body.model_dump()
    wish["values"] = public.effective_values(visit, body.values)
    with principal.seeing_as_role(visit.link.role_id):  # the link role's row rules (phase 07)
        options = data.filter_options(
            db, visit.dashboard.created_by or 0, document, key, wish, viewer_rows=public.viewer_rows(visit)
        )
    return ok(options)


@public_router.get(
    "/public/embeds/{token}/frame-policy", name="public_embed_frame_policy",
    response_model=Envelope[PublicFramePolicyOut],
)  # fmt: skip
def public_embed_frame_policy(token: str, request: Request, db: Session = Depends(platform_db)) -> JSONResponse:
    """The page server asks this before it sends /embed/dashboards/{token}: which sites may frame the page.
    Unknown tokens get our own pages only, so the browser shows nothing in someone else's site."""
    ratelimit.hit("public_dashboard", f"frame:{client_ip(request) or '-'}")
    return ok({"policy": public.frame_policy_for_token(db, token)})
