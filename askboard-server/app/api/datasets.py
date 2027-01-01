"""Datasets (plan 03 section 6). Read with `datasets.read`; change with `datasets.manage`."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require
from app.core.envelope import ERROR_RESPONSES, Envelope, PagedEnvelope, not_found, ok, validation_error
from app.datasets import imports, service, sync
from app.datasets.schemas import (
    ColumnIn,
    ColumnPatch,
    DatasetColumnOut,
    DatasetDeleted,
    DatasetDetail,
    DatasetIn,
    DatasetItem,
    DatasetPatch,
    DatasetRefreshOut,
    DatasetStatsOut,
    Deleted,
    Dependencies,
    ImportOut,
    MetricIn,
    MetricOut,
    MetricPatch,
    PreviewOut,
    RefreshIn,
    SyncIn,
    SyncReport,
    ValidateIn,
    ValidateOut,
)
from app.governance import reach
from app.governance.policies import enforce
from app.models import Dataset, DatasetImport

router = APIRouter(tags=["datasets"], responses=ERROR_RESPONSES)

READ = "datasets.read"
MANAGE = "datasets.manage"
SOURCE_TYPES = ("table", "sql", "python")
QUERY_MODES = ("direct_query", "import")


def _get_row(db: Session, dataset_id: int) -> Dataset:
    """A dataset in the person's reach: outside their role's scopes it answers 404, like a missing one."""
    row = service.get_row(db, dataset_id=dataset_id)
    if not reach.in_reach(db, "dataset", row.id, row.created_by):
        raise not_found()
    return row


@router.get("/datasets/stats", name="datasets_stats", response_model=Envelope[DatasetStatsOut])
def datasets_stats(_: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.stats(db))


@router.get("/datasets", name="datasets_list", response_model=PagedEnvelope[DatasetItem])
def datasets_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    q: str = "",
    sort: str = "-updated_at",
    source_type: str | None = None,
    query_mode: str | None = None,
    connection_id: int | None = None,
    certification: str | None = None,
    _: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    if sort not in service.SORTS:
        raise validation_error({"sort": f"Sort by one of: {', '.join(service.SORTS)}."})
    if source_type and source_type not in SOURCE_TYPES:
        raise validation_error({"source_type": f"Use one of: {', '.join(SOURCE_TYPES)}."})
    if query_mode and query_mode not in QUERY_MODES:
        raise validation_error({"query_mode": f"Use one of: {', '.join(QUERY_MODES)}."})
    rows, total = service.list_rows(
        db,
        q=q,
        source_type=source_type,
        query_mode=query_mode,
        connection_id=connection_id,
        certification=certification,
        sort=sort,
        page=page,
        page_size=page_size,
        limit=reach.limit(db, "dataset"),
    )
    return ok(rows, meta={"page": page, "page_size": page_size, "total": total})


@router.post("/datasets/validate", name="datasets_validate", response_model=Envelope[ValidateOut])
def datasets_validate(
    body: ValidateIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.validate(db, auth.user.id, auth.can(service.BYPASS), body.model_dump()))


@router.post("/datasets", name="datasets_create", response_model=Envelope[DatasetDetail], status_code=201)
def datasets_create(
    body: DatasetIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    payload = body.model_dump(exclude_unset=True)
    payload["connection_id"] = body.connection_id
    dataset, import_id = service.create(db, auth.org_id, auth.user.id, auth.can(service.BYPASS), payload)
    return ok(service.detail_out(db, dataset, import_id=import_id), status_code=201)


@router.get("/datasets/{dataset_id}", name="datasets_get", response_model=Envelope[DatasetDetail])
def datasets_get(dataset_id: int, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.detail_out(db, _get_row(db, dataset_id)))


@router.patch("/datasets/{dataset_id}", name="datasets_update", response_model=Envelope[DatasetDetail])
def datasets_update(
    dataset_id: int, body: DatasetPatch, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    dataset = _get_row(db, dataset_id)
    report = service.update(db, dataset, auth.user.id, auth.can(service.BYPASS), body.model_dump(exclude_unset=True))
    return ok(service.detail_out(db, dataset, sync_report=report))


@router.delete("/datasets/{dataset_id}", name="datasets_delete", response_model=Envelope[DatasetDeleted])
def datasets_delete(
    dataset_id: int,
    cascade: bool = False,
    force: bool = False,
    _: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    charts = service.delete(db, _get_row(db, dataset_id), cascade=cascade, force=force)
    return ok({"id": dataset_id, "deleted": True, "charts_deleted": charts})


@router.get("/datasets/{dataset_id}/dependencies", name="datasets_dependencies", response_model=Envelope[Dependencies])
def datasets_dependencies(
    dataset_id: int, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(sync.dependencies(db, _get_row(db, dataset_id).id))


# --- Columns ------------------------------------------------------------------------------------------------------


@router.get("/datasets/{dataset_id}/columns", name="datasets_columns", response_model=Envelope[list[DatasetColumnOut]])
def datasets_columns(
    dataset_id: int, auth: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    # Phase 07: columns a column rule hides from this person are left out; `protected_by` names the rules
    # for those who may read them.
    dataset = _get_row(db, dataset_id)
    rows = service.list_columns(db, dataset)
    return ok(enforce.columns_view(db, auth.user.id, dataset, rows, show_protection=auth.can("security_policies.read")))


@router.post(
    "/datasets/{dataset_id}/columns",
    name="datasets_columns_create",
    response_model=Envelope[DatasetColumnOut],
    status_code=201,
)
def datasets_columns_create(
    dataset_id: int, body: ColumnIn, _: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    column = service.create_column(db, _get_row(db, dataset_id), body.model_dump())
    return ok(service.column_out(column), status_code=201)


@router.post("/datasets/{dataset_id}/columns/sync", name="datasets_columns_sync", response_model=Envelope[SyncReport])
def datasets_columns_sync(
    dataset_id: int, body: SyncIn, _: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    dataset = _get_row(db, dataset_id)
    return ok(service.sync_columns(db, dataset, dry_run=body.dry_run, confirm=body.confirm_breaking))


@router.patch(
    "/datasets/{dataset_id}/columns/{column_id}",
    name="datasets_columns_update",
    response_model=Envelope[DatasetColumnOut],
)
def datasets_columns_update(
    dataset_id: int,
    column_id: int,
    body: ColumnPatch,
    _: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    dataset = _get_row(db, dataset_id)
    column = service.update_column(
        db, dataset, service.get_column(db, dataset, column_id), body.model_dump(exclude_unset=True)
    )
    return ok(service.column_out(column))


@router.delete(
    "/datasets/{dataset_id}/columns/{column_id}", name="datasets_columns_delete", response_model=Envelope[Deleted]
)
def datasets_columns_delete(
    dataset_id: int,
    column_id: int,
    confirm_breaking: bool = False,
    _: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    dataset = _get_row(db, dataset_id)
    service.delete_column(db, dataset, service.get_column(db, dataset, column_id), confirm_breaking)
    return ok({"id": column_id, "deleted": True})


# --- Metrics ------------------------------------------------------------------------------------------------------


@router.get("/datasets/{dataset_id}/metrics", name="datasets_metrics", response_model=Envelope[list[MetricOut]])
def datasets_metrics(dataset_id: int, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok([service.metric_out(m) for m in service.list_metrics(db, _get_row(db, dataset_id))])


@router.post(
    "/datasets/{dataset_id}/metrics",
    name="datasets_metrics_create",
    response_model=Envelope[MetricOut],
    status_code=201,
)
def datasets_metrics_create(
    dataset_id: int, body: MetricIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    metric = service.create_metric(db, _get_row(db, dataset_id), auth.user.id, body.model_dump())
    return ok(service.metric_out(metric), status_code=201)


@router.patch(
    "/datasets/{dataset_id}/metrics/{metric_id}", name="datasets_metrics_update", response_model=Envelope[MetricOut]
)
def datasets_metrics_update(
    dataset_id: int,
    metric_id: int,
    body: MetricPatch,
    _: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    dataset = _get_row(db, dataset_id)
    metric = service.update_metric(
        db, dataset, service.get_metric(db, dataset, metric_id), body.model_dump(exclude_unset=True)
    )
    return ok(service.metric_out(metric))


@router.delete(
    "/datasets/{dataset_id}/metrics/{metric_id}", name="datasets_metrics_delete", response_model=Envelope[Deleted]
)
def datasets_metrics_delete(
    dataset_id: int, metric_id: int, _: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    dataset = _get_row(db, dataset_id)
    db.delete(service.get_metric(db, dataset, metric_id))
    db.commit()
    return ok({"id": metric_id, "deleted": True})


# --- Preview and imports ------------------------------------------------------------------------------------------


@router.get("/datasets/{dataset_id}/preview", name="datasets_preview", response_model=Envelope[PreviewOut])
def datasets_preview(
    dataset_id: int,
    limit: int = Query(50, ge=1, le=10_000),
    refresh: bool = False,
    auth: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    return ok(service.preview(db, auth.user.id, _get_row(db, dataset_id), limit, refresh))


@router.post(
    "/datasets/{dataset_id}/refresh",
    name="datasets_refresh",
    response_model=Envelope[DatasetRefreshOut],
    status_code=202,
)
def datasets_refresh(
    dataset_id: int, body: RefreshIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    dataset = _get_row(db, dataset_id)
    row = imports.start(db, dataset, trigger="manual", user_id=auth.user.id, strategy=body.strategy)
    return ok({"import_id": row.id, "status": row.status}, status_code=202)


@router.get("/datasets/{dataset_id}/imports", name="datasets_imports", response_model=PagedEnvelope[ImportOut])
def datasets_imports(
    dataset_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    dataset = _get_row(db, dataset_id)
    where = DatasetImport.dataset_id == dataset.id
    total = int(db.scalar(select(func.count()).select_from(DatasetImport).where(where)) or 0)
    rows = db.scalars(
        select(DatasetImport)
        .where(where)
        .order_by(DatasetImport.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return ok([service.import_out(r) for r in rows], meta={"page": page, "page_size": page_size, "total": total})
