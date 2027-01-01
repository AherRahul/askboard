"""Alerts and reports: save, list, change, test and log (plan 10 sections 4.1, 4.6, 4.7, 4.10 and 6.1).

- One table for both (`type` alert or report). A row belongs to the workspace and is owned by its creator; it
  reads and sends as its owner. Editing, pausing, deleting or sending someone else's needs the owner or an admin.
- `active` and `status` go together: active rows are `active` (or `broken` once a scheduled check found a column
  missing); paused rows are `paused` and have no `next_run_at`.
- Saves run the same checks as the dialog (`app.alerts.checks`) and refuse with 400 `validation_error` and
  `details.issues` while any remain. Every create, update, delete, pause, resume and send-now is audited
  (`entity_type` alert).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Select, delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.alerts import checks, delivery, messages, sources
from app.alerts import condition as cond
from app.alerts.checks import Draft, Validation
from app.alerts.schemas import AlertFields
from app.api.deps import Auth
from app.core import audit, clock
from app.core.envelope import ApiError
from app.models import Alert, AlertDelivery, ChatConversation, Dashboard, User
from app.schedules import service as schedules

LIMIT = 200  # alerts and reports per workspace while plans have no limit (plan 4.12)
NOT_FOUND = "Alert not found."
PLAN_LIMIT = f"This workspace has {LIMIT} alerts and digests, the most it can have. Delete one to make room."
TYPE_FIXED = "The type can't change. Make a new one instead."
NOT_YOURS = "Only its owner or an admin can change this."
WAITING = "This is waiting for approval and can't be sent yet."
SEND_FAILED = "The test couldn't be sent: {reason}"
OWNER_LEFT = "Paused: the owner left the workspace"
CHART_DELETED = "The chart was deleted."
DATASET_DELETED = "The dataset was deleted."
DASHBOARD_DELETED = "The board was deleted."
COPY = "{name} (copy)"

SORTS: dict[str, list[Any]] = {
    "-updated_at": [Alert.updated_at.desc(), Alert.id.desc()],
    "updated_at": [Alert.updated_at, Alert.id],
    "-created_at": [Alert.created_at.desc(), Alert.id.desc()],
    "name": [func.lower(Alert.name), Alert.id],
    "-name": [func.lower(Alert.name).desc(), Alert.id.desc()],
    "next_run_at": [Alert.next_run_at.asc().nulls_last(), Alert.id],
    "-last_triggered_at": [Alert.last_triggered_at.desc().nulls_last(), Alert.id.desc()],
}
RUNNABLE_APPROVALS = ("not_needed", "approved")


# --- Shapes ---------------------------------------------------------------------------------------------------------


def normalize_condition(raw: Any) -> dict[str, Any]:
    """`{"expression", "mode", "rows"}`; an empty `{}` stays empty."""
    if isinstance(raw, str):
        raw = {"expression": raw}
    if not isinstance(raw, dict) or not raw:
        return {}
    text = cond.text_of(raw)
    mode = raw.get("mode") if raw.get("mode") in ("builder", "text") else "text"
    rows = [r for r in raw.get("rows") or [] if isinstance(r, dict)][:20] if isinstance(raw.get("rows"), list) else []
    if not text and not rows:
        return {}
    return {"expression": text[: cond.MAX_LENGTH + 100], "mode": mode, "rows": rows}


def draft_from(db: Session, organization_id: int, fields: AlertFields) -> Draft:
    return Draft(
        name=fields.name.strip(),
        type=fields.type,
        description=(fields.description or "").strip() or None,
        dataset_id=fields.dataset_id or None,
        chart_id=fields.chart_id or None,
        dashboard_id=fields.dashboard_id or None,
        condition=normalize_condition(fields.condition),
        channel=fields.channel,
        recipients=[str(r) for r in fields.recipients],
        format=fields.format,
        schedule_cron=" ".join(fields.schedule_cron.split()),
        timezone=(fields.timezone or "").strip() or schedules.workspace_timezone(db, organization_id),
    )


def _describe(cron: str, timezone: str) -> str | None:
    try:
        return schedules.describe(cron, timezone)
    except (schedules.ScheduleError, ValueError, KeyError):
        return None


def can_edit(auth: Auth, row: Alert) -> bool:
    if not auth.can("alerts.manage"):
        return False
    membership = auth.membership
    return row.created_by == auth.user.id or (
        membership is not None and (membership.is_admin or membership.membership.is_owner)
    )


def item_out(db: Session, row: Alert, auth: Auth | None = None) -> dict[str, Any]:
    source = sources.data_source(db, row.chart_id, row.dataset_id)
    board = sources.dashboard_ref(db, row.dashboard_id) if row.dashboard_id else None
    owner = db.get(User, row.created_by)
    return {
        "id": row.id,
        "type": row.type,
        "name": row.name,
        "description": row.description,
        "dataset_id": row.dataset_id,
        "chart_id": row.chart_id,
        "dashboard_id": row.dashboard_id,
        "source": source.as_json() if source is not None and source.exists else None,
        "dashboard": board.as_json() if board is not None and board.exists else None,
        "condition": row.condition or {},
        "channel": row.channel,
        "recipients": list(row.recipients or []),
        "format": row.format,
        "schedule_cron": row.schedule_cron,
        "timezone": row.timezone,
        "schedule_description": _describe(row.schedule_cron, row.timezone),
        "active": row.active,
        "status": row.status,
        "paused_reason": row.paused_reason,
        "broken_reason": row.broken_reason,
        "next_run_at": row.next_run_at,
        "last_run_at": row.last_run_at,
        "last_triggered_at": row.last_triggered_at,
        "last_status": row.last_status,
        "last_error": row.last_error,
        "approval_status": row.approval_status,
        "created_by": row.created_by,
        "owner_name": f"{owner.first_name} {owner.last_name}".strip() if owner is not None else None,
        "can_edit": can_edit(auth, row) if auth is not None else False,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def chat_channel_names(db: Session, rows: list[AlertDelivery]) -> dict[str, str]:
    """Team chat deliveries keep channel ids as their recipients; the log shows "#name" (a channel since deleted
    keeps its id)."""
    ids = {int(r) for row in rows if row.channel == "chat" for r in row.recipients or [] if str(r).isdigit()}
    if not ids:
        return {}
    found = db.execute(select(ChatConversation.id, ChatConversation.name).where(ChatConversation.id.in_(ids)))
    return {str(cid): f"#{name}" for cid, name in found if name}


def delivery_out(row: AlertDelivery, names: dict[str, str] | None = None) -> dict[str, Any]:
    """One delivery log row; `names` turns chat channel ids into "#name" (chat_channel_names)."""
    shown = names or {}
    return {
        "id": row.id,
        "alert_id": row.alert_id,
        "trigger": row.trigger,
        "is_test": row.is_test,
        "status": row.status,
        "skip_reason": row.skip_reason,
        "channel": row.channel,
        "recipients": [shown.get(str(r), str(r)) for r in row.recipients or []],
        "rows_read": row.rows_read,
        "matching_rows": row.matching_rows,
        "totals": row.totals,
        "attachment_name": row.attachment_name,
        "attachment_bytes": row.attachment_bytes,
        "error": row.error,
        "created_by": row.created_by,
        "started_at": row.started_at,
        "finished_at": row.finished_at,
    }


def _audit_view(row: Alert) -> dict[str, Any]:
    """What the audit log keeps of a row (no secrets live on alerts; recipients are kept)."""
    return {
        "type": row.type,
        "name": row.name,
        "dataset_id": row.dataset_id,
        "chart_id": row.chart_id,
        "dashboard_id": row.dashboard_id,
        "condition": cond.text_of(row.condition),
        "channel": row.channel,
        "recipients": list(row.recipients or []),
        "format": row.format,
        "schedule_cron": row.schedule_cron,
        "timezone": row.timezone,
        "active": row.active,
        "status": row.status,
    }


def issues_error(validation: Validation) -> ApiError:
    fields: dict[str, str] = {}
    for issue in validation.issues:
        fields.setdefault(issue.path, issue.message)
    return ApiError(
        400,
        "validation_error",
        validation.issues[0].message if validation.issues else "Check the highlighted fields.",
        {"fields": fields, "issues": [i.as_json() for i in validation.issues]},
    )


# --- Reading --------------------------------------------------------------------------------------------------------


def get_row(db: Session, alert_id: int) -> Alert:
    row = db.get(Alert, alert_id)
    if row is None:
        raise ApiError(404, "not_found", NOT_FOUND)
    return row


def list_rows(
    db: Session,
    *,
    type_: str | None,
    active: bool | None,
    q: str | None,
    sort: str,
    page: int,
    page_size: int,
) -> tuple[list[Alert], int]:
    stmt: Select[Any] = select(Alert)
    if type_:
        stmt = stmt.where(Alert.type == type_)
    if active is True:
        stmt = stmt.where(Alert.status == "active")
    elif active is False:
        stmt = stmt.where(Alert.status == "paused")
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(Alert.name).like(like), func.lower(Alert.description).like(like)))
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    order = SORTS.get(sort, SORTS["-updated_at"])
    rows = list(db.scalars(stmt.order_by(*order).offset((page - 1) * page_size).limit(page_size)))
    return rows, total


def stats(db: Session) -> dict[str, int]:
    """ACTIVE and PAUSED count alerts only; broken alerts count as neither (plan 6.1)."""
    counts: dict[str, int] = {
        str(kind): int(n) for kind, n in db.execute(select(Alert.type, func.count()).group_by(Alert.type))
    }
    by_status: dict[str, int] = {
        str(status): int(n)
        for status, n in db.execute(
            select(Alert.status, func.count()).where(Alert.type == "alert").group_by(Alert.status)
        )
    }
    return {
        "alerts": int(counts.get("alert", 0)),
        "active": int(by_status.get("active", 0)),
        "paused": int(by_status.get("paused", 0)),
        "reports": int(counts.get("report", 0)),
    }


def deliveries(db: Session, alert_id: int, page: int, page_size: int) -> tuple[list[AlertDelivery], int]:
    stmt = select(AlertDelivery).where(AlertDelivery.alert_id == alert_id)
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = list(
        db.scalars(
            stmt.order_by(AlertDelivery.started_at.desc(), AlertDelivery.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return rows, total


# --- Writing --------------------------------------------------------------------------------------------------------


def _next_run(row: Alert) -> datetime | None:
    if not row.active or row.status != "active":
        return None
    try:
        return schedules.next_run_at(row.schedule_cron, row.timezone)
    except schedules.ScheduleError:
        return None


def _apply(row: Alert, draft: Draft) -> None:
    row.name = draft.name
    row.description = draft.description
    row.dataset_id = draft.dataset_id
    row.chart_id = draft.chart_id
    row.dashboard_id = draft.dashboard_id if draft.format == "pdf" or draft.dashboard_id else None
    row.condition = draft.condition if draft.is_alert else {}
    row.channel = draft.channel
    row.recipients = checks.recipients_for_delivery(draft)
    row.format = draft.format
    row.schedule_cron = draft.schedule_cron
    row.timezone = draft.timezone


def _check_limit(db: Session) -> None:
    if int(db.scalar(select(func.count(Alert.id))) or 0) >= LIMIT:
        raise ApiError(403, "plan_limit", PLAN_LIMIT, {"limit": LIMIT})


def create(
    db: Session, auth: Auth, fields: AlertFields, *, active: bool = True, approval_status: str = "not_needed"
) -> Alert:
    _check_limit(db)
    draft = draft_from(db, auth.org_id, fields)
    checks.check_plan(db, auth.org_id, draft)
    validation = checks.validate(db, auth, draft)
    if validation.issues:
        raise issues_error(validation)
    row = Alert(
        organization_id=auth.org_id,
        type=draft.type,
        created_by=auth.user.id,
        updated_by=auth.user.id,
        active=active,
        status="active" if active else "paused",
        approval_status=approval_status,
    )
    _apply(row, draft)
    row.next_run_at = _next_run(row) if approval_status in RUNNABLE_APPROVALS else None
    db.add(row)
    db.flush()
    audit.write(
        db, organization_id=auth.org_id, action="create", entity_type="alert", entity_id=row.id, after=_audit_view(row)
    )
    db.commit()
    return row


def require_editor(auth: Auth, row: Alert) -> None:
    if not can_edit(auth, row):
        raise ApiError(403, "forbidden", NOT_YOURS)


def set_active(db: Session, auth: Auth, row: Alert, active: bool) -> Alert:
    """Pause or resume. Resuming runs the checks again (as the person resuming) and plans the next run."""
    before = _audit_view(row)
    if not active:
        row.active = False
        row.status = "paused"
        row.paused_reason = None
        row.next_run_at = None
        action = "pause"
    else:
        checks.check_plan(db, auth.org_id, checks.draft_of(row))
        validation = checks.validate(db, auth, checks.draft_of(row))
        if validation.issues:
            raise issues_error(validation)
        row.active = True
        row.status = "active"
        row.paused_reason = None
        row.broken_reason = None
        row.next_run_at = _next_run(row) if row.approval_status in RUNNABLE_APPROVALS else None
        action = "resume"
    row.updated_by = auth.user.id
    row.updated_at = clock.now()
    audit.write(
        db,
        organization_id=auth.org_id,
        action=action,
        entity_type="alert",
        entity_id=row.id,
        before=before,
        after=_audit_view(row),
    )
    db.commit()
    return row


def update_row(db: Session, auth: Auth, row: Alert, changes: dict[str, Any]) -> Alert:
    """`PATCH /alerts/{id}`: `changes` holds only the fields sent."""
    if "type" in changes and changes["type"] is not None and changes["type"] != row.type:
        raise ApiError(400, "validation_error", TYPE_FIXED, {"fields": {"type": TYPE_FIXED}})
    fields = {k: v for k, v in changes.items() if k not in ("type", "active")}
    if not fields and "active" in changes and changes["active"] is not None:
        return set_active(db, auth, row, bool(changes["active"]))
    current = checks.draft_of(row)
    merged = AlertFields(
        name=fields["name"] if fields.get("name") is not None else current.name,
        type=row.type,  # type: ignore[arg-type]
        description=fields.get("description", current.description),
        dataset_id=fields.get("dataset_id", current.dataset_id),
        chart_id=fields.get("chart_id", current.chart_id),
        dashboard_id=fields.get("dashboard_id", current.dashboard_id),
        condition=fields["condition"] if fields.get("condition") is not None else current.condition,
        channel=fields.get("channel") or current.channel,  # type: ignore[arg-type]
        recipients=fields["recipients"] if fields.get("recipients") is not None else current.recipients,
        format=fields.get("format") or current.format,  # type: ignore[arg-type]
        schedule_cron=fields.get("schedule_cron") or current.schedule_cron,
        timezone=fields.get("timezone") or current.timezone,
    )
    # Picking one source clears the other (plan 4.2).
    if fields.get("chart_id") and "dataset_id" not in fields:
        merged.dataset_id = None
    if fields.get("dataset_id") and "chart_id" not in fields:
        merged.chart_id = None
    draft = draft_from(db, auth.org_id, merged)
    checks.check_plan(db, auth.org_id, draft)
    validation = checks.validate(db, auth, draft)
    if validation.issues:
        raise issues_error(validation)
    before = _audit_view(row)
    schedule_changed = (draft.schedule_cron, draft.timezone) != (row.schedule_cron, row.timezone)
    _apply(row, draft)
    if "active" in changes and changes["active"] is not None:
        row.active = bool(changes["active"])
    was_broken = row.status == "broken"
    row.status = "active" if row.active else "paused"
    if not row.active:
        row.next_run_at = None
    elif schedule_changed or was_broken or row.next_run_at is None:
        row.next_run_at = _next_run(row) if row.approval_status in RUNNABLE_APPROVALS else None
    row.broken_reason = None
    row.paused_reason = None if row.active else row.paused_reason
    row.updated_by = auth.user.id
    row.updated_at = clock.now()
    audit.write(
        db,
        organization_id=auth.org_id,
        action="update",
        entity_type="alert",
        entity_id=row.id,
        before=before,
        after=_audit_view(row),
    )
    db.commit()
    return row


def delete_row(db: Session, auth: Auth, row: Alert) -> None:
    before = _audit_view(row)
    alert_id = row.id
    db.execute(delete(AlertDelivery).where(AlertDelivery.alert_id == alert_id))
    db.delete(row)
    audit.write(
        db, organization_id=auth.org_id, action="delete", entity_type="alert", entity_id=alert_id, before=before
    )
    db.commit()


def duplicate(db: Session, auth: Auth, row: Alert) -> Alert:
    """A paused copy named "{name} (copy)", owned by whoever copied it."""
    _check_limit(db)
    copy = Alert(
        organization_id=auth.org_id,
        type=row.type,
        name=COPY.format(name=row.name)[:120],
        description=row.description,
        dataset_id=row.dataset_id,
        chart_id=row.chart_id,
        dashboard_id=row.dashboard_id,
        condition=dict(row.condition or {}),
        channel=row.channel,
        recipients=list(row.recipients or []),
        format=row.format,
        schedule_cron=row.schedule_cron,
        timezone=row.timezone,
        active=False,
        status="paused",
        approval_status="not_needed",
        created_by=auth.user.id,
        updated_by=auth.user.id,
    )
    db.add(copy)
    db.flush()
    audit.write(
        db,
        organization_id=auth.org_id,
        action="create",
        entity_type="alert",
        entity_id=copy.id,
        after={**_audit_view(copy), "duplicate_of": row.id},
    )
    db.commit()
    return copy


def send_now(db: Session, auth: Auth, row: Alert) -> int:
    """Queue a run now (a report sends; an alert checks and sends only when it fires). Returns the delivery id the
    log row will have once the run is done."""
    from app.alerts import runner  # the runner imports this module

    if row.approval_status not in RUNNABLE_APPROVALS:
        raise ApiError(409, "approval_pending", WAITING)
    checks.check_plan(db, auth.org_id, checks.draft_of(row))
    delivery_id = runner.allocate_delivery_id(db)
    audit.write(
        db,
        organization_id=auth.org_id,
        action="send_now",
        entity_type="alert",
        entity_id=row.id,
        after={"delivery_id": delivery_id, "name": row.name},
    )
    db.commit()
    runner.dispatch(
        {
            "alert_id": row.id,
            "organization_id": auth.org_id,
            "trigger": "send_now",
            "delivery_id": delivery_id,
            "attempt": 1,
            "requested_by": auth.user.id,
        }
    )
    return delivery_id


# --- The dialog's checks (POST /alerts/test) ------------------------------------------------------------------------


def _check_result(fires: bool | None, rows_read: int | None, matching: int | None, totals: dict[str, Any],
                  message: str) -> dict[str, Any]:  # fmt: skip
    return {"fires": fires, "rows_read": rows_read, "matching_rows": matching, "totals": totals, "message": message}


def check(db: Session, auth: Auth, draft: Draft, validation: Validation) -> dict[str, Any] | None:
    """`mode: "check"`: read the source as the person in the dialog and say what would happen (plan 4.7)."""
    blocked_paths = {i.path for i in validation.issues if i.code in ("NO_ACCESS", "SOURCE_REQUIRED")}
    source = validation.source
    if draft.is_alert:
        if validation.condition is None or source is None or not source.exists:
            return None
        if any(i.path == "condition" for i in validation.issues) or blocked_paths & {"chart_id", "dataset_id"}:
            return None
        try:
            rows = sources.read(db, auth.user.id, source, max_rows=delivery.read_limit(draft, source))
        except sources.ReadFailed as failure:
            return _check_result(
                None, None, None, {}, delivery.COULD_NOT_READ.format(source=source.label, reason=failure.reason)
            )
        try:
            evaluation = cond.evaluate(
                validation.condition, rows.columns, [[r.get(c) for c in rows.columns] for r in rows.rows]
            )
        except cond.MissingColumn as missing:
            return _check_result(
                None, rows.count, None, {}, cond.UNKNOWN_COLUMN.format(name=missing.name, source=source.name)
            )
        except cond.NotCheckable as problem:
            return _check_result(
                None, rows.count, None, {}, cond.NOT_CHECKABLE.format(source=source.name, reason=problem.reason)
            )
        totals = {str(k): v for k, v in delivery._plain_totals(evaluation.totals).items()}
        return _check_result(
            evaluation.fires,
            evaluation.rows_read,
            evaluation.matching_rows,
            totals,
            cond.check_sentence(validation.condition, evaluation),
        )
    if draft.format == "pdf":
        board = validation.dashboard
        if board is None or not board.exists or "dashboard_id" in blocked_paths:
            return None
        tabs = sources.tab_count(db, board.id)
        return _check_result(None, None, None, {}, messages.report_check_sentence("pdf", None, board, tabs))
    if source is None:
        if draft.format == "none":
            return _check_result(None, None, None, {}, messages.report_check_sentence("none", None, None, 0))
        return None
    if blocked_paths & {"chart_id", "dataset_id"} or not source.exists:
        return None
    try:
        rows = sources.read(db, auth.user.id, source, max_rows=delivery.read_limit(draft, source))
    except sources.ReadFailed as failure:
        return _check_result(
            None, None, None, {}, delivery.COULD_NOT_READ.format(source=source.label, reason=failure.reason)
        )
    return _check_result(
        None, rows.count, None, {}, messages.report_check_sentence(draft.format, rows, None, 0)
    )  # fmt: skip


def log_delivery(
    db: Session,
    *,
    organization_id: int,
    alert_id: int | None,
    trigger: str,
    channel: str,
    outcome: delivery.Outcome | None = None,
    status: str | None = None,
    skip_reason: str | None = None,
    recipients: list[str] | None = None,
    is_test: bool = False,
    created_by: int | None = None,
    delivery_id: int | None = None,
    started_at: datetime | None = None,
) -> AlertDelivery:
    """One log row (inserted with `delivery_id` when send-now promised one, updated when a retry reuses it)."""
    row = db.get(AlertDelivery, delivery_id) if delivery_id is not None else None
    if row is None:
        row = AlertDelivery(organization_id=organization_id, trigger=trigger, channel=channel, is_test=is_test)
        if delivery_id is not None:
            row.id = delivery_id
        # Set here, not left to the column default: that fills in at the INSERT, after `finished_at` below, so a
        # row read as finishing before it started. The runner passes the moment the run began.
        row.started_at = started_at or clock.now()
        db.add(row)
    row.alert_id = alert_id
    row.created_by = created_by
    if outcome is not None:
        row.status = outcome.status
        row.recipients = outcome.recipients
        row.rows_read = outcome.rows_read
        row.matching_rows = outcome.matching_rows
        row.totals = outcome.totals
        row.attachment_name = outcome.attachment_name
        row.attachment_bytes = outcome.attachment_bytes
        row.export_job_id = outcome.export_job_id
        row.error = outcome.error
        row.skip_reason = None
    else:
        row.status = status or "skipped"
        row.skip_reason = skip_reason
        row.recipients = recipients or []
    row.finished_at = clock.now()
    db.flush()
    return row


def test(db: Session, auth: Auth, mode: str, fields: AlertFields) -> dict[str, Any]:
    """`POST /alerts/test`: validate, check or send a test. Issues come back with 200."""
    draft = draft_from(db, auth.org_id, fields)
    if mode == "send":
        checks.check_plan(db, auth.org_id, draft)
    validation = checks.validate(db, auth, draft)
    reply: dict[str, Any] = {**validation.as_json(), "test_message_sent": False}
    if mode == "check":
        reply["check"] = check(db, auth, draft, validation)
    if mode != "send" or validation.blocks_delivery():
        return reply
    saved = db.get(Alert, fields.id) if fields.id else None
    started = clock.now()
    outcome = delivery.perform(
        db, organization_id=auth.org_id, reader_id=auth.user.id, draft=draft, test=True,
        alert_id=saved.id if saved is not None else None,
    )  # fmt: skip
    row = log_delivery(
        db,
        organization_id=auth.org_id,
        alert_id=saved.id if saved is not None else None,
        trigger="test",
        channel=draft.channel,
        outcome=outcome,
        is_test=True,
        created_by=auth.user.id,
        started_at=started,
    )
    db.commit()
    reply["delivery_id"] = row.id
    if outcome.status == "sent":
        reply["test_message_sent"] = True
    else:
        reason = (outcome.error or "it couldn't be sent").rstrip(".")
        reply["issues"].append({"path": "channel", "code": "SEND_FAILED", "message": SEND_FAILED.format(reason=reason)})
        reply["valid"] = False
    return reply


# --- When things they use go away (plan 4.13) -----------------------------------------------------------------------


def pause_where(db: Session, condition: Any, reason: str) -> int:
    """Pause the matching alerts and reports with a reason (in the caller's transaction)."""
    result = db.execute(
        update(Alert)
        .where(condition, Alert.status != "paused")
        .values(active=False, status="paused", paused_reason=reason, next_run_at=None, updated_at=clock.now())
        .execution_options(synchronize_session=False)
    )
    return int(getattr(result, "rowcount", 0) or 0)


def on_chart_deleted(db: Session, chart_id: int) -> None:
    pause_where(db, Alert.chart_id == chart_id, CHART_DELETED)


def on_dataset_deleted(db: Session, dataset_id: int) -> int:
    pause_where(db, Alert.dataset_id == dataset_id, DATASET_DELETED)
    return 0  # no charts deleted here


def on_dashboard_deleted(db: Session, dashboard_id: int) -> None:
    pause_where(db, (Alert.dashboard_id == dashboard_id) & (Alert.format == "pdf"), DASHBOARD_DELETED)


def _items(rows: Any) -> list[dict[str, Any]]:
    return [{"id": r.id, "name": r.name, "type": r.type} for r in rows]


def alerts_on_chart(db: Session, chart_id: int) -> list[dict[str, Any]]:
    return _items(db.scalars(select(Alert).where(Alert.chart_id == chart_id).order_by(Alert.name)))


def alerts_on_dataset(db: Session, dataset_id: int) -> list[dict[str, Any]]:
    return _items(db.scalars(select(Alert).where(Alert.dataset_id == dataset_id).order_by(Alert.name)))


def alerts_on_dashboard(db: Session, dashboard_id: int) -> list[dict[str, Any]]:
    return _items(db.scalars(select(Alert).where(Alert.dashboard_id == dashboard_id).order_by(Alert.name)))


def dashboard_exists(db: Session, dashboard_id: int) -> bool:
    board = db.get(Dashboard, dashboard_id)
    return board is not None and board.deleted_at is None
