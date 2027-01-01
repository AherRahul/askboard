"""What an alert or report sends (plan 10 section 4.9).

- **Email**: subject "{name}" (alerts "Alert: {name}"; tests start with "[Test] "), the condition and how many rows
  matched with the first 10 matching rows as a small table, a "View in Askboard" link, the phase 07
  report footer text, and the attachment for the format:
  - `csv`: the rows (an alert's matching rows; a report's whole result), cut at 10 MB with the line "The
    attachment was cut at 10 MB: it has {n} of {m} rows.";
  - `pdf`: phase 06's dashboard PDF, made through an `export_jobs` row requested by the owner (the export worker
    prints it; we wait for it);
  - `image`: the chart drawn as an SVG picture by this module (the PNG renderer the plan suggests would need a
    headless browser in the alerts worker; an SVG opens in any browser and mail app that shows images);
  - `none`: the message only.
- **Slack, WhatsApp**: a short summary (name, condition or row count, the link); attachments go by email only.
"""

from __future__ import annotations

import html
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.alerts import condition as cond
from app.alerts.sources import Rows, SourceRef
from app.config import get_settings
from app.connections import files
from app.core import clock
from app.core.envelope import ApiError
from app.db import new_session
from app.exports import csv_export, jobs, state
from app.integrations.senders import Attachment
from app.models import Dashboard, ExportJob, Organization
from app.services import workspace as ws

PRODUCT = "Askboard"
TABLE_ROWS = 10  # matching rows shown in an email
TABLE_COLUMNS = 8
CSV_LIMIT_BYTES = 10 * 1024 * 1024
CSV_CUT = "The attachment was cut at 10 MB: it has {n} of {m} rows."
PDF_WAIT_S = 180
PDF_POLL_S = 1.0
VIEW_LINK = f"View in {PRODUCT}"
PDF_FAILED = "The PDF couldn't be made: {reason}"
PDF_SLOW = f"The PDF wasn't ready within {PDF_WAIT_S // 60} minutes"


@dataclass
class Message:
    subject: str
    text: str  # the email's plain text, and what Slack and WhatsApp get when `short` is empty
    html: str
    short: str  # the summary for Slack and WhatsApp
    attachments: list[Attachment] = field(default_factory=list)


@dataclass
class Content:
    """What a run found, for the message."""

    name: str
    is_alert: bool
    test: bool = False
    expression: str = ""
    source: SourceRef | None = None
    rows: Rows | None = None
    matched: list[int] | None = None  # indexes of matching rows (alerts)
    totals: dict[str, Any] = field(default_factory=dict)
    link: str = ""
    footer: str = ""
    timezone: str = "UTC"
    note: str | None = None  # "The attachment was cut at 10 MB..."


# --- Links and words ------------------------------------------------------------------------------------------------


def link_for(db: Session, organization_id: int, path: str) -> str:
    organization = db.get(Organization, organization_id)
    slug = organization.slug if organization is not None else ""
    return f"{get_settings().workspace_url(slug)}{path}"


def footer_text(db: Session, organization_id: int) -> str:
    return str(ws.get_value(db, organization_id, "report_footer_text") or "").strip()


def rows_word(count: int) -> str:
    return f"{count:,} row" if count == 1 else f"{count:,} rows"


def subject_of(content: Content) -> str:
    base = f"Alert: {content.name}" if content.is_alert else content.name
    return f"[Test] {base}" if content.test else base


def file_stem(content: Content) -> str:
    day = clock.now().astimezone(_zone(content.timezone)).date().isoformat()
    return f"{jobs.safe_name(content.name, 'Digest')} - {day}"


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError):
        return ZoneInfo("UTC")


def _shown_rows(content: Content) -> list[dict[str, Any]]:
    if content.rows is None:
        return []
    if content.matched is not None:
        return [content.rows.rows[i] for i in content.matched if i < len(content.rows.rows)]
    return content.rows.rows


def summary_line(content: Content) -> str:
    """The one line both email and chat lead with."""
    rows = content.rows
    if content.is_alert and content.expression:
        if content.matched is not None and rows is not None and content.source is not None:
            if rows.count and content.matched:
                return (
                    f"It fired: {content.expression} ({rows_word(len(content.matched))} matched "
                    f"of {rows.count:,} in {content.source.name})."
                )
            if content.totals:
                parts = ", ".join(f"{k} is {cond.number_text(v)}" for k, v in content.totals.items())
                return f"It fired: {content.expression} ({parts})."
            return f"It fired: {content.expression}."
        return f"Fires when: {content.expression}."
    if rows is not None and content.source is not None:
        return f"{rows_word(rows.count)} from {content.source.name}."
    if content.source is not None:
        return f"{content.source.name}."
    return f"Your digest from {PRODUCT}."


