"""Validation of alerts and reports (plan 10 section 4.6), the channels list (6.1 `GET /alerts/channels`) and the
recipient rules per channel (3.5.5).

The dialog calls `POST /alerts/test` in `validate` mode on open and after each change; saves run the same checks.
Issues come back in this order:

1. `REQUIRED` name (only when blank; the dialog sends "Untitled alert"), `REQUIRED` recipients.
2. Alerts: `CONDITION_REQUIRED`, `CONDITION_INVALID`, `TOTAL_ON_DATASET`, `UNKNOWN_COLUMN`.
3. `SOURCE_REQUIRED` (alerts once there is a condition; CSV and image reports once there are recipients, so the
   empty report form shows only the recipients issue), `NO_ACCESS`, `DASHBOARD_REQUIRED`.
4. `FORMAT_NOT_SUPPORTED`, `CHANNEL_NOT_READY`, `INVALID_RECIPIENT` (one per bad entry), `TOO_MANY_RECIPIENTS`,
   `DOMAIN_NOT_ALLOWED` (phase 07 allowed domains, email only).
5. `SCHEDULE_INVALID` / `SCHEDULE_TOO_FREQUENT` from the shared schedules module.

Warnings: `RECIPIENT_EXTERNAL` (an email address that isn't a member's) and `SLACK_WEBHOOK_ONLY`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.alerts import condition as cond
from app.alerts import sources
from app.alerts.sources import SourceRef
from app.api.deps import Auth
from app.core.validation import EMAIL_RE
from app.governance import access, reach
from app.integrations import senders
from app.integrations.settings import slack_config, smtp_config, whatsapp_config
from app.models import Membership, User
from app.plans import service as plans
from app.schedules import service as schedules
from app.services import workspace as ws

FEATURE = "alerts.alerts"  # the "Alerts & digests" part of the access catalogue (phase 07 switches)

CHANNEL_NAMES = {"email": "Email", "slack": "Slack", "whatsapp": "WhatsApp", "chat": "Team chat"}
MAX_RECIPIENTS = {"email": 50, "slack": 20, "whatsapp": 20, "chat": 5}
RECIPIENT_FORMATS = {
    "email": "email",
    "slack": "Channel (#name or C0123) or user (U0123)",
    "whatsapp": "E.164 phone number",
    "chat": "Team chat channel",
}
CHANNEL_FORMATS = {"email": ["csv", "pdf", "image", "none"], "slack": ["none"], "whatsapp": ["none"], "chat": ["none"]}
NOT_SET_UP_RUN = {  # what a run logs when the channel isn't connected
    "email": senders.SMTP_NOT_CONFIGURED,
    "slack": senders.SLACK_NOT_SET_UP,
    "whatsapp": senders.WHATSAPP_NOT_SET_UP,
    "chat": "Team chat isn't set up",
}

# Issue texts (plan 4.6).
NAME_REQUIRED = "Give it a name."
RECIPIENTS_REQUIRED = "Add at least one recipient so the message reaches someone."
SOURCE_REQUIRED = "Choose a dataset or a chart to read."
IMAGE_NEEDS_CHART = "An image is drawn from a chart. Choose a chart, or send a CSV."
DASHBOARD_REQUIRED = "Choose which board to print."
FORMAT_NOT_SUPPORTED = "{channel} can't carry attachments; it sends a summary instead."
CHANNEL_NOT_READY = "{channel} isn't set up yet. An admin can connect it in Settings > Integrations."
BAD_EMAIL = "Invalid email address: {entry}"
BAD_SLACK = "Not a Slack channel or user: {entry}"
BAD_PHONE = "Not a phone number in international format: {entry}"
BAD_CHAT = "Not a team chat channel: {entry}"
TOO_MANY = "{channel} can send to at most {max} recipients."
DOMAIN_NOT_ALLOWED = "{address} is outside the workspace's allowed domains."
NO_ACCESS = "You can't read {name}."
GONE = "That {kind} doesn't exist any more. Choose another."
EXTERNAL = "Some recipients are outside your workspace; they get the data you can see."
WEBHOOK_ONLY = "This webhook always posts to the channel it was made for."

SLACK_RE = re.compile(r"^(?:#[a-z0-9][a-z0-9._-]{0,79}|[CGDUW][A-Z0-9]{6,20})$")
PHONE_RE = re.compile(r"^\+[1-9]\d{6,14}$")
PHONE_PUNCTUATION = re.compile(r"[\s().-]")
SPLIT_RE = re.compile(r"[,;\n]+")

READ_RIGHT = {"chart": "charts.read", "dataset": "datasets.read", "dashboard": "dashboards.read"}

# Checks that stop a delivery (a test send or a run); the others are about saving.
DELIVERY_CODES = frozenset(
    {
        "REQUIRED",
        "NO_ACCESS",
        "DASHBOARD_REQUIRED",
        "FORMAT_NOT_SUPPORTED",
        "CHANNEL_NOT_READY",
        "INVALID_RECIPIENT",
        "TOO_MANY_RECIPIENTS",
        "DOMAIN_NOT_ALLOWED",
    }
)


# --- What is being checked ------------------------------------------------------------------------------------------


@dataclass
class Draft:
    """An alert or report as the dialog sends it, or as a saved row has it."""

    name: str = ""
    type: str = "alert"
    description: str | None = None
    dataset_id: int | None = None
    chart_id: int | None = None
    dashboard_id: int | None = None
    condition: dict[str, Any] = field(default_factory=dict)
    channel: str = "email"
    recipients: list[str] = field(default_factory=list)
    format: str = "csv"
    schedule_cron: str = "0 9 * * *"
    timezone: str = "UTC"

    @property
    def expression(self) -> str:
        return cond.text_of(self.condition)

    @property
    def is_alert(self) -> bool:
        return self.type == "alert"


def draft_of(row: Any) -> Draft:
    """The Draft of a saved `Alert` row."""
    return Draft(
        name=row.name,
        type=row.type,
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
    )


@dataclass
class Issue:
    path: str
    code: str
    message: str

    def as_json(self) -> dict[str, str]:
        return {"path": self.path, "code": self.code, "message": self.message}


@dataclass
class Validation:
    issues: list[Issue] = field(default_factory=list)
    warnings: list[Issue] = field(default_factory=list)
    channel_ready: bool = True
    source: SourceRef | None = None  # the chart or dataset rows come from
    dashboard: SourceRef | None = None
    condition: cond.Condition | None = None  # parsed, when it parses

    @property
    def valid(self) -> bool:
        return not self.issues

    def add(self, path: str, code: str, message: str) -> None:
        self.issues.append(Issue(path, code, message))

    def warn(self, path: str, code: str, message: str) -> None:
        self.warnings.append(Issue(path, code, message))

    def blocks_delivery(self) -> list[Issue]:
        return [i for i in self.issues if i.code in DELIVERY_CODES and not (i.code == "REQUIRED" and i.path == "name")]

    def as_json(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "issues": [i.as_json() for i in self.issues],
            "warnings": [w.as_json() for w in self.warnings],
            "channel_ready": self.channel_ready,
        }


# --- Channels -------------------------------------------------------------------------------------------------------


# The plan switch each channel needs (phase 12). Email always works: without `integration.smtp` it goes through the
# platform's sender instead of the workspace's own server.
PLAN_CHANNEL_FEATURES = {"slack": "integration.slack", "whatsapp": "integration.whatsapp"}


def in_plan(db: Session, organization_id: int, channel: str) -> bool:
    """The plan's `integration.*` switches (phase 12): a channel the plan leaves out is never ready."""
    feature = PLAN_CHANNEL_FEATURES.get(channel)
    return feature is None or plans.feature_enabled(db, organization_id, feature)


