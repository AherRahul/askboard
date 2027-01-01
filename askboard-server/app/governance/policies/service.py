"""The security policies API's rules (plan 07 sections 3.11 to 3.13, 4.8, 4.9 and 6.6).

The routes in `app/api/security_policies.py` are thin; the rules live here. Every query runs in a session
scoped to the caller's workspace, so another workspace's policy or dataset is simply not found (404).

Saving checks a policy the same way the compile step reads it (`condition.parse` against the dataset's
columns), so a saved policy is always valid on the day it is saved. Datasets change afterwards: lists, the
health card and Who's covered re-check every policy against today's columns and store the answer in
`is_valid` / `invalid_reason` (those two columns are left out of the audit log on purpose).
Creates, changes and deletes are audited by the flush hooks in `app/core/audit.py`; "Test as a member" writes
its own `preview` entry.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

import sqlglot
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.core import audit
from app.core.envelope import ApiError, not_found, validation_error
from app.core.permissions import ADMIN_ROLE
from app.datasets import source
from app.governance.policies import condition, enforce
from app.governance.policies.enforce import Rule, Who
from app.models import (
    Dataset,
    DatasetColumn,
    Membership,
    MembershipRole,
    Role,
    SecurityPolicy,
    SecurityPolicyTarget,
    User,
)
from app.sqllab import runner
from app.sqllab.values import json_value

TYPES = ("rls", "cls")
STATUSES = ("draft", "active")
TARGET_TYPES = ("role", "user")
MAX_NAME = 120
MAX_DESCRIPTION = 500
PREVIEW_ROWS = 50
PREVIEW_TIMEOUT_S = 30
MAX_TEMPLATES = 4

NAME_REQUIRED = "Give the rule a name."
NAME_TOO_LONG = f"Use {MAX_NAME} characters or fewer."
DESCRIPTION_TOO_LONG = f"Use {MAX_DESCRIPTION} characters or fewer."
TYPE_REQUIRED = "Pick row-level or column-level security."
STATUS_REQUIRED = "Pick Draft or Active."
PICK_DATASET = "Pick a dataset."
COLUMNS_REQUIRED = "Pick at least one column to hide."
TARGETS_UNKNOWN = "Pick roles and members of this workspace."
NAME_TAKEN = "A rule with this name already exists on this dataset."
COVERS_NOBODY = "Covers nobody yet, so it has no effect."
PICK_MEMBER = "Pick a member of this workspace."
UNTITLED = "This rule"

# Columns whose names suggest a template (GET /security-policies/templates).
EMAIL_WORDS = ("email", "e_mail", "mail")
TEAM_WORDS = ("region", "country", "team", "department", "territory", "branch", "division")


# --- People of the workspace ---------------------------------------------------------------------------------------


@dataclass
class Member:
    user_id: int
    name: str
    email: str
    role_ids: set[int] = field(default_factory=set)
    role_names: list[str] = field(default_factory=list)
    is_admin: bool = False

    def who(self) -> Who:
        """The member as the compile step sees them (variables included)."""
        values = {"user.email": self.email, "user.id": self.user_id, "user.name": self.name,
                  "user.roles": list(self.role_names)}  # fmt: skip
        return Who(self.user_id, frozenset(self.role_ids), values, self.is_admin, self.name or self.email)


def full_name(user: User) -> str:
    return f"{user.first_name} {user.last_name}".strip()


def members(db: Session) -> list[Member]:
    """Active members, A to Z, with their switched-on roles."""
    rows = db.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.is_active.is_(True), Membership.removed_at.is_(None))
        .order_by(func.lower(User.first_name), func.lower(User.last_name), User.id)
    ).all()
    found = {m.id: Member(u.id, full_name(u), u.email, is_admin=m.is_owner) for m, u in rows}
    if found:
        role_rows = db.execute(
            select(MembershipRole.membership_id, Role.id, Role.name, Role.is_system)
            .join(Role, Role.id == MembershipRole.role_id)
            .where(MembershipRole.membership_id.in_(list(found)), Role.is_active.is_(True))
            .order_by(Role.id)
        ).all()
        for membership_id, role_id, role_name, is_system in role_rows:
            member = found[membership_id]
            member.role_ids.add(role_id)
            member.role_names.append(role_name)
            if is_system and role_name == ADMIN_ROLE:
                member.is_admin = True
    return list(found.values())


def covered_count(rule: Rule, people: list[Member]) -> int:
    return sum(1 for m in people if rule.covers(m.who()))


# --- Validity (4.8.4) ------------------------------------------------------------------------------------------------


def problem(policy_type: str, text: str | None, hidden: Iterable[str] | None, names: list[str]) -> str | None:
    """Why a policy can't be applied to the dataset as it is today, or None. Shown after "can't be applied:"."""
    if policy_type == "rls":
        try:
            condition.parse(text, names)
        except condition.ConditionError as err:
            if err.code == "unknown_column":
                return f'column "{err.details.get("name")}" isn\'t in the dataset'
            return "its condition can't be read"
        return None
    missing = [h for h in hidden or [] if condition.resolve(h, names) is None]
    if missing:
        return f'column "{missing[0]}" isn\'t in the dataset'
    return None


