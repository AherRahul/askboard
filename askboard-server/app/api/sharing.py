"""The share dialog's API (plan 06 sections 6.1 to 6.3): people, share options, public links and embeds.

Every route needs `dashboards.manage` (the dialog is for people who can edit the dashboard; the `can.share`
flag of plan 05 is the same rule). Links are found through the workspace-scoped session, so an id from
another workspace is a 404.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, ok
from app.dashboards import service as dashboards
from app.dashboards.service import MANAGE
from app.governance import reach
from app.models import Dashboard
from app.sharing import access, links
from app.sharing.schemas import (
    AccessLevelIn,
    AccessOut,
    AccessPersonOut,
    AccessRemovedOut,
    EmbedSecretOut,
    PreviewViewerIn,
    PreviewViewerOut,
    ShareLinkDeletedOut,
    ShareLinkIn,
    ShareLinkOut,
    ShareLinkPatch,
    ShareLinkSavedOut,
    ShareOptionsOut,
)

router = APIRouter(tags=["sharing"], responses=ERROR_RESPONSES)


def _dashboard(db: Session, dashboard_id: int) -> Dashboard:
    """The dashboard, or 404 when it's missing or outside the person's role scopes."""
    row = dashboards.get_row(db, dashboard_id)
    if not reach.in_reach(db, "dashboard", row.id, row.created_by):
        raise ApiError(404, "not_found", dashboards.NOT_FOUND)
    return row


# --- People (6.1) -------------------------------------------------------------------------------------------------


@router.get("/dashboards/{dashboard_id}/access", name="dashboards_access", response_model=Envelope[AccessOut])
def dashboards_access(
    dashboard_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(access.access_out(db, _dashboard(db, dashboard_id)))


@router.get(
    "/dashboards/{dashboard_id}/access/candidates", name="dashboards_access_candidates",
    response_model=Envelope[list[AccessPersonOut]],
)  # fmt: skip
def dashboards_access_candidates(
    dashboard_id: int, q: str = "", auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """ "Add people by name or email": up to 5 members, with what their role allows."""
    return ok(access.candidates(db, _dashboard(db, dashboard_id), q[:100]))


@router.put(
    "/dashboards/{dashboard_id}/access/users/{user_id}", name="dashboards_access_grant",
    response_model=Envelope[AccessPersonOut],
)  # fmt: skip
def dashboards_access_grant(
    dashboard_id: int,
    user_id: int,
    body: AccessLevelIn,
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    return ok(access.grant(db, _dashboard(db, dashboard_id), auth.user.id, user_id, body.level))


@router.delete(
    "/dashboards/{dashboard_id}/access/users/{user_id}", name="dashboards_access_remove",
    response_model=Envelope[AccessRemovedOut],
)  # fmt: skip
def dashboards_access_remove(
    dashboard_id: int, user_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    access.remove(db, _dashboard(db, dashboard_id), auth.user.id, user_id)
    return ok({"removed": True})


# --- Share options (6.2) ------------------------------------------------------------------------------------------


@router.get(
    "/dashboards/{dashboard_id}/share-options", name="dashboards_share_options",
    response_model=Envelope[ShareOptionsOut],
)  # fmt: skip
def dashboards_share_options(
    dashboard_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(links.share_options(db, _dashboard(db, dashboard_id)))


# --- Public links and embeds (6.3) --------------------------------------------------------------------------------


@router.get(
    "/dashboards/{dashboard_id}/share-links", name="dashboards_share_links",
    response_model=Envelope[list[ShareLinkOut]],
)  # fmt: skip
def dashboards_share_links(
    dashboard_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(links.list_links(db, _dashboard(db, dashboard_id)))


@router.post(
    "/dashboards/{dashboard_id}/share-links", name="dashboards_share_link_create",
    response_model=Envelope[ShareLinkSavedOut], status_code=201,
)  # fmt: skip
def dashboards_share_link_create(
    dashboard_id: int, body: ShareLinkIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    wish = body.model_dump(exclude_unset=True)
    wish["kind"] = body.kind
    link, secret = links.create(db, _dashboard(db, dashboard_id), auth.user.id, wish)
    return ok({**links.one_out(db, link), "secret": secret}, status_code=201)


@router.patch("/share-links/{link_id}", name="share_links_update", response_model=Envelope[ShareLinkSavedOut])
def share_links_update(
    link_id: int, body: ShareLinkPatch, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    link, secret = links.update(db, links.get_link(db, link_id), auth.user.id, body.model_dump(exclude_unset=True))
    return ok({**links.one_out(db, link), "secret": secret})


@router.post("/share-links/{link_id}/replace", name="share_links_replace", response_model=Envelope[ShareLinkOut])
def share_links_replace(
    link_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    link = links.replace(db, links.get_link(db, link_id), auth.user.id)
    return ok(links.one_out(db, link))


@router.delete("/share-links/{link_id}", name="share_links_delete", response_model=Envelope[ShareLinkDeletedOut])
def share_links_delete(
    link_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    links.delete(db, links.get_link(db, link_id), auth.user.id)
    return ok({"id": link_id, "deleted": True})


@router.get("/share-links/{link_id}/secret", name="share_links_secret", response_model=Envelope[EmbedSecretOut])
def share_links_secret(
    link_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    link = links.get_link(db, link_id)
    return ok({"secret": links.secret_of(link), "rotated_at": link.secret_rotated_at})


@router.post("/share-links/{link_id}/secret", name="share_links_secret_rotate", response_model=Envelope[EmbedSecretOut])
def share_links_secret_rotate(
    link_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(links.rotate_secret(db, links.get_link(db, link_id), auth.user.id))


@router.post(
    "/share-links/{link_id}/preview-viewer", name="share_links_preview_viewer",
    response_model=Envelope[PreviewViewerOut],
)  # fmt: skip
def share_links_preview_viewer(
    link_id: int, body: PreviewViewerIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """ "Open as this viewer": the embed address with a 10-minute token for the typed values."""
    return ok(links.preview_viewer(db, links.get_link(db, link_id), auth.user.id, body.rows))
