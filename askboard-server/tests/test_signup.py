"""Sign-up and verification codes (plan 7.3 items 3 and 4)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.core import clock
from app.core.mail import MemoryMailer
from app.db import platform_session
from app.models import Membership, MembershipRole, Organization, Role, User, WorkspacePreferences
from tests.conftest import PASSWORD, Api, Org, data, error

FORM: dict[str, Any] = {
    "organization": {"name": "acme marketing 2"},
    "user": {
        "email": "Rahul@Example.com",
        "password": PASSWORD,
        "first_name": "Rahul",
        "last_name": "Aher",
        "mobile_number": "+91 98765 43210",
    },
}


def sign_up(root: Api, **changes: Any) -> Any:
    body = {"organization": dict(FORM["organization"]), "user": dict(FORM["user"])}
    for key, value in changes.items():
        part, field = key.split("__")
        body[part][field] = value
    return root.post("/auth/signup", json=body)


def last_code(mailer: MemoryMailer) -> str:
    return mailer.outbox[-1].meta["code"]


def test_sign_up_creates_everything_in_one_go(root: Api, mailer: MemoryMailer) -> None:
    preview = data(root.get("/workspaces/address", params={"name": "acme marketing 2"}))
    assert preview == {"slug": "acme-marketing-2", "url": "http://acme-marketing-2.localhost:5173", "available": True}

    response = sign_up(root)
    assert response.status_code == 201
    reply = data(response)
    assert reply["organization"]["slug"] == preview["slug"]
    assert reply["organization"]["name"] == "acme marketing 2"  # stored as typed
    assert reply["organization"]["status"] == "active"
    assert reply["user"]["email"] == "rahul@example.com"
    assert reply["user"]["mobile_number"] == "+919876543210"
    assert reply["user"]["is_email_verified"] is False
    assert reply["email_verification_required"] is True and reply["mobile_verification_required"] is False
    assert reply["verification_token"]
    assert reply["code_expires_at"].endswith("Z")
    assert "password" not in str(reply) or "password_hash" not in str(reply)

    with platform_session() as db:
        organization = db.scalar(select(Organization).where(Organization.slug == "acme-marketing-2"))
        assert organization is not None
        roles = {r.name: r for r in db.scalars(select(Role).where(Role.organization_id == organization.id))}
        assert set(roles) == {"admin", "member"}
        assert roles["admin"].is_system and roles["admin"].description == "System admin role"
        membership = db.scalar(select(Membership).where(Membership.organization_id == organization.id))
        assert membership is not None
        assigned = db.scalars(select(MembershipRole.role_id).where(MembershipRole.membership_id == membership.id))
        assert list(assigned) == [roles["admin"].id]
        prefs = db.get(WorkspacePreferences, organization.id)
        assert prefs is not None
        assert (prefs.timezone, prefs.week_start, prefs.fiscal_start, prefs.currency, prefs.locale) == (
            "UTC", 0, 1, "USD", "en-US",
        )  # fmt: skip

    assert len(mailer.outbox) == 1
    mail = mailer.outbox[0]
    assert mail.to == "rahul@example.com" and len(mail.meta["code"]) == 6
    assert "Askboard" in mail.subject and "DataViz AI" not in mail.html


def test_verify_then_sign_in(root: Api, mailer: MemoryMailer) -> None:
    reply = data(sign_up(root))
    verified = root.post(
        "/auth/signup/verify",
        json={"verification_token": reply["verification_token"], "channel": "email", "code": last_code(mailer)},
    )
    assert data(verified) == {"is_email_verified": True, "is_otp_verified": False, "done": True}
    login = data(root.login("rahul@example.com"))
    assert login["organization"]["slug"] == "acme-marketing-2"
    assert login["requires_email_verification"] is False


@pytest.mark.parametrize(
    ("changes", "field", "message"),
    [
        ({"user__first_name": "  "}, "user.first_name", "This field is required."),
        ({"user__email": "not-an-email"}, "user.email", "Enter a valid email address."),
        (
            {"user__password": "weakpassword"},
            "user.password",
            "At least 12 characters, using 3 or more of: lowercase, uppercase, digits, symbols.",
        ),
        ({"user__mobile_number": "12345"}, "user.mobile_number", "Enter a valid mobile number."),
        ({"user__mobile_number": ""}, "user.mobile_number", "This field is required."),
        ({"organization__name": "%%%"}, "organization.name", "Use at least one letter or number."),
        ({"organization__name": ""}, "organization.name", "This field is required."),
    ],
)
def test_field_errors(root: Api, changes: dict[str, str], field: str, message: str) -> None:
    response = sign_up(root, **changes)
    assert response.status_code == 400
    body = error(response)
    assert body["code"] == "validation_error"
    assert body["details"]["fields"][field] == message


def test_every_missing_field_is_reported_at_once(root: Api) -> None:
    body = error(root.post("/auth/signup", json={}))
    assert set(body["details"]["fields"]) == {
        "user.first_name", "user.last_name", "user.email", "user.mobile_number", "user.password", "organization.name",
    }  # fmt: skip


def test_taken_and_reserved_addresses(root: Api, org_a: Org) -> None:
    taken = sign_up(root, organization__name="Bluebird  Traders!")
    assert taken.status_code == 409
    assert error(taken) | {"request_id": None} == {
        "code": "slug_taken",
        "message": "That workspace name is taken. Try another.",
        "details": {},
        "request_id": None,
    }
    assert data(root.get("/workspaces/address", params={"name": "Bluebird Traders"}))["available"] is False
    assert error(sign_up(root, organization__name="Admin"))["code"] == "slug_taken"


def test_email_already_used(root: Api, org_a: Org) -> None:
    response = sign_up(root, user__email=org_a.admin.email.upper())
    assert response.status_code == 409
    assert error(response)["code"] == "email_taken"


def test_signup_closed(root: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "signup_open", False)
    monkeypatch.setattr(get_settings(), "signup_closed_message", "Invites only for now.")
    status = data(root.get("/auth/signup/status"))
    assert status["open"] is False and status["message"] == "Invites only for now."
    response = sign_up(root)
    assert response.status_code == 403
    assert error(response) | {"request_id": None} == {
        "code": "signup_closed", "message": "Invites only for now.", "details": {}, "request_id": None,
    }  # fmt: skip


def test_sign_up_needs_our_origin(root: Api) -> None:
    response = root.post("/auth/signup", json=FORM, headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert error(response)["code"] == "csrf_failed"


# --- Codes --------------------------------------------------------------------------------------


def _verify(root: Api, token: str, code: str) -> Any:
    return root.post("/auth/signup/verify", json={"verification_token": token, "channel": "email", "code": code})


def test_wrong_code(root: Api, mailer: MemoryMailer) -> None:
    token = data(sign_up(root))["verification_token"]
    wrong = "000000" if last_code(mailer) != "000000" else "111111"
    response = _verify(root, token, wrong)
    assert response.status_code == 400
    assert error(response)["message"] == "That code isn't right. Check it and try again."


def test_expired_code(root: Api, mailer: MemoryMailer) -> None:
    clock.freeze(clock.now())
    token = data(sign_up(root))["verification_token"]
    clock.advance(timedelta(minutes=10, seconds=1))
    response = _verify(root, token, last_code(mailer))
    assert response.status_code == 400
    assert error(response) | {"request_id": None} == {
        "code": "code_expired", "message": "That code has expired. Send a new one.", "details": {}, "request_id": None,
    }  # fmt: skip


def test_resend_cooldown_then_only_the_newest_code_works(root: Api, mailer: MemoryMailer) -> None:
    clock.freeze(clock.now())
    token = data(sign_up(root))["verification_token"]
    first = last_code(mailer)

    too_soon = root.post("/auth/signup/resend", json={"verification_token": token, "channel": "email"})
    assert too_soon.status_code == 429
    body = error(too_soon)
    assert body["code"] == "rate_limited"
    assert body["message"] == "Wait a moment before asking for another code."
    assert body["details"]["retry_after"] == 60

    clock.advance(timedelta(seconds=61))
    times = data(root.post("/auth/signup/resend", json={"verification_token": token, "channel": "email"}))
    assert set(times) == {"code_expires_at", "resend_available_at"}
    second = last_code(mailer)
    if first != second:  # a replaced code reads as expired, not wrong
        assert error(_verify(root, token, first))["code"] == "code_expired"
    assert data(_verify(root, token, second))["done"] is True


def test_five_wrong_tries_kill_the_code(root: Api, mailer: MemoryMailer) -> None:
    token = data(sign_up(root))["verification_token"]
    right = last_code(mailer)
    wrong = "000000" if right != "000000" else "111111"
    codes = [_verify(root, token, wrong).status_code for _ in range(5)]
    assert codes == [400, 400, 400, 400, 429]
    after = _verify(root, token, right)
    assert after.status_code == 429
    assert error(after)["code"] == "too_many_attempts"


def test_unknown_token(root: Api) -> None:
    assert error(_verify(root, "made-up-token", "123456"))["code"] == "invalid_code"


def test_user_is_not_verified_until_the_code_is_used(root: Api) -> None:
    data(sign_up(root))
    with platform_session() as db:
        user = db.scalar(select(User).where(User.email == "rahul@example.com"))
        assert user is not None and user.is_email_verified is False