def columns_by_dataset(db: Session, dataset_ids: Iterable[int]) -> dict[int, list[DatasetColumn]]:
    ids = list(set(dataset_ids))
    found: dict[int, list[DatasetColumn]] = {i: [] for i in ids}
    if ids:
        rows = db.scalars(
            select(DatasetColumn)
            .where(DatasetColumn.dataset_id.in_(ids))
            .order_by(DatasetColumn.position, DatasetColumn.id)
        )
        for column in rows:
            found[column.dataset_id].append(column)
    return found


def refresh_validity(db: Session, policies: list[SecurityPolicy]) -> None:
    """Re-check each policy against its dataset's columns today; store the answer when it changed."""
    columns = columns_by_dataset(db, (p.dataset_id for p in policies))
    changed = False
    for policy in policies:
        names = [c.column_name for c in columns.get(policy.dataset_id, [])]
        reason = problem(policy.policy_type, policy.condition, policy.hidden_columns, names)
        if policy.is_valid != (reason is None) or policy.invalid_reason != reason:
            policy.is_valid = reason is None
            policy.invalid_reason = reason
            changed = True
    if changed:
        db.commit()


# --- Shapes ----------------------------------------------------------------------------------------------------------


def _targets_out(db: Session, targets: dict[int, list[tuple[str, int]]]) -> dict[int, list[dict[str, Any]]]:
    """Each policy's targets with names (roles first, then members, as stored)."""
    role_ids = {i for pairs in targets.values() for t, i in pairs if t == "role"}
    user_ids = {i for pairs in targets.values() for t, i in pairs if t == "user"}
    role_names = dict(db.execute(select(Role.id, Role.name).where(Role.id.in_(role_ids))).all()) if role_ids else {}
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids)))} if user_ids else {}
    out: dict[int, list[dict[str, Any]]] = {}
    for policy_id, pairs in targets.items():
        items = []
        for kind, target_id in pairs:
            if kind == "role" and target_id in role_names:
                items.append({"type": "role", "id": target_id, "name": role_names[target_id]})
            elif kind == "user" and target_id in users:
                user = users[target_id]
                items.append({"type": "user", "id": target_id, "name": full_name(user) or user.email})
        out[policy_id] = items
    return out


def item_out(policy: SecurityPolicy, dataset_name: str, targets: list[dict[str, Any]], covers: int) -> dict[str, Any]:
    return {
        "id": policy.id,
        "name": policy.name,
        "description": policy.description,
        "policy_type": policy.policy_type,
        "status": policy.status,
        "dataset": {"id": policy.dataset_id, "name": dataset_name},
        "applies_to_everyone": policy.applies_to_everyone,
        "targets": targets,
        "condition": policy.condition,
        "hidden_columns": list(policy.hidden_columns) if policy.hidden_columns is not None else None,
        "columns_used": list(policy.columns_used or []),
        "variables_used": list(policy.variables_used or []),
        "is_valid": policy.is_valid,
        "invalid_reason": policy.invalid_reason,
        "covers_members": covers,
        "version": policy.version,
        "created_by": policy.created_by,
        "updated_by": policy.updated_by,
        "created_at": policy.created_at,
        "updated_at": policy.updated_at,
    }


