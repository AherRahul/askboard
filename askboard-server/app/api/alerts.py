"""Alerts and scheduled reports API (plan 10 section 6.1).

- Reading (the page, the log, the dialog's checks) needs `alerts.read`; creating, editing, pausing, deleting,
  sending and test sends need `alerts.manage`, and someone else's alert also needs its owner or an admin.
  With "Alerts & Reports" switched off (phase 07) every call answers 403 `feature_disabled`.
- `POST /alerts/test` never fails for issues: they come back with 200. Test sends are limited to 5 a
  minute per person, send-now to 10 (429 `rate_limited`).
- `GET /alerts/columns` lists what a condition can name on a chart or dataset, for the builder.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.alerts import checks, hooks, service, sources  # noqa: F401 - hooks registers the dependency hooks
from app.alerts.schemas import (
    AlertColumnOut,
    AlertCreateIn,
    AlertDeleted,
    AlertOut,
    AlertPatchIn,
    AlertStatsOut,
    AlertTestIn,
    AlertTestOut,
    ChannelOut,
    ChatChannelOut,
    DeliveryOut,
    DeliveryStarted,
)
from app.api.deps import Auth, check_permission, get_db, require
from app.core import ratelimit
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, PagedEnvelope, ok
from app.models import Chart, Dataset

router = APIRouter(prefix="/alerts", tags=["alerts"], responses=ERROR_RESPONSES)

READ = "alerts.read"
MANAGE = "alerts.manage"

ratelimit.BUCKETS.setdefault("alerts_test", (5, 60))  # test sends per person (plan 4.7)
ratelimit.BUCKETS.setdefault("alerts_send_now", (10, 60))  # send-now per person
TOO_MANY_TESTS = "You've sent 5 tests in the last minute. Wait a moment and try again."
TOO_MANY_SENDS = "You've sent 10 in the last minute. Wait a moment and try again."
CHOOSE_ONE = "Choose a chart or a dataset."
NO_SOURCE = "Not found."

Sort = Literal["-updated_at", "updated_at", "-created_at", "name", "-name", "next_run_at", "-last_triggered_at"]


@router.get("", name="alerts_list", response_model=PagedEnvelope[AlertOut])
def alerts_list(
    type: Literal["alert", "report"] | None = Query(None),
    active: bool | None = Query(None),
    q: str | None = Query(None, max_length=200),
    sort: Sort = Query("-updated_at"),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Alerts or digests (`kind=report`), newest change first (`page_size` 12 for alerts, 9 for digests)."""
    rows, total = service.list_rows(
        db, type_=type, active=active, q=q, sort=sort, page=page, page_size=page_size
    )  # fmt: skip
    return ok(
        [service.item_out(db, r, auth) for r in rows], meta={"page": page, "page_size": page_size, "total": total}
    )


@router.get("/stats", name="alerts_stats", response_model=Envelope[AlertStatsOut])
def alerts_stats(_: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.stats(db))


