"""The Integrations keys (plan 10 sections 4.11 and 5.3): phase 00 `workspace_settings` rows, secrets sealed with the
workspace data key, never sent back (`GET /workspace/settings` says only whether a secret is set).

- Email (SMTP): smtp.host, smtp.port (587), smtp.user, smtp.from, smtp.password (secret), smtp.tls (true).
  Connected when host and user are saved.
- Slack Workspace: slack.webhook_url and slack.bot_token (both secret). Connected when either is saved.
- WhatsApp Business: whatsapp.phone_number_id, whatsapp.access_token (secret), whatsapp.template_name,
  whatsapp.template_language ("en"). Connected when the phone number ID and the token are saved.

Reading them here is all a delivery needs: a change takes effect at the next delivery, with no restart.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.validation import EMAIL_RE
from app.services import workspace as ws
from app.services.workspace import SettingSpec, register_setting

SECTION = "integrations"
WRITE = "organization.manage"
READ = "organization.read"

SMTP_KEYS = ("smtp.host", "smtp.port", "smtp.user", "smtp.from", "smtp.password", "smtp.tls")
SLACK_KEYS = ("slack.webhook_url", "slack.bot_token")
WHATSAPP_KEYS = (
    "whatsapp.phone_number_id",
    "whatsapp.access_token",
    "whatsapp.template_name",
    "whatsapp.template_language",
)

SLACK_WEBHOOK_PREFIX = "https://hooks.slack.com/"

# Field checks (plan 3.11 to 3.13; texts ours except the Slack one, which the plan words).
BAD_HOST = "Enter a host name, such as smtp.yourcompany.com."
BAD_FROM = "Enter the sender address, such as reports@yourcompany.com."
BAD_WEBHOOK = "Paste the webhook URL Slack gave you. It starts with https://hooks.slack.com/."
BAD_TOKEN = "Paste the bot token Slack gave you. It starts with xoxb-."  # noqa: S105 - a message, not a secret
BAD_PHONE_ID = "The phone number ID is the long number under WhatsApp > API Setup, 10 to 20 digits."
BAD_TEMPLATE = "Use the template's name as Meta shows it: lower-case letters, digits and underscores."
BAD_LANGUAGE = "Use Meta's language code, such as en, en_US or hi."

_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
HOST_RE = re.compile(rf"^(?=.{{1,253}}$){_LABEL}(?:\.{_LABEL})*$")
PHONE_ID_RE = re.compile(r"^\d{10,20}$")
TEMPLATE_RE = re.compile(r"^[a-z0-9_]{1,512}$")
LANGUAGE_RE = re.compile(r"^[a-z]{2,3}(?:_[A-Z]{2})?$")

for spec in (
    SettingSpec("smtp.host", write_permission=WRITE, read_permission=READ, max_length=253, section=SECTION),
    SettingSpec("smtp.port", write_permission=WRITE, read_permission=READ, kind="int", default=587, minimum=1,
                maximum=65535, section=SECTION),
    SettingSpec("smtp.user", write_permission=WRITE, read_permission=READ, max_length=320, section=SECTION),
    SettingSpec("smtp.from", write_permission=WRITE, read_permission=READ, max_length=320, section=SECTION),
    SettingSpec("smtp.password", write_permission=WRITE, read_permission=READ, is_secret=True, max_length=1000,
                section=SECTION),
    SettingSpec("smtp.tls", write_permission=WRITE, read_permission=READ, kind="bool", default=True,
                section=SECTION),
    SettingSpec("slack.webhook_url", write_permission=WRITE, read_permission=READ, is_secret=True, max_length=500,
                section=SECTION),
    SettingSpec("slack.bot_token", write_permission=WRITE, read_permission=READ, is_secret=True, max_length=500,
                section=SECTION),
    SettingSpec("whatsapp.phone_number_id", write_permission=WRITE, read_permission=READ, max_length=20,
                section=SECTION),
    SettingSpec("whatsapp.access_token", write_permission=WRITE, read_permission=READ, is_secret=True,
                max_length=1000, section=SECTION),
    SettingSpec("whatsapp.template_name", write_permission=WRITE, read_permission=READ, max_length=512,
                section=SECTION),
    SettingSpec("whatsapp.template_language", write_permission=WRITE, read_permission=READ, default="en",
                max_length=15, section=SECTION),
):  # fmt: skip
    register_setting(spec)


def value_problem(key: str, text: str | None) -> str | None:
    """Checks beyond the registry's type and range for these keys (None: fine). Empty text clears a key."""
    if text is None or text == "":
        return None
    value = text.strip()
    if key == "smtp.host" and not HOST_RE.match(value):
        return BAD_HOST
    if key == "smtp.from" and not EMAIL_RE.match(_address(value)):
        return BAD_FROM
    if key == "slack.webhook_url" and not value.startswith(SLACK_WEBHOOK_PREFIX):
        return BAD_WEBHOOK
    if key == "slack.bot_token" and not value.startswith("xox"):
        return BAD_TOKEN
    if key == "whatsapp.phone_number_id" and not PHONE_ID_RE.match(value):
        return BAD_PHONE_ID
    if key == "whatsapp.template_name" and not TEMPLATE_RE.match(value):
        return BAD_TEMPLATE
    if key == "whatsapp.template_language" and not LANGUAGE_RE.match(value):
        return BAD_LANGUAGE
    return None