def items_out(db: Session, policies: list[SecurityPolicy]) -> list[dict[str, Any]]:
    """The list's items: dataset names, named targets and how many members each policy covers."""
    if not policies:
        return []
    refresh_validity(db, policies)
    names = dict(
        db.execute(select(Dataset.id, Dataset.name).where(Dataset.id.in_({p.dataset_id for p in policies}))).all()
    )
    organization_id = policies[0].organization_id
    targets = enforce.targets_of(db, organization_id, (p.id for p in policies))
    named = _targets_out(db, targets)
    people = members(db)
    return [
        item_out(p, names.get(p.dataset_id, ""), named[p.id], covered_count(enforce.rule_of(p, targets[p.id]), people))
        for p in policies
    ]


def get_row(db: Session, policy_id: int) -> SecurityPolicy:
    row = db.get(SecurityPolicy, policy_id)
    if row is None:
        raise not_found()
    return row


def list_policies(
    db: Session, *, dataset_id: int | None = None, policy_type: str | None = None, status: str | None = None
) -> list[dict[str, Any]]:
    """Every policy at once, newest change first (the page filters, sorts and searches on its own)."""
    query = select(SecurityPolicy).order_by(SecurityPolicy.updated_at.desc(), SecurityPolicy.id.desc())
    if dataset_id is not None:
        query = query.where(SecurityPolicy.dataset_id == dataset_id)
    if policy_type:
        query = query.where(SecurityPolicy.policy_type == policy_type)
    if status:
        query = query.where(SecurityPolicy.status == status)
    return items_out(db, list(db.scalars(query)))


def detail(db: Session, policy: SecurityPolicy) -> dict[str, Any]:
    return items_out(db, [policy])[0]


# --- Saving ---------------------------------------------------------------------------------------------------------


@dataclass
class Cleaned:
    """A policy's fields after every check, ready to store."""

    name: str
    description: str | None
    policy_type: str
    status: str
    dataset: Dataset
    everyone: bool
    targets: list[tuple[str, int]]
    condition: str | None
    hidden_columns: list[str] | None
    columns_used: list[str]
    variables_used: list[str]


def condition_error(err: condition.ConditionError) -> ApiError:
    """400 invalid_condition / unknown_column with the parser's details; an empty condition is a field error."""
    if err.message == condition.EMPTY:
        return validation_error({"condition": condition.EMPTY})
    return ApiError(400, err.code, err.message, err.details)


def _targets(db: Session, raw: list[dict[str, Any]] | None) -> list[tuple[str, int]]:
    """The roles and members a policy applies to: they must be this workspace's (roles) and active members."""
    pairs: list[tuple[str, int]] = []
    for item in raw or []:
        kind, target_id = str(item.get("type") or ""), item.get("id")
        if kind not in TARGET_TYPES or not isinstance(target_id, int):
            raise validation_error({"targets": TARGETS_UNKNOWN})
        if (kind, target_id) not in pairs:
            pairs.append((kind, target_id))
    role_ids = [i for k, i in pairs if k == "role"]
    user_ids = [i for k, i in pairs if k == "user"]
    if role_ids and len(set(db.scalars(select(Role.id).where(Role.id.in_(role_ids))))) != len(role_ids):
        raise validation_error({"targets": TARGETS_UNKNOWN})
    if user_ids:
        found = set(
            db.scalars(
                select(Membership.user_id).where(
                    Membership.user_id.in_(user_ids), Membership.is_active.is_(True), Membership.removed_at.is_(None)
                )
            )
        )
        if found != set(user_ids):
            raise validation_error({"targets": TARGETS_UNKNOWN})
    return pairs


