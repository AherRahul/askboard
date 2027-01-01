"""Sending email. Development sends to Mailpit (http://localhost:8025); tests keep mail in memory. A real
SMTP server is set with the DV_SMTP_* settings in .env (see app/config.py and .env.example).

A failed send is logged and never fails the request: the person can ask for the code or link again.
"""

from __future__ import annotations

import smtplib
import ssl
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Protocol

from app.config import get_settings
from app.core.logging import get_logger

log = get_logger("dataviz.mail")


@dataclass
class Mail:
    to: str
    subject: str
    text: str
    html: str
    # Machine-readable bits for tests and the dev log (never logged in production).
    meta: dict[str, str] = field(default_factory=dict)


class Mailer(Protocol):
    def send(self, mail: Mail) -> None: ...


def open_smtp(timeout: float = 10) -> smtplib.SMTP:
    """A signed-in connection to the platform's SMTP server (the DV_SMTP_* settings), for `with` blocks.

    SSL opens TLS from the first byte (port 465); STARTTLS upgrades a plain connection (port 587). Both check the
    server's certificate. Mailpit in development needs neither.
    """
    settings = get_settings()
    context = ssl.create_default_context()
    client: smtplib.SMTP
    if settings.smtp_ssl:
        client = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=timeout, context=context)
    else:
        client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=timeout)
    try:
        if settings.smtp_starttls and not settings.smtp_ssl:
            client.starttls(context=context)
        if settings.smtp_username:
            client.login(settings.smtp_username, settings.smtp_password or "")
    except BaseException:
        client.close()
        raise
    return client


class SmtpMailer:
    def send(self, mail: Mail) -> None:
        settings = get_settings()
        message = EmailMessage()
        message["From"] = settings.mail_from
        message["To"] = mail.to
        message["Subject"] = mail.subject
        message.set_content(mail.text)
        message.add_alternative(mail.html, subtype="html")
        with open_smtp() as smtp:
            smtp.send_message(message)


class MemoryMailer:
    def __init__(self) -> None:
        self.outbox: list[Mail] = []

    def send(self, mail: Mail) -> None:
        self.outbox.append(mail)


_mailer: Mailer | None = None


def get_mailer() -> Mailer:
    global _mailer
    if _mailer is None:
        _mailer = MemoryMailer() if get_settings().mail_backend == "memory" else SmtpMailer()
    return _mailer


def set_mailer(mailer: Mailer | None) -> None:
    global _mailer
    _mailer = mailer


def send_mail(mail: Mail) -> None:
    try:
        get_mailer().send(mail)
        log.info("mail.sent", to=mail.to, subject=mail.subject)
    except Exception:
        log.exception("mail.failed", to=mail.to, subject=mail.subject)
