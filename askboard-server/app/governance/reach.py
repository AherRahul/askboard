"""Resource scopes and reach (plan 07 sections 4.5 and 5.6).

A custom role can be narrowed to chosen databases, datasets, charts or dashboards. Reach passes down the
chain: a database reaches every dataset built on it, the charts made from those datasets and the dashboards
that show those charts; a dataset reaches its charts and their dashboards; a chart reaches the dashboards
showing it; a dashboard reaches itself (and, inside it only, the data of its tiles).

A role with no scope rows reaches everything of each kind it has rights to. Scope rows have no foreign key
(they point at four tables). When a scoped item is deleted its row stays behind as a dangling pointer: the
role keeps reaching only what's left, never widening to "everything" (the plan's safety choice), and the
role shows the warning "A scoped item was deleted; this role now reaches fewer items." Saving the role's
scopes again drops the dangling rows.

Reach is per right: the union, over the person's roles that give the right, of each role's reach. Owners
and admins reach everything; items a person created are always in reach; dashboards shared with them by
name or through a role (phase 06) are in reach too.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from sqlalchemy import ColumnElement, and_, false, or_, select
from sqlalchemy.orm import Session

from app.governance import access, catalogue
from app.models import Chart, Connection, Dashboard, DashboardItem, Dataset, Role, RoleScope, Share, User

if TYPE_CHECKING:
    from app.api.deps import Auth

KINDS = ("database", "dataset", "chart", "dashboard")
DELETED_SCOPE = "A scoped item was deleted; this role now reaches fewer items."

# The read right of each kind: what a list or an open needs.
READ_RIGHT = {
    "database": "databases.read",
    "dataset": "datasets.read",
    "chart": "charts.read",
    "dashboard": "dashboards.read",
}


@dataclass
class Reached:
    """Ids per kind, with how each one was reached ("database:12"), for the scopes dialog's greyed ticks."""

    ids: dict[str, set[int]]
    via: dict[tuple[str, int], str]


def _empty() -> dict[str, set[int]]:
    return {kind: set() for kind in KINDS}


def scope_rows(db: Session, role_ids: Iterable[int]) -> dict[int, dict[str, set[int]]]:
    """Scope rows per role id (roles without rows are left out: they reach everything)."""
    found: dict[int, dict[str, set[int]]] = {}
    ids = list(role_ids)
    if not ids:
        return found
    for role_id, kind, resource_id in db.execute(
        select(RoleScope.role_id, RoleScope.resource_type, RoleScope.resource_id).where(RoleScope.role_id.in_(ids))
    ):
        found.setdefault(role_id, _empty())[kind].add(int(resource_id))
    return found


def flow(db: Session, scoped: dict[str, set[int]]) -> Reached:
    """Everything a set of scoped items reaches, following access downward."""
    ids = {kind: set(scoped.get(kind, set())) for kind in KINDS}
    via: dict[tuple[str, int], str] = {}
    if ids["database"]:
        for dataset_id, connection_id in db.execute(
            select(Dataset.id, Dataset.connection_id).where(Dataset.connection_id.in_(ids["database"]))
        ):
            if dataset_id not in ids["dataset"]:
                ids["dataset"].add(dataset_id)
                via[("dataset", dataset_id)] = f"database:{connection_id}"
    if ids["dataset"]:
        for chart_id, dataset_id in db.execute(
            select(Chart.id, Chart.dataset_id).where(Chart.dataset_id.in_(ids["dataset"]))
        ):
            if chart_id not in ids["chart"]:
                ids["chart"].add(chart_id)
                via[("chart", chart_id)] = via.get(("dataset", dataset_id), f"dataset:{dataset_id}")
    if ids["chart"]:
        for dashboard_id, tile_chart in db.execute(
            select(DashboardItem.dashboard_id, DashboardItem.chart_id).where(
                DashboardItem.chart_id.in_(ids["chart"]), DashboardItem.kind == "chart"
            )
        ):
            if dashboard_id not in ids["dashboard"] and tile_chart is not None:
                ids["dashboard"].add(dashboard_id)
                via[("dashboard", dashboard_id)] = via.get(("chart", tile_chart), f"chart:{tile_chart}")
    return Reached(ids, via)