def clean(
    db: Session, body: dict[str, Any], current: SecurityPolicy | None = None, *, need_name: bool = True
) -> Cleaned:
    """Check a create, a change (merged over the saved policy) or the dialog's unsaved fields."""

    def pick(key: str, default: Any) -> Any:
        return body[key] if key in body and body[key] is not None else default

    fields: dict[str, str] = {}
    name = str(pick("name", current.name if current else "") or "").strip()
    if not name and need_name:
        fields["name"] = NAME_REQUIRED
    elif len(name) > MAX_NAME:
        fields["name"] = NAME_TOO_LONG
    # A description sent as null or blank clears it; left out, it stays.
    raw_description = body.get("description", current.description if current else None)
    description = str(raw_description or "").strip() or None
    if description and len(description) > MAX_DESCRIPTION:
        fields["description"] = DESCRIPTION_TOO_LONG
    policy_type = str(pick("policy_type", current.policy_type if current else "rls"))
    if policy_type not in TYPES:
        fields["policy_type"] = TYPE_REQUIRED
    status = str(pick("status", current.status if current else "draft"))
    if status not in STATUSES:
        fields["status"] = STATUS_REQUIRED
    dataset_id = pick("dataset_id", current.dataset_id if current else None)
    dataset = db.get(Dataset, dataset_id) if isinstance(dataset_id, int) else None
    if dataset is None:
        fields["dataset_id"] = PICK_DATASET
    if fields:
        raise validation_error(fields)
    assert dataset is not None

    everyone = bool(pick("applies_to_everyone", current.applies_to_everyone if current else False))
    if "targets" in body and body["targets"] is not None:
        targets = _targets(db, body["targets"])
    elif current is not None:
        targets = enforce.targets_of(db, current.organization_id, [current.id])[current.id]
    else:
        targets = []

    names = [c.column_name for c in source.dataset_columns(db, dataset.id)]
    if policy_type == "rls":
        text = str(pick("condition", current.condition if current and current.policy_type == "rls" else "") or "")
        try:
            parsed = condition.parse(text, names)
        except condition.ConditionError as err:
            raise condition_error(err) from err
        return Cleaned(name, description, policy_type, status, dataset, everyone, targets, text.strip(), None,
                       parsed.columns, parsed.variables)  # fmt: skip

    wanted = pick("hidden_columns", current.hidden_columns if current and current.policy_type == "cls" else [])
    hidden: list[str] = []
    for raw in wanted or []:
        stored = condition.resolve(str(raw), names)
        if stored is None:
            raise ApiError(400, "unknown_column", condition.UNKNOWN_COLUMN.format(name=raw),
                           {"name": raw, "suggestion": condition.suggest(str(raw), names)})  # fmt: skip
        if stored not in hidden:
            hidden.append(stored)
    if not hidden:
        raise validation_error({"hidden_columns": COLUMNS_REQUIRED})
    return Cleaned(name, description, policy_type, status, dataset, everyone, targets, None, hidden, [], [])


def _check_name(db: Session, cleaned: Cleaned, policy_id: int | None) -> None:
    query = select(SecurityPolicy.id).where(
        SecurityPolicy.dataset_id == cleaned.dataset.id, func.lower(SecurityPolicy.name) == cleaned.name.lower()
    )
    if policy_id is not None:
        query = query.where(SecurityPolicy.id != policy_id)
    if db.scalar(query.limit(1)) is not None:
        raise ApiError(409, "policy_name_taken", NAME_TAKEN)


def _store(db: Session, policy: SecurityPolicy, cleaned: Cleaned, user_id: int) -> None:
    policy.name = cleaned.name
    policy.description = cleaned.description
    policy.policy_type = cleaned.policy_type
    policy.status = cleaned.status
    policy.dataset_id = cleaned.dataset.id
    policy.applies_to_everyone = cleaned.everyone
    policy.condition = cleaned.condition
    policy.hidden_columns = cleaned.hidden_columns
    policy.columns_used = cleaned.columns_used
    policy.variables_used = cleaned.variables_used
    policy.is_valid = True
    policy.invalid_reason = None
    policy.updated_by = user_id


def _write_targets(db: Session, policy: SecurityPolicy, targets: list[tuple[str, int]]) -> None:
    db.execute(delete(SecurityPolicyTarget).where(SecurityPolicyTarget.policy_id == policy.id))
    for kind, target_id in targets:
        db.add(SecurityPolicyTarget(organization_id=policy.organization_id, policy_id=policy.id, target_type=kind,
                                    target_id=target_id))  # fmt: skip


def _commit(db: Session) -> None:
    """Commit; the unique (dataset, lower(name)) index can still catch a race with another save."""
    try:
        db.commit()
    except IntegrityError as err:
        db.rollback()
        if "uq_security_policies_dataset_id_lower_name" in str(err.orig):
            raise ApiError(409, "policy_name_taken", NAME_TAKEN) from err
        raise


