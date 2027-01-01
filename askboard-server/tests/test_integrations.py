"""Integrations: the settings keys, the three test calls and the senders (plan 10 sections 4.11 and 6.2).

SMTP servers are fakes in this process; Slack and Meta are answered by respx. Nothing leaves the machine.
"""

from __future__ import annotations

import json
import smtplib
from email.message import EmailMessage
from typing import Any, ClassVar

import httpx
import pytest
import respx

from app.connections import guard
from app.db import platform_session
from app.integrations import senders
from app.integrations.senders import Attachment
from tests.conftest import Org, data, error, grant, signed_in

SLACK_POST = "https://slack.com/api/chat.postMessage"
WEBHOOK = "https://hooks.slack.com/services/T000/B000/XXXX"
GRAPH = "https://graph.facebook.com/v21.0"


class FakeSmtp:
    """Stands in for smtplib.SMTP: records what was sent, or refuses the login."""

    sent: ClassVar[list[EmailMessage]] = []
    logins: ClassVar[list[tuple[str, str]]] = []
    refuse_login = False
    opened: ClassVar[list[tuple[str, int]]] = []
    tls = 0

    def __init__(self, host: str, port: int, timeout: float = 0) -> None:
        FakeSmtp.opened.append((host, port))

    def __enter__(self) -> FakeSmtp:
        return self

    def __exit__(self, *exc: Any) -> None:
        return None

    def starttls(self, context: Any = None) -> None:
        FakeSmtp.tls += 1

    def login(self, user: str, password: str) -> None:
        if FakeSmtp.refuse_login:
            raise smtplib.SMTPAuthenticationError(535, b"Authentication failed")
        FakeSmtp.logins.append((user, password))

    def send_message(self, message: EmailMessage) -> None:
        FakeSmtp.sent.append(message)


@pytest.fixture
def smtp(monkeypatch: pytest.MonkeyPatch) -> type[FakeSmtp]:
    FakeSmtp.sent, FakeSmtp.logins, FakeSmtp.opened, FakeSmtp.refuse_login, FakeSmtp.tls = [], [], [], False, 0
    monkeypatch.setattr(senders.smtplib, "SMTP", FakeSmtp)
    monkeypatch.setattr(guard, "resolve", lambda host, port: None)
    return FakeSmtp


def put(api: Any, **values: str | None) -> list[dict[str, Any]]:
    return list(data(api.put("/workspace/settings", json=[{"key": k.replace("__", "."), "value": v}
                                                           for k, v in values.items()])))  # fmt: skip


def setting(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    return next(r for r in rows if r["key"] == key)


# --- The settings keys ----------------------------------------------------------------------------------------------


def test_the_keys_are_registered_and_secrets_never_come_back(org_a: Org) -> None:
    api = signed_in(org_a)
    rows = data(api.get("/workspace/settings"))
    keys = {r["key"] for r in rows}
    assert {
        "smtp.host", "smtp.port", "smtp.user", "smtp.from", "smtp.password", "smtp.tls", "slack.webhook_url",
        "slack.bot_token", "whatsapp.phone_number_id", "whatsapp.access_token", "whatsapp.template_name",
        "whatsapp.template_language",
    } <= keys  # fmt: skip
    assert setting(rows, "smtp.port")["value"] == "587"
    assert setting(rows, "whatsapp.template_language")["value"] == "en"
    assert setting(rows, "smtp.password") == {
        "key": "smtp.password", "value": None, "is_secret": True, "is_set": False, "is_default": True,
    }  # fmt: skip
    rows = put(api, smtp__host="smtp.bluebird.example", smtp__password="s3cret-pass", slack__bot_token="xoxb-1")
    assert setting(rows, "smtp.host")["value"] == "smtp.bluebird.example"
    assert setting(rows, "smtp.password")["value"] is None and setting(rows, "smtp.password")["is_set"] is True
    assert "s3cret-pass" not in json.dumps(data(api.get("/workspace/settings")))
    # Clearing a secret (null) makes it the default again.
    cleared = setting(put(api, smtp__password=None), "smtp.password")
    assert (cleared["is_set"], cleared["is_default"]) == (False, True)
    put(api, smtp__password="s3cret-pass")
    # The audit entry masks the secrets.
    with platform_session() as db:
        from sqlalchemy import select

        from app.models import AuditEntry

        after = db.scalars(select(AuditEntry.after).where(AuditEntry.entity_type == "workspace_settings")).all()
    assert "s3cret-pass" not in json.dumps(after) and "xoxb-1" not in json.dumps(after)


def test_members_cant_change_the_keys(org_a: Org) -> None:
    member = signed_in(org_a, "member")
    refused = member.put("/workspace/settings", json=[{"key": "smtp.host", "value": "smtp.x.example"}])
    assert refused.status_code == 403


def test_members_without_the_read_right_dont_see_the_keys(org_a: Org) -> None:
    put(signed_in(org_a), smtp__host="smtp.bluebird.example")
    member = signed_in(org_a, "member")
    keys = {r["key"] for r in data(member.get("/workspace/settings"))}
    assert not {k for k in keys if k.startswith(("smtp.", "slack.", "whatsapp."))}
    assert "allowed_invite_domains" in keys  # keys with no read right stay visible to every member
    grant(org_a, org_a.member.id, "organization.read", role_name="Settings reader")
    rows = data(member.get("/workspace/settings"))
    assert setting(rows, "smtp.host")["value"] == "smtp.bluebird.example"


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("smtp.host", "not a host!", "Enter a host name, such as smtp.yourcompany.com."),
        ("smtp.from", "reports at acme", "Enter the sender address, such as reports@yourcompany.com."),
        ("slack.webhook_url", "https://example.com/hook", "It starts with https://hooks.slack.com/."),
        ("whatsapp.phone_number_id", "12ab", "10 to 20 digits."),
        ("whatsapp.template_language", "English", "such as en, en_US or hi."),
    ],
)
def test_saving_checks_each_value(org_a: Org, key: str, value: str, message: str) -> None:
    refused = signed_in(org_a).put("/workspace/settings", json=[{"key": key, "value": value}])
    assert refused.status_code == 400
    assert message in error(refused)["details"]["fields"][key]