def plan_features_needed(draft: Draft) -> list[str]:
    """The plan features (phase 12, 4.5) an alert or report needs: reports, its channel and a PDF attachment."""
    needed = []
    if draft.type == "report":
        needed.append("service.scheduled_reports")
    if draft.channel in PLAN_CHANNEL_FEATURES:
        needed.append(PLAN_CHANNEL_FEATURES[draft.channel])
    if draft.format == "pdf":
        needed.append("service.pdf_export")
    return needed


def check_plan(db: Session, organization_id: int, draft: Draft) -> None:
    """403 `plan_feature` for the first feature the draft needs that the plan leaves out (saving, resuming, sending)."""
    for feature in plan_features_needed(draft):
        plans.check_feature(db, organization_id, feature)


def plan_blocks(db: Session, organization_id: int, draft: Draft) -> bool:
    """For runs: True when the plan leaves out something this alert or report needs (the run is skipped, the row
    stays as it is and runs again once the plan has it)."""
    return any(not plans.feature_enabled(db, organization_id, f) for f in plan_features_needed(draft))


def channel_state(db: Session, organization_id: int, channel: str) -> tuple[bool, list[str]]:
    """(configured, missing_keys) for one channel."""
    if not in_plan(db, organization_id, channel):
        return False, []
    if channel == "email":
        smtp = smtp_config(db, organization_id)
        if senders.own_smtp(db, organization_id) is not None or senders.platform_mail_ready():
            return True, []
        return False, [k for k, v in (("smtp.host", smtp.host), ("smtp.user", smtp.user)) if not v]
    if channel == "slack":
        slack = slack_config(db, organization_id)
        return (True, []) if slack.connected else (False, ["slack.bot_token"])  # the missing key
    if channel == "whatsapp":
        wa = whatsapp_config(db, organization_id)
        missing = [
            k for k, v in (("whatsapp.phone_number_id", wa.phone_number_id), ("whatsapp.access_token", wa.access_token))
            if not v
        ]  # fmt: skip
        return not missing, missing
    # Team chat (phase 13): ready while the workspace's Team Chat module is on.
    from app.chat import access as chat_access

    return (True, []) if chat_access.feature_on(db, organization_id) else (False, [])