def warnings_for(db: Session, policy: SecurityPolicy) -> list[str]:
    """`meta.warnings`: an active policy that covers nobody has no effect."""
    if policy.status != "active":
        return []
    targets = enforce.targets_of(db, policy.organization_id, [policy.id])[policy.id]
    if covered_count(enforce.rule_of(policy, targets), members(db)) == 0:
        return [COVERS_NOBODY]
    return []


def create(db: Session, organization_id: int, user_id: int, body: dict[str, Any]) -> SecurityPolicy:
    cleaned = clean(db, body)
    _check_name(db, cleaned, None)
    policy = SecurityPolicy(organization_id=organization_id, created_by=user_id, version=1)
    _store(db, policy, cleaned, user_id)
    db.add(policy)
    db.flush()
    _write_targets(db, policy, cleaned.targets)
    _commit(db)
    return policy


def update(db: Session, policy: SecurityPolicy, user_id: int, body: dict[str, Any]) -> SecurityPolicy:
    """A change: the rule is re-checked (type and dataset may change too) and the version goes up."""
    cleaned = clean(db, body, policy)
    _check_name(db, cleaned, policy.id)
    _store(db, policy, cleaned, user_id)
    policy.version += 1  # part of what the answer caches see: the compiled SQL changes with the rule
    _write_targets(db, policy, cleaned.targets)
    _commit(db)
    return policy


def remove(db: Session, policy: SecurityPolicy) -> None:
    db.delete(policy)  # its targets go with it (on delete cascade)
    db.commit()


def duplicate(db: Session, policy: SecurityPolicy, user_id: int, name: str | None) -> SecurityPolicy:
    """A copy as a draft, named "{name} (copy)" (then "(copy 2)", ...) unless a free name is given."""
    taken = {
        n.lower() for n in db.scalars(select(SecurityPolicy.name).where(SecurityPolicy.dataset_id == policy.dataset_id))
    }
    wanted = (name or "").strip()
    if not wanted:
        base = f"{policy.name} (copy)"[:MAX_NAME]
        wanted, number = base, 2
        while wanted.lower() in taken:
            wanted = f"{policy.name} (copy {number})"[:MAX_NAME]
            number += 1
    targets = enforce.targets_of(db, policy.organization_id, [policy.id])[policy.id]
    body = {
        "name": wanted,
        "description": policy.description,
        "policy_type": policy.policy_type,
        "dataset_id": policy.dataset_id,
        "status": "draft",
        "applies_to_everyone": policy.applies_to_everyone,
        "targets": [{"type": t, "id": i} for t, i in targets],
        "condition": policy.condition,
        "hidden_columns": policy.hidden_columns,
    }
    return create(db, policy.organization_id, user_id, body)


# --- Validate and templates -------------------------------------------------------------------------------------------


def validate(db: Session, body: dict[str, Any]) -> dict[str, Any]:
    """The editor's check as the person types: `{valid, error, columns_used, variables_used}`."""
    dataset = db.get(Dataset, body.get("dataset_id")) if isinstance(body.get("dataset_id"), int) else None
    if dataset is None:
        raise validation_error({"dataset_id": PICK_DATASET})
    names = [c.column_name for c in source.dataset_columns(db, dataset.id)]
    try:
        parsed = condition.parse(body.get("condition"), names)
    except condition.ConditionError as err:
        error = {
            "code": err.code,
            "message": err.message,
            "suggestion": err.details.get("suggestion"),
            "position": err.details.get("position"),
        }
        return {"valid": False, "error": error, "columns_used": [], "variables_used": []}
    return {"valid": True, "error": None, "columns_used": parsed.columns, "variables_used": parsed.variables}


def _ref(name: str) -> str:
    """A column as a condition writes it: bare when it can be, otherwise in double quotes."""
    if name.isidentifier() and name.lower() == name and name.upper() not in _RESERVED:
        return name
    return '"' + name.replace('"', '""') + '"'


_RESERVED = {"AND", "OR", "NOT", "IN", "IS", "NULL", "LIKE", "ILIKE", "BETWEEN", "TRUE", "FALSE", "SELECT", "FROM"}