def _role_rights(db: Session, role_ids: tuple[int, ...]) -> dict[int, frozenset[str]]:
    """Each switched-on role's own rights (before feature switches; those are already out of `access.codes`)."""
    roles = list(db.scalars(select(Role).where(Role.id.in_(role_ids)))) if role_ids else []
    return {r.id: access.codes_of_roles(db, [r]) for r in roles}


def reachable(db: Session, auth: Auth, kind: str, right: str | None = None) -> set[int] | None:
    """The ids of `kind` this person reaches through the right (`None` = everything). Owned items and
    dashboard shares are added by `clause()`, not here."""
    if auth.access.is_owner or auth.access.is_admin:
        return None
    code = catalogue.code_for(right or READ_RIGHT[kind])
    cache: dict[Any, Any] = db.info.setdefault("reach_cache", {})
    key = (auth.user.id, auth.org_id, kind, code)
    if key in cache:
        return cache[key]
    rights = cache.get(("rights", auth.org_id, auth.access.role_ids))
    if rights is None:
        rights = cache[("rights", auth.org_id, auth.access.role_ids)] = _role_rights(db, auth.access.role_ids)
    giving = [role_id for role_id, codes in rights.items() if code in codes]
    scoped = scope_rows(db, giving)
    result: set[int] | None
    if any(role_id not in scoped for role_id in giving):
        result = None  # an unscoped role that gives the right reaches everything
    else:
        result = set()
        for role_id in giving:
            result |= flow(db, scoped[role_id]).ids[kind]
    cache[key] = result
    return result


_COLUMNS: dict[str, tuple[Any, Any]] = {
    "database": (Connection.id, Connection.created_by),
    "dataset": (Dataset.id, Dataset.created_by),
    "chart": (Chart.id, Chart.created_by),
    "dashboard": (Dashboard.id, Dashboard.created_by),
}


def clause(db: Session, auth: Auth, kind: str, right: str | None = None) -> ColumnElement[bool] | None:
    """A WHERE clause limiting a list to what the person reaches, or None when they reach everything."""
    ids = reachable(db, auth, kind, right)
    if ids is None:
        return None
    id_col, owner_col = _COLUMNS[kind]
    parts: list[ColumnElement[bool]] = [owner_col == auth.user.id]
    if ids:
        parts.append(id_col.in_(ids))
    if kind == "dashboard":
        shared = select(Share.object_id).where(
            Share.object_type == "dashboard",
            or_(
                Share.user_id == auth.user.id,
                Share.role_id.in_(auth.access.role_ids) if auth.access.role_ids else false(),
            ),
        )
        parts.append(id_col.in_(shared))
    return or_(*parts)


def reaches(db: Session, auth: Auth, kind: str, item_id: int, created_by: int | None, right: str | None = None) -> bool:
    """Whether one item is in reach (opens and edits answer 404 when it isn't)."""
    ids = reachable(db, auth, kind, right)
    if ids is None or item_id in ids or (created_by is not None and created_by == auth.user.id):
        return True
    if kind == "dashboard":
        return (
            db.scalar(
                select(Share.id).where(
                    Share.object_type == "dashboard",
                    Share.object_id == item_id,
                    or_(
                        Share.user_id == auth.user.id,
                        Share.role_id.in_(auth.access.role_ids) if auth.access.role_ids else false(),
                    ),
                )
            )
            is not None
        )
    return False


# --- Enforcement in the routes -------------------------------------------------------------------------------------
# `current_auth` puts the signed-in person on the session (db.info["auth"]) and `require()` notes the right the
# route asked for (db.info["reach_right"]). Lists add `limit()` to their WHERE; opens and edits call
# `in_reach()` and answer 404, as for a missing item. The services' own lookups stay unlimited: a dataset in
# reach must still load its connection to run, and a dashboard in reach shows its tiles' data.