def channels(db: Session, organization_id: int) -> list[dict[str, Any]]:
    """`GET /alerts/channels`: a list in this order."""
    out = []
    for channel in ("email", "slack", "whatsapp", "chat"):
        configured, missing = channel_state(db, organization_id, channel)
        out.append(
            {
                "channel": channel,
                "configured": configured,
                "missing_keys": missing,
                "recipient_format": RECIPIENT_FORMATS[channel],
                "max_recipients": MAX_RECIPIENTS[channel],
                "formats": CHANNEL_FORMATS[channel],
            }
        )
    return out


def chat_channels(db: Session, organization_id: int, user_id: int) -> list[dict[str, Any]]:
    """`GET /alerts/chat-channels`: the team chat channels this person can post in (phase 13 service; the first
    chat call in a workspace sets chat up, so "general" is there)."""
    from app.chat import access as chat_access
    from app.chat import service as chat_service

    if not chat_access.feature_on(db, organization_id):
        return []
    chat_service.ensure_setup(db, organization_id, user_id)
    return [
        {"id": str(c.id), "name": c.name or "", "is_private": c.is_private}
        for c in _chat_postable(db, organization_id, user_id)
    ]


def _chat_postable(db: Session, organization_id: int, user_id: int) -> list[Any]:
    from app.chat import messages as chat_messages

    return chat_messages.postable_channels(db, organization_id, user_id)


def feature_off(db: Session, organization_id: int) -> bool:
    return FEATURE in access.switched_off(db, organization_id)


# --- Recipients -----------------------------------------------------------------------------------------------------


