"""The compile step: row and column rules added to every query that reads a dataset (plan 07 section 4.8.6).

Every data path (chart previews and runs, dashboard tiles and filter options, dataset previews, CSV exports,
public links, embeds, TV screens and PDFs) builds its SQL over the dataset's FROM item and hands it to
`source.apply_security`, which calls `secure` here. For the person (or link role) it runs as:

1. the active policies on the dataset that cover them (everyone, them by name, or a switched-on role);
2. column rules: the hidden set, plus calculated columns built on a hidden column. A query that names one
   (a chart field, metric, filter or sort, any spelling, quoted or not) is refused with 403 `column_hidden`;
   the rest of the query never sees them, because the dataset's FROM item only selects visible columns;
3. row rules: each condition is checked again against today's columns and compiled for the database's
   dialect with the person's variables as escaped literals; they are ANDed together;
4. the dataset's own FROM item, wherever it appears (Top N reads it twice), becomes
   `(SELECT <visible columns> FROM <dataset> AS __secured WHERE (<rule 1>) AND (<rule 2>))`.

Rules fail safe (4.8.4): a covering rule that can't be applied any more (a removed column, a broken
condition, a hidden column the dataset lost) or a variable with no value turns the filter into `1 = 0`, so
the person sees no rows rather than all of them. Because the final SQL carries the conditions and the values,
the answer caches (which key on the SQL) never share rows between people with different rules.

Also here: hidden columns for the columns API and CSV exports, and the raw-access guard for SQL Lab (4.8.7):
someone covered by any active policy on a connection's datasets can't query that connection directly.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

import sqlglot
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.connections import registry
from app.core.envelope import ApiError
from app.core.permissions import ADMIN_ROLE
from app.datasets import formula, source, sync
from app.governance.policies import condition, principal
from app.models import (
    Connection,
    Dataset,
    DatasetColumn,
    Membership,
    MembershipRole,
    Role,
    SecurityPolicy,
    SecurityPolicyTarget,
    User,
)
from app.sqllab import jobs

SECURED = "__secured"
CHECK_BASE = "__dv_base"
BLOCKED = "1 = 0"

COLUMN_HIDDEN = "This uses a column you can't see."
RULE_UNAVAILABLE = "An access rule on this dataset can't be applied right now, so no rows are shown. Ask an admin."


# --- Who a query runs as -----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Who:
    """The security context (4.8.6 step 1): a member, or a public link's role (no user, no variables)."""

    user_id: int | None
    role_ids: frozenset[int]
    values: dict[str, Any] = field(default_factory=dict)
    is_admin: bool = False
    name: str = ""


def link_who(role_id: int) -> Who:
    return Who(user_id=None, role_ids=frozenset({role_id}), values={}, name="public link")


def member_who(db: Session, organization_id: int, user_id: int | None) -> Who:
    """A member's switched-on roles and variable values in this workspace. Someone who isn't an active
    member (a removed creator behind an old link, a system job) has no roles and no values."""
    user = db.get(User, user_id) if user_id else None
    membership = None
    if user is not None:
        membership = db.scalar(
            select(Membership).where(
                Membership.organization_id == organization_id,
                Membership.user_id == user.id,
                Membership.is_active.is_(True),
                Membership.removed_at.is_(None),
            )
        )
    if user is None or membership is None:
        return Who(user_id=user_id or None, role_ids=frozenset())
    roles = list(
        db.scalars(
            select(Role)
            .join(MembershipRole, MembershipRole.role_id == Role.id)
            .where(
                MembershipRole.membership_id == membership.id,
                MembershipRole.organization_id == organization_id,
                Role.is_active.is_(True),
            )
            .order_by(Role.id)
        )
    )
    name = f"{user.first_name} {user.last_name}".strip()
    values: dict[str, Any] = {
        "user.email": user.email,
        "user.id": user.id,
        "user.name": name,
        "user.roles": [r.name for r in roles],
    }
    is_admin = membership.is_owner or any(r.is_system and r.name == ADMIN_ROLE for r in roles)
    return Who(user.id, frozenset(r.id for r in roles), values, is_admin, name or user.email)


def who_for(db: Session, organization_id: int, user_id: int | None) -> Who:
    """The link's role inside a public route, otherwise the member whose id the data path passed."""
    role_id = principal.link_role()
    return link_who(role_id) if role_id is not None else member_who(db, organization_id, user_id)


# --- Policies ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Rule:
    """One policy as the compile step needs it."""

    id: int
    name: str
    dataset_id: int
    policy_type: str
    condition: str | None
    hidden_columns: tuple[str, ...]
    everyone: bool
    roles: frozenset[int]
    users: frozenset[int]
    version: int = 1

    def covers(self, who: Who) -> bool:
        """4.8.1: everyone, them by name, or a switched-on role they hold (a link: its role)."""
        if self.everyone:
            return True
        if who.user_id is not None and who.user_id in self.users:
            return True
        return bool(self.roles & who.role_ids)