def _address(value: str) -> str:
    """ "Reports <reports@acme.com>" -> "reports@acme.com"."""
    match = re.search(r"<([^<>]+)>\s*$", value)
    return (match.group(1) if match else value).strip()


# --- Reading --------------------------------------------------------------------------------------------------------


def _text(db: Session, organization_id: int, key: str) -> str | None:
    value = ws.get_value(db, organization_id, key)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _secret(db: Session, organization_id: int, key: str) -> str | None:
    value = ws.read_secret_setting(db, organization_id, key)
    if value is None:
        return None
    return value.strip() or None


@dataclass(frozen=True)
class SmtpConfig:
    host: str | None
    port: int
    user: str | None
    sender: str | None  # smtp.from
    password: str | None
    tls: bool

    @property
    def connected(self) -> bool:
        return bool(self.host and self.user)

    @property
    def from_address(self) -> str:
        return self.sender or self.user or ""


@dataclass(frozen=True)
class SlackConfig:
    webhook_url: str | None
    bot_token: str | None

    @property
    def connected(self) -> bool:
        return bool(self.webhook_url or self.bot_token)


@dataclass(frozen=True)
class WhatsAppConfig:
    phone_number_id: str | None
    access_token: str | None
    template_name: str | None
    template_language: str

    @property
    def connected(self) -> bool:
        return bool(self.phone_number_id and self.access_token)


def smtp_config(db: Session, organization_id: int) -> SmtpConfig:
    port = ws.get_value(db, organization_id, "smtp.port")
    tls = ws.get_value(db, organization_id, "smtp.tls")
    return SmtpConfig(
        host=_text(db, organization_id, "smtp.host"),
        port=int(port) if port else 587,
        user=_text(db, organization_id, "smtp.user"),
        sender=_text(db, organization_id, "smtp.from"),
        password=_secret(db, organization_id, "smtp.password"),
        tls=bool(tls) if tls is not None else True,
    )


def slack_config(db: Session, organization_id: int) -> SlackConfig:
    return SlackConfig(
        webhook_url=_secret(db, organization_id, "slack.webhook_url"),
        bot_token=_secret(db, organization_id, "slack.bot_token"),
    )


def whatsapp_config(db: Session, organization_id: int) -> WhatsAppConfig:
    return WhatsAppConfig(
        phone_number_id=_text(db, organization_id, "whatsapp.phone_number_id"),
        access_token=_secret(db, organization_id, "whatsapp.access_token"),
        template_name=_text(db, organization_id, "whatsapp.template_name"),
        template_language=_text(db, organization_id, "whatsapp.template_language") or "en",
    )
