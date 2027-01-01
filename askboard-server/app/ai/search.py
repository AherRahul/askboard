"""`find_data` (plan 08 sections 4.6 row 13 and 4.14): where the answer to a question probably lives.

Three lists, each scored and best first:

- **verified answers**: verified only, by Postgres full-text search over the question, note and SQL
  (`search_text`) and trigram similarity of the question; the top 3. The assistant is told to run a matching
  one (`query_dataset` with `verified_answer`) rather than write its own query;
- **datasets** the member reaches with `datasets.read`: full text over the name and description, trigram
  word similarity of the name, and the columns whose name, label or description match (hidden columns never
  count and are never named);
- **tables** described in Data Context, on connections the member reaches with `databases.read`: full text
  over the table name, its description and its columns' names and meanings, and word similarity of the name.

The question becomes an OR of its words for full text (a question rarely contains every word of a
description). A conversation scoped to one database searches only that database and its datasets.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from sqlalchemy import Float, cast, func, literal, or_, select
from sqlalchemy.orm import Session

from app.ai import verified
from app.governance import reach
from app.governance.policies import enforce
from app.models import Connection, DataContextColumn, DataContextTable, Dataset, DatasetColumn, VerifiedAnswer

if TYPE_CHECKING:
    from app.api.deps import Auth

VERIFIED_TOP = 3
DEFAULT_LIMIT = 5
MAX_LIMIT = 10
MIN_SIMILARITY = 0.3  # trigram similarity that counts as a match on its own
MIN_WORD_SIMILARITY = 0.5

_WORD = re.compile(r"[A-Za-z0-9]+")


def words(question: str) -> list[str]:
    """The question's words, lower case, without duplicates; snake_case and camelCase are split."""
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", question)
    seen: list[str] = []
    for word in _WORD.findall(spaced.replace("_", " ")):
        lowered = word.lower()
        if len(lowered) > 1 and lowered not in seen:
            seen.append(lowered)
    return seen[:40]


def or_query(question: str) -> Any | None:
    """`to_tsquery('english', 'revenue | region | month')`, or None when the question has no words. The words
    are letters and digits only, so they can't carry tsquery syntax."""
    found = words(question)
    if not found:
        return None
    return func.to_tsquery("english", " | ".join(found))


def _spaced(column: Any) -> Any:
    """`order_lines` reads as "order lines" for full text."""
    return func.replace(column, "_", " ")


def _score(value: Any) -> float:
    return round(float(value or 0), 3)


# --- Verified answers ------------------------------------------------------------------------------------------


def find_verified(
    db: Session, auth: Auth, question: str, scope_connection_id: int | None
) -> list[tuple[VerifiedAnswer, float, str]]:
    """(answer, score, name of what it applies to), best first, verified answers only."""
    if not (auth.can("datasets.read") or auth.can("databases.read")):
        return []
    tsq = or_query(question)
    text = question.strip()
    rank = func.ts_rank(VerifiedAnswer.search_text, tsq) if tsq is not None else literal(0.0)
    sim = func.similarity(VerifiedAnswer.question, text)
    score = func.greatest(cast(rank, Float), cast(sim, Float))
    matches = [sim >= MIN_SIMILARITY]
    if tsq is not None:
        matches.append(VerifiedAnswer.search_text.op("@@")(tsq))
    query = (
        verified.verified_for_search(db, auth)
        .add_columns(score.label("score"), func.coalesce(Dataset.name, Connection.name).label("target_name"))
        .where(or_(*matches))
    )
    # An answer is offered only on what the member may read: its dataset, or its database.
    if not auth.can("datasets.read"):
        query = query.where(VerifiedAnswer.dataset_id.is_(None))
    if not auth.can("databases.read"):
        query = query.where(VerifiedAnswer.connection_id.is_(None))
    if scope_connection_id is not None:
        query = query.where(
            or_(VerifiedAnswer.connection_id == scope_connection_id, Dataset.connection_id == scope_connection_id)
        )
    rows = db.execute(query.order_by(score.desc(), VerifiedAnswer.id).limit(VERIFIED_TOP))
    return [(answer, _score(value), str(name or "")) for answer, value, name in rows]


# --- Datasets --------------------------------------------------------------------------------------------------