def _sample(column: DatasetColumn) -> str:
    values = [v for v in column.sample_values or [] if isinstance(v, str) and v.strip()]
    text = values[0] if values else "..."
    return "'" + text.replace("'", "''") + "'"


def templates(db: Session, dataset_id: int | None) -> list[dict[str, str]]:
    """Up to four suggested conditions for the dataset's columns (an email-like column, team-like columns)."""
    dataset = db.get(Dataset, dataset_id) if isinstance(dataset_id, int) else None
    if dataset is None:
        raise not_found()
    columns = [c for c in source.dataset_columns(db, dataset.id) if not c.is_calculated]
    out: list[dict[str, str]] = []
    for column in columns:
        lowered = column.column_name.lower()
        if any(word in lowered for word in EMAIL_WORDS):
            out.append({"label": "Each member sees their own rows",
                        "condition": f"LOWER({_ref(column.column_name)}) = LOWER(${{user.email}})"})  # fmt: skip
            break
    for column in columns:
        lowered = column.column_name.lower()
        if any(word in lowered for word in TEAM_WORDS):
            ref = _ref(column.column_name)
            out.append({"label": f"Members see the {lowered} named like their role",
                        "condition": f"{ref} IN (${{user.roles}})"})  # fmt: skip
            out.append({"label": f"Only one {lowered}", "condition": f"{ref} = {_sample(column)}"})
    return out[:MAX_TEMPLATES]


# --- Security Health (4.9) --------------------------------------------------------------------------------------------


def _tables_read(dataset: Dataset, dialect: str) -> set[tuple[str, str]]:
    """(schema, table) pairs a dataset reads, lowercased; schema "" when the query doesn't say."""
    if dataset.source_type == "table" and dataset.table_name:
        return {((dataset.schema_name or "").lower(), dataset.table_name.lower())}
    if not dataset.sql_text:
        return set()
    try:
        tree = sqlglot.parse_one(dataset.sql_text, read=dialect)
    except SqlglotError:
        return set()
    ctes = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    found = set()
    for table in tree.find_all(exp.Table):
        if not table.name or table.name.lower() in ctes:
            continue
        found.add(((table.db or "").lower(), table.name.lower()))
    return found


def _same_table(a: tuple[str, str], b: tuple[str, str]) -> bool:
    return a[1] == b[1] and (not a[0] or not b[0] or a[0] == b[0])


def health(db: Session) -> dict[str, Any]:
    datasets = list(db.scalars(select(Dataset).order_by(func.lower(Dataset.name), Dataset.id)))
    names = {d.id: d.name for d in datasets}
    policies = list(db.scalars(select(SecurityPolicy).order_by(SecurityPolicy.id)))
    refresh_validity(db, policies)
    people = members(db)
    targets = enforce.targets_of(db, policies[0].organization_id, (p.id for p in policies)) if policies else {}

    active = [p for p in policies if p.status == "active"]
    working = {
        p.dataset_id for p in active if p.is_valid and covered_count(enforce.rule_of(p, targets[p.id]), people) > 0
    }
    with_rules = {p.dataset_id for p in active}
    total = len(datasets)
    broken = [
        {"id": p.id, "name": p.name, "dataset_id": p.dataset_id, "dataset_name": names.get(p.dataset_id, ""),
         "reason": p.invalid_reason or "it can't be checked"}
        for p in active if not p.is_valid
    ]  # fmt: skip

    pii: dict[int, list[str]] = {}
    for dataset_id, column_name in db.execute(
        select(DatasetColumn.dataset_id, DatasetColumn.column_name)
        .where(DatasetColumn.is_pii.is_(True))
        .order_by(DatasetColumn.column_name)
    ):
        pii.setdefault(dataset_id, []).append(column_name)
    sensitive = [
        {"id": d.id, "name": d.name, "columns": pii[d.id]} for d in datasets if d.id in pii and d.id not in working
    ]

    siblings: list[dict[str, Any]] = []
    if with_rules:
        dialects: dict[int, str] = {}
        reads: dict[int, set[tuple[str, str]]] = {}
        for dataset in datasets:
            if dataset.connection_id is None:
                continue
            if dataset.connection_id not in dialects:
                dialects[dataset.connection_id] = enforce.connection_dialect(db, dataset)
            reads[dataset.id] = _tables_read(dataset, dialects[dataset.connection_id])
        by_id = {d.id: d for d in datasets}
        for protected_id in sorted(with_rules, key=lambda i: names.get(i, "").lower()):
            protected = by_id.get(protected_id)
            if protected is None or protected.id not in reads:
                continue
            for other in datasets:
                if other.id in with_rules or other.id not in reads or other.connection_id != protected.connection_id:
                    continue
                if any(_same_table(a, b) for a in reads[protected.id] for b in reads[other.id]):
                    siblings.append({"dataset_id": other.id, "dataset_name": other.name,
                                     "sibling_of_id": protected.id, "sibling_of_name": protected.name})  # fmt: skip
    return {
        "datasets_total": total,
        "datasets_protected": len(working),
        "coverage_percent": round(len(working) / total * 100) if total else 0,
        "rules_total": len(policies),
        "rules_active": len(active),
        "rules_valid": sum(1 for p in active if p.is_valid),
        "rules_row": sum(1 for p in active if p.policy_type == "rls"),
        "rules_column": sum(1 for p in active if p.policy_type == "cls"),
        "rules_draft": sum(1 for p in policies if p.status == "draft"),
        "rules_broken": broken,
        "unprotected_sensitive_datasets": sensitive,
        "unprotected_siblings": siblings,
    }