# --- The table in the email -----------------------------------------------------------------------------------------


def _cell_text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return cond.number_text(value)
    return "" if value is None else str(value)


def _table(columns: list[str], rows: list[dict[str, Any]]) -> tuple[str, str]:
    """(plain text, html) of up to 10 rows and 8 columns."""
    shown_cols = columns[:TABLE_COLUMNS]
    shown = rows[:TABLE_ROWS]
    lines = [" | ".join(shown_cols)]
    for row in shown:
        lines.append(" | ".join(_cell_text(row.get(c)) for c in shown_cols))
    head = "".join(
        f'<th style="text-align:left;padding:4px 8px;border-bottom:1px solid #d0d7de">{html.escape(c)}</th>'
        for c in shown_cols
    )
    body = "".join(
        "<tr>"
        + "".join(
            f'<td style="padding:4px 8px;border-bottom:1px solid #eef1f4">{html.escape(_cell_text(r.get(c)))}</td>'
            for c in shown_cols
        )
        + "</tr>"
        for r in shown
    )
    markup = (
        '<table style="border-collapse:collapse;font-size:13px;margin:12px 0">'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
    )
    return "\n".join(lines), markup


# --- The message ----------------------------------------------------------------------------------------------------


def build(content: Content, attachments: list[Attachment] | None = None) -> Message:
    subject = subject_of(content)
    line = summary_line(content)
    text_parts = [subject, "", line]
    html_parts = [
        f'<h2 style="font-size:18px;margin:0 0 8px">{html.escape(subject)}</h2>',
        f'<p style="margin:0 0 8px">{html.escape(line)}</p>',
    ]
    shown = _shown_rows(content)
    if shown and content.rows is not None:
        text_table, html_table = _table(content.rows.columns, shown)
        heading = "First matching rows:" if content.is_alert else "First rows:"
        if len(shown) > TABLE_ROWS:
            heading = f"{heading[:-1]} ({TABLE_ROWS} of {len(shown):,}):"
        text_parts += ["", heading, text_table]
        html_parts += [f'<p style="margin:12px 0 0">{html.escape(heading)}</p>', html_table]
    if content.note:
        text_parts += ["", content.note]
        html_parts.append(f'<p style="margin:8px 0;color:#9a6700">{html.escape(content.note)}</p>')
    if content.link:
        text_parts += ["", f"{VIEW_LINK}: {content.link}"]
        html_parts.append(f'<p style="margin:16px 0"><a href="{html.escape(content.link)}">{VIEW_LINK}</a></p>')
    if content.footer:
        text_parts += ["", content.footer]
        html_parts.append(f'<p style="margin:16px 0 0;color:#57606a;font-size:12px">{html.escape(content.footer)}</p>')
    body = "\n".join(text_parts).strip() + "\n"
    page = (
        '<div style="font-family:Arial,Helvetica,sans-serif;color:#1f2328;max-width:680px">'
        + "".join(html_parts)
        + "</div>"
    )
    short = [subject, line]
    if content.link:
        short.append(content.link)
    return Message(subject=subject, text=body, html=page, short="\n".join(short), attachments=attachments or [])


# --- Attachments ----------------------------------------------------------------------------------------------------


def csv_attachment(content: Content) -> tuple[Attachment | None, str | None]:
    """The rows as CSV, cut at 10 MB (the note says so)."""
    if content.rows is None:
        return None, None
    rows = _shown_rows(content) if content.is_alert else content.rows.rows
    columns = content.rows.columns
    header = list(columns)
    kept: list[list[str]] = []
    size = len(",".join(header).encode()) + 5
    note = None
    for row in rows:
        line = [csv_export.cell(row.get(c)) for c in columns]
        size += sum(len(v.encode()) + 3 for v in line) + 2
        if size > CSV_LIMIT_BYTES:
            note = CSV_CUT.format(n=f"{len(kept):,}", m=f"{len(rows):,}")
            break
        kept.append(line)
    data = csv_export.to_bytes(csv_export.Table(header=header, rows=kept, truncated=note is not None))
    return Attachment(f"{file_stem(content)}.csv", data, "text/csv; charset=utf-8"), note


def _svg_text(value: str, limit: int = 28) -> str:
    text = value if len(value) <= limit else value[: limit - 1] + "..."
    return html.escape(text)


