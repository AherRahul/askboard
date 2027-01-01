"""Delivery channels (plan 10 sections 4.9, 4.11 and 4.17): email, Slack and WhatsApp, used by alerts, reports and
the workflows' output steps.

- **Email**: the workspace's own SMTP server when its card is connected (host and user saved), otherwise the
  platform mail settings from the environment (Mailpit in development; kept in memory in tests). With neither, the
  delivery fails with "SMTP is not configured". STARTTLS, or TLS from the start on port 465; 15 s.
  One message per recipient, so people don't see each other's addresses. The workspace host goes through phase
  01's private network guard first.
- **Slack**: with a bot token, `chat.postMessage` to each recipient channel or user; with only a webhook, one post
  to the channel the webhook was made for (recipients ignored). Webhooks must be on hooks.slack.com. 10 s.
- **WhatsApp**: Meta's Cloud API `POST /{phone_number_id}/messages` with the access token: the saved template with
  the text as its one variable when there is one, otherwise a plain text message (only delivered to people who
  wrote to the number in the last 24 hours). 10 s.

Nothing here raises for a delivery problem: `SendResult.ok` is False and `error` is the sentence people see.
Secrets (passwords, tokens, webhook URLs) are never logged or put in an error.
"""

from __future__ import annotations

import base64
import html as html_lib
import json
import smtplib
import socket
import ssl
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formataddr
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connections import guard
from app.core.logging import get_logger
from app.core.mail import Mail, MemoryMailer, SmtpMailer, get_mailer, open_smtp
from app.integrations.settings import (
    SLACK_WEBHOOK_PREFIX,
    SmtpConfig,
    slack_config,
    smtp_config,
    whatsapp_config,
)
from app.plans import service as plans

log = get_logger("dataviz.integrations")

SMTP_TIMEOUT_S = 15
HTTP_TIMEOUT_S = 10
SLACK_POST_URL = "https://slack.com/api/chat.postMessage"
GRAPH_URL = "https://graph.facebook.com/v21.0"
PRODUCT = "Askboard"

# The sentences people see, all in the same short style.
SMTP_NOT_CONFIGURED = "SMTP is not configured"
SLACK_NOT_SET_UP = "Slack isn't set up"
WHATSAPP_NOT_SET_UP = "WhatsApp isn't set up"
NO_RECIPIENTS = "There's no one to send this to."
BAD_WEBHOOK = "Paste the webhook URL Slack gave you. It starts with https://hooks.slack.com/."
NO_TLS = "The server doesn't offer TLS. Turn SMTP TLS off only if your server says so."


@dataclass(frozen=True)
class Attachment:
    filename: str
    content: bytes
    content_type: str


@dataclass
class SendResult:
    ok: bool
    error: str | None = None
    sent_to: list[str] = field(default_factory=list)


def _clean(recipients: Sequence[str]) -> list[str]:
    out: list[str] = []
    for item in recipients:
        text = str(item).strip()
        if text and text not in out:
            out.append(text)
    return out


def _result(sent: list[str], errors: list[str]) -> SendResult:
    return SendResult(ok=not errors and bool(sent), error=errors[0] if errors else None, sent_to=sent)


# --- Email -----------------------------------------------------------------------------------------------------------


def platform_mail_ready() -> bool:
    """The platform can send mail itself (an SMTP host in the environment, or the test mailer)."""
    settings = get_settings()
    return settings.mail_backend == "memory" or bool((settings.smtp_host or "").strip())


def _message(
    sender: str, to: str, subject: str, text: str, html: str | None, attachments: Sequence[Attachment]
) -> EmailMessage:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)
    if html:
        message.add_alternative(html, subtype="html")
    for item in attachments:
        maintype, _, subtype = item.content_type.partition("/")
        subtype = subtype.split(";", 1)[0].strip() or "octet-stream"
        message.add_attachment(item.content, maintype=maintype or "application", subtype=subtype,
                               filename=item.filename)  # fmt: skip
    return message


