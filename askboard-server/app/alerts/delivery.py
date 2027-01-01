"""One delivery of an alert or report: read the source, check the condition, build the message, send it (plan 10
sections 4.7 to 4.9). Shared by "Send a test" (as the person in the dialog) and the runner (as the owner).

Nothing here writes the delivery log or changes the alert: the caller does, with the `Outcome`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.alerts import condition as cond
from app.alerts import messages, sources
from app.alerts.checks import NOT_SET_UP_RUN, Draft, parse_recipients
from app.alerts.messages import Content, Message
from app.alerts.sources import ReadFailed, Rows, SourceRef
from app.integrations import senders
from app.integrations.senders import Attachment, SendResult
from app.sqllab.values import json_value

ALERTS_PAGE = "/app/alerts-reports"
COULD_NOT_READ = "Couldn't read {source}: {reason}."
NOT_CHECKABLE = "Couldn't check the condition: {reason}."
MISSING = "{column} is no longer in {source}."


@dataclass
class Outcome:
    status: str  # sent, failed, not_fired
    recipients: list[str]
    rows_read: int | None = None
    matching_rows: int | None = None
    totals: dict[str, Any] | None = None
    error: str | None = None
    attachment_name: str | None = None
    attachment_bytes: int | None = None
    export_job_id: int | None = None
    missing_column: str | None = None  # the condition names a column the source no longer has
    broken_reason: str | None = None
    fired: bool | None = None  # alerts: whether the condition held
    sent_to: list[str] = field(default_factory=list)


def read_limit(draft: Draft, source: SourceRef) -> int:
    """How many rows to read: an alert reads the first 500 of a dataset; a CSV report up to the CSV cap."""
    if source.kind == "dataset":
        return cond.DATASET_ROW_CAP if draft.is_alert else sources.CSV_ROW_CAP
    return sources.CSV_ROW_CAP


def _post_to_chat(
    db: Session, organization_id: int, recipients: list[str], message: Message, poster_id: int, source: str,
    source_id: int | None,
) -> SendResult:  # fmt: skip
    """Team chat (phase 13 4.6): the summary as a message in each chosen channel, posted as `poster_id` (the owner,
    or the person sending a test); a channel they can't post in fails the delivery with the reason."""
    from app.chat import messages as chat_messages

    sent: list[str] = []
    refused: list[str] = []
    for entry in recipients:
        try:
            chat_messages.post_as(
                db, organization_id, poster_id, int(entry), message.short or message.text, source=source,
                source_id=source_id,
            )  # fmt: skip
            sent.append(entry)
        except chat_messages.CannotPost as refusal:
            refused.append(refusal.reason)
    return SendResult(False, refused[0], sent) if refused else SendResult(True, None, sent)


def deliver(
    db: Session,
    organization_id: int,
    channel: str,
    recipients: list[str],
    message: Message,
    *,
    poster_id: int | None = None,
    source: str = "alert",
    source_id: int | None = None,
) -> SendResult:
    """Send one message on one channel. Never raises. Team chat posts as `poster_id`."""
    try:
        if channel == "chat" and poster_id is not None:
            return _post_to_chat(db, organization_id, recipients, message, poster_id, source, source_id)
        if channel == "email":
            return senders.send_email(
                db,
                organization_id,
                recipients=recipients,
                subject=message.subject,
                text=message.text,
                html=message.html,
                attachments=message.attachments,
            )
        if channel == "slack":
            return senders.send_slack(db, organization_id, recipients=recipients, text=message.short)
        if channel == "whatsapp":
            return senders.send_whatsapp(db, organization_id, recipients=recipients, text=message.short)
    except Exception as error:  # a sender bug must not lose the delivery row
        return SendResult(False, f"The message couldn't be sent: {type(error).__name__}.")
    return SendResult(False, NOT_SET_UP_RUN.get(channel, "This channel isn't set up"))


def _plain_totals(totals: dict[str, Any]) -> dict[str, Any]:
    return {str(k): json_value(v) for k, v in totals.items()}


def perform(
    db: Session,
    *,
    organization_id: int,
    reader_id: int,
    draft: Draft,
    test: bool,
    alert_id: int | None = None,
) -> Outcome:
    """Read as `reader_id`, check, build and send. A test sends whatever the condition says."""
    recipients = parse_recipients(draft.channel, draft.recipients)[0]
    outcome = Outcome(status="failed", recipients=recipients)
    source = sources.data_source(db, draft.chart_id, draft.dataset_id)
    content = Content(
        name=draft.name or ("Untitled alert" if draft.is_alert else "Untitled digest"),
        is_alert=draft.is_alert,
        test=test,
        expression=draft.expression,
        source=source,
        footer=messages.footer_text(db, organization_id),
        timezone=draft.timezone,
    )
    path = source.path if source is not None and source.exists else ALERTS_PAGE
    content.link = messages.link_for(db, organization_id, path)

    # 1. Read the rows the message and the condition need.
    rows: Rows | None = None
    wants_rows = source is not None and (draft.is_alert or draft.format != "pdf")
    if wants_rows and source is not None:
        try:
            rows = sources.read(db, reader_id, source, max_rows=read_limit(draft, source))
        except ReadFailed as failure:
            outcome.error = COULD_NOT_READ.format(source=source.label, reason=failure.reason)
            return outcome
        outcome.rows_read = rows.count
        content.rows = rows

    # 2. Alerts: check the condition.
    if draft.is_alert and draft.expression and rows is not None and source is not None:
        try:
            parsed = cond.parse(draft.expression)
            evaluation = cond.evaluate(parsed, rows.columns, [[r.get(c) for c in rows.columns] for r in rows.rows])
        except cond.ConditionError as error:
            outcome.error = error.message
            return outcome
        except cond.MissingColumn as missing:
            outcome.missing_column = missing.name
            outcome.broken_reason = MISSING.format(column=missing.name, source=source.name)
            outcome.error = outcome.broken_reason
            return outcome
        except cond.NotCheckable as problem:
            outcome.error = NOT_CHECKABLE.format(reason=problem.reason)
            return outcome
        outcome.fired = evaluation.fires
        outcome.matching_rows = evaluation.matching_rows
        outcome.totals = _plain_totals(evaluation.totals)
        content.matched = evaluation.matched if parsed.row_wise else None
        content.totals = outcome.totals
        if not evaluation.fires and not test:
            outcome.status = "not_fired"
            return outcome

    # 3. The attachment (email only).
    attachments: list[Attachment] = []
    if draft.channel == "email" and draft.format != "none":
        if draft.format == "csv":
            found, note = messages.csv_attachment(content)
            content.note = note
            if found is not None:
                attachments.append(found)
        elif draft.format == "image":
            picture = messages.image_attachment(content)
            if picture is not None:
                attachments.append(picture)
        elif draft.format == "pdf" and draft.dashboard_id:
            pdf = messages.render_pdf(db, organization_id, reader_id, draft.dashboard_id, content.name)
            outcome.export_job_id = pdf.job_id
            if pdf.attachment is None:
                outcome.error = pdf.error
                return outcome
            attachments.append(pdf.attachment)
    if attachments:
        outcome.attachment_name = attachments[0].filename
        outcome.attachment_bytes = len(attachments[0].content)

    # 4. Send.
    message = messages.build(content, attachments)
    result = deliver(
        db, organization_id, draft.channel, recipients, message, poster_id=reader_id,
        source="alert" if draft.is_alert else "report", source_id=alert_id,
    )  # fmt: skip
    outcome.sent_to = result.sent_to
    if result.ok:
        outcome.status = "sent"
    else:
        outcome.error = result.error or "The message couldn't be sent."
    return outcome
