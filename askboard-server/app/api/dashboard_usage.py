"""Dashboard usage (plan 13 part D: sections 3.16, 4.13 and 6.13).

- `POST /dashboards/{id}/views`: the dashboard page counts an open after 3 seconds visible (`dashboards.read`).
- `GET /dashboards/{id}/usage`: one dashboard's numbers, for people who can change it (`can.usage`).
- `GET /dashboards/usage`: every dashboard the person can change (the Dashboards page's "Usage" menu item).
- `GET /share-links/{id}/usage`: a public link's opens per day, for its card's sparkline.

Public links and embeds count through Phase 06's `POST /public/dashboards/{token}/opens` (app/api/dashboards.py).
This router is mounted before the dashboards router so `/dashboards/usage` is never read as a dashboard id.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, ok, validation_error
from app.dashboards import service, usage
from app.dashboards.usage_schemas import (
    DashboardUsageOut,
    DashboardViewCountIn,
    DashboardViewCountOut,
    LinkUsageOut,
    WorkspaceUsageOut,
)
from app.governance import reach
from app.models import Dashboard
from app.sharing import links

router = APIRouter(tags=["dashboard usage"], responses=ERROR_RESPONSES)

PERIOD_MESSAGE = "Pick 7, 30, 90 or 365 days."


def _period(days: int) -> int:
    if days not in usage.PERIODS:
        raise validation_error({"days": PERIOD_MESSAGE})
    return days


def _dashboard(db: Session, auth: Auth, dashboard_id: int) -> Dashboard:
    """The dashboard, or 404 when it's missing, a draft the reader can't open, or outside their role scopes."""
    row = service.get_row(db, dashboard_id, can_edit=auth.can(service.MANAGE))
    if not reach.in_reach(db, "dashboard", row.id, row.created_by):
        raise ApiError(404, "not_found", service.NOT_FOUND)
    return row


@router.get("/dashboards/usage", name="dashboards_usage_workspace", response_model=Envelope[WorkspaceUsageOut])
def dashboards_usage_workspace(
    days: int = Query(30, description="7, 30, 90 or 365."),
    auth: Auth = Depends(require(service.MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    return ok(usage.workspace_usage(db, _period(days), reach.limit(db, "dashboard")))


@router.post(
    "/dashboards/{dashboard_id}/views", name="dashboards_count_view", response_model=Envelope[DashboardViewCountOut]
)
def dashboards_count_view(
    dashboard_id: int,
    body: DashboardViewCountIn,
    auth: Auth = Depends(require(service.READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = _dashboard(db, auth, dashboard_id)
    return ok({"counted": usage.count_member_open(db, row, auth.user.id, body.tab_key)})


@router.get("/dashboards/{dashboard_id}/usage", name="dashboards_usage", response_model=Envelope[DashboardUsageOut])
def dashboards_usage(
    dashboard_id: int,
    days: int = Query(30, description="7, 30, 90 or 365."),
    auth: Auth = Depends(require(service.MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = _dashboard(db, auth, dashboard_id)
    return ok(usage.dashboard_usage(db, row, _period(days)))


@router.get("/share-links/{link_id}/usage", name="share_links_usage", response_model=Envelope[LinkUsageOut])
def share_links_usage(
    link_id: int,
    days: int = Query(30, description="7, 30, 90 or 365."),
    auth: Auth = Depends(require(service.MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    return ok(usage.link_usage(db, links.get_link(db, link_id), _period(days)))