def _smtp_error(error: Exception, host: str, port: int) -> str:
    """The server's reply ("535 Authentication failed") or why it couldn't be reached."""
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        address, (code, reply) = next(iter(error.recipients.items()))
        return f"{code} {_text(reply)} ({address})"
    if isinstance(error, smtplib.SMTPResponseException):
        return f"{error.smtp_code} {_text(error.smtp_error)}".strip()
    if isinstance(error, smtplib.SMTPNotSupportedError):
        return NO_TLS
    if isinstance(error, ssl.SSLError):
        return f"The secure connection to {host}:{port} failed: {error.reason or error}."
    if isinstance(error, socket.timeout | TimeoutError):
        return f"Couldn't reach {host}:{port}: it didn't answer within {SMTP_TIMEOUT_S} seconds."
    if isinstance(error, smtplib.SMTPServerDisconnected):
        return f"{host}:{port} closed the connection."
    if isinstance(error, OSError):
        return f"Couldn't reach {host}:{port}: {error.strerror or error}."
    return f"Couldn't send through {host}:{port}: {error}."


def _text(value: bytes | str) -> str:
    return value.decode(errors="replace") if isinstance(value, bytes) else str(value)


def _open_smtp(host: str, port: int, *, tls: bool) -> smtplib.SMTP:
    if tls and port == 465:
        return smtplib.SMTP_SSL(host, port, timeout=SMTP_TIMEOUT_S, context=ssl.create_default_context())
    client = smtplib.SMTP(host, port, timeout=SMTP_TIMEOUT_S)
    if tls:
        client.starttls(context=ssl.create_default_context())
    return client


def smtp_send(
    config: SmtpConfig,
    recipients: Sequence[str],
    *,
    subject: str,
    text: str,
    html: str | None = None,
    attachments: Sequence[Attachment] = (),
) -> SendResult:
    """Send through one SMTP server (the workspace's, or one being tested from the SMTP dialog)."""
    to = _clean(recipients)
    host, port = config.host or "", config.port
    if not host:
        return SendResult(False, SMTP_NOT_CONFIGURED)
    if not to:
        return SendResult(False, NO_RECIPIENTS)
    try:
        guard.resolve(host, port)
    except guard.AddressRefused as refused:
        return SendResult(False, refused.message)
    sender = config.from_address
    sent: list[str] = []
    errors: list[str] = []
    try:
        with _open_smtp(host, port, tls=config.tls) as client:
            if config.user and config.password:
                client.login(config.user, config.password)
            for address in to:
                try:
                    client.send_message(_message(sender, address, subject, text, html, attachments))
                    sent.append(address)
                except smtplib.SMTPRecipientsRefused as error:
                    errors.append(f"Couldn't send to {address}: {_smtp_error(error, host, port)}")
    except (smtplib.SMTPException, OSError) as error:
        message = _smtp_error(error, host, port)
        log.info("smtp.failed", host=host, port=port, reason=message)
        return SendResult(False, message, sent)
    return _result(sent, errors)


def _platform_send(
    to: list[str], subject: str, text: str, html: str | None, attachments: Sequence[Attachment]
) -> SendResult:
    """The platform mail settings (Mailpit in development). Tests keep the mail in memory, attachments in `meta`."""
    settings = get_settings()
    mailer = get_mailer()
    body_html = html or f"<pre>{html_lib.escape(text)}</pre>"
    if isinstance(mailer, MemoryMailer) or not isinstance(mailer, SmtpMailer):
        meta = {"from": settings.mail_from, "attachments": json.dumps([a.filename for a in attachments])}
        for item in attachments:
            meta[f"attachment:{item.filename}"] = base64.b64encode(item.content).decode()
            meta[f"attachment_type:{item.filename}"] = item.content_type
        sent: list[str] = []
        errors: list[str] = []
        for address in to:
            try:
                mailer.send(Mail(to=address, subject=subject, text=text, html=body_html, meta=dict(meta)))
                sent.append(address)
            except Exception as error:  # a custom mailer's failure is the delivery's, not ours
                errors.append(f"Couldn't send to {address}: {error}")
        return _result(sent, errors)
    host, port = settings.smtp_host, settings.smtp_port
    sent, errors = [], []
    try:
        with open_smtp(timeout=SMTP_TIMEOUT_S) as client:
            for address in to:
                try:
                    client.send_message(_message(settings.mail_from, address, subject, text, html, attachments))
                    sent.append(address)
                except smtplib.SMTPRecipientsRefused as error:
                    errors.append(f"Couldn't send to {address}: {_smtp_error(error, host, port)}")
    except (smtplib.SMTPException, OSError) as error:
        message = _smtp_error(error, host, port)
        log.info("mail.platform_failed", reason=message)
        return SendResult(False, message, sent)
    return _result(sent, errors)