def image_attachment(content: Content) -> Attachment | None:
    """The chart's result drawn as bars: its first column against its first number column (up to 30 bars)."""
    rows = content.rows
    if rows is None or not rows.columns:
        return None
    numbers = [c for c in rows.columns if rows.kinds.get(c) == "number"]
    labels = [c for c in rows.columns if c not in numbers]
    if not numbers:
        return None
    measure = numbers[0]
    label = labels[0] if labels else None
    data = []
    for index, row in enumerate(rows.rows[:30]):
        value = row.get(measure)
        if isinstance(value, int | float) and not isinstance(value, bool):
            name = str(row.get(label)) if label is not None else str(index + 1)
            data.append((name, float(value)))
    width, bar_h, gap, left, top = 760, 22, 8, 200, 56
    height = top + len(data) * (bar_h + gap) + 32
    peak = max((abs(v) for _, v in data), default=1.0) or 1.0
    span = width - left - 110
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        'font-family="Arial, Helvetica, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="16" y="28" font-size="18" font-weight="bold" fill="#1f2328">{_svg_text(content.name, 60)}</text>',
        f'<text x="16" y="46" font-size="12" fill="#57606a">{_svg_text(measure, 60)}</text>',
    ]
    for index, (name, value) in enumerate(data):
        y = top + index * (bar_h + gap)
        w = max(1.0, abs(value) / peak * span)
        parts.append(
            f'<text x="{left - 8}" y="{y + 15}" font-size="12" text-anchor="end" fill="#1f2328">'
            f"{_svg_text(name)}</text>"
        )
        parts.append(f'<rect x="{left}" y="{y}" width="{w:.1f}" height="{bar_h}" rx="3" fill="#0f766e"/>')
        parts.append(
            f'<text x="{left + w + 6:.1f}" y="{y + 15}" font-size="12" fill="#57606a">{cond.number_text(value)}</text>'
        )
    parts.append("</svg>")
    return Attachment(f"{file_stem(content)}.svg", "".join(parts).encode("utf-8"), "image/svg+xml")


@dataclass
class PdfResult:
    attachment: Attachment | None
    job_id: int | None
    error: str | None


def render_pdf(db: Session, organization_id: int, owner_id: int, dashboard_id: int, name: str) -> PdfResult:
    """Phase 06's dashboard PDF as the owner: an `export_jobs` row the export worker prints; wait for the file."""
    board = db.get(Dashboard, dashboard_id)
    if board is None or board.deleted_at is not None:
        return PdfResult(None, None, PDF_FAILED.format(reason="the board was deleted"))
    saved = state.clean({})
    cover = (board.settings or {}).get("cover")
    options = {
        "paper": "a4",
        "orientation": "landscape",
        "colors": "theme",
        "cover": isinstance(cover, dict) and cover.get("enabled") is True,
        "filters_in_words": True,
        "state": saved,
        "version": board.published_version or board.version,
    }
    try:
        job = jobs.start(
            db,
            organization_id=organization_id,
            kind="pdf",
            requester=jobs.Requester(user_id=owner_id),
            dashboard_id=board.id,
            options=options,
            file_name=jobs.pdf_name(board.name, clock.now(), state.zone_of(db, saved)),
        )
    except ApiError as error:
        return PdfResult(None, None, PDF_FAILED.format(reason=error.message.rstrip(".")))
    job_id = job.id
    deadline = time.monotonic() + PDF_WAIT_S
    while time.monotonic() < deadline:
        with new_session() as poll:
            poll.info["organization_id"] = organization_id
            row = poll.get(ExportJob, job_id)
            if row is not None and row.status == "done" and row.file_path:
                data = files.path_of(row.file_path).read_bytes()
                return PdfResult(Attachment(row.file_name or f"{name}.pdf", data, "application/pdf"), job_id, None)
            if row is None or row.status == "failed":
                reason = (row.error if row is not None else None) or "the export failed"
                return PdfResult(None, job_id, PDF_FAILED.format(reason=reason.rstrip(".")))
        time.sleep(PDF_POLL_S)
    return PdfResult(None, job_id, PDF_SLOW)


def report_check_sentence(fmt: str, rows: Rows | None, dashboard: SourceRef | None, tabs: int) -> str:
    """ "It would send 4 rows." / "It would send a PDF of Sales overview (3 tabs)." (plan 4.7)."""
    if fmt == "pdf" and dashboard is not None:
        return f"It would send a PDF of {dashboard.name} ({tabs} {'tab' if tabs == 1 else 'tabs'})."
    if rows is not None and fmt in ("csv", "image"):
        return f"It would send {rows_word(rows.count)}."
    if rows is not None:
        return f"It would send a summary of {rows_word(rows.count)}, with no attachment."
    return "It would send a summary, with no attachment."


def when_text(moment: datetime, zone: str) -> str:
    return moment.astimezone(_zone(zone)).strftime("%a %d %b, %H:%M")