def rule_of(policy: SecurityPolicy, targets: Iterable[tuple[str, int]]) -> Rule:
    pairs = list(targets)
    return Rule(
        id=policy.id,
        name=policy.name,
        dataset_id=policy.dataset_id,
        policy_type=policy.policy_type,
        condition=policy.condition,
        hidden_columns=tuple(policy.hidden_columns or ()),
        everyone=policy.applies_to_everyone,
        roles=frozenset(i for t, i in pairs if t == "role"),
        users=frozenset(i for t, i in pairs if t == "user"),
        version=policy.version,
    )


def targets_of(db: Session, organization_id: int, policy_ids: Iterable[int]) -> dict[int, list[tuple[str, int]]]:
    ids = list(policy_ids)
    found: dict[int, list[tuple[str, int]]] = {i: [] for i in ids}
    if not ids:
        return found
    rows = db.execute(
        select(SecurityPolicyTarget.policy_id, SecurityPolicyTarget.target_type, SecurityPolicyTarget.target_id)
        .where(SecurityPolicyTarget.organization_id == organization_id, SecurityPolicyTarget.policy_id.in_(ids))
        .order_by(SecurityPolicyTarget.target_type, SecurityPolicyTarget.target_id)
    )
    for policy_id, kind, target_id in rows:
        found[policy_id].append((kind, target_id))
    return found


def active_rules(db: Session, organization_id: int, dataset_id: int) -> list[Rule]:
    """The active policies on one dataset (one query; a second for their targets when there are any)."""
    policies = list(
        db.scalars(
            select(SecurityPolicy)
            .where(
                SecurityPolicy.organization_id == organization_id,
                SecurityPolicy.dataset_id == dataset_id,
                SecurityPolicy.status == "active",
            )
            .order_by(SecurityPolicy.id)
        )
    )
    if not policies:
        return []
    targets = targets_of(db, organization_id, (p.id for p in policies))
    return [rule_of(p, targets[p.id]) for p in policies]


# --- What the covering rules take away -----------------------------------------------------------------------------


@dataclass
class Shield:
    """The covering rules' effect on one dataset for one person."""

    rules: list[Rule]
    columns: list[DatasetColumn]
    hidden: set[str] = field(default_factory=set)  # stored names, calculated columns built on them included
    conditions: list[condition.Parsed] = field(default_factory=list)
    blocked: bool = False  # a covering rule can't be applied: no rows at all

    @property
    def row_rules(self) -> list[Rule]:
        return [r for r in self.rules if r.policy_type == "rls"]


def tainted(columns: list[DatasetColumn], hidden: set[str]) -> set[str]:
    """Calculated columns whose formula reads a hidden column, directly or through another such column."""
    names = [c.column_name for c in columns]
    out = set(hidden)
    changed = True
    while changed:
        changed = False
        for column in columns:
            if not column.is_calculated or column.column_name in out:
                continue
            used = {condition.resolve(n, names) for n in formula.names_used(column.expression)}
            if used & out:
                out.add(column.column_name)
                changed = True
    return out


def shield_for(columns: list[DatasetColumn], rules: list[Rule]) -> Shield:
    """Check every covering rule against today's columns; a rule that no longer fits blocks the rows."""
    shield = Shield(rules=rules, columns=columns)
    names = [c.column_name for c in columns]
    hidden: set[str] = set()
    for rule in rules:
        if rule.policy_type == "cls":
            for wanted in rule.hidden_columns:
                stored = condition.resolve(wanted, names)
                if stored is None:
                    shield.blocked = True  # 4.8.4: a column rule that can't be checked blocks the dataset
                else:
                    hidden.add(stored)
            continue
        try:
            shield.conditions.append(condition.parse(rule.condition, names))
        except condition.ConditionError:
            shield.blocked = True
    shield.hidden = tainted(columns, hidden)
    return shield


def where_sql(shield: Shield, who: Who, dialect: str, calculated: dict[str, str]) -> str | None:
    """The rows filter in the target dialect: the conditions ANDed, `1 = 0` when anything can't be applied,
    or None when no row rule covers the person."""
    if shield.blocked:
        return BLOCKED
    parts: list[str] = []
    for parsed in shield.conditions:
        try:
            compiled = condition.compile_sql(parsed, who.values, dialect, calculated)
        except (SqlglotError, KeyError, ValueError):
            compiled = None
        if compiled is None:
            return BLOCKED  # a variable with no value, or a calculated column that no longer reads
        parts.append(compiled)
    return " AND ".join(parts) or None