@router.get("/channels", name="alerts_channels", response_model=Envelope[list[ChannelOut]])
def alerts_channels(auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    """Each channel, whether it is set up, what is missing, and its recipient rules."""
    return ok(checks.channels(db, auth.org_id))


@router.get("/chat-channels", name="alerts_chat_channels", response_model=Envelope[list[ChatChannelOut]])
def alerts_chat_channels(auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    """Team chat channels the person can post in (phase 13; none until it is built)."""
    return ok(checks.chat_channels(db, auth.org_id, auth.user.id))


@router.get("/columns", name="alerts_columns", response_model=Envelope[list[AlertColumnOut]])
def alerts_columns(
    chart_id: int | None = Query(None),
    dataset_id: int | None = Query(None),
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """What a condition can name: a chart's result columns, or a dataset's columns the person may see, A to Z."""
    if bool(chart_id) == bool(dataset_id):
        raise ApiError(400, "validation_error", CHOOSE_ONE, {"fields": {"chart_id": CHOOSE_ONE}})
    ref = sources.chart_ref(db, chart_id) if chart_id else sources.dataset_ref(db, dataset_id or 0)
    if not checks.can_read(db, auth, ref):
        raise ApiError(404, "not_found", NO_SOURCE)
    if ref.kind == "chart":
        chart = db.get(Chart, ref.id)
        found = sources.chart_columns(db, auth.user.id, chart) if chart is not None else []
        return ok(sorted(found, key=lambda c: c["name"].lower()))
    dataset = db.get(Dataset, ref.id)
    return ok(sources.dataset_columns(db, auth.user.id, dataset) if dataset is not None else [])


@router.post("/test", name="alerts_test", response_model=Envelope[AlertTestOut])
def alerts_test(body: AlertTestIn, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    """`validate` (issues and warnings), `check` (read the data now and say whether it would fire) or `send` (one
    test message to the recipients, whatever the condition says)."""
    if body.mode == "send":
        check_permission(auth, MANAGE)
        ratelimit.hit("alerts_test", f"user:{auth.user.id}", TOO_MANY_TESTS)
    return ok(service.test(db, auth, body.mode, body.alert))


@router.post("", name="alerts_create", status_code=201, response_model=Envelope[AlertOut])
def alerts_create(
    body: AlertCreateIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Save an alert or digest. 400 `validation_error` with `details.issues` while any issue remains."""
    row = service.create(db, auth, body, active=body.active)
    return ok(service.item_out(db, row, auth), status_code=201)


@router.get("/{alert_id}", name="alerts_get", response_model=Envelope[AlertOut])
def alerts_get(alert_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.item_out(db, service.get_row(db, alert_id), auth))


@router.patch("/{alert_id}", name="alerts_update", response_model=Envelope[AlertOut])
def alerts_update(
    alert_id: int, body: AlertPatchIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Any field; `{"active": false}` pauses and `{"active": true}` resumes (the next run is planned from now).
    The type can't change."""
    row = service.get_row(db, alert_id)
    service.require_editor(auth, row)
    row = service.update_row(db, auth, row, body.model_dump(exclude_unset=True))
    return ok(service.item_out(db, row, auth))


@router.delete("/{alert_id}", name="alerts_delete", response_model=Envelope[AlertDeleted])
def alerts_delete(alert_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)) -> JSONResponse:
    """Stops it at once and deletes its delivery log."""
    row = service.get_row(db, alert_id)
    service.require_editor(auth, row)
    service.delete_row(db, auth, row)
    return ok({"deleted": True})


@router.post("/{alert_id}/duplicate", name="alerts_duplicate", status_code=201, response_model=Envelope[AlertOut])
def alerts_duplicate(
    alert_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """A paused copy named "{name} (copy)", owned by whoever copied it."""
    row = service.duplicate(db, auth, service.get_row(db, alert_id))
    return ok(service.item_out(db, row, auth), status_code=201)


@router.post("/{alert_id}/send-now", name="alerts_send_now", status_code=202, response_model=Envelope[DeliveryStarted])
def alerts_send_now(
    alert_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Run it now on the queue. A digest sends; an alert checks and sends only if it fires. The delivery row with
    `delivery_id` appears in the log when the run ends."""
    row = service.get_row(db, alert_id)
    service.require_editor(auth, row)
    ratelimit.hit("alerts_send_now", f"user:{auth.user.id}", TOO_MANY_SENDS)
    return ok({"delivery_id": service.send_now(db, auth, row)}, status_code=202)


@router.get("/{alert_id}/deliveries", name="alerts_deliveries", response_model=PagedEnvelope[DeliveryOut])
def alerts_deliveries(
    alert_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """The delivery log, newest first (kept 90 days)."""
    row = service.get_row(db, alert_id)
    rows, total = service.deliveries(db, row.id, page, page_size)
    names = service.chat_channel_names(db, rows)
    return ok(
        [service.delivery_out(r, names) for r in rows], meta={"page": page, "page_size": page_size, "total": total}
    )