# --- The test calls -------------------------------------------------------------------------------------------------


def test_smtp_test_sends_to_you_with_the_saved_password(org_a: Org, smtp: type[FakeSmtp]) -> None:
    api = signed_in(org_a)
    put(api, smtp__password="saved-pass")
    request = {"host": "smtp.bluebird.example", "port": 587, "user": "reports", "from": "reports@bluebird.example",
               "tls": True}  # fmt: skip
    reply = data(api.post("/integrations/smtp/test", json=request))
    assert reply == {
        "ok": True,
        "message": "Test email sent to asha@bluebird.example.",
        "sent_to": "asha@bluebird.example",
    }
    assert smtp.opened == [("smtp.bluebird.example", 587)] and smtp.tls == 1
    assert smtp.logins == [("reports", "saved-pass")]
    [message] = smtp.sent
    assert (message["To"], message["From"]) == ("asha@bluebird.example", "reports@bluebird.example")
    assert message["Subject"] == "Test email from Askboard"
    smtp.refuse_login = True
    refused = data(api.post("/integrations/smtp/test", json={**request, "password": "wrong"}))
    assert refused["ok"] is False and refused["message"] == "535 Authentication failed"
    missing = api.post("/integrations/smtp/test", json={"port": 587})
    assert missing.status_code == 400 and error(missing)["message"] == "Enter the SMTP host first."
    # Nothing was stored by the tests.
    rows = data(api.get("/workspace/settings"))
    assert setting(rows, "smtp.host")["value"] is None


def test_slack_test_with_a_webhook_or_a_bot_token(org_a: Org) -> None:
    api = signed_in(org_a)
    with respx.mock(assert_all_called=False) as mock:
        hook = mock.post(WEBHOOK).mock(return_value=httpx.Response(200, text="ok"))
        bot = mock.post(SLACK_POST).mock(
            return_value=httpx.Response(200, json={"ok": False, "error": "not_in_channel"})
        )
        sent = data(api.post("/integrations/slack/test", json={"webhook_url": WEBHOOK}))
        assert sent == {"ok": True, "message": "Test message sent."}
        assert json.loads(hook.calls[0].request.content) == {"text": "Askboard is connected to this channel."}
        refused = data(api.post("/integrations/slack/test", json={"bot_token": "xoxb-1", "channel": "#sales"}))
        assert refused["ok"] is False
        assert refused["message"] == "Slack refused the message to #sales: not_in_channel."
        assert bot.calls[0].request.headers["Authorization"] == "Bearer xoxb-1"
    wrong = api.post("/integrations/slack/test", json={"webhook_url": "https://example.com/hook"})
    assert wrong.status_code == 400
    assert error(wrong)["message"] == "Paste the webhook URL Slack gave you. It starts with https://hooks.slack.com/."
    nothing = api.post("/integrations/slack/test", json={})
    assert error(nothing)["message"] == "Paste a webhook URL or a bot token first."


def test_whatsapp_test_reads_the_number_and_sends_nothing(org_a: Org) -> None:
    api = signed_in(org_a)
    put(api, whatsapp__access_token="EAAG-saved")
    with respx.mock(assert_all_called=True) as mock:
        lookup = mock.get(f"{GRAPH}/1234567890").mock(
            return_value=httpx.Response(200, json={"display_phone_number": "+91 98123 45678",
                                                   "verified_name": "Bluebird Traders", "id": "1234567890"})
        )  # fmt: skip
        reply = data(api.post("/integrations/whatsapp/test", json={"phone_number_id": "1234567890"}))
    assert reply == {
        "ok": True,
        "message": "Connected. Messages will come from +91 98123 45678 (Bluebird Traders).",
        "display_phone_number": "+91 98123 45678",
        "verified_name": "Bluebird Traders",
    }
    request = lookup.calls[0].request
    assert request.headers["Authorization"] == "Bearer EAAG-saved"
    assert request.url.params["fields"] == "display_phone_number,verified_name"
    with respx.mock() as mock:
        mock.get(f"{GRAPH}/1234567890").mock(
            return_value=httpx.Response(401, json={"error": {"message": "Invalid OAuth access token.", "code": 190}})
        )
        refused = data(api.post("/integrations/whatsapp/test", json={"phone_number_id": "1234567890",
                                                                       "access_token": "EAAG-bad"}))  # fmt: skip
    assert refused == {"ok": False, "message": "Meta refused the token: Invalid OAuth access token."}
    bad_id = api.post("/integrations/whatsapp/test", json={"phone_number_id": "12ab"})
    assert bad_id.status_code == 400
    assert error(bad_id)["message"] == (
        "The phone number ID is the long number under WhatsApp > API Setup, 10 to 20 digits."
    )


