"""Saved queries (plan 02 sections 3.15, 4.5 and API 6.10 to 6.14).

A saved query keeps a name, its connection, schema and SQL. Names are unique per person, ignoring case.
Everyone with `saved_queries.read` sees all of the workspace's saved queries; `saved_queries.manage`
creates, edits and deletes them (anyone's). Deleting a connection deletes its saved queries (the foreign
key cascades), and phase 01's delete check lists them through `SAVED_QUERY_SOURCE`.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.connections import service as connections
from app.core.envelope import REQUIRED, ApiError, not_found, validation_error
from app.models import Connection, SavedQuery, User
from app.services.workspace import register_count

NAME_TAKEN = "You already have a saved query with this name."
NEEDS_SQL = "Write a query to save."
PREVIEW_CHARS = 500

SORTS: dict[str, list[Any]] = {
    "-updated_at": [SavedQuery.updated_at.desc(), SavedQuery.id.desc()],
    "name": [func.lower(SavedQuery.name), SavedQuery.id],
    "-created_at": [SavedQuery.created_at.desc(), SavedQuery.id.desc()],
}


def like(term: str) -> str:
    """A LIKE pattern that matches the text literally."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _count(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(SavedQuery)) or 0)


def _by_connection(db: Session, ids: list[int]) -> dict[int, list[tuple[int, str]]]:
    found: dict[int, list[tuple[int, str]]] = {}
    if not ids:
        return found
    rows = db.execute(
        select(SavedQuery.connection_id, SavedQuery.id, SavedQuery.name)
        .where(SavedQuery.connection_id.in_(ids))
        .order_by(func.lower(SavedQuery.name))
    )
    for connection_id, saved_id, name in rows:
        found.setdefault(int(connection_id), []).append((int(saved_id), str(name)))
    return found


register_count("saved_queries", _count)
connections.SAVED_QUERY_SOURCE.append(_by_connection)


# --- Reading ----------------------------------------------------------------------------------------------------


def _names(db: Session, rows: list[SavedQuery]) -> tuple[dict[int, str], dict[int, str]]:
    connection_ids = {r.connection_id for r in rows}
    user_ids = {r.created_by for r in rows if r.created_by is not None}
    connection_names: dict[int, str] = {}
    if rows:
        query = select(Connection.id, Connection.name).where(Connection.id.in_(connection_ids))
        connection_names = {int(cid): str(name) for cid, name in db.execute(query)}
    users = db.execute(select(User.id, User.first_name, User.last_name, User.email).where(User.id.in_(user_ids)))
    people = {uid: (f"{first} {last}".strip() or email) for uid, first, last, email in users}
    return connection_names, people


def out(db: Session, row: SavedQuery, preview: bool = False) -> dict[str, Any]:
    connection_names, people = _names(db, [row])
    return _shape(row, connection_names, people, preview)


def _shape(row: SavedQuery, connection_names: dict[int, str], people: dict[int, str], preview: bool) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": row.id,
        "name": row.name,
        "connection_id": row.connection_id,
        "connection_name": connection_names.get(row.connection_id, ""),
        "schema_name": row.schema_name,
        "created_by": row.created_by,
        "created_by_name": people.get(row.created_by or 0, ""),
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }
    if preview:
        body["sql_preview"] = row.sql_text[:PREVIEW_CHARS]
    else:
        body["updated_by"] = row.updated_by
        body["sql_text"] = row.sql_text
    return body


def list_rows(
    db: Session, *, user_id: int, search: str, mine: bool, sort: str, page: int, page_size: int
) -> tuple[list[dict[str, Any]], int]:
    query: Select[SavedQuery] = select(SavedQuery)
    term = search.strip()
    if term:
        query = query.where(or_(SavedQuery.name.ilike(like(term)), SavedQuery.sql_text.ilike(like(term))))
    if mine:
        query = query.where(SavedQuery.created_by == user_id)
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = list(db.scalars(query.order_by(*SORTS[sort]).offset((page - 1) * page_size).limit(page_size)))
    connection_names, people = _names(db, rows)
    return [_shape(r, connection_names, people, preview=True) for r in rows], total


def get_row(db: Session, saved_id: int) -> SavedQuery:
    row = db.get(SavedQuery, saved_id) if saved_id > 0 else None
    if row is None or row.organization_id != db.info.get("organization_id"):
        raise not_found()
    return row


# --- Writing ----------------------------------------------------------------------------------------------------


def _clean_name(value: str | None) -> str:
    name = (value or "").strip()
    if not name:
        raise validation_error({"name": REQUIRED})
    return name


def _clean_sql(value: str | None) -> str:
    if not (value or "").strip():
        raise validation_error({"sql_text": NEEDS_SQL})
    return str(value)


def _taken(db: Session, user_id: int | None, name: str, exclude_id: int | None = None) -> bool:
    query = select(SavedQuery.id).where(SavedQuery.created_by == user_id, func.lower(SavedQuery.name) == name.lower())
    if exclude_id is not None:
        query = query.where(SavedQuery.id != exclude_id)
    return db.scalar(query.limit(1)) is not None


def _name_taken() -> ApiError:
    return ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}})


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:  # two saves racing for the same name
        db.rollback()
        raise _name_taken() from exc


def create(db: Session, organization_id: int, user_id: int, body: dict[str, Any]) -> SavedQuery:
    name = _clean_name(body.get("name"))
    sql = _clean_sql(body.get("sql_text"))
    connection = connections.get_row(db, int(body["connection_id"]))
    if _taken(db, user_id, name):
        raise _name_taken()
    row = SavedQuery(
        organization_id=organization_id,
        name=name,
        connection_id=connection.id,
        schema_name=(body.get("schema_name") or None),
        sql_text=sql,
        created_by=user_id,
        updated_by=user_id,
    )
    db.add(row)
    _commit(db)
    return row


def update(db: Session, row: SavedQuery, user_id: int, body: dict[str, Any]) -> SavedQuery:
    if "name" in body:
        name = _clean_name(body.get("name"))
        if _taken(db, row.created_by, name, exclude_id=row.id):
            raise _name_taken()
        row.name = name
    if "sql_text" in body:
        row.sql_text = _clean_sql(body.get("sql_text"))
    if body.get("connection_id") is not None:
        row.connection_id = connections.get_row(db, int(body["connection_id"])).id
    if "schema_name" in body:
        row.schema_name = body.get("schema_name") or None
    row.updated_by = user_id
    _commit(db)
    return row


def delete(db: Session, row: SavedQuery) -> None:
    db.delete(row)
    db.commit()
