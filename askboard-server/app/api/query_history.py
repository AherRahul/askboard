"""Query history (plan 02 sections 6.15 to 6.19).

`query_history.read` sees everyone's runs and may export them; someone who can only run SQL Lab
(`sqllab.execute`) sees their own runs (SQL Lab's History tab).
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require, workspace_auth
from app.core.envelope import ERROR_RESPONSES, Envelope, forbidden, ok, validation_error
from app.sqllab import guardrails, history
from app.sqllab.schemas import Deleted, HistoryOut, HistoryPage, HistorySummary, HistoryUser

router = APIRouter(tags=["run history"], responses=ERROR_RESPONSES)

READ_ALL = "query_history.read"
EXECUTE = "sqllab.execute"
ADMIN = "organization.manage"


def _readers() -> Callable[[Auth], Auth]:
    def check(auth: Auth = Depends(workspace_auth)) -> Auth:
        if not (auth.can(READ_ALL) or auth.can(EXECUTE)):
            raise forbidden()
        return auth

    return check


READERS = _readers()


def _out(row: object) -> dict[str, object]:
    return HistoryOut.model_validate(row, from_attributes=True).model_dump(mode="json")


def _check_filters(timeframe: str, status: str | None) -> None:
    if timeframe not in history.TIMEFRAMES:
        raise validation_error({"timeframe": f"Use one of: {', '.join(history.TIMEFRAMES)}."})
    if status is not None and status not in history.STATUS_FILTERS:
        raise validation_error({"status": f"Use one of: {', '.join(history.STATUS_FILTERS)}."})


@router.get("/query-history", name="query_history_list", response_model=HistoryPage)
def query_history_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    timeframe: str = "all",
    status: str | None = None,
    user_id: int | None = None,
    search: str = "",
    mine: bool = False,
    connection_id: int | None = None,
    auth: Auth = Depends(READERS),
    db: Session = Depends(get_db),
) -> JSONResponse:
    _check_filters(timeframe, status)
    can_read_all = auth.can(READ_ALL)
    query = history.filtered(
        user_id=auth.user.id, can_read_all=can_read_all, mine=mine, timeframe=timeframe, status=status,
        person=user_id, search=search, connection_id=connection_id,
    )  # fmt: skip
    rows, total = history.page_of(db, query, page, page_size)
    meta = {
        "page": page,
        "page_size": page_size,
        "total": total,
        "can_read_all": can_read_all,
        "retention_days": guardrails.read(db).retention_days,
    }
    return ok([_out(r) for r in rows], meta=meta)


@router.get("/query-history/summary", name="query_history_summary", response_model=Envelope[HistorySummary])
def query_history_summary(auth: Auth = Depends(READERS), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(history.summary(db, auth.user.id, auth.can(READ_ALL)))


@router.get("/query-history/users", name="query_history_users", response_model=Envelope[list[HistoryUser]])
def query_history_users(auth: Auth = Depends(READERS), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(history.people(db, auth.user.id, auth.can(READ_ALL)))


@router.get("/query-history/export", name="query_history_export", response_class=StreamingResponse)
def query_history_export(
    timeframe: str = "all",
    status: str | None = None,
    user_id: int | None = None,
    search: str = "",
    connection_id: int | None = None,
    auth: Auth = Depends(require(READ_ALL)),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    _check_filters(timeframe, status)
    query = history.filtered(
        user_id=auth.user.id, can_read_all=True, timeframe=timeframe, status=status, person=user_id,
        search=search, connection_id=connection_id,
    )  # fmt: skip
    return StreamingResponse(
        history.export_lines(db, query),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="query-history.csv"'},
    )


@router.get("/query-history/{history_id}", name="query_history_get", response_model=Envelope[HistoryOut])
def query_history_get(history_id: int, auth: Auth = Depends(READERS), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(_out(history.get_row(db, history_id, auth.user.id, auth.can(READ_ALL))))


@router.delete("/query-history/{history_id}", name="query_history_delete", response_model=Envelope[Deleted])
def query_history_delete(history_id: int, auth: Auth = Depends(READERS), db: Session = Depends(get_db)) -> JSONResponse:
    can_read_all = auth.can(READ_ALL)
    row = history.get_row(db, history_id, auth.user.id, can_read_all)
    history.delete(db, row, auth.user.id, is_admin=can_read_all and auth.can(ADMIN))
    return ok({"id": history_id, "deleted": True})
