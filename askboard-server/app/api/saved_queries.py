"""Saved queries (plan 02 sections 6.10 to 6.14). Read with `saved_queries.read`; change with `saved_queries.manage`."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require
from app.core.envelope import ERROR_RESPONSES, Envelope, PagedEnvelope, ok, validation_error
from app.sqllab import saved
from app.sqllab.schemas import Deleted, SavedQueryIn, SavedQueryItem, SavedQueryOut, SavedQueryPatch

router = APIRouter(tags=["query library"], responses=ERROR_RESPONSES)

READ = "saved_queries.read"
MANAGE = "saved_queries.manage"


@router.get("/saved-queries", name="saved_queries_list", response_model=PagedEnvelope[SavedQueryItem])
def saved_queries_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(15, ge=1, le=100),
    search: str = "",
    mine: bool = False,
    sort: str = "-updated_at",
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    if sort not in saved.SORTS:
        raise validation_error({"sort": f"Sort by one of: {', '.join(saved.SORTS)}."})
    rows, total = saved.list_rows(
        db, user_id=auth.user.id, search=search, mine=mine, sort=sort, page=page, page_size=page_size
    )
    return ok(rows, meta={"page": page, "page_size": page_size, "total": total})


@router.post("/saved-queries", name="saved_queries_create", response_model=Envelope[SavedQueryOut], status_code=201)
def saved_queries_create(
    body: SavedQueryIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = saved.create(db, auth.org_id, auth.user.id, body.model_dump())
    return ok(saved.out(db, row), status_code=201)


@router.get("/saved-queries/{saved_query_id}", name="saved_queries_get", response_model=Envelope[SavedQueryOut])
def saved_queries_get(
    saved_query_id: int, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(saved.out(db, saved.get_row(db, saved_query_id)))


@router.patch("/saved-queries/{saved_query_id}", name="saved_queries_update", response_model=Envelope[SavedQueryOut])
def saved_queries_update(
    saved_query_id: int, body: SavedQueryPatch, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = saved.update(db, saved.get_row(db, saved_query_id), auth.user.id, body.model_dump(exclude_unset=True))
    return ok(saved.out(db, row))


@router.delete("/saved-queries/{saved_query_id}", name="saved_queries_delete", response_model=Envelope[Deleted])
def saved_queries_delete(
    saved_query_id: int, _: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = saved.get_row(db, saved_query_id)
    saved.delete(db, row)
    return ok({"id": saved_query_id, "deleted": True})