def send_email(
    db: Session,
    organization_id: int,
    *,
    recipients: list[str],
    subject: str,
    text: str,
    html: str | None = None,
    attachments: Sequence[Attachment] = (),
) -> SendResult:
    """One email to each recipient, through the workspace's SMTP server or the platform's."""
    to = _clean(recipients)
    if not to:
        return SendResult(False, NO_RECIPIENTS)
    config = own_smtp(db, organization_id)
    if config is not None:
        return smtp_send(config, to, subject=subject, text=text, html=html, attachments=attachments)
    if not platform_mail_ready():
        return SendResult(False, SMTP_NOT_CONFIGURED)
    return _platform_send(to, subject, text, html, attachments)


def own_smtp(db: Session, organization_id: int) -> SmtpConfig | None:
    """The workspace's own SMTP server when it is set up and its plan includes it (phase 12, `integration.smtp`).
    None means mail goes through the platform's sender; the stored settings stay for when the plan has it again."""
    config = smtp_config(db, organization_id)
    if not config.connected or not plans.feature_enabled(db, organization_id, "integration.smtp"):
        return None
    return config


def email_from(db: Session, organization_id: int) -> str:
    """The From address people will see (the workspace's SMTP From, else the platform's)."""
    config = own_smtp(db, organization_id)
    if config is not None:
        return config.from_address
    return get_settings().mail_from


# --- Slack ----------------------------------------------------------------------------------------------------------

Poster = Callable[..., httpx.Response]


def _client() -> httpx.Client:
    return httpx.Client(timeout=HTTP_TIMEOUT_S, follow_redirects=False)


def slack_webhook_post(url: str, text: str) -> SendResult:
    """One message to the channel a webhook was made for."""
    if not url.startswith(SLACK_WEBHOOK_PREFIX):
        return SendResult(False, BAD_WEBHOOK)
    try:
        with _client() as client:
            response = client.post(url, json={"text": text})
    except httpx.HTTPError as error:
        return SendResult(False, f"Couldn't reach Slack: {_http_reason(error)}.")
    if response.status_code == 200:
        return SendResult(True, None, ["the webhook's channel"])
    reason = (response.text or str(response.status_code)).strip()[:200]
    return SendResult(False, f"Slack refused the message: {reason}.")


def slack_bot_post(token: str, channels: Sequence[str], text: str) -> SendResult:
    """`chat.postMessage` to each channel (#name or C0123) or user (U0123)."""
    to = _clean(channels)
    if not to:
        return SendResult(False, NO_RECIPIENTS)
    sent: list[str] = []
    errors: list[str] = []
    try:
        with _client() as client:
            for channel in to:
                response = client.post(
                    SLACK_POST_URL,
                    headers={"Authorization": f"Bearer {token}"},
                    json={"channel": channel, "text": text, "unfurl_links": False},
                )
                body = _json(response)
                if response.status_code == 200 and body.get("ok") is True:
                    sent.append(channel)
                else:
                    reason = str(body.get("error") or response.status_code)
                    errors.append(f"Slack refused the message to {channel}: {reason}.")
    except httpx.HTTPError as error:
        return SendResult(False, f"Couldn't reach Slack: {_http_reason(error)}.", sent)
    return _result(sent, errors)


def send_slack(db: Session, organization_id: int, *, recipients: list[str], text: str) -> SendResult:
    """With a bot token, to each recipient; with only a webhook, to the webhook's channel (recipients ignored)."""
    config = slack_config(db, organization_id)
    if config.bot_token:
        return slack_bot_post(config.bot_token, recipients, text)
    if config.webhook_url:
        return slack_webhook_post(config.webhook_url, text)
    return SendResult(False, SLACK_NOT_SET_UP)


# --- WhatsApp --------------------------------------------------------------------------------------------------------


def phone_digits(number: str) -> str:
    """ "+91 98123-45678" -> "919812345678" (Meta takes the number without + or spaces)."""
    return "".join(ch for ch in number if ch.isdigit())


