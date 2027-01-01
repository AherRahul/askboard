"""TV screens (plan 06 sections 3.14 to 3.17, 4.9 and 6.6).

Signed in (`dashboards.manage`): the TV screens page and the "Add a TV", "Edit" and "Connect a TV" dialogs.
Public, no sign-in: the /tv page's code and claim calls, then the TV's own calls with its device token in
`Authorization: TV {token}` (the playlist, which is also its heartbeat, and the tiles' data).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import Auth, client_ip, get_db, platform_db, require
from app.core import ratelimit
from app.core.envelope import ERROR_RESPONSES, Envelope, ok
from app.dashboards import data, public
from app.dashboards import service as dashboards
from app.dashboards.schemas import DashboardDataIn, DashboardDataOut
from app.dashboards.service import MANAGE
from app.governance.policies import principal
from app.sharing import tv
from app.sharing.schemas import (
    TvClaimIn,
    TvClaimOut,
    TvCodeOut,
    TvConnectIn,
    TvOptionsOut,
    TvPlaylistOut,
    TvScreenDeletedOut,
    TvScreenIn,
    TvScreenOut,
    TvScreenPatch,
)

router = APIRouter(tags=["tv screens"], responses=ERROR_RESPONSES)
public_router = APIRouter(tags=["tv screens"], responses=ERROR_RESPONSES)


# --- The TV screens page (3.16, 3.17) ------------------------------------------------------------------------------


@router.get("/tv-screens", name="tv_screens_list", response_model=Envelope[list[TvScreenOut]])
def tv_screens_list(auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(tv.list_screens(db))


@router.get("/tv-screens/options", name="tv_screens_options", response_model=Envelope[TvOptionsOut])
def tv_screens_options(auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(tv.options(db))


@router.post("/tv-screens", name="tv_screens_create", response_model=Envelope[TvScreenOut], status_code=201)
def tv_screens_create(
    body: TvScreenIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    screen = tv.create(db, auth.org_id, auth.user.id, body.model_dump())
    return ok(tv.screen_out(db, screen), status_code=201)


@router.patch("/tv-screens/{screen_id}", name="tv_screens_update", response_model=Envelope[TvScreenOut])
def tv_screens_update(
    screen_id: int, body: TvScreenPatch, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    screen = tv.update(db, tv.get_screen(db, screen_id), auth.user.id, body.model_dump(exclude_unset=True))
    return ok(tv.screen_out(db, screen))


@router.post("/tv-screens/{screen_id}/connect", name="tv_screens_connect", response_model=Envelope[TvScreenOut])
def tv_screens_connect(
    screen_id: int, body: TvConnectIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    screen = tv.connect(db, tv.get_screen(db, screen_id), auth.user.id, body.code)
    return ok(tv.screen_out(db, screen))


@router.delete("/tv-screens/{screen_id}", name="tv_screens_delete", response_model=Envelope[TvScreenDeletedOut])
def tv_screens_delete(
    screen_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    tv.remove(db, tv.get_screen(db, screen_id), auth.user.id)
    return ok({"id": screen_id, "deleted": True})


# --- The /tv page: a code, then the claim it polls (3.14) ----------------------------------------------------------


@public_router.post("/public/tv/code", name="public_tv_code", response_model=Envelope[TvCodeOut], status_code=201)
def public_tv_code(request: Request, db: Session = Depends(platform_db)) -> JSONResponse:
    ip = client_ip(request)
    ratelimit.hit("tv_code", ip or "-")
    return ok(tv.new_code(db, ip), status_code=201)


@public_router.post("/public/tv/claim", name="public_tv_claim", response_model=Envelope[TvClaimOut])
def public_tv_claim(body: TvClaimIn, db: Session = Depends(platform_db)) -> JSONResponse:
    ratelimit.hit("tv_device", f"claim:{body.claim[:16]}")
    return ok(tv.claim(db, body.claim))


# --- The TV's own calls (3.15) --------------------------------------------------------------------------------------


@public_router.get("/public/tv/playlist", name="public_tv_playlist", response_model=Envelope[TvPlaylistOut])
def public_tv_playlist(authorization: str | None = Header(None), db: Session = Depends(platform_db)) -> JSONResponse:
    screen = tv.device(db, authorization)
    ratelimit.hit("tv_device", f"screen:{screen.id}")
    return ok(tv.playlist(db, screen, public.formats(db)))


@public_router.post(
    "/public/tv/dashboards/{dashboard_id}/data", name="public_tv_dashboard_data",
    response_model=Envelope[DashboardDataOut],
)  # fmt: skip
def public_tv_dashboard_data(
    dashboard_id: int,
    body: DashboardDataIn,
    authorization: str | None = Header(None),
    db: Session = Depends(platform_db),
) -> JSONResponse:
    screen = tv.device(db, authorization)
    ratelimit.hit("tv_device", f"screen:{screen.id}")
    row = tv.dashboard_for(db, screen, dashboard_id)
    document, _ = dashboards.public_document(db, row)
    # Row and column rules apply as the screen's role, not as the dashboard's creator (phase 07).
    with principal.seeing_as_role(screen.role_id):
        reply = data.run_tiles(
            db,
            row.created_by or 0,
            document,
            values={},  # a TV has no filter bar: every filter shows its default
            cross_filters=[],
            tile_keys=body.tile_keys,
            force_refresh=False,
            tz=body.tz,
            detail=False,
            currency=body.currency,  # a TV shows the board's default unless the page asks for another
        )
    return ok(reply)