# --- Who's covered (3.13) and mine ----------------------------------------------------------------------------------


def report(db: Session, dataset_id: int, page: int, page_size: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Every member at least one active policy on the dataset covers, with what it does to them."""
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise not_found()
    rules = enforce.active_rules(db, dataset.organization_id, dataset.id)
    people = members(db)
    columns = source.dataset_columns(db, dataset.id)
    rows: list[dict[str, Any]] = []
    for person in people:
        who = person.who()
        covering = [r for r in rules if r.covers(who)]
        if not covering:
            continue
        shield = enforce.shield_for(columns, covering)
        missing = any(not condition.has_value(who.values.get(v)) for p in shield.conditions for v in p.variables)
        hidden = sorted({h for r in covering if r.policy_type == "cls" for h in r.hidden_columns}, key=str.lower)
        rows.append(
            {
                "user": {"id": person.user_id, "name": person.name or person.email, "email": person.email},
                "roles": person.role_names,
                "row_policies": [{"id": r.id, "name": r.name} for r in covering if r.policy_type == "rls"],
                "column_policies": [{"id": r.id, "name": r.name} for r in covering if r.policy_type == "cls"],
                "hidden_columns": hidden,
                "sees_nothing": shield.blocked or missing,
            }
        )
    start = (page - 1) * page_size
    meta = {"total": len(rows), "page": page, "page_size": page_size, "members": len(people)}
    return rows[start : start + page_size], meta


def mine(db: Session, organization_id: int, user_id: int) -> list[dict[str, Any]]:
    """The active policies covering the signed-in person: ids and types only, never the rule text."""
    policies = list(
        db.scalars(select(SecurityPolicy).where(SecurityPolicy.status == "active").order_by(SecurityPolicy.id))
    )
    if not policies:
        return []
    who = enforce.member_who(db, organization_id, user_id)
    targets = enforce.targets_of(db, organization_id, (p.id for p in policies))
    return [
        {"id": p.id, "dataset_id": p.dataset_id, "policy_type": p.policy_type}
        for p in policies
        if enforce.rule_of(p, targets[p.id]).covers(who)
    ]


def options(db: Session) -> dict[str, Any]:
    """What the dialogs pick from: datasets, roles (with how many members hold each) and members."""
    datasets = [{"id": i, "name": n} for i, n in db.execute(
        select(Dataset.id, Dataset.name).order_by(func.lower(Dataset.name), Dataset.id))]  # fmt: skip
    people = members(db)
    roles = []
    for role in db.scalars(select(Role).where(Role.is_active.is_(True)).order_by(Role.is_system.desc(), Role.name)):
        held = sum(1 for m in people if role.id in m.role_ids)
        roles.append({"id": role.id, "name": role.name, "is_system": role.is_system, "members": held})
    return {
        "datasets": datasets,
        "roles": roles,
        "members": [
            {"id": m.user_id, "name": m.name or m.email, "email": m.email, "roles": m.role_names} for m in people
        ],
    }


# --- Test as a member (4.8.9) ---------------------------------------------------------------------------------------


def preview(db: Session, organization_id: int, body: dict[str, Any]) -> dict[str, Any]:
    """The dataset's first rows as a member would see them, with the dialog's unsaved policy in place of its
    saved version (or added, when new) plus their other active rules. Audited as `preview`."""
    user_id = body.get("user_id")
    person = next((m for m in members(db) if m.user_id == user_id), None)
    if person is None:
        raise validation_error({"user_id": PICK_MEMBER})
    policy_id = body.get("policy_id")
    current = get_row(db, policy_id) if isinstance(policy_id, int) else None
    cleaned = clean(db, body.get("policy") or {}, current, need_name=False)
    dataset = cleaned.dataset
    limit = max(1, min(int(body.get("limit") or PREVIEW_ROWS), PREVIEW_ROWS))

    rules = [r for r in enforce.active_rules(db, organization_id, dataset.id) if current is None or r.id != current.id]
    draft = Rule(
        id=current.id if current else 0,
        name=cleaned.name or (current.name if current else UNTITLED),
        dataset_id=dataset.id,
        policy_type=cleaned.policy_type,
        condition=cleaned.condition,
        hidden_columns=tuple(cleaned.hidden_columns or ()),
        everyone=cleaned.everyone,
        roles=frozenset(i for t, i in cleaned.targets if t == "role"),
        users=frozenset(i for t, i in cleaned.targets if t == "user"),
    )
    who = person.who()
    covering = [r for r in [*rules, draft] if r.covers(who)]
    reader = source.reader(db, dataset)
    rows_sql = reader.sql_for("*", limit + 1)
    count_sql = reader.sql_for("COUNT(*)", None, needed=set())
    shield = enforce.shield_for(reader.columns, covering) if covering else None
    secured_rows, secured_count = rows_sql, count_sql
    if shield is not None:
        secured_rows = enforce.rewrite(db, dataset, rows_sql, shield, who)
        secured_count = enforce.rewrite(db, dataset, count_sql, shield, who)
    try:
        fetched = reader.run(secured_rows, max_rows=limit, timeout_s=PREVIEW_TIMEOUT_S)
        visible = reader.run(secured_count, max_rows=1, timeout_s=PREVIEW_TIMEOUT_S)
        total = reader.run(count_sql, max_rows=1, timeout_s=PREVIEW_TIMEOUT_S)
    except runner.Stopped as stop:
        raise ApiError(400, "query_timeout", runner.timeout_message(PREVIEW_TIMEOUT_S)) from stop
    except runner.QueryFailed as failure:
        raise ApiError(400, "query_failed", failure.message) from failure
    types = {c.column_name: c.data_type for c in reader.columns}
    sees_nothing = False
    if shield is not None:
        calculated = source.calculated_sql(reader.columns, reader.dialect)
        sees_nothing = enforce.where_sql(shield, who, reader.dialect, calculated) == enforce.BLOCKED
    audit.write(db, organization_id=organization_id, action="preview", entity_type="security_policy",
                entity_id=current.id if current else None,
                after={"dataset_id": dataset.id, "as_user_id": person.user_id, "policy_type": cleaned.policy_type,
                       "applied_policies": [r.id for r in covering]})  # fmt: skip
    db.commit()
    return {
        "columns": [{"name": str(n), "data_type": types.get(str(n))} for n in fetched.names],
        "rows": [[json_value(v) for v in row] for row in fetched.rows[:limit]],
        "row_count": min(len(fetched.rows), limit),
        "visible_rows": int(visible.rows[0][0]) if visible.rows else 0,
        "total_rows": int(total.rows[0][0]) if total.rows else 0,
        "applied_policies": [{"id": r.id, "name": r.name} for r in covering],
        "hidden_columns": sorted(shield.hidden, key=str.lower) if shield else [],
        "sees_nothing": sees_nothing,
        "user": {"id": person.user_id, "name": person.name or person.email, "email": person.email},
    }