def split_recipients(entries: list[str]) -> list[str]:
    """Entries as typed (a list, each possibly "a@x.com, b@x.com"), trimmed, empty ones and repeats dropped."""
    out: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        for part in SPLIT_RE.split(str(entry)):
            text = part.strip()
            if text and text.lower() not in seen:
                seen.add(text.lower())
                out.append(text)
    return out


def normalize_recipient(channel: str, entry: str) -> str | None:
    """The entry as we store and send it, or None when it isn't valid for the channel."""
    if channel == "email":
        return entry if EMAIL_RE.match(entry) else None
    if channel == "slack":
        return entry if SLACK_RE.match(entry) else None
    if channel == "whatsapp":
        number = PHONE_PUNCTUATION.sub("", entry)
        if number.startswith("00"):
            number = "+" + number[2:]
        return number if PHONE_RE.match(number) else None
    return entry if entry.isdigit() else None


BAD_ENTRY = {"email": BAD_EMAIL, "slack": BAD_SLACK, "whatsapp": BAD_PHONE, "chat": BAD_CHAT}


def parse_recipients(channel: str, entries: list[str]) -> tuple[list[str], list[str]]:
    """(valid recipients, normalized; bad entries as typed)."""
    good: list[str] = []
    bad: list[str] = []
    for entry in split_recipients(entries):
        found = normalize_recipient(channel, entry)
        if found is None:
            bad.append(entry)
        elif found not in good:
            good.append(found)
    return good, bad


def domain_of(address: str) -> str:
    return address.rsplit("@", 1)[-1].lower()


def allowed_domains(db: Session, organization_id: int) -> list[str]:
    found = ws.get_value(db, organization_id, "allowed_invite_domains") or []
    return [str(d).lower().lstrip("@").strip() for d in found if str(d).strip()]


def member_emails(db: Session, organization_id: int) -> set[str]:
    rows = db.scalars(
        select(func.lower(User.email))
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.organization_id == organization_id, Membership.is_active.is_(True))
        .execution_options(skip_org_scope=True)
    )
    return {str(r) for r in rows}


def outside_recipients(db: Session, organization_id: int, channel: str, recipients: list[str]) -> list[str]:
    """Email recipients who aren't members of the workspace (Slack and WhatsApp can't be told apart: none)."""
    if channel != "email":
        return []
    members = member_emails(db, organization_id)
    return [r for r in recipients if r.lower() not in members]


# --- Sources --------------------------------------------------------------------------------------------------------


def can_read(db: Session, auth: Auth, ref: SourceRef) -> bool:
    """The person holds the kind's read right and reaches the item (phase 07 role scopes)."""
    if not ref.exists or not auth.can(READ_RIGHT[ref.kind]):
        return False
    return reach.reaches(db, auth, ref.kind, ref.id, ref.created_by, READ_RIGHT[ref.kind])


# --- The checks -----------------------------------------------------------------------------------------------------