# --- Rewriting the dataset's FROM item ------------------------------------------------------------------------------


def connection_dialect(db: Session, dataset: Dataset) -> str:
    """The dialect the reader uses for a direct read (DuckDB for files and when the connection is gone)."""
    row = db.get(Connection, dataset.connection_id) if dataset.connection_id is not None else None
    spec = registry.get_type(row.db_type) if row is not None else None
    if spec is None:
        return "duckdb"
    return spec.dialect or ("duckdb" if spec.is_file else "postgres")


def _item_pattern(base: str, dialect: str) -> re.Pattern[str]:
    """`<base> AS __source_sub` or, under the calculated layer, `<base> AS __s` (whole alias only)."""
    aliases = (source.alias(source.ALIAS, dialect), source.alias(source.INNER, dialect))
    return re.compile(re.escape(base) + "(" + "|".join(re.escape(a) for a in aliases) + r")(?![A-Za-z0-9_])")


def locate(db: Session, dataset: Dataset, sql: str) -> tuple[str, str, re.Pattern[str]]:
    """Which FROM item the reader wrote (an imported snapshot or the source) and in which dialect."""
    dialect = connection_dialect(db, dataset)
    candidates = [(source.SNAPSHOT_VIEW, "duckdb"), (source.base_item(dataset, dialect), dialect)]
    if dialect != "duckdb":
        candidates.append((source.base_item(dataset, "duckdb"), "duckdb"))
    for base, found_dialect in candidates:
        pattern = _item_pattern(base, found_dialect)
        if pattern.search(sql):
            return base, found_dialect, pattern
    # Never run the query without its rules: if the item can't be found, refuse.
    raise ApiError(409, "security_rule_unavailable", RULE_UNAVAILABLE)


def column_hidden(names: Iterable[str], who: Who) -> ApiError:
    """403 column_hidden; only admins learn which columns (4.8.5)."""
    details = {"columns": sorted(set(names))} if who.is_admin else {}
    return ApiError(403, "column_hidden", COLUMN_HIDDEN, details)


def check_references(sql: str, hidden: set[str], dialect: str, who: Who) -> None:
    """Refuse a query that names a hidden column outside the dataset's own source (case ignored, quoted or not).

    `sql` has the dataset's own FROM item swapped for a placeholder, so the dataset's SQL (which may well read
    the column) doesn't count. If sqlglot can't read the query, look for the names as whole words instead:
    a false alarm is better than a leak.
    """
    lowered = {h.lower(): h for h in hidden}
    try:
        tree = sqlglot.parse_one(sql, read=dialect)
        found = {lowered[c.name.lower()] for c in tree.find_all(exp.Column) if c.name.lower() in lowered}
    except SqlglotError:
        found = {
            h for h in hidden if re.search(rf"(?<![A-Za-z0-9_]){re.escape(h)}(?![A-Za-z0-9_])", sql, re.IGNORECASE)
        }
    if found:
        raise column_hidden(found, who)


def rewrite(db: Session, dataset: Dataset, sql: str, shield: Shield, who: Who) -> str:
    """Put the covering rules into a query over the dataset (steps 2 to 4 above)."""
    base, dialect, pattern = locate(db, dataset, sql)
    calculated = source.calculated_sql(shield.columns, dialect)
    if shield.hidden:
        # Calculated columns built on hidden ones leave the calculated layer (`SELECT *` previews list them all).
        for name in sorted(shield.hidden):
            if name in calculated:
                sql = sql.replace(f", ({calculated[name]}) AS {source.quote(name, dialect)}", "")
        check_references(pattern.sub(lambda m: CHECK_BASE + m.group(1), sql), shield.hidden, dialect, who)
    physical = [c.column_name for c in shield.columns if not c.is_calculated]
    visible = [name for name in physical if name not in shield.hidden]
    hides_physical = len(visible) < len(physical)
    if hides_physical and not visible:
        raise column_hidden(physical, who)
    select_list = ", ".join(source.quote(name, dialect) for name in visible) if hides_physical else "*"
    where = where_sql(shield, who, dialect, calculated)
    if select_list == "*" and where is None:
        return sql
    inner = source.limited(select_list, f"{base}{source.alias(SECURED, dialect)}", None, dialect, where)
    secured = f"({inner}\n)"
    return pattern.sub(lambda m: secured + m.group(1), sql)


def shield_of(db: Session, user_id: int | None, dataset: Dataset) -> tuple[Shield | None, Who | None]:
    """The covering rules' effect for whoever this request runs as, or (None, None) when no rule covers them."""
    rules = active_rules(db, dataset.organization_id, dataset.id)
    if not rules:
        return None, None
    who = who_for(db, dataset.organization_id, user_id)
    covering = [r for r in rules if r.covers(who)]
    if not covering:
        return None, who
    return shield_for(source.dataset_columns(db, dataset.id), covering), who


