"""What a person may use in a workflow (plan 10 sections 4.10, 4.15 rule 6 and 4.16).

Validation asks as the person validating ("You can't ..."); a run asks as the person it runs for (the starter, or
for a scheduled run the person who last published it), named in the message. The checks are the same:

- Database input: `databases.read`, the connection in reach, and no row or column security rule covering the
  person on that connection (unless they may bypass them), like SQL Lab (phase 02 4.1).
- Dataset input: `datasets.read` and the dataset in reach; the rows are read through the dataset layer, so its
  row and column rules apply.
- Store to Database: owner access to the connection (its creator, or `databases.manage`), a login that can
  write (not `read_only_verified`), the connection's "Allow DDL and DML" switch on, and Postgres, MySQL or MariaDB.
- Workspace dataset target: `datasets.manage` (and the dataset in reach when it already exists).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from sqlalchemy.orm import Session

from app.connections import service as connections
from app.connections.config import ConnConfig
from app.governance import reach
from app.models import Connection, Dataset, User

if TYPE_CHECKING:
    from app.api.deps import Auth

WRITABLE_ENGINES = ("postgres", "mysql", "mariadb")

CONNECTION_GONE = "The source this step uses no longer exists."
DATASET_GONE = "The dataset this step uses no longer exists."
CANT_USE_CONNECTION = "{who} can't use this source."
CANT_READ_DATASET = "{who} can't read this dataset."
POLICY_COVERS = (
    "An access rule covers {whom} on this source, so an automation can't query it directly. "
    "Use one of its datasets instead."
)
NOT_OWNER = "Writing needs owner access to the source; whoever created it has that by default."
READ_ONLY_LOGIN = "This source's login can only read."
WRITES_OFF = 'This source only allows reading. Turn on "Allow DDL and DML" in its settings to write to it.'
ENGINE_UNSUPPORTED = "Writing to {engine} isn't supported yet."
CANT_MANAGE_DATASETS = "{who} can't create or change datasets."
NOT_OURS = "An automation can only write to a dataset an automation made. Leave Dataset empty to make a new one."


class Refused(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def person_name(user: User | None) -> str:
    if user is None:
        return "The person this automation runs for"
    name = f"{user.first_name or ''} {user.last_name or ''}".strip()
    return name or str(user.email)


@dataclass(frozen=True)
class Who:
    """Who is asking, for the messages: "You" when validating, the person's name in a run."""

    auth: Auth | None
    subject: str = "You"
    obj: str = "you"

    @classmethod
    def for_run(cls, auth: Auth | None, user: User | None) -> Who:
        name = person_name(user)
        return cls(auth=auth, subject=name, obj=name)


def _id(value: Any) -> int | None:
    try:
        found = int(value)
    except (TypeError, ValueError):
        return None
    return found if found > 0 else None


def _connection(db: Session, connection_id: Any) -> Connection:
    found = _id(connection_id)
    row = db.get(Connection, found) if found is not None else None
    if row is None or row.organization_id != db.info.get("organization_id"):
        raise Refused(CONNECTION_GONE)
    return row


def _dataset(db: Session, dataset_id: Any) -> Dataset:
    found = _id(dataset_id)
    row = db.get(Dataset, found) if found is not None else None
    if row is None or row.organization_id != db.info.get("organization_id"):
        raise Refused(DATASET_GONE)
    return row


def readable_connection(db: Session, who: Who, connection_id: Any) -> tuple[Connection, ConnConfig]:
    """A connection a Database input may query, with its config."""
    from app.sqllab import jobs

    row = _connection(db, connection_id)
    auth = who.auth
    if auth is not None:
        if not auth.can("databases.read") or not reach.reaches(
            db, auth, "database", row.id, row.created_by, "databases.read"
        ):
            raise Refused(CANT_USE_CONNECTION.format(who=who.subject))
        bypass = auth.can("security_policies.bypass")
        if not bypass and any(covers(db, auth.user.id, row.id) for covers in jobs.SECURITY_POLICY_COVERS):
            raise Refused(POLICY_COVERS.format(whom=who.obj))
    return row, connections.config_from_row(db, row)


def writable_connection(db: Session, who: Who, connection_id: Any) -> tuple[Connection, ConnConfig]:
    """A connection Store to Database may write to, with its config."""
    row = _connection(db, connection_id)
    auth = who.auth
    if auth is not None:
        if not reach.reaches(db, auth, "database", row.id, row.created_by, "databases.read"):
            raise Refused(CANT_USE_CONNECTION.format(who=who.subject))
        if row.created_by != auth.user.id and not auth.can("databases.manage"):
            raise Refused(NOT_OWNER)
    cfg = connections.config_from_row(db, row)
    if cfg.db_type not in WRITABLE_ENGINES or cfg.spec.is_file:
        raise Refused(ENGINE_UNSUPPORTED.format(engine=cfg.spec.label))
    if row.read_only_verified:
        raise Refused(READ_ONLY_LOGIN)
    if not cfg.allow_writes:
        raise Refused(WRITES_OFF)
    return row, cfg


def readable_dataset(db: Session, who: Who, dataset_id: Any) -> Dataset:
    dataset = _dataset(db, dataset_id)
    auth = who.auth
    if auth is not None and (
        not auth.can("datasets.read")
        or not reach.reaches(db, auth, "dataset", dataset.id, dataset.created_by, "datasets.read")
    ):
        raise Refused(CANT_READ_DATASET.format(who=who.subject))
    return dataset


def dataset_target(db: Session, who: Who, dataset_id: Any) -> Dataset | None:
    """The workspace dataset a Store to Database step writes (None: a new one is made on the first run)."""
    auth = who.auth
    if auth is not None and not auth.can("datasets.manage"):
        raise Refused(CANT_MANAGE_DATASETS.format(who=who.subject))
    if dataset_id in (None, ""):
        return None
    dataset = _dataset(db, dataset_id)
    if auth is not None and not reach.reaches(db, auth, "dataset", dataset.id, dataset.created_by, "datasets.manage"):
        raise Refused(CANT_READ_DATASET.format(who=who.subject))
    if dataset.source_type != "python":
        raise Refused(NOT_OURS)
    return dataset