def find_datasets(
    db: Session, auth: Auth, question: str, limit: int, scope_connection_id: int | None
) -> list[tuple[Dataset, float, list[str]]]:
    """(dataset, score, matched columns), best first."""
    if not auth.can("datasets.read"):
        return []
    tsq = or_query(question)
    text = question.strip()
    document = func.to_tsvector("english", _spaced(Dataset.name) + " " + func.coalesce(Dataset.description, ""))
    column_doc = func.to_tsvector(
        "english",
        _spaced(DatasetColumn.column_name)
        + " "
        + func.coalesce(DatasetColumn.label, "")
        + " "
        + func.coalesce(DatasetColumn.description, ""),
    )
    rank = func.ts_rank(document, tsq) if tsq is not None else literal(0.0)
    name_sim = func.word_similarity(Dataset.name, text)
    score = func.greatest(cast(rank, Float), cast(name_sim, Float))

    matched_columns: dict[int, list[str]] = {}
    if tsq is not None:
        column_rows = db.execute(
            select(DatasetColumn.dataset_id, DatasetColumn.column_name)
            .where(column_doc.op("@@")(tsq))
            .order_by(DatasetColumn.dataset_id, DatasetColumn.position, DatasetColumn.id)
        )
        for dataset_id, name in column_rows:
            matched_columns.setdefault(int(dataset_id), []).append(str(name))

    matches = [name_sim >= MIN_WORD_SIMILARITY]
    if tsq is not None:
        matches.append(document.op("@@")(tsq))
    if matched_columns:
        matches.append(Dataset.id.in_(list(matched_columns)))
    query = select(Dataset, score.label("score")).where(or_(*matches))
    limit_clause = reach.clause(db, auth, "dataset", "datasets.read")
    if limit_clause is not None:
        query = query.where(limit_clause)
    if scope_connection_id is not None:
        query = query.where(Dataset.connection_id == scope_connection_id)
    candidates = list(db.execute(query.order_by(score.desc(), Dataset.id).limit(limit * 3)))

    found: list[tuple[Dataset, float, list[str]]] = []
    for dataset, value in candidates:
        hidden = {h.lower() for h in enforce.hidden_names(db, auth.user.id, dataset)}
        columns = [c for c in matched_columns.get(dataset.id, []) if c.lower() not in hidden]
        # Each matching column adds a little, so a dataset that holds the question's measures ranks higher.
        found.append((dataset, _score(float(value or 0) + 0.05 * len(columns)), columns[:10]))
    found.sort(key=lambda item: (-item[1], item[0].id))
    return found[:limit]


# --- Data Context tables ---------------------------------------------------------------------------------------


def find_tables(
    db: Session, auth: Auth, question: str, limit: int, scope_connection_id: int | None
) -> list[tuple[DataContextTable, Connection, float]]:
    """Described tables, best first."""
    if not auth.can("databases.read"):
        return []
    tsq = or_query(question)
    text = question.strip()
    columns_text = (
        select(
            func.string_agg(
                _spaced(DataContextColumn.name)
                + " "
                + func.coalesce(DataContextColumn.label, "")
                + " "
                + func.coalesce(DataContextColumn.description, ""),
                " ",
            )
        )
        .where(DataContextColumn.table_id == DataContextTable.id)
        .scalar_subquery()
    )
    document = func.to_tsvector(
        "english",
        _spaced(DataContextTable.table_name)
        + " "
        + func.coalesce(DataContextTable.description, "")
        + " "
        + func.coalesce(columns_text, ""),
    )
    rank = func.ts_rank(document, tsq) if tsq is not None else literal(0.0)
    name_sim = func.word_similarity(DataContextTable.table_name, text)
    score = func.greatest(cast(rank, Float), cast(name_sim, Float))
    matches = [name_sim >= MIN_WORD_SIMILARITY]
    if tsq is not None:
        matches.append(document.op("@@")(tsq))
    query = (
        select(DataContextTable, Connection, score.label("score"))
        .join(Connection, Connection.id == DataContextTable.connection_id)
        .where(func.length(func.trim(func.coalesce(DataContextTable.description, ""))) > 0, or_(*matches))
    )
    limit_clause = reach.clause(db, auth, "database", "databases.read")
    if limit_clause is not None:
        query = query.where(limit_clause)
    if scope_connection_id is not None:
        query = query.where(Connection.id == scope_connection_id)
    rows = db.execute(query.order_by(score.desc(), DataContextTable.id).limit(limit))
    return [(table, connection, _score(value)) for table, connection, value in rows]


def find(
    db: Session, auth: Auth, question: str, limit: int = DEFAULT_LIMIT, scope_connection_id: int | None = None
) -> tuple[
    list[tuple[VerifiedAnswer, float, str]],
    list[tuple[Dataset, float, list[str]]],
    list[tuple[DataContextTable, Connection, float]],
]:
    limit = max(1, min(limit, MAX_LIMIT))
    return (
        find_verified(db, auth, question, scope_connection_id),
        find_datasets(db, auth, question, limit, scope_connection_id),
        find_tables(db, auth, question, limit, scope_connection_id),
    )
