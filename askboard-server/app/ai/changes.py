"""AI changes and undo (plan 08 sections 3.23, 4.9, 5.9 and 6.8).

Every write tool returns `Change`s; the runner stores them as `ai_actions` rows with the state before and after
and a fingerprint of the after state. This module holds:

- the state snapshots and fingerprints the tools record (`chart_state`, `dataset_state`, `semantics_state`,
  `dashboard_state`, `fingerprint`), so a later undo can tell whether the item changed since;
- the AI changes list (`GET /ai/changes`, "Mine" or "Everyone's" with `mcp.manage`);
- undo (`POST /ai/changes/{id}/undo`), run with the rights of the member pressing it now: a created item is
  deleted, a changed one put back, a published dashboard returned to draft. Refusals: 409 `changed_since`,
  `already_gone`, `already_undone`, `not_undoable`; 403 `forbidden` without the right now. Each undo (and each
  refused one) writes an AI Activity row of kind `undo`; a done undo also writes the audit entry `ai.undo`.

Phase 09's MCP-only tools add (plan 09 section 4.4.2, "Undo"):

- deletes are restored: a dashboard comes back from its soft delete; a chart (phase 04 deletes for good) is made
  again from the recorded state, under a new id; a security policy likewise; a removed member gets their
  membership and roles back (their ended sessions and AI connections stay ended);
- `restore_dashboard_version` puts the previous version back (a new version, like any undo of an edit);
- member roles, roles (name, description, rights, scopes, AI access) and security policies are put back from the
  recorded state through phase 07's services (same checks: the granting rule, the owner and the last admin);
- an invitation the AI sent is cancelled while it is still open.

A delete's undo checks the item is still deleted instead of comparing fingerprints.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import activity
from app.ai.tools.runner import UNDO_LABELS
from app.charts import service as chart_service
from app.core import audit, clock
from app.core.envelope import ApiError, forbidden
from app.dashboards import service as dashboards
from app.datasets import service as datasets
from app.governance import catalogue, invitations, members, reach, roles
from app.governance.policies import enforce
from app.governance.policies import service as policies
from app.models import (
    AiAction,
    Chart,
    Dashboard,
    Dataset,
    DatasetColumn,
    DatasetMetric,
    Invitation,
    Membership,
    Role,
    SecurityPolicy,
    User,
)
from app.plans import service as plans
from app.services.workspace import forget_stats

if TYPE_CHECKING:
    from app.api.deps import Auth

EVERYONE_RIGHT = "mcp.manage"
CHANGED_SINCE = "It changed after the AI's change, so it can't be undone automatically."
ALREADY_GONE = "It no longer exists."
ALREADY_UNDONE = "This change was already undone."
NOT_UNDOABLE = "This change can't be undone."
NOT_FOUND = "This change doesn't exist."

# The right that changing each kind needs now (and, for items, the reach it is checked through).
MANAGE_RIGHT = {
    "chart": "charts.manage",
    "dataset": "datasets.manage",
    "dashboard": "dashboards.manage",
    # Phase 09's Workspace admin tools.
    "member": "members.manage",
    "invitation": "members.manage",
    "role": "roles.manage",
    "policy": "security_policies.manage",
}
NOUNS = {"chart": "chart", "dataset": "dataset", "dashboard": "board"}
REACHED_KINDS = ("chart", "dataset", "dashboard")  # kinds role scopes limit (phase 07 reach)


# --- State snapshots and fingerprints ---------------------------------------------------------------------------


def fingerprint(state: dict[str, Any] | None) -> str:
    return hashlib.sha256(json.dumps(state, sort_keys=True, default=str).encode()).hexdigest()


def chart_state(chart: Chart) -> dict[str, Any]:
    return {
        "name": chart.name,
        "description": chart.description,
        "chart_type": chart.chart_type,
        "dataset_id": chart.dataset_id,
        "config": chart.config,
        "cache_timeout": chart.cache_timeout,
    }


def dataset_state(dataset: Dataset) -> dict[str, Any]:
    """What a created dataset is (its columns' profiling may change later without counting as a change)."""
    return {
        "name": dataset.name,
        "description": dataset.description,
        "source_type": dataset.source_type,
        "schema_name": dataset.schema_name,
        "table_name": dataset.table_name,
        "sql_text": dataset.sql_text,
    }


def _metric_state(metric: DatasetMetric | None) -> dict[str, Any] | None:
    if metric is None:
        return None
    return {
        "label": metric.label,
        "expression": metric.expression,
        "format_pattern": metric.format_pattern,
        "description": metric.description,
    }


def semantics_state(db: Session, dataset: Dataset, columns: list[str], metrics: list[str]) -> dict[str, Any]:
    """The described parts of a dataset that an `update_dataset_semantics` call touches: the description, the
    named columns' label and description, the named metrics (None for one that doesn't exist)."""
    found = {c.column_name: c for c in db.scalars(select(DatasetColumn).where(DatasetColumn.dataset_id == dataset.id))}
    stored = {m.metric_name: m for m in db.scalars(select(DatasetMetric).where(DatasetMetric.dataset_id == dataset.id))}
    return {
        "description": dataset.description,
        "columns": {
            name: {"label": found[name].label, "description": found[name].description}
            for name in columns
            if name in found
        },
        "metrics": {name: _metric_state(stored.get(name)) for name in metrics},
    }


def dashboard_state(board: Dashboard) -> dict[str, Any]:
    return {
        "version": board.version,
        "publish_state": board.publish_state,
        "published_version": board.published_version,
        "is_published": board.is_published,
    }


def member_roles_state(db: Session, user_id: int) -> dict[str, Any] | None:
    """A member's role ids (sorted); None once they are no longer a member."""
    found = members.rows(db, user_id=user_id)
    if not found:
        return None
    return {"role_ids": sorted(r.id for r in found[0].roles)}


def role_state(db: Session, role: Role) -> dict[str, Any]:
    """What undo puts back of a role: phase 07's snapshot (name, description, rights as catalogue keys, scopes)."""
    return roles.snapshot(db, role)


def policy_state(db: Session, policy: SecurityPolicy) -> dict[str, Any]:
    """A security policy as phase 07's save takes it (6.6 body), targets included."""
    targets = enforce.targets_of(db, policy.organization_id, [policy.id])[policy.id]
    return {
        "name": policy.name,
        "description": policy.description,
        "policy_type": policy.policy_type,
        "status": policy.status,
        "dataset_id": policy.dataset_id,
        "applies_to_everyone": policy.applies_to_everyone,
        "targets": [{"type": kind, "id": target_id} for kind, target_id in targets],
        "condition": policy.condition,
        "hidden_columns": list(policy.hidden_columns) if policy.hidden_columns is not None else None,
    }


def _current(db: Session, row: AiAction) -> dict[str, Any] | None:
    """The item's state now, in the shape recorded after the AI's change; None when it is gone."""
    after = row.after or {}
    if row.entity_type == "member":
        return member_roles_state(db, row.entity_id)
    if row.entity_type == "role":
        role = db.get(Role, row.entity_id)
        return role_state(db, role) if role is not None else None
    if row.entity_type == "policy":
        policy = db.get(SecurityPolicy, row.entity_id)
        return policy_state(db, policy) if policy is not None else None
    if row.entity_type == "invitation":
        invitation = db.get(Invitation, row.entity_id)
        if invitation is None or invitations.status_now(invitation) != "pending":
            return None  # accepted, cancelled or expired: nothing left to cancel
        return {"email": invitation.email}
    if row.entity_type == "chart":
        chart = db.get(Chart, row.entity_id)
        return chart_state(chart) if chart is not None else None
    if row.entity_type == "dataset":
        dataset = db.get(Dataset, row.entity_id)
        if dataset is None:
            return None
        if row.action == "update":
            columns = list((after.get("columns") or {}).keys())
            metrics = list((after.get("metrics") or {}).keys())
            return semantics_state(db, dataset, columns, metrics)
        return dataset_state(dataset)
    if row.entity_type == "dashboard":
        board = db.get(Dashboard, row.entity_id)
        if board is None or board.deleted_at is not None:
            return None
        return dashboard_state(board)
    return None


# --- The list (6.8) -----------------------------------------------------------------------------------------------


def open_url(db: Session, row: AiAction) -> str | None:
    """Where "Open ↗" goes (a path in the app); None once the item is gone."""
    if row.entity_type == "chart":
        return f"/app/charts/{row.entity_id}/edit" if db.get(Chart, row.entity_id) is not None else None
    if row.entity_type == "dataset":
        return f"/app/datasets/{row.entity_id}" if db.get(Dataset, row.entity_id) is not None else None
    if row.entity_type == "dashboard":
        board = db.get(Dashboard, row.entity_id)
        return f"/app/dashboards/{board.slug}" if board is not None and board.deleted_at is None else None
    if row.entity_type in ("member", "invitation"):
        return "/app/users"
    if row.entity_type == "role":
        return f"/app/users/roles/{row.entity_id}" if db.get(Role, row.entity_id) is not None else None
    if row.entity_type == "policy":
        return "/app/security-policies"
    return None


def _names(db: Session, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = db.execute(select(User.id, User.first_name, User.last_name, User.email).where(User.id.in_(ids)))
    return {uid: (f"{first} {last}".strip() or email) for uid, first, last, email in rows}


def item_out(db: Session, row: AiAction, names: dict[int, str]) -> dict[str, Any]:
    label = UNDO_LABELS.get(row.action) if row.undoable and row.undone_at is None else None
    through_label = row.client_label or activity.THROUGH_LABELS.get(row.through, row.through)
    return {
        "id": row.id,
        "action": row.action,
        "summary": row.summary,
        "entity": {"type": row.entity_type, "id": row.entity_id, "name": row.entity_name},
        "through": {"type": row.through, "label": through_label},
        "user": {"id": row.user_id, "name": names.get(row.user_id, "")},
        "created_at": row.created_at,
        "open_url": open_url(db, row),
        "undo_label": label,
        "undoable": label is not None,
        "undone_at": row.undone_at,
    }


def list_changes(db: Session, auth: Auth, who: str, page: int, page_size: int) -> tuple[list[dict[str, Any]], int]:
    """Newest first. "everyone" needs `mcp.manage` (4.9)."""
    stmt = select(AiAction)
    if who == "everyone":
        if not auth.can(EVERYONE_RIGHT):
            raise forbidden()
    else:
        stmt = stmt.where(AiAction.user_id == auth.user.id)
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = list(db.scalars(stmt.order_by(AiAction.created_at.desc(), AiAction.id.desc()).offset((page - 1) * page_size)
                           .limit(page_size)))  # fmt: skip
    names = _names(db, {r.user_id for r in rows})
    return [item_out(db, r, names) for r in rows], total


# --- Undo (4.9) ---------------------------------------------------------------------------------------------------


def _get(db: Session, auth: Auth, change_id: int) -> AiAction:
    """A change the member may undo: their own, or anyone's with `mcp.manage`. Anything else is not found."""
    row = db.get(AiAction, change_id)
    if row is None or (row.user_id != auth.user.id and not auth.can(EVERYONE_RIGHT)):
        raise ApiError(404, "not_found", NOT_FOUND)
    return row


def _check_rights(db: Session, auth: Auth, row: AiAction) -> None:
    """The right to change the item now, and the item in the member's reach through it."""
    right = MANAGE_RIGHT.get(row.entity_type)
    if right is None:
        raise ApiError(409, "not_undoable", NOT_UNDOABLE)
    if not auth.can(right):
        raise forbidden()
    if row.entity_type not in REACHED_KINDS:
        return  # members, roles and policies: the right is all (phase 07 has no scopes for them)
    owner: int | None = None
    item: Chart | Dataset | Dashboard | None
    if row.entity_type == "chart":
        item = db.get(Chart, row.entity_id)
    elif row.entity_type == "dataset":
        item = db.get(Dataset, row.entity_id)
    else:
        item = db.get(Dashboard, row.entity_id)
    if item is not None:
        owner = item.created_by
        if not reach.reaches(db, auth, row.entity_type, row.entity_id, owner, right):
            raise forbidden()


def _restore_chart(db: Session, auth: Auth, row: AiAction) -> str:
    chart = chart_service.get_row(db, row.entity_id)
    before = row.before or {}
    body = {k: before.get(k) for k in ("name", "description", "chart_type", "dataset_id", "config")}
    body["cache_timeout"] = before.get("cache_timeout") if before.get("cache_timeout") is not None else -1
    chart_service.update(db, chart, auth.user.id, body)
    return f'Put back the chart "{chart.name}".'


def _restore_semantics(db: Session, auth: Auth, row: AiAction) -> str:
    dataset = datasets.get_row(db, row.entity_id)
    before = row.before or {}
    after = row.after or {}
    if before.get("description") != after.get("description"):
        datasets.update(
            db, dataset, auth.user.id, auth.can(datasets.BYPASS), {"description": before.get("description")}
        )
    found = {c.column_name: c for c in db.scalars(select(DatasetColumn).where(DatasetColumn.dataset_id == dataset.id))}
    for name, old in (before.get("columns") or {}).items():
        if name in found:
            datasets.update_column(
                db, dataset, found[name], {"label": old.get("label"), "description": old.get("description")}
            )
    stored = {m.metric_name: m for m in db.scalars(select(DatasetMetric).where(DatasetMetric.dataset_id == dataset.id))}
    for name, old in (before.get("metrics") or {}).items():
        metric = stored.get(name)
        if old is None and metric is not None:  # the AI added it
            db.delete(metric)
            db.commit()
        elif old is not None and metric is not None:
            datasets.update_metric(db, dataset, metric, dict(old))
    return f'Put back the dataset "{dataset.name}".'


def _unpublish(db: Session, auth: Auth, row: AiAction) -> str:
    board = dashboards.get_row(db, row.entity_id)
    before = row.before or {}
    if before.get("publish_state") == "draft-only" or before.get("published_version") is None:
        dashboards.patch(db, board.id, auth.user.id, {"publish": False})
    else:
        # It was published at an older version: that version is what readers see again.
        board.published_version = int(before["published_version"])
        board.is_published = True
        board.publish_state = "published-with-draft"
        board.updated_by = auth.user.id
        db.commit()
    return f'Unpublished the board "{board.name}".'


# --- Phase 09: deletes, version restores, members, roles and security policies ----------------------------------


def _membership(db: Session, user_id: int) -> Membership | None:
    return db.scalar(select(Membership).where(Membership.user_id == user_id))


def _check_still_deleted(db: Session, row: AiAction) -> None:
    """A delete's undo needs the item still deleted: a dashboard still soft-deleted, a member still removed.
    Charts and security policies are deleted for good (undo makes them again), so there is nothing to check."""
    if row.entity_type == "dashboard":
        board = db.get(Dashboard, row.entity_id)
        if board is None:
            raise ApiError(409, "already_gone", ALREADY_GONE)  # purged 30 days after the delete
        if board.deleted_at is None:
            raise ApiError(409, "changed_since", CHANGED_SINCE)
    elif row.entity_type == "member":
        membership = _membership(db, row.entity_id)
        if membership is None or db.get(User, row.entity_id) is None:
            raise ApiError(409, "already_gone", ALREADY_GONE)
        if membership.removed_at is None:
            raise ApiError(409, "changed_since", CHANGED_SINCE)


def _undelete_dashboard(db: Session, row: AiAction) -> str:
    """Back from the soft delete, with a fresh address if another live dashboard took its slug meanwhile."""
    board = db.get(Dashboard, row.entity_id)
    assert board is not None  # _check_still_deleted
    taken = db.scalar(
        select(Dashboard.id).where(
            Dashboard.slug == board.slug, Dashboard.deleted_at.is_(None), Dashboard.id != board.id
        )
    )
    if taken is not None:
        board.slug = dashboards.unique_slug(db, board.name)
    plans.check_limit(db, board.organization_id, "dashboards")  # phase 12: back from the bin, it counts again
    board.deleted_at = None
    db.commit()
    forget_stats(board.organization_id)
    return f'Restored the board "{board.name}".'


def _remake_chart(db: Session, auth: Auth, row: AiAction) -> str:
    """Phase 04 deletes charts for good: the chart is made again from its recorded state (a new id; favourites
    and certification are not part of it). Its owner stays the one it had, if they still exist."""
    before = row.before or {}
    owner = before.get("created_by")
    if not isinstance(owner, int) or db.get(User, owner) is None:
        owner = auth.user.id
    body = {k: before.get(k) for k in ("name", "description", "chart_type", "dataset_id", "config", "cache_timeout")}
    chart = chart_service.create(db, auth.org_id, owner, body)  # 404 when its dataset was deleted since
    return f'Restored the chart "{chart.name}".'


def _readd_member(db: Session, auth: Auth, row: AiAction) -> str:
    """Phase 07's "a removed member comes back" (`members.join`) with the roles they had, under the granting rule.
    Their sessions and AI connections ended with the removal and stay ended."""
    from app.core.permissions import MEMBER_ROLE

    before = row.before or {}
    user = db.get(User, row.entity_id)
    assert user is not None and auth.organization is not None  # _check_still_deleted
    wanted = list(db.scalars(select(Role).where(Role.id.in_(before.get("role_ids") or []))))
    if not wanted:
        wanted = list(db.scalars(select(Role).where(Role.is_system.is_(True), Role.name == MEMBER_ROLE)))
    roles.check_can_give(db, auth, wanted)
    plans.check_limit(db, auth.org_id, "members")  # phase 12
    members.join(db, auth.organization, user, wanted[0], auth.user.id)
    if len(wanted) > 1:
        members.update_member(db, auth, members.get_row(db, user.id), first_name=None, last_name=None, full_name=None,
                              role_ids=[r.id for r in wanted], is_active=None, fields={"role_ids"})  # fmt: skip
    if before.get("is_active") is False:  # their sign-in was off before the removal
        members.update_member(db, auth, members.get_row(db, user.id), first_name=None, last_name=None, full_name=None,
                              role_ids=None, is_active=False, fields={"is_active"})  # fmt: skip
    restored = members.get_row(db, user.id)
    audit.write(db, organization_id=auth.org_id, action="restore", entity_type="member", entity_id=user.id,
                after=members.snapshot(restored))  # fmt: skip
    db.commit()
    return f"Brought {roles.full_name(user.first_name, user.last_name) or user.email} back to the workspace."


def _put_back_member_roles(db: Session, auth: Auth, row: AiAction) -> str:
    found = members.get_row(db, row.entity_id)
    role_ids = list((row.before or {}).get("role_ids") or [])
    members.update_member(db, auth, found, first_name=None, last_name=None, full_name=None, role_ids=role_ids,
                          is_active=None, fields={"role_ids"})  # fmt: skip
    db.commit()
    return f"Put back {roles.full_name(found.user.first_name, found.user.last_name) or found.user.email}'s roles."


def _put_back_role(db: Session, auth: Auth, row: AiAction) -> str:
    """Name, description, rights and scopes as recorded before the AI's change (each through phase 07's checks)."""
    role = roles.get_role(db, row.entity_id)
    before = row.before or {}
    roles.update_role(db, auth, role, name=before.get("name"), description=before.get("description"), active=None,
                      fields={"name", "description"})  # fmt: skip
    ids = [p.id for key in before.get("permissions") or [] if (p := catalogue.by_code(str(key))) is not None]
    roles.replace_permissions(db, auth, role, ids)
    items: list[tuple[str | None, int | None]] = [
        (kind, int(item_id)) for kind, found in (before.get("scopes") or {}).items() for item_id in found
    ]
    roles.replace_scopes(db, auth, role, "only" if items else "all", items)
    db.commit()
    return f'Put back the role "{role.name}".'


def _undo_admin_change(db: Session, auth: Auth, row: AiAction) -> str | None:
    """The Workspace admin tools' undo (plan 09 4.4.2); None when the change isn't one of theirs."""
    kind, action = row.entity_type, row.action
    if kind == "member" and action == "delete":
        return _readd_member(db, auth, row)
    if kind == "member" and action == "update":
        return _put_back_member_roles(db, auth, row)
    if kind == "invitation" and action == "create":
        invitation = invitations.get(db, row.entity_id)
        invitations.cancel(db, auth, invitation)
        db.commit()
        return f"Cancelled the invitation to {invitation.email}."
    if kind == "role" and action == "create":
        role = roles.get_role(db, row.entity_id)
        name = role.name
        roles.delete_role(db, auth, role)  # 409 role_in_use while links or TV screens see as it
        db.commit()
        return f'Deleted the role "{name}".'
    if kind == "role" and action == "update":
        return _put_back_role(db, auth, row)
    if kind == "policy" and action == "create":
        policy = policies.get_row(db, row.entity_id)
        name = policy.name
        policies.remove(db, policy)
        return f'Deleted the access rule "{name}".'
    if kind == "policy" and action == "update":
        policy = policies.update(db, policies.get_row(db, row.entity_id), auth.user.id, dict(row.before or {}))
        return f'Put back the access rule "{policy.name}".'
    if kind == "policy" and action == "delete":
        policy = policies.create(db, auth.org_id, auth.user.id, dict(row.before or {}))  # a new id
        return f'Restored the access rule "{policy.name}".'
    return None


def _undo_change(db: Session, auth: Auth, row: AiAction) -> str:
    """Do the undo through the app's services; returns the toast sentence."""
    kind, action = row.entity_type, row.action
    if action == "create" and kind == "chart":
        chart = chart_service.get_row(db, row.entity_id)
        name = chart.name
        chart_service.delete(db, chart, force=False)  # 409 chart_in_use while a dashboard shows it
        return f'Deleted the chart "{name}".'
    if action == "create" and kind == "dataset":
        dataset = datasets.get_row(db, row.entity_id)
        name = dataset.name
        datasets.delete(db, dataset, cascade=False, force=False)  # 409 dataset_in_use while charts use it
        return f'Deleted the dataset "{name}".'
    if action == "create" and kind == "dashboard":
        board = dashboards.get_row(db, row.entity_id)
        dashboards.delete_row(db, board)  # soft delete (phase 05)
        return f'Deleted the board "{board.name}".'
    if action == "update" and kind == "chart":
        return _restore_chart(db, auth, row)
    if action == "update" and kind == "dataset":
        return _restore_semantics(db, auth, row)
    if action in ("update", "restore") and kind == "dashboard":  # a version restore is undone like an edit
        before, after = row.before or {}, row.after or {}
        board = dashboards.restore(db, row.entity_id, auth.user.id, int(before["version"]), int(after["version"]))
        return f'Put back the board "{board.name}".'
    if action == "publish" and kind == "dashboard":
        return _unpublish(db, auth, row)
    if action == "delete" and kind == "dashboard":
        return _undelete_dashboard(db, row)
    if action == "delete" and kind == "chart":
        return _remake_chart(db, auth, row)
    done = _undo_admin_change(db, auth, row)
    if done is not None:
        return done
    raise ApiError(409, "not_undoable", NOT_UNDOABLE)


def _record(db: Session, auth: Auth, row: AiAction, result: str, summary: str, reason: str | None = None) -> None:
    activity.record(
        db,
        organization_id=row.organization_id,
        kind="undo",
        result=result,
        summary=summary,
        through=row.through,
        user_id=row.user_id,
        actor_user_id=auth.user.id,
        reason=reason,
        approval_id=row.approval_id,
        connection_id=row.connection_id,
        client_label=row.client_label,
    )


def undo(db: Session, auth: Auth, change_id: int) -> dict[str, Any]:
    row = _get(db, auth, change_id)
    try:
        if row.undone_at is not None:
            raise ApiError(409, "already_undone", ALREADY_UNDONE)
        if not row.undoable or UNDO_LABELS.get(row.action) is None:
            raise ApiError(409, "not_undoable", NOT_UNDOABLE)
        _check_rights(db, auth, row)  # first: without the right now, nothing about the item is said
        if row.action == "delete":
            _check_still_deleted(db, row)
        else:
            current = _current(db, row)
            if current is None:
                raise ApiError(409, "already_gone", ALREADY_GONE)
            if row.after_fingerprint is not None and fingerprint(current) != row.after_fingerprint:
                raise ApiError(409, "changed_since", CHANGED_SINCE)
        message = _undo_change(db, auth, row)
    except ApiError as err:
        db.rollback()
        _record(db, auth, row, "refused", f"Couldn't undo: {row.summary}"[:400], err.message)
        db.commit()
        raise
    row.undone_at = clock.now()
    row.undone_by = auth.user.id
    _record(db, auth, row, "ok", message)
    audit.write(
        db,
        organization_id=row.organization_id,
        action="ai.undo",
        entity_type=row.entity_type,
        entity_id=row.entity_id,
        before=row.after,
        after=row.before,
        actor=audit.actor_for(db, auth.user.id),
    )
    db.commit()
    return {"undone": True, "message": message}