def secure(db: Session, user_id: int, dataset: Dataset, sql: str) -> str:
    """The `source.SECURITY_HOOKS` entry: the query with the covering rules in it."""
    shield, who = shield_of(db, user_id, dataset)
    if shield is None or who is None:
        return sql
    return rewrite(db, dataset, sql, shield, who)


def hidden_names(db: Session, user_id: int, dataset: Dataset) -> set[str]:
    """The columns hidden from this person (CSV "Dataset rows" leaves them out instead of failing)."""
    shield, _ = shield_of(db, user_id, dataset)
    return set(shield.hidden) if shield is not None else set()


def protectors(db: Session, dataset: Dataset) -> dict[str, list[dict[str, Any]]]:
    """Per column, the active column rules hiding it (the columns API's `protected_by`, for admins)."""
    out: dict[str, list[dict[str, Any]]] = {}
    for rule in active_rules(db, dataset.organization_id, dataset.id):
        for name in rule.hidden_columns if rule.policy_type == "cls" else ():
            out.setdefault(name.lower(), []).append({"id": rule.id, "name": rule.name})
    return out


def columns_view(
    db: Session, user_id: int, dataset: Dataset, rows: list[dict[str, Any]], *, show_protection: bool
) -> list[dict[str, Any]]:
    """`GET /datasets/{id}/columns` for this person: hidden columns left out; `protected_by` filled for those
    who may read the policies."""
    hidden = hidden_names(db, user_id, dataset)
    shown = [row for row in rows if row["column_name"] not in hidden]
    if show_protection:
        found = protectors(db, dataset)
        for row in shown:
            row["protected_by"] = found.get(str(row["column_name"]).lower(), [])
    return shown


# --- SQL Lab's raw-access guard (4.8.7) ------------------------------------------------------------------------------


def covers_connection(db: Session, user_id: int, connection_id: int) -> bool:
    """True when an active policy on any dataset of this connection covers the person."""
    connection = db.get(Connection, connection_id)
    if connection is None:
        return False
    organization_id = connection.organization_id
    policies = list(
        db.scalars(
            select(SecurityPolicy)
            .join(Dataset, Dataset.id == SecurityPolicy.dataset_id)
            .where(
                SecurityPolicy.organization_id == organization_id,
                SecurityPolicy.status == "active",
                Dataset.connection_id == connection_id,
            )
        )
    )
    if not policies:
        return False
    targets = targets_of(db, organization_id, (p.id for p in policies))
    who = member_who(db, organization_id, user_id)
    return any(rule_of(p, targets[p.id]).covers(who) for p in policies)


# --- A link role's row rules (shown beside the role in the share dialog) ---------------------------------------------


def role_rules(db: Session, role: Role) -> list[dict[str, Any]]:
    """The active row rules a public link, embed or TV seeing as this role gets: everyone's, plus the role's own.

    Rules that name members never reach a link (a link has no person), so only "everyone" and role targets count.
    """
    policies = list(
        db.scalars(
            select(SecurityPolicy)
            .where(
                SecurityPolicy.organization_id == role.organization_id,
                SecurityPolicy.status == "active",
                SecurityPolicy.policy_type == "rls",
            )
            .order_by(SecurityPolicy.name, SecurityPolicy.id)
        )
    )
    if not policies:
        return []
    targets = targets_of(db, role.organization_id, (p.id for p in policies))
    who = link_who(role.id)
    names = dict(
        db.execute(select(Dataset.id, Dataset.name).where(Dataset.id.in_({p.dataset_id for p in policies}))).all()
    )
    return [
        {
            "id": p.id,
            "name": p.name,
            "dataset_id": p.dataset_id,
            "dataset_name": names.get(p.dataset_id),
            "condition": p.condition,
        }
        for p in policies
        if rule_of(p, targets[p.id]).covers(who)
    ]


# --- What depends on a dataset (phase 03's dependencies and column sync reports) ------------------------------------


def dependents(db: Session, dataset_id: int) -> list[dict[str, Any]]:
    """Every policy on the dataset, with the columns it uses (row rules) or hides (column rules)."""
    rows = db.scalars(select(SecurityPolicy).where(SecurityPolicy.dataset_id == dataset_id).order_by(SecurityPolicy.id))
    return [
        {
            "id": p.id,
            "name": p.name,
            "columns": list(p.columns_used or []) if p.policy_type == "rls" else list(p.hidden_columns or []),
        }
        for p in rows
    ]


# Registered once, when this module is first imported (source.py imports it at its end).
source.SECURITY_HOOKS.append(secure)
jobs.SECURITY_POLICY_COVERS.append(covers_connection)
sync.register_finder("security_policies", dependents)
