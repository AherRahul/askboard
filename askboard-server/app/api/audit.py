"""Audit Logs tab (plan 07 sections 3.14 and 6.7): the list, the selects' values and the CSV export.

Readers need the audit read right or the roles read right (admins hold both).
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require_any
from app.core import audit, clock
from app.core.envelope import ERROR_RESPONSES, Envelope, PagedEnvelope, ok, validation_error
from app.governance import audit_log
from app.governance.schemas import AuditEventOut, AuditFacetsOut

router = APIRouter(tags=["audit"], responses=ERROR_RESPONSES)

READERS = ("audit_logs.read", "roles.read")


def _filters(
    q: str = Query("", max_length=200),
    action: str | None = Query(None, max_length=60),
    entity_type: str | None = Query(None, max_length=60),
    actor_user_id: int | None = None,
    start: datetime | None = Query(None, alias="from", description="UTC; the page converts the browser's zone."),
    end: datetime | None = Query(None, alias="to", description="UTC, not included."),
) -> audit_log.Filters:
    if start is not None and end is not None and end <= start:
        raise validation_error({"to": "Pick an end after the start."})
    return audit_log.Filters(
        q=q, action=action or None, entity_type=entity_type or None, actor_user_id=actor_user_id, start=start, end=end
    )


@router.get("/audit/events", name="audit_events", response_model=PagedEnvelope[AuditEventOut])
def audit_events(
    page: int = Query(1, ge=1),
    page_size: int = Query(audit_log.PAGE_SIZE, ge=1, le=100),
    filters: audit_log.Filters = Depends(_filters),
    _: Auth = Depends(require_any(*READERS)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Newest first."""
    rows, total = audit_log.search(db, filters, page, page_size)
    return ok(rows, meta={"page": page, "page_size": page_size, "total": total})


@router.get("/audit/facets", name="audit_facets", response_model=Envelope[AuditFacetsOut])
def audit_facets(auth: Auth = Depends(require_any(*READERS)), db: Session = Depends(get_db)) -> JSONResponse:
    """The actions, entity types and people in this workspace's log (cached 5 minutes)."""
    return ok(audit_log.facets(db, auth.org_id))


@router.get("/audit/events/export", name="audit_events_export", response_class=StreamingResponse)
def audit_events_export(
    filters: audit_log.Filters = Depends(_filters),
    auth: Auth = Depends(require_any(*READERS)),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """The filtered entries as CSV (UTF-8 with a BOM), up to 100,000; the export is itself an entry."""
    audit.write(
        db, organization_id=auth.org_id, action="export", entity_type="audit_log",
        after={
            "q": filters.q or None, "action": filters.action, "entity_type": filters.entity_type,
            "actor_user_id": filters.actor_user_id,
            "from": filters.start.isoformat() if filters.start else None,
            "to": filters.end.isoformat() if filters.end else None,
        },
    )  # fmt: skip
    db.commit()
    organization = auth.organization
    assert organization is not None
    name = f"audit-log-{organization.slug}-{clock.now().date().isoformat()}.csv"
    return StreamingResponse(
        audit_log.export_lines(auth.org_id, filters),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
    )
