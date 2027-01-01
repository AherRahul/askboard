"""Database engine, sessions and organization scoping (plan 7.1 step 8).

Every model that mixes in `OrgScoped` belongs to one organization. A `do_orm_execute` hook adds
`organization_id = <current>` to every ORM select, update and delete on those models, using the
organization a request dependency put in `session.info["organization_id"]`.

It fails closed: touching an org-scoped model with no organization set raises, unless the session is
marked as a platform session (`session.info["platform"] = True`, used by sign-in and sign-up, which work
across organizations) or the statement opts out with `.execution_options(skip_org_scope=True)`.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from functools import lru_cache

from sqlalchemy import BigInteger, DateTime, Engine, ForeignKey, MetaData, create_engine, event, func
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    ORMExecuteState,
    Session,
    mapped_column,
    sessionmaker,
    with_loader_criteria,
)

from app.config import get_settings
from app.core import clock

NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)
    type_annotation_map = {datetime: DateTime(timezone=True)}  # noqa: RUF012 - SQLAlchemy reads it as a class attribute


class OrgScoped:
    """Mixin for tables owned by one organization."""

    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )


def created_at_column() -> Mapped[datetime]:
    # The Python default uses the app clock (so tests can freeze time); now() covers raw SQL inserts.
    return mapped_column(default=clock.now, server_default=func.now(), nullable=False)


def updated_at_column() -> Mapped[datetime]:
    return mapped_column(default=clock.now, onupdate=clock.now, server_default=func.now(), nullable=False)


class OrgScopeMissing(RuntimeError):
    """An org-scoped table was queried with no organization set: a bug, never a user error."""


@event.listens_for(Session, "do_orm_execute")
def _scope_to_organization(state: ORMExecuteState) -> None:
    if not (state.is_select or state.is_update or state.is_delete):
        return
    if state.is_column_load or state.is_relationship_load:
        return  # the criteria added to the parent statement already cover these
    if state.execution_options.get("skip_org_scope"):
        return
    org_id = state.session.info.get("organization_id")
    if org_id is None:
        if state.session.info.get("platform"):
            return
        if any(issubclass(m.class_, OrgScoped) for m in state.all_mappers):
            raise OrgScopeMissing("org-scoped query without an organization")
        return
    state.statement = state.statement.options(
        with_loader_criteria(OrgScoped, lambda cls: cls.organization_id == org_id, include_aliases=True)
    )


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True, pool_size=10, max_overflow=10)


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


def new_session() -> Session:
    return _session_factory()()


@contextmanager
def platform_session() -> Iterator[Session]:
    """A session for platform work across organizations (CLI, jobs, tests)."""
    db = new_session()
    db.info["platform"] = True
    try:
        yield db
    finally:
        db.close()