def test_tests_need_the_right_and_are_limited(org_a: Org, smtp: type[FakeSmtp]) -> None:
    member = signed_in(org_a, "member")
    assert member.post("/integrations/smtp/test", json={"host": "smtp.x.example"}).status_code == 403
    api = signed_in(org_a)
    for _ in range(10):
        assert api.post("/integrations/smtp/test", json={"host": "smtp.x.example"}).status_code == 200
    limited = api.post("/integrations/smtp/test", json={"host": "smtp.x.example"})
    assert limited.status_code == 429 and error(limited)["code"] == "rate_limited"


# --- The senders ----------------------------------------------------------------------------------------------------


def test_send_email_uses_the_workspace_smtp_when_connected(org_a: Org, smtp: type[FakeSmtp]) -> None:
    api = signed_in(org_a)
    put(api, smtp__host="smtp.bluebird.example", smtp__user="reports", smtp__password="pw",
        smtp__from="Reports <reports@bluebird.example>")  # fmt: skip
    with platform_session() as db:
        db.info["organization_id"] = org_a.id
        result = senders.send_email(
            db,
            org_a.id,
            recipients=["a@x.example", "b@x.example", "a@x.example"],
            subject="Weekly",
            text="Hello",
            attachments=[Attachment("rows.csv", b"a,b\r\n1,2\r\n", "text/csv")],
        )
    assert (result.ok, result.error, result.sent_to) == (True, None, ["a@x.example", "b@x.example"])
    assert [m["To"] for m in smtp.sent] == ["a@x.example", "b@x.example"]  # one message each
    parts = [p.get_filename() for p in smtp.sent[0].iter_attachments()]
    assert parts == ["rows.csv"]


def test_send_email_without_any_mail_settings(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(senders, "platform_mail_ready", lambda: False)
    with platform_session() as db:
        db.info["organization_id"] = org_a.id
        result = senders.send_email(db, org_a.id, recipients=["a@x.example"], subject="s", text="t")
        slack = senders.send_slack(db, org_a.id, recipients=["#sales"], text="t")
        whatsapp = senders.send_whatsapp(db, org_a.id, recipients=["+14155550134"], text="t")
    assert (result.ok, result.error) == (False, "SMTP is not configured")
    assert (slack.ok, slack.error) == (False, "Slack isn't set up")
    assert (whatsapp.ok, whatsapp.error) == (False, "WhatsApp isn't set up")


def test_send_slack_with_only_a_webhook_posts_once(org_a: Org) -> None:
    api = signed_in(org_a)
    put(api, slack__webhook_url=WEBHOOK)
    with respx.mock(assert_all_called=True) as mock:
        hook = mock.post(WEBHOOK).mock(return_value=httpx.Response(200, text="ok"))
        with platform_session() as db:
            db.info["organization_id"] = org_a.id
            result = senders.send_slack(db, org_a.id, recipients=["#a", "#b"], text="Revenue fell")
    assert result.ok is True and len(hook.calls) == 1
    channels = data(api.get("/alerts/channels"))
    assert channels[1]["configured"] is True
    reply = data(api.post("/alerts/test", json={"mode": "validate", "alert": {
        "name": "x", "type": "report", "channel": "slack", "format": "none", "recipients": ["#sales"],
        "schedule_cron": "0 9 * * *", "timezone": "UTC"}}))  # fmt: skip
    assert reply["warnings"] == [
        {"path": "recipients", "code": "SLACK_WEBHOOK_ONLY",
         "message": "This webhook always posts to the channel it was made for."}
    ]  # fmt: skip


def test_whatsapp_without_a_template_sends_text(org_a: Org) -> None:
    with respx.mock(assert_all_called=True) as mock:
        route = mock.post(f"{GRAPH}/1234567890/messages").mock(
            return_value=httpx.Response(400, json={"error": {"message": "Recipient phone number not in allowed list"}})
        )
        result = senders.whatsapp_post("1234567890", "EAAG", ["+14155550134"], "Line one\nLine two")
    body = json.loads(route.calls[0].request.content)
    assert body == {"messaging_product": "whatsapp", "to": "14155550134", "type": "text",
                    "text": {"body": "Line one\nLine two", "preview_url": False}}  # fmt: skip
    assert (result.ok, result.error) == (
        False,
        "Meta refused the message to +14155550134: Recipient phone number not in allowed list.",
    )
