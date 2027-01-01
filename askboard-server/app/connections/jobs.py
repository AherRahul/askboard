"""Background jobs for connections (plan 01 section 4.2): the health check and the test history clean-up."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, select

from app.connections import service
from app.core import clock
from app.db import new_session, platform_session
from app.models import Connection, ConnectionTest, Organization

TEST_HISTORY_DAYS = 90


def health_check() -> int:
    """Re-test every connection that at least one dataset reads from. Returns how many were tested."""
    tested = 0
    with platform_session() as db:
        organization_ids = list(db.scalars(select(Organization.id).where(Organization.is_suspended.is_(False))))
    for organization_id in organization_ids:
        db = new_session()
        db.info["organization_id"] = organization_id
        try:
            rows = list(db.scalars(select(Connection)))
            in_use = service._dependents(service.DATASET_SOURCE, db, [r.id for r in rows])
            for row in rows:
                if in_use.get(row.id):
                    service.test_saved(db, row, None, trigger="health")
                    tested += 1
        finally:
            db.close()
    return tested


def cleanup_tests() -> int:
    cutoff = clock.now() - timedelta(days=TEST_HISTORY_DAYS)
    with platform_session() as db:
        result = db.execute(
            delete(ConnectionTest).where(ConnectionTest.created_at < cutoff).execution_options(skip_org_scope=True)
        )
        db.commit()
        return int(getattr(result, "rowcount", 0) or 0)
