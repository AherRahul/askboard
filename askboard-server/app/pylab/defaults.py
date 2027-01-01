"""Each workspace's "Default" runtime environment (plan 11 section 4.7). Sign-up makes it with the workspace; the
migration made it for the workspaces that already existed; `default_environment` makes it on first use for any
workspace that still lacks one (the examples workspace, test fixtures)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models.python_lab import (
    DEFAULT_ENVIRONMENT_DESCRIPTION,
    DEFAULT_ENVIRONMENT_NAME,
    DEFAULT_RESOURCE_LIMITS,
    PythonLabEnvironment,
)


def new_default(organization_id: int) -> PythonLabEnvironment:
    """A Default environment row, ready at once: it runs the base image (`packages` empty)."""
    return PythonLabEnvironment(
        organization_id=organization_id,
        name=DEFAULT_ENVIRONMENT_NAME,
        description=DEFAULT_ENVIRONMENT_DESCRIPTION,
        python_version="3.12",
        packages=[],
        resource_limits=dict(DEFAULT_RESOURCE_LIMITS),
        status="ready",
        is_default=True,
        built_at=clock.now(),
    )


def default_environment(db: Session, organization_id: int) -> PythonLabEnvironment:
    """The workspace's default environment, made (and flushed) when it has none."""
    found = db.scalar(
        select(PythonLabEnvironment)
        .where(PythonLabEnvironment.organization_id == organization_id, PythonLabEnvironment.is_default.is_(True))
        .execution_options(skip_org_scope=True)
    )
    if found is not None:
        return found
    row = new_default(organization_id)
    db.add(row)
    db.flush()
    return row
