"""Integration test calls: SMTP, Slack, WhatsApp (plan 10 sections 4.11 and 6.2).

Each test uses the values in the request, fills a secret left out with the saved one (so you can test before
saving, and test a saved card without typing the secret again), and stores nothing. They answer 200 with `ok`
true or false and the sentence to show; 400 only when there is nothing to test with. Organization Profile
manage is needed (the Integrations page edits workspace settings); 10 tests a minute per workspace.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require
from app.core import ratelimit
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, ok
from app.integrations import senders
from app.integrations import settings as keys
from app.integrations.settings import SmtpConfig
from app.plans.service import require_plan_feature
from app.services import workspace as ws

router = APIRouter(prefix="/integrations", tags=["integrations"], responses=ERROR_RESPONSES)

MANAGE = "organization.manage"
ratelimit.BUCKETS.setdefault("integration_test", (10, 60))  # per workspace

PRODUCT = "Askboard"
TOO_MANY = "That's 10 tests in the last minute. Wait a moment and try again."
SMTP_HOST_FIRST = "Enter the SMTP host first."
SMTP_SUBJECT = f"Test email from {PRODUCT}"
SMTP_TEXT = f"This is a test email from {PRODUCT}. Your SMTP settings work: alerts and digests can be sent by email."
SMTP_SENT = "Test email sent to {email}."
SLACK_TEXT = f"{PRODUCT} is connected to this channel."
SLACK_SENT = "Test message sent."
SLACK_FIRST = "Paste a webhook URL or a bot token first."
SLACK_CHANNEL_FIRST = "Enter a channel to send the test to, such as #general."
WA_ID_FIRST = "Enter the phone number ID first."
WA_TOKEN_FIRST = "Paste the access token first."  # noqa: S105 - a message, not a secret
WA_CONNECTED = "Connected. Messages will come from {display} ({name})."
WA_CONNECTED_NO_NAME = "Connected. Messages will come from {display}."


class SmtpTestIn(BaseModel):
    host: str | None = Field(default=None, max_length=253)
    port: int | None = Field(default=None, ge=1, le=65535)
    user: str | None = Field(default=None, max_length=320)
    from_: str | None = Field(default=None, alias="from", max_length=320)
    password: str | None = Field(default=None, max_length=1000, description="Left out: the saved password.")
    tls: bool | None = None


class SlackTestIn(BaseModel):
    webhook_url: str | None = Field(default=None, max_length=500, description="Left out: the saved webhook.")
    bot_token: str | None = Field(default=None, max_length=500, description="Left out: the saved token.")
    channel: str | None = Field(default=None, max_length=100, description="Where a bot token posts the test.")


class WhatsAppTestIn(BaseModel):
    phone_number_id: str | None = Field(default=None, max_length=20)
    access_token: str | None = Field(default=None, max_length=1000, description="Left out: the saved token.")


class TestOut(BaseModel):
    ok: bool
    message: str
    sent_to: str | None = None
    display_phone_number: str | None = None
    verified_name: str | None = None


def _filled(value: str | None) -> str | None:
    return value.strip() if value is not None and value.strip() else None


def _check(fields: dict[str, str | None]) -> None:
    problems = {}
    for key, value in fields.items():
        problem = keys.value_problem(key, value)
        if problem:
            problems[key] = problem
    if problems:
        raise ApiError(400, "validation_error", next(iter(problems.values())), {"fields": problems})


def _limit(auth: Auth) -> None:
    ratelimit.hit("integration_test", f"org:{auth.org_id}", TOO_MANY)


@router.post(
    "/smtp/test",
    name="integrations_smtp_test",
    response_model=Envelope[TestOut],
    dependencies=[Depends(require_plan_feature("integration.smtp"))],
)
def integrations_smtp_test(
    body: SmtpTestIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Send a test email to you through these SMTP settings."""
    host = _filled(body.host)
    if host is None:
        raise ApiError(400, "validation_error", SMTP_HOST_FIRST, {"fields": {"host": SMTP_HOST_FIRST}})
    _check({"smtp.host": host, "smtp.from": _filled(body.from_)})
    _limit(auth)
    password = body.password if body.password else ws.read_secret_setting(db, auth.org_id, "smtp.password")
    config = SmtpConfig(
        host=host,
        port=body.port or 587,
        user=_filled(body.user),
        sender=_filled(body.from_),
        password=password or None,
        tls=True if body.tls is None else body.tls,
    )
    result = senders.smtp_send(config, [auth.user.email], subject=SMTP_SUBJECT, text=SMTP_TEXT)
    if result.ok:
        return ok({"ok": True, "sent_to": auth.user.email, "message": SMTP_SENT.format(email=auth.user.email)})
    return ok({"ok": False, "sent_to": None, "message": result.error or senders.SMTP_NOT_CONFIGURED})


@router.post(
    "/slack/test",
    name="integrations_slack_test",
    response_model=Envelope[TestOut],
    dependencies=[Depends(require_plan_feature("integration.slack"))],
)
def integrations_slack_test(
    body: SlackTestIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Post a test message: with a bot token to `channel`, else to the webhook's channel."""
    saved = keys.slack_config(db, auth.org_id)
    webhook = _filled(body.webhook_url) or saved.webhook_url
    token = _filled(body.bot_token) or saved.bot_token
    channel = _filled(body.channel)
    _check({"slack.webhook_url": _filled(body.webhook_url), "slack.bot_token": _filled(body.bot_token)})
    if not webhook and not token:
        raise ApiError(400, "validation_error", SLACK_FIRST, {"fields": {"webhook_url": SLACK_FIRST}})
    if token and channel:
        _limit(auth)
        result = senders.slack_bot_post(token, [channel], SLACK_TEXT)
    elif webhook:
        _limit(auth)
        result = senders.slack_webhook_post(webhook, SLACK_TEXT)
    else:
        raise ApiError(400, "validation_error", SLACK_CHANNEL_FIRST, {"fields": {"channel": SLACK_CHANNEL_FIRST}})
    if result.ok:
        return ok({"ok": True, "message": SLACK_SENT})
    return ok({"ok": False, "message": result.error or senders.SLACK_NOT_SET_UP})


@router.post(
    "/whatsapp/test",
    name="integrations_whatsapp_test",
    response_model=Envelope[TestOut],
    dependencies=[Depends(require_plan_feature("integration.whatsapp"))],
)
def integrations_whatsapp_test(
    body: WhatsAppTestIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Sign in to Meta and read the business number; messages no one."""
    saved = keys.whatsapp_config(db, auth.org_id)
    phone_id = _filled(body.phone_number_id) or saved.phone_number_id
    token = _filled(body.access_token) or saved.access_token
    if not phone_id:
        raise ApiError(400, "validation_error", WA_ID_FIRST, {"fields": {"phone_number_id": WA_ID_FIRST}})
    _check({"whatsapp.phone_number_id": phone_id})
    if not token:
        raise ApiError(400, "validation_error", WA_TOKEN_FIRST, {"fields": {"access_token": WA_TOKEN_FIRST}})
    _limit(auth)
    found = senders.whatsapp_lookup(phone_id, token)
    if not found.ok:
        return ok({"ok": False, "message": found.message or senders.WHATSAPP_NOT_SET_UP})
    message = (
        WA_CONNECTED.format(display=found.display_phone_number, name=found.verified_name)
        if found.verified_name
        else WA_CONNECTED_NO_NAME.format(display=found.display_phone_number)
    )
    return ok(
        {
            "ok": True,
            "message": message,
            "display_phone_number": found.display_phone_number,
            "verified_name": found.verified_name,
        }
    )