def _template_text(text: str) -> str:
    """A template variable can't hold new lines, tabs or more than four spaces in a row (Meta's rule)."""
    return " · ".join(part.strip() for part in text.splitlines() if part.strip())[:1000]


def whatsapp_post(
    phone_number_id: str,
    access_token: str,
    numbers: Sequence[str],
    text: str,
    *,
    template_name: str | None = None,
    template_language: str = "en",
) -> SendResult:
    to = _clean(numbers)
    if not to:
        return SendResult(False, NO_RECIPIENTS)
    url = f"{GRAPH_URL}/{phone_digits(phone_number_id)}/messages"
    sent: list[str] = []
    errors: list[str] = []
    try:
        with _client() as client:
            for number in to:
                payload: dict[str, Any] = {"messaging_product": "whatsapp", "to": phone_digits(number)}
                if template_name:
                    payload["type"] = "template"
                    payload["template"] = {
                        "name": template_name,
                        "language": {"code": template_language or "en"},
                        "components": [
                            {"type": "body", "parameters": [{"type": "text", "text": _template_text(text)}]}
                        ],
                    }
                else:
                    payload["type"] = "text"
                    payload["text"] = {"body": text[:4096], "preview_url": False}
                response = client.post(url, headers={"Authorization": f"Bearer {access_token}"}, json=payload)
                if 200 <= response.status_code < 300:
                    sent.append(number)
                else:
                    errors.append(f"Meta refused the message to {number}: {_meta_reason(response)}.")
    except httpx.HTTPError as error:
        return SendResult(False, f"Couldn't reach Meta: {_http_reason(error)}.", sent)
    return _result(sent, errors)


def send_whatsapp(db: Session, organization_id: int, *, recipients: list[str], text: str) -> SendResult:
    config = whatsapp_config(db, organization_id)
    if not config.connected:
        return SendResult(False, WHATSAPP_NOT_SET_UP)
    assert config.phone_number_id is not None and config.access_token is not None
    return whatsapp_post(
        config.phone_number_id,
        config.access_token,
        recipients,
        text,
        template_name=config.template_name,
        template_language=config.template_language,
    )


@dataclass(frozen=True)
class WhatsAppNumber:
    ok: bool
    display_phone_number: str | None = None
    verified_name: str | None = None
    message: str | None = None


def whatsapp_lookup(phone_number_id: str, access_token: str) -> WhatsAppNumber:
    """Sign in to Meta and read the business number messages come from, without messaging anyone."""
    url = f"{GRAPH_URL}/{phone_digits(phone_number_id)}"
    try:
        with _client() as client:
            response = client.get(
                url,
                params={"fields": "display_phone_number,verified_name"},
                headers={"Authorization": f"Bearer {access_token}"},
            )
    except httpx.HTTPError as error:
        return WhatsAppNumber(False, message=f"Couldn't reach Meta: {_http_reason(error)}.")
    body = _json(response)
    if response.status_code == 200 and body.get("display_phone_number"):
        return WhatsAppNumber(True, str(body["display_phone_number"]), _opt(body.get("verified_name")))
    problem = body.get("error")
    code = problem.get("code") if isinstance(problem, dict) else None
    if response.status_code in (401, 403) or code == 190:
        return WhatsAppNumber(False, message=f"Meta refused the token: {_meta_reason(response)}.")
    if response.status_code in (400, 404) and code in (100, 803, None):
        return WhatsAppNumber(False, message="No phone number with that ID in this WhatsApp account.")
    return WhatsAppNumber(False, message=f"Meta refused the request: {_meta_reason(response)}.")


# --- Small helpers ---------------------------------------------------------------------------------------------------


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        found = response.json()
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def _opt(value: Any) -> str | None:
    return str(value) if value not in (None, "") else None


def _meta_reason(response: httpx.Response) -> str:
    error = _json(response).get("error")
    if isinstance(error, dict) and error.get("message"):
        return str(error["message"]).rstrip(".")[:300]
    return f"HTTP {response.status_code}"


def _http_reason(error: httpx.HTTPError) -> str:
    if isinstance(error, httpx.TimeoutException):
        return f"no answer within {HTTP_TIMEOUT_S} seconds"
    return type(error).__name__ if not str(error) else str(error).split("\n", 1)[0][:200]


def from_header(name: str, address: str) -> str:
    return formataddr((name, address))
