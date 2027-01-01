"""Charts (plan 04 section 6). Read and run saved charts with `charts.read`; everything else with `charts.manage`.

Certification needs the certify permission of phase 07; until it exists, `charts.manage` stands in.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require
from app.charts import registry, service
from app.charts.schemas import (
    CertifyIn,
    ChartDeleted,
    ChartDependencies,
    ChartDetail,
    ChartIn,
    ChartItem,
    ChartPatch,
    ChartPreviewIn,
    ChartPreviewOut,
    ChartStats,
    ChartTypeOut,
    ChartValidateIn,
    ChartValidateOut,
    DataIn,
    DataOut,
    DuplicateIn,
    FavoriteOut,
    FormulaCheckIn,
    FormulaCheckOut,
    SuggestIn,
    SuggestOut,
)
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, PagedEnvelope, ok, validation_error
from app.governance import reach
from app.models import Chart

router = APIRouter(tags=["charts"], responses=ERROR_RESPONSES)

READ = "charts.read"
MANAGE = "charts.manage"


def _get_row(db: Session, chart_id: int) -> Chart:
    """A chart in the person's reach: outside their role's scopes it answers 404, like a missing one."""
    row = service.get_row(db, chart_id=chart_id)
    if not reach.in_reach(db, "chart", row.id, row.created_by):
        raise ApiError(404, "not_found", "Chart not found.")
    return row


@router.get("/charts/types", name="charts_types", response_model=Envelope[list[ChartTypeOut]])
def charts_types(_: Auth = Depends(require(READ))) -> JSONResponse:
    return ok(registry.as_json())


@router.get("/charts/stats", name="charts_stats", response_model=Envelope[ChartStats])
def charts_stats(auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.stats(db, auth.user.id))


@router.get("/charts", name="charts_list", response_model=PagedEnvelope[ChartItem])
def charts_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    search: str = "",
    q: str = Query("", description="The same as `search`; the quick launcher (Ctrl+K) sends `q` to every list."),
    sort: str = "-updated_at",
    chart_type: str | None = None,
    dataset_id: int | None = None,
    scope: str | None = None,
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    if sort not in service.SORTS:
        raise validation_error({"sort": f"Sort by one of: {', '.join(service.SORTS)}."})
    if scope and scope not in service.SCOPES:
        raise validation_error({"scope": f"Use one of: {', '.join(service.SCOPES)}."})
    if chart_type and registry.get(chart_type) is None:
        raise validation_error({"chart_type": service.UNKNOWN_TYPE})
    rows, total = service.list_rows(
        db,
        auth.user.id,
        search=search or q,
        chart_type=chart_type,
        dataset_id=dataset_id,
        scope=scope,
        sort=sort,
        page=page,
        page_size=page_size,
        limit=reach.limit(db, "chart"),
    )
    return ok(rows, meta={"page": page, "page_size": page_size, "total": total})


@router.post("/charts/validate", name="charts_validate", response_model=Envelope[ChartValidateOut])
def charts_validate(
    body: ChartValidateIn, _: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.validate(db, body.model_dump()))


@router.post("/charts/preview", name="charts_preview", response_model=Envelope[ChartPreviewOut])
def charts_preview(
    body: ChartPreviewIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.preview(db, auth.user.id, body.model_dump()))


@router.post(
    "/charts/calculated-fields/check", name="charts_calculated_fields_check", response_model=Envelope[FormulaCheckOut]
)
def charts_calculated_fields_check(
    body: FormulaCheckIn, _: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.check_formula(db, body.model_dump()))


@router.post("/charts/suggest", name="charts_suggest", response_model=Envelope[SuggestOut])
def charts_suggest(body: SuggestIn, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.suggest(db, body.model_dump()))


@router.post("/charts", name="charts_create", response_model=Envelope[ChartDetail], status_code=201)
def charts_create(body: ChartIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)) -> JSONResponse:
    chart = service.create(db, auth.org_id, auth.user.id, body.model_dump())
    return ok(service.detail_out(db, chart, auth.user.id), status_code=201)


@router.get("/charts/{chart_id}", name="charts_get", response_model=Envelope[ChartDetail])
def charts_get(chart_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.detail_out(db, _get_row(db, chart_id), auth.user.id))


@router.put("/charts/{chart_id}", name="charts_update", response_model=Envelope[ChartDetail])
def charts_update(
    chart_id: int, body: ChartPatch, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    chart = service.update(db, _get_row(db, chart_id), auth.user.id, body.model_dump(exclude_unset=True))
    return ok(service.detail_out(db, chart, auth.user.id))


@router.delete("/charts/{chart_id}", name="charts_delete", response_model=Envelope[ChartDeleted])
def charts_delete(
    chart_id: int, force: bool = False, _: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    service.delete(db, _get_row(db, chart_id), force=force)
    return ok({"id": chart_id, "deleted": True})


@router.get("/charts/{chart_id}/dependencies", name="charts_dependencies", response_model=Envelope[ChartDependencies])
def charts_dependencies(chart_id: int, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.dependencies(db, _get_row(db, chart_id)))


@router.post(
    "/charts/{chart_id}/duplicate", name="charts_duplicate", response_model=Envelope[ChartDetail], status_code=201
)
def charts_duplicate(
    chart_id: int,
    body: DuplicateIn | None = None,
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    name = body.name if body else None
    copy = service.duplicate(db, _get_row(db, chart_id), auth.user.id, name)
    return ok(service.detail_out(db, copy, auth.user.id), status_code=201)


@router.put("/charts/{chart_id}/favorite", name="charts_favorite", response_model=Envelope[FavoriteOut])
def charts_favorite(chart_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok({"is_favorite": service.set_favorite(db, _get_row(db, chart_id), auth.user.id, True)})


@router.delete("/charts/{chart_id}/favorite", name="charts_unfavorite", response_model=Envelope[FavoriteOut])
def charts_unfavorite(
    chart_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok({"is_favorite": service.set_favorite(db, _get_row(db, chart_id), auth.user.id, False)})


@router.put("/charts/{chart_id}/certification", name="charts_certify", response_model=Envelope[ChartDetail])
def charts_certify(
    chart_id: int,
    body: CertifyIn | None = None,
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    chart = service.certify(db, _get_row(db, chart_id), auth.user.id, body.note if body else None)
    return ok(service.detail_out(db, chart, auth.user.id))


@router.delete("/charts/{chart_id}/certification", name="charts_uncertify", response_model=Envelope[ChartDetail])
def charts_uncertify(
    chart_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    chart = service.uncertify(db, _get_row(db, chart_id))
    return ok(service.detail_out(db, chart, auth.user.id))


@router.post("/charts/{chart_id}/data", name="charts_data", response_model=Envelope[DataOut])
def charts_data(
    chart_id: int, body: DataIn, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.data(db, auth.user.id, _get_row(db, chart_id), body.model_dump()))
