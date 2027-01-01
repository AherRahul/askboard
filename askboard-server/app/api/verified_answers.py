"""Verified answers (plan 08, 6.11): questions paired with the SQL that answers them.

Read with `saved_queries.read`; add, edit, verify, withdraw, delete and "Run SQL" with `saved_queries.manage`.
The service is `app/ai/verified.py`.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.ai import verified
from app.api.deps import Auth, get_db, require
from app.core.envelope import ERROR_RESPONSES, Envelope, PageMeta, ok
from app.schemas import UtcDatetime

router = APIRouter(tags=["verified answers"], responses=ERROR_RESPONSES)


# --- Shapes ---------------------------------------------------------------------------------------------------


class VerifiedAnswerTarget(BaseModel):
    type: str  # dataset, connection
    id: int
    name: str


class VerifiedAnswerOut(BaseModel):
    id: int
    question: str
    sql: str
    note: str | None
    applies_to: VerifiedAnswerTarget
    is_verified: bool
    verified_by: int | None
    verified_by_name: str | None
    verified_at: UtcDatetime | None
    created_by: int
    created_by_name: str | None
    created_through: str  # app, insight_ai, mcp
    created_at: UtcDatetime
    updated_at: UtcDatetime


class VerifiedAnswerPageMeta(PageMeta):
    verified: int  # "{verified} of {total} verified"


class VerifiedAnswerListEnvelope(BaseModel):
    success: Literal[True] = True
    data: list[VerifiedAnswerOut]
    meta: VerifiedAnswerPageMeta


class VerifiedAnswerIn(BaseModel):
    """Add an answer. Lengths and the SQL are checked by the service with the plan's messages."""

    model_config = ConfigDict(extra="ignore")

    question: str = Field(default="", max_length=2000)
    sql: str = Field(default="", max_length=verified.SQL_MAX)
    note: str | None = Field(default=None, max_length=5000)
    dataset_id: int | None = None
    connection_id: int | None = None
    is_verified: bool = False


class VerifiedAnswerPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    question: str | None = Field(default=None, max_length=2000)
    sql: str | None = Field(default=None, max_length=verified.SQL_MAX)
    note: str | None = Field(default=None, max_length=5000)
    dataset_id: int | None = None
    connection_id: int | None = None
    is_verified: bool | None = None


class VerifiedAnswerRunIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sql: str = Field(default="", max_length=verified.SQL_MAX)
    dataset_id: int | None = None
    connection_id: int | None = None


class VerifiedAnswerRunOut(BaseModel):
    columns: list[dict[str, Any]]
    rows: list[list[Any]]
    row_count: int
    truncated: bool


class VerifiedAnswerDeleted(BaseModel):
    id: int
    deleted: bool


# --- Routes ---------------------------------------------------------------------------------------------------


@router.get("/verified-answers", name="verified_answers_list", response_model=VerifiedAnswerListEnvelope)
def verified_answers_list(
    q: str = Query("", max_length=300),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    auth: Auth = Depends(require(verified.READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    rows, total, count = verified.list_rows(db, auth, q, page, page_size)
    data = [VerifiedAnswerOut.model_validate(item) for item in verified.outs(db, rows)]
    return ok(data, meta={"page": page, "page_size": page_size, "total": total, "verified": count})


@router.post(
    "/verified-answers", name="verified_answers_create", response_model=Envelope[VerifiedAnswerOut], status_code=201
)
def verified_answers_create(
    body: VerifiedAnswerIn, auth: Auth = Depends(require(verified.MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = verified.create(
        db,
        auth,
        question=body.question,
        sql=body.sql,
        note=body.note,
        dataset_id=body.dataset_id,
        connection_id=body.connection_id,
        is_verified=body.is_verified,
    )
    db.commit()
    return ok(VerifiedAnswerOut.model_validate(verified.out(db, row)), status_code=201)


# Declared before /{answer_id} routes so "run" is never read as an id.
@router.post("/verified-answers/run", name="verified_answers_run", response_model=Envelope[VerifiedAnswerRunOut])
def verified_answers_run(
    body: VerifiedAnswerRunIn, auth: Auth = Depends(require(verified.MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """ "Run SQL" in the dialog: the first 5 rows, run exactly as Ask AI would run the answer."""
    target = verified.target_of(db, auth, body.dataset_id, body.connection_id)
    ran = verified.run_sql(db, auth, target, body.sql, verified.RUN_ROWS, history_source="verified_answer")
    return ok({"columns": ran.columns, "rows": ran.rows, "row_count": ran.row_count, "truncated": ran.truncated})


@router.get("/verified-answers/{answer_id}", name="verified_answers_get", response_model=Envelope[VerifiedAnswerOut])
def verified_answers_get(
    answer_id: int, auth: Auth = Depends(require(verified.READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(VerifiedAnswerOut.model_validate(verified.out(db, verified.get_row(db, auth, answer_id))))


@router.patch(
    "/verified-answers/{answer_id}", name="verified_answers_update", response_model=Envelope[VerifiedAnswerOut]
)
def verified_answers_update(
    answer_id: int,
    body: VerifiedAnswerPatch,
    auth: Auth = Depends(require(verified.MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = verified.update(db, auth, verified.get_row(db, auth, answer_id), body.model_dump(exclude_unset=True))
    db.commit()
    return ok(VerifiedAnswerOut.model_validate(verified.out(db, row)))


@router.post(
    "/verified-answers/{answer_id}/verify", name="verified_answers_verify", response_model=Envelope[VerifiedAnswerOut]
)
def verified_answers_verify(
    answer_id: int, auth: Auth = Depends(require(verified.MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = verified.set_verified(db, auth, verified.get_row(db, auth, answer_id), True)
    db.commit()
    return ok(VerifiedAnswerOut.model_validate(verified.out(db, row)))


@router.post(
    "/verified-answers/{answer_id}/withdraw",
    name="verified_answers_withdraw",
    response_model=Envelope[VerifiedAnswerOut],
)
def verified_answers_withdraw(
    answer_id: int, auth: Auth = Depends(require(verified.MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = verified.set_verified(db, auth, verified.get_row(db, auth, answer_id), False)
    db.commit()
    return ok(VerifiedAnswerOut.model_validate(verified.out(db, row)))


@router.delete(
    "/verified-answers/{answer_id}", name="verified_answers_delete", response_model=Envelope[VerifiedAnswerDeleted]
)
def verified_answers_delete(
    answer_id: int, auth: Auth = Depends(require(verified.MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    verified.delete(db, auth, verified.get_row(db, auth, answer_id))
    db.commit()
    return ok({"id": answer_id, "deleted": True})