def _request_auth(db: Session) -> Auth | None:
    """The person behind this request, or None for jobs, the CLI and public links (they aren't limited)."""
    auth = db.info.get("auth")
    return auth if auth is not None and auth.membership is not None else None


def _right(db: Session, kind: str) -> str:
    """The route's right when it belongs to this kind (an edit checks reach through the edit right); otherwise the
    kind's read right (a chart route opening its dataset, say)."""
    wanted = db.info.get("reach_right")
    if wanted:
        code = catalogue.code_for(wanted)
        if code.split(".")[0] == READ_RIGHT[kind].split(".")[0]:
            return code
    return READ_RIGHT[kind]


def limit(db: Session, kind: str) -> ColumnElement[bool] | None:
    """The WHERE clause for a list of `kind` in this request, or None when nothing is limited."""
    auth = _request_auth(db)
    return clause(db, auth, kind, _right(db, kind)) if auth else None


def in_reach(db: Session, kind: str, item_id: int, created_by: int | None) -> bool:
    """Whether this request's person reaches the item (always True outside a signed-in request)."""
    auth = _request_auth(db)
    return auth is None or reaches(db, auth, kind, item_id, created_by, _right(db, kind))


# --- The scopes dialog (3.9) ---------------------------------------------------------------------------------------


def _names(db: Session, kind: str, ids: set[int]) -> dict[int, tuple[str, str | None]]:
    """Name and the small grey detail of 3.9 per id: connection type, the dataset's database, the chart's
    dataset, the dashboard's owner."""
    if not ids:
        return {}
    if kind == "database":
        databases = db.execute(select(Connection.id, Connection.name, Connection.db_type).where(Connection.id.in_(ids)))
        return {i: (n, t) for i, n, t in databases}
    if kind == "dataset":
        datasets = db.execute(
            select(Dataset.id, Dataset.name, Connection.name)
            .outerjoin(Connection, Connection.id == Dataset.connection_id)
            .where(Dataset.id.in_(ids))
        )
        return {i: (n, c) for i, n, c in datasets}
    if kind == "chart":
        charts = db.execute(
            select(Chart.id, Chart.name, Dataset.name)
            .join(Dataset, Dataset.id == Chart.dataset_id)
            .where(Chart.id.in_(ids))
        )
        return {i: (n, d) for i, n, d in charts}
    dashboards = db.execute(
        select(Dashboard.id, Dashboard.name, User.first_name, User.last_name)
        .outerjoin(User, User.id == Dashboard.created_by)
        .where(Dashboard.id.in_(ids), Dashboard.deleted_at.is_(None))
    )
    return {i: (n, f"{f or ''} {ln or ''}".strip() or None) for i, n, f, ln in dashboards}


def describe(db: Session, scoped: dict[str, set[int]]) -> list[dict[str, Any]]:
    """The role's scope items with names; deleted ones are kept and flagged `missing`."""
    out: list[dict[str, Any]] = []
    for kind in KINDS:
        names = _names(db, kind, scoped.get(kind, set()))
        for item_id in sorted(scoped.get(kind, set())):
            name, detail = names.get(item_id, (f"Deleted {kind} #{item_id}", None))
            out.append(
                {
                    "resource_type": kind,
                    "resource_id": item_id,
                    "name": name,
                    "detail": detail,
                    "missing": item_id not in names,
                }
            )
    return out


def has_missing(db: Session, scoped: dict[str, set[int]]) -> bool:
    return any(item["missing"] for item in describe(db, scoped))


def exists(db: Session, kind: str, item_id: int) -> bool:
    id_col, _ = _COLUMNS[kind]
    stmt = select(id_col).where(id_col == item_id)
    if kind == "dashboard":
        stmt = stmt.where(and_(Dashboard.deleted_at.is_(None)))
    return db.scalar(stmt) is not None


def summary(scoped: dict[str, set[int]] | None) -> dict[str, int] | None:
    """`{"database": 2, "dashboard": 1}` for the role card, or None for an unscoped role."""
    if not scoped:
        return None
    return {kind: len(ids) for kind, ids in scoped.items() if ids}