def validate(db: Session, auth: Auth, draft: Draft) -> Validation:
    """Every issue and warning of a draft, read as `auth` (the person in the dialog, or the owner at a run)."""
    found = Validation()
    org_id = auth.org_id
    channel = draft.channel
    label = CHANNEL_NAMES.get(channel, channel)
    good, bad = parse_recipients(channel, draft.recipients)

    if not draft.name.strip():
        found.add("name", "REQUIRED", NAME_REQUIRED)
    if not good and not bad:
        found.add("recipients", "REQUIRED", RECIPIENTS_REQUIRED)

    # The source rows come from, and the condition on them.
    source = sources.data_source(db, draft.chart_id, draft.dataset_id)
    found.source = source
    text = draft.expression
    if draft.is_alert:
        _condition_issues(db, auth, found, text, source)

    needs_source = (draft.is_alert and bool(text)) or (
        not draft.is_alert and draft.format in ("csv", "image") and bool(good or bad)
    )
    if source is None and needs_source:
        found.add("dataset_id", "SOURCE_REQUIRED", SOURCE_REQUIRED)
    if source is not None:
        _access_issue(db, auth, found, source, "chart_id" if source.kind == "chart" else "dataset_id")
    if channel == "email" and draft.format == "image" and source is not None and source.kind != "chart":
        found.add("chart_id", "SOURCE_REQUIRED", IMAGE_NEEDS_CHART)

    if draft.format == "pdf" and channel == "email":
        if not draft.dashboard_id:
            found.add("dashboard_id", "DASHBOARD_REQUIRED", DASHBOARD_REQUIRED)
        else:
            board = sources.dashboard_ref(db, draft.dashboard_id)
            found.dashboard = board
            _access_issue(db, auth, found, board, "dashboard_id")

    # The channel and who it goes to.
    if draft.format != "none" and draft.format not in CHANNEL_FORMATS.get(channel, ["none"]):
        found.add("format", "FORMAT_NOT_SUPPORTED", FORMAT_NOT_SUPPORTED.format(channel=label))
    ready, _ = channel_state(db, org_id, channel)
    found.channel_ready = ready
    if not ready:
        found.add("channel", "CHANNEL_NOT_READY", CHANNEL_NOT_READY.format(channel=label))
    for entry in bad[:10]:
        found.add("recipients", "INVALID_RECIPIENT", BAD_ENTRY[channel].format(entry=entry))
    if len(good) + len(bad) > MAX_RECIPIENTS[channel]:
        found.add("recipients", "TOO_MANY_RECIPIENTS", TOO_MANY.format(channel=label, max=MAX_RECIPIENTS[channel]))
    if channel == "chat" and ready:
        # Phase 13: only channels the person (the owner at a run) can post in.
        postable = {str(c.id) for c in _chat_postable(db, org_id, auth.user.id)}
        for entry in good:
            if entry not in postable:
                found.add("recipients", "INVALID_RECIPIENT", BAD_CHAT.format(entry=entry))
    if channel == "email":
        allowed = allowed_domains(db, org_id)
        if allowed:
            for address in good:
                if domain_of(address) not in allowed:
                    found.add("recipients", "DOMAIN_NOT_ALLOWED", DOMAIN_NOT_ALLOWED.format(address=address))
        if outside_recipients(db, org_id, channel, good):
            found.warn("recipients", "RECIPIENT_EXTERNAL", EXTERNAL)
    if channel == "slack" and ready:
        slack = slack_config(db, org_id)
        if slack.webhook_url and not slack.bot_token:
            found.warn("recipients", "SLACK_WEBHOOK_ONLY", WEBHOOK_ONLY)

    problem = schedules.issue(draft.schedule_cron, draft.timezone)
    if problem is not None:
        found.add("schedule_cron", problem[0], problem[1])
    return found


def _condition_issues(db: Session, auth: Auth, found: Validation, text: str, source: SourceRef | None) -> None:
    if not text:
        found.add("condition", "CONDITION_REQUIRED", cond.REQUIRED)
        return
    try:
        parsed = cond.parse(text)
    except cond.ConditionError as error:
        found.add("condition", error.code, error.message)
        return
    found.condition = parsed
    if source is None or not source.exists:
        return
    if source.kind == "dataset" and parsed.has_totals:
        found.add("condition", "TOTAL_ON_DATASET", cond.TOTAL_ON_DATASET)
        return
    available = sources.available_columns(db, auth.user.id, source)
    if available:
        problem = cond.column_issue(parsed, available, source.name)
        if problem:
            found.add("condition", "UNKNOWN_COLUMN", problem)


def _access_issue(db: Session, auth: Auth, found: Validation, ref: SourceRef, path: str) -> None:
    if not ref.exists:
        found.add(path, "NO_ACCESS", GONE.format(kind=ref.kind))
    elif not can_read(db, auth, ref):
        found.add(path, "NO_ACCESS", NO_ACCESS.format(name=ref.name))


def recipients_for_delivery(draft: Draft) -> list[str]:
    return parse_recipients(draft.channel, draft.recipients)[0]
