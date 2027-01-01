"""The Schedules toolset: alerts and scheduled reports for Insight AI and AI clients (plan 08 section 4.5 rows 3,
6, 28, 30, 40 and 44; plan 09 sections 4.4.2 and 4.12, row 21 `delete_schedule` in Delete & restore).

- Codes are `sch_...` for an alert or report, `ch_`, `ds_`, `dash_` for what it reads or prints.
- The work is phase 10's (`app.alerts.service`): the same checks as the dialog, saved as the member (the owner).
- Sending to anyone but the member asks first ("Sends data to people other than you.", and "Sends data outside
  your domain." for an email address outside the member's domain); otherwise the workspace's write policy
  decides. Through an AI client (MCP), an email address outside the member's domain and the policy's
  `report_allowed_domains` is refused.
- Changes are recorded for AI changes but can't be undone from there yet (phase 08's undo has no schedule kind).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.ai import approvals
from app.ai.tools.base import Change, ToolContext, ToolError, ToolResult, not_found
from app.ai.tools.charts import arguments_of
from app.ai.tools.core import app_url
from app.ai.tools.mcp_common import ASKING, ASKS_FIRST
from app.ai.tools.registry import tool
from app.alerts import checks, runner
from app.alerts import condition as cond
from app.alerts import service as alerts
from app.alerts.schemas import AlertFields
from app.core.envelope import ApiError
from app.models import Alert, AlertDelivery
from app.schedules import service as schedules

READ = "alerts.read"
MANAGE = "alerts.manage"
PAGE = "/app/alerts-reports"
STEP = "Setting up the schedule"

OTHERS_REASON = "Sends data to people other than you."
OUTSIDE_REASON = "Sends data outside your domain."
DELETE_REASON = "Deletes it for everyone, with its delivery log. It can't be restored."
NOT_ALLOWED_DOMAIN = "AI-made digests can't go to {domain}. An admin can allow it under AI connectors."
ONE_CHANNEL = "An alert sends on one channel. Make one alert per channel."
QUERY_TARGET = "Digests send a saved chart, dataset or board. Save the query as a chart first, then schedule it."
NOT_YOURS = "Only its owner or an admin can change this."
NOTHING_TO_CHANGE = "Say what to change: name, schedule_text, timezone, recipients, condition or is_active."
DID_NOT_FIRE = "It didn't fire, so nothing was sent."

Channel = Literal["email", "slack", "whatsapp"]
Operator = Literal[
    ">", ">=", "<", "<=", "=", "!=", "in", "not in", "between", "like", "contains", "starts with", "is null",
    "is not null",
]  # fmt: skip


# --- Shared -----------------------------------------------------------------------------------------------------------


class ConditionIn(BaseModel):
    column: str = Field(description='A column of the source, a total such as "sum(revenue)", or "row_count"')
    operator: Operator
    value: Any = Field(default=None, description="A number, text, a list for in / between, or nothing for is null")


def _literal(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return repr(value) if isinstance(value, float) else str(value)
    text = str(value).replace("'", "''")
    return f"'{text}'"


def _name(column: str) -> str:
    text = column.strip()
    if "(" in text or text.lower() == cond.ROW_COUNT or text.replace("_", "").isalnum():
        return text
    return '"' + text.replace('"', '""') + '"'


def condition_text(found: ConditionIn | str) -> str:
    """`{column, operator, value}` in the condition language ("revenue < 1000", "region in ('A', 'B')")."""
    if isinstance(found, str):
        return found.strip()
    column, op, value = _name(found.column), found.operator, found.value
    if op in ("is null", "is not null"):
        return f"{column} {op}"
    if op in ("in", "not in"):
        items = value if isinstance(value, list) else [value]
        return f"{column} {op} ({', '.join(_literal(v) for v in items)})"
    if op == "between":
        if not isinstance(value, list) or len(value) != 2:
            raise ToolError("invalid_condition", "between takes two values, such as [10, 20].")
        return f"{column} between {_literal(value[0])} and {_literal(value[1])}"
    if op == "contains":
        return f"{column} like {_literal('%' + str(value) + '%')}"
    if op == "starts with":
        return f"{column} like {_literal(str(value) + '%')}"
    return f"{column} {op} {_literal(value)}"


def schedule_for(ctx: ToolContext, code: object) -> Alert:
    row = ctx.db.get(Alert, ctx.id_of("schedule", code))
    if row is None:
        raise not_found("schedule", code)
    return row


def own_email(ctx: ToolContext) -> str:
    return (ctx.auth.user.email or "").lower()


def own_domain(ctx: ToolContext) -> str:
    return checks.domain_of(own_email(ctx))


def others(ctx: ToolContext, channel: str, recipients: list[str]) -> list[str]:
    """Recipients other than the member (on Slack and WhatsApp every recipient counts)."""
    me = own_email(ctx)
    return [r for r in recipients if channel != "email" or r.lower() != me]


def outside(ctx: ToolContext, channel: str, recipients: list[str]) -> list[str]:
    if channel != "email":
        return []
    return [r for r in recipients if checks.domain_of(r) != own_domain(ctx)]


def check_mcp_domains(ctx: ToolContext, channel: str, recipients: list[str]) -> None:
    """Through an AI client, email may go only to the member's domain and the policy's allowed domains."""
    if ctx.caller.through != "mcp" or channel != "email":
        return
    from app.mcp import policy  # phase 09; loaded when used

    allowed = {own_domain(ctx), *(d.lower() for d in policy.read(ctx.db, ctx.organization_id).report_allowed_domains)}
    for address in recipients:
        if checks.domain_of(address) not in allowed:
            raise ToolError("domain_not_allowed", NOT_ALLOWED_DOMAIN.format(domain=checks.domain_of(address)))


def reasons_for(ctx: ToolContext, channel: str, new_recipients: list[str]) -> list[str]:
    reasons = []
    if others(ctx, channel, new_recipients):
        reasons.append(OTHERS_REASON)
        if outside(ctx, channel, new_recipients):
            reasons.append(OUTSIDE_REASON)
    elif approvals.needs_policy_approval(ctx):
        reasons.append(approvals.STRICT_REASON)
    return reasons


def _issues(error: ApiError) -> ToolError:
    issues = (error.details or {}).get("issues") or []
    text = " ".join(i["message"] for i in issues) if issues else error.message
    return ToolError("invalid", text)


def _validate(ctx: ToolContext, fields: AlertFields) -> list[str]:
    """The member's email when no one is named, normalized recipients; raises with the dialog's issues."""
    draft = alerts.draft_from(ctx.db, ctx.organization_id, fields)
    found = checks.validate(ctx.db, ctx.auth, draft)
    if found.issues:
        raise ToolError("invalid", " ".join(i.message for i in found.issues))
    return checks.recipients_for_delivery(draft)


def _details(fields: AlertFields, recipients: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"label": "Schedule", "value": _describe(fields.schedule_cron, fields.timezone)}]
    if fields.type == "alert" and fields.condition:
        out.append({"label": "Fires when", "value": cond.text_of(fields.condition)})
    out.append({"label": "Recipients", "items": recipients})
    return out


def _describe(cron: str, zone: str | None) -> str:
    try:
        return schedules.describe(cron, zone or "UTC")
    except (schedules.ScheduleError, ValueError, KeyError):
        return cron


def _resolve(ctx: ToolContext, text: str, timezone: str | None) -> schedules.Schedule:
    zone = timezone or schedules.workspace_timezone(ctx.db, ctx.organization_id)
    try:
        return schedules.resolve(text, zone)
    except schedules.ScheduleError as error:
        raise ToolError("invalid_schedule", error.message) from None


def _state(row: Alert) -> dict[str, Any]:
    return {"name": row.name, "type": row.type, "schedule_cron": row.schedule_cron, "timezone": row.timezone,
            "recipients": list(row.recipients or []), "active": row.active}  # fmt: skip


def _next(row: Alert) -> str | None:
    return row.next_run_at.isoformat() if row.next_run_at is not None else None


def _recipients_or_me(ctx: ToolContext, channel: str, given: list[str] | None) -> list[str]:
    if given:
        return [str(r) for r in given]
    if channel == "email":
        return [ctx.auth.user.email]
    raise ToolError("recipients_required", checks.RECIPIENTS_REQUIRED)


# --- list_schedules (28) ------------------------------------------------------------------------------------------


class ListSchedulesIn(BaseModel):
    kind: Literal["alert", "report"] | None = None
    mine: bool = Field(default=False, description="Only the ones you own")


@tool(
    "list_schedules",
    group="schedules",
    description="Alerts and digests (kind report means a digest).",
    input_model=ListSchedulesIn,
    rights=(READ,),
    needs_phase="10",
)
def list_schedules(ctx: ToolContext, args: ListSchedulesIn) -> ToolResult:
    rows, _ = alerts.list_rows(ctx.db, type_=args.kind, active=None, q=None, sort="-updated_at", page=1,
                               page_size=100)  # fmt: skip
    out = []
    for row in rows:
        if args.mine and row.created_by != ctx.user_id:
            continue
        target = None
        if row.chart_id:
            target = ctx.code("chart", row.chart_id)
        elif row.dataset_id:
            target = ctx.code("dataset", row.dataset_id)
        if row.format == "pdf" and row.dashboard_id:
            target = ctx.code("dashboard", row.dashboard_id)
        out.append(
            {
                "schedule": ctx.code("schedule", row.id),
                "kind": row.type,
                "name": row.name,
                "target": target,
                "schedule_text": _describe(row.schedule_cron, row.timezone),
                "recipients_count": len(row.recipients or []),
                "next_run_at": _next(row),
                "is_active": row.active and row.status == "active",
            }
        )
    return ToolResult(content={"schedules": out, "url": app_url(ctx, PAGE)})


# --- preview_schedule (30) ----------------------------------------------------------------------------------------


class PreviewScheduleIn(BaseModel):
    schedule: str = Field(max_length=200, description='A cron such as "0 9 * * 1" or a phrase: "every monday at 9:00"')
    timezone: str | None = Field(default=None, max_length=64, description="IANA zone; the workspace's when left out")
    count: int = Field(default=3, ge=1, le=5)


@tool(
    "preview_schedule",
    group="schedules",
    description='Preview the next run times of a schedule, for example "every Monday at 9:00".',
    input_model=PreviewScheduleIn,
    rights=(READ,),
    needs_phase="10",
)
def preview_schedule(ctx: ToolContext, args: PreviewScheduleIn) -> ToolResult:
    zone = args.timezone or schedules.workspace_timezone(ctx.db, ctx.organization_id)
    try:
        found = schedules.resolve(args.schedule, zone)
        runs = schedules.next_runs(found.cron, found.timezone, args.count)
    except schedules.ScheduleError as error:
        return ToolResult(content={"error": error.message})
    return ToolResult(
        content={"cron": found.cron, "description": found.description, "next_runs": [r.isoformat() for r in runs]}
    )


# --- create_alert (3) ---------------------------------------------------------------------------------------------


class CreateAlertIn(BaseModel):
    source: str = Field(description="The chart (ch_...) or dataset (ds_...) to watch")
    condition: ConditionIn | str = Field(description="{column, operator, value}, or the condition as text")
    schedule: str = Field(max_length=200, description='When to check: a cron or a phrase such as "every day at 9:00"')
    timezone: str | None = Field(default=None, max_length=64)
    channels: list[Channel] = Field(default_factory=lambda: list[Channel](["email"]), max_length=3)
    recipients: list[str] | None = Field(default=None, max_length=50, description="Left out: just you, by email")
    name: str | None = Field(default=None, max_length=120)


@tool(
    "create_alert",
    group="schedules",
    description="Create an alert on a chart or dataset. Sending to anyone but you asks first.",
    input_model=CreateAlertIn,
    risk="write",
    rights=(MANAGE,),
    step_label=STEP,
    needs_phase="10",
)
def create_alert(ctx: ToolContext, args: CreateAlertIn) -> ToolResult:
    if len(set(args.channels)) > 1:
        raise ToolError("one_channel", ONE_CHANNEL)
    channel = args.channels[0] if args.channels else "email"
    kind, item_id = ctx.kind_and_id(args.source, ("chart", "dataset"))
    text = condition_text(args.condition)
    found = _resolve(ctx, args.schedule, args.timezone)
    recipients = _recipients_or_me(ctx, channel, args.recipients)
    fields = AlertFields(
        name=(args.name or f"Alert: {text}")[:120],
        type="alert",
        chart_id=item_id if kind == "chart" else None,
        dataset_id=item_id if kind == "dataset" else None,
        condition={"expression": text, "mode": "text", "rows": []},
        channel=channel,
        recipients=recipients,
        format="csv" if channel == "email" else "none",
        schedule_cron=found.cron,
        timezone=found.timezone,
    )
    clean = _validate(ctx, fields)
    check_mcp_domains(ctx, channel, clean)
    reasons = reasons_for(ctx, channel, clean)
    if reasons and not ctx.approved:
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Create the alert "{fields.name}"',
            reasons=reasons,
            details=_details(fields, clean),
        )
    return _create(ctx, fields, "alert")


def _create(ctx: ToolContext, fields: AlertFields, key: str) -> ToolResult:
    try:
        row = alerts.create(ctx.db, ctx.auth, fields, approval_status="approved" if ctx.approved else "not_needed")
    except ApiError as error:
        raise _issues(error) from None
    noun = "alert" if row.type == "alert" else "digest"
    summary = f'Created the {noun} "{row.name}"'
    change = Change("create", "schedule", row.id, row.name, summary, after=_state(row), undoable=False)
    content = {key: ctx.code("schedule", row.id), "name": row.name, "next_run_at": _next(row),
               "url": app_url(ctx, PAGE)}  # fmt: skip
    return ToolResult(content=content, changes=[change], summary=summary[:400])


# --- create_report (6) --------------------------------------------------------------------------------------------


class CreateReportIn(BaseModel):
    target: str | dict[str, Any] = Field(description="The chart (ch_...), dataset (ds_...) or board (dash_...)")
    format: Literal["csv", "pdf", "png", "none"] = Field(
        default="csv", description="csv of a chart or dataset, pdf of a board, png of a chart, or none"
    )
    schedule: str = Field(max_length=200)
    timezone: str | None = Field(default=None, max_length=64)
    channel: Literal["email", "slack", "whatsapp"] = "email"
    recipients: list[str] | None = Field(default=None, max_length=50, description="Left out: just you, by email")
    name: str = Field(max_length=120)


@tool(
    "create_report",
    group="schedules",
    description="Schedule a chart, dataset or board as a digest. Sending to anyone but you asks first.",
    input_model=CreateReportIn,
    risk="write",
    rights=(MANAGE,),
    step_label=STEP,
    needs_phase="10",
)
def create_report(ctx: ToolContext, args: CreateReportIn) -> ToolResult:
    if isinstance(args.target, dict):
        raise ToolError("not_supported", QUERY_TARGET)
    kind, item_id = ctx.kind_and_id(args.target, ("chart", "dataset", "dashboard"))
    found = _resolve(ctx, args.schedule, args.timezone)
    recipients = _recipients_or_me(ctx, args.channel, args.recipients)
    fmt = {"png": "image"}.get(args.format, args.format) if args.channel == "email" else "none"
    fields = AlertFields(
        name=args.name,
        type="report",
        chart_id=item_id if kind == "chart" else None,
        dataset_id=item_id if kind == "dataset" else None,
        dashboard_id=item_id if kind == "dashboard" else None,
        channel=args.channel,
        recipients=recipients,
        format=("pdf" if kind == "dashboard" and fmt != "none" else fmt),  # type: ignore[arg-type]
        schedule_cron=found.cron,
        timezone=found.timezone,
    )
    clean = _validate(ctx, fields)
    check_mcp_domains(ctx, args.channel, clean)
    reasons = reasons_for(ctx, args.channel, clean)
    if reasons and not ctx.approved:
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Schedule the digest "{fields.name}"',
            reasons=reasons,
            details=_details(fields, clean),
        )
    return _create(ctx, fields, "report")


# --- update_schedule (44) -----------------------------------------------------------------------------------------


class UpdateScheduleIn(BaseModel):
    schedule: str = Field(description="The alert or digest (sch_...)")
    name: str | None = Field(default=None, max_length=120)
    schedule_text: str | None = Field(default=None, max_length=200, description="A cron or a phrase")
    timezone: str | None = Field(default=None, max_length=64)
    recipients: list[str] | None = Field(default=None, max_length=50)
    condition: ConditionIn | str | None = None
    is_active: bool | None = None


@tool(
    "update_schedule",
    group="schedules",
    description="Change an alert or digest. Adding anyone but you asks first.",
    input_model=UpdateScheduleIn,
    risk="write",
    rights=(MANAGE,),
    step_label=STEP,
    needs_phase="10",
)
def update_schedule(ctx: ToolContext, args: UpdateScheduleIn) -> ToolResult:
    row = schedule_for(ctx, args.schedule)
    if not alerts.can_edit(ctx.auth, row):
        raise ToolError("forbidden", NOT_YOURS)
    changes: dict[str, Any] = {}
    if args.name is not None:
        changes["name"] = args.name
    if args.schedule_text is not None or args.timezone is not None:
        found = _resolve(ctx, args.schedule_text or row.schedule_cron, args.timezone or row.timezone)
        changes["schedule_cron"], changes["timezone"] = found.cron, found.timezone
    if args.recipients is not None:
        changes["recipients"] = [str(r) for r in args.recipients]
    if args.condition is not None:
        changes["condition"] = {"expression": condition_text(args.condition), "mode": "text", "rows": []}
    if args.is_active is not None:
        changes["active"] = args.is_active
    if not changes:
        raise ToolError("nothing_to_change", NOTHING_TO_CHANGE)
    added: list[str] = []
    if "recipients" in changes:
        new, bad = checks.parse_recipients(row.channel, changes["recipients"])
        if bad:
            raise ToolError("invalid", " ".join(checks.BAD_ENTRY[row.channel].format(entry=b) for b in bad))
        old = {r.lower() for r in row.recipients or []}
        added = [r for r in new if r.lower() not in old]
        check_mcp_domains(ctx, row.channel, new)
    reasons = reasons_for(ctx, row.channel, added)
    if reasons and not ctx.approved:
        details: list[dict[str, Any]] = [{"label": "Schedule", "value": row.name}]
        if added:
            details.append({"label": "Adds", "items": added})
        return approvals.request(
            ctx, arguments_of(args), title=f'Schedule the digest "{changes.get("name", row.name)}"', reasons=reasons,
            details=details, targets=[approvals.target(ctx.db, "alert", row.id)],
        )  # fmt: skip
    before = _state(row)
    try:
        row = alerts.update_row(ctx.db, ctx.auth, row, changes)
    except ApiError as error:
        raise _issues(error) from None
    summary = f'Changed the {"alert" if row.type == "alert" else "digest"} "{row.name}"'
    change = Change("update", "schedule", row.id, row.name, summary, before=before, after=_state(row), undoable=False)
    content = {"schedule": ctx.code("schedule", row.id), "next_run_at": _next(row)}
    return ToolResult(content=content, changes=[change], summary=summary[:400])


# --- send_schedule_now (40) ---------------------------------------------------------------------------------------


class ScheduleIn(BaseModel):
    schedule: str = Field(description="The alert or digest (sch_...)")


@tool(
    "send_schedule_now",
    group="schedules",
    description="Send a digest now (an alert checks now and sends only if it fires). Sending to anyone but you asks "
    "first.",
    input_model=ScheduleIn,
    risk="write",
    rights=(MANAGE,),
    step_label=STEP,
    needs_phase="10",
)
def send_schedule_now(ctx: ToolContext, args: ScheduleIn) -> ToolResult:
    row = schedule_for(ctx, args.schedule)
    if not alerts.can_edit(ctx.auth, row):
        raise ToolError("forbidden", NOT_YOURS)
    recipients = list(row.recipients or [])
    check_mcp_domains(ctx, row.channel, recipients)
    reasons = reasons_for(ctx, row.channel, recipients)
    if reasons and not ctx.approved:
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Send the digest "{row.name}" now',
            reasons=reasons,
            details=[{"label": "Schedule", "value": row.name}, {"label": "Recipients", "items": recipients}],
            targets=[approvals.target(ctx.db, "alert", row.id)],
        )
    if row.approval_status not in alerts.RUNNABLE_APPROVALS:
        raise ToolError("approval_pending", alerts.WAITING)
    delivery_id = runner.allocate_delivery_id(ctx.db)
    runner.run_task(
        {"alert_id": row.id, "organization_id": ctx.organization_id, "trigger": "send_now",
         "delivery_id": delivery_id, "attempt": 1, "requested_by": ctx.user_id}
    )  # fmt: skip
    ctx.db.expire_all()
    logged = ctx.db.get(AlertDelivery, delivery_id)
    if logged is None or logged.status == "failed":
        raise ToolError("send_failed", (logged.error if logged else None) or "It couldn't be sent.", outcome="error")
    if logged.status == "skipped":
        raise ToolError("skipped", f"It was skipped: {(logged.skip_reason or '').replace('_', ' ')}.")
    if logged.status == "not_fired":
        return ToolResult(content={"sent": False, "fired": False, "message": DID_NOT_FIRE})
    summary = f'Sent "{row.name}" now'
    change = Change("send", "schedule", row.id, row.name, summary, undoable=False)
    return ToolResult(
        content={"sent": True, "delivered_to": list(logged.recipients or [])}, changes=[change], summary=summary
    )


# --- delete_schedule (plan 09 row 21, Delete & restore) -------------------------------------------------------------


@tool(
    "delete_schedule",
    group="manage",
    description="Delete an alert or digest." + ASKS_FIRST,
    input_model=ScheduleIn,
    risk="asks_first",
    rights=(MANAGE,),
    surfaces=("mcp",),
    step_label=ASKING,
    needs_phase="10",
)
def delete_schedule(ctx: ToolContext, args: ScheduleIn) -> ToolResult:
    row = schedule_for(ctx, args.schedule)
    if not alerts.can_edit(ctx.auth, row):
        raise ToolError("forbidden", NOT_YOURS)
    noun = "alert" if row.type == "alert" else "digest"
    if not ctx.approved:
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Delete the {noun} "{row.name}"',
            reasons=[DELETE_REASON],
            details=[{"label": noun.capitalize(), "value": row.name},
                     {"label": "Schedule", "value": _describe(row.schedule_cron, row.timezone)}],
            targets=[approvals.target(ctx.db, "alert", row.id)],
        )  # fmt: skip
    before = _state(row)
    alert_id, name = row.id, row.name
    alerts.delete_row(ctx.db, ctx.auth, row)
    summary = f'Deleted the {noun} "{name}"'
    change = Change("delete", "schedule", alert_id, name, summary, before=before, undoable=False)
    return ToolResult(content={"deleted": True, "schedule": args.schedule}, changes=[change], summary=summary)
