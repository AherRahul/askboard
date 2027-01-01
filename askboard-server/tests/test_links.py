"""Links by email: reset password, magic link, find workspaces (plan 7.3 items 9 and 11)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core import clock
from app.core.mail import MemoryMailer
from app.db import platform_session
from app.models import Organization, User
from app.services.accounts import add_member
from tests.conftest import Api, Org, browser, data, error, signed_in

LINK_INVALID = "This link has expired or was already used."


def _token(url: str) -> str:
    fragment = urlparse(url).fragment
    assert fragment.startswith("token=")
    return fragment.removeprefix("token=")


def _reply(response: httpx.Response) -> dict[str, Any]:
    """The reply without its request id, for "same answer either way" checks."""
    body = dict(response.json())
    body.pop("request_id", None)
    return {"status": response.status_code, **body}


def test_forgot_password_gives_the_same_reply_for_unknown_emails(root: Api, org_a: Org, mailer: MemoryMailer) -> None:
    known = root.post("/auth/password/forgot", json={"email": org_a.admin.email})
    unknown = root.post("/auth/password/forgot", json={"email": "nobody@nowhere.example"})
    assert _reply(known) == _reply(unknown) == {"status": 200, "success": True, "data": {}}
    assert len(mailer.outbox) == 1
    assert mailer.outbox[0].to == org_a.admin.email
    assert "/reset-password#token=" in mailer.outbox[0].meta["url"]


def test_reset_password_from_the_workspace_page(org_a: Org, mailer: MemoryMailer) -> None:
    signed = signed_in(org_a)
    data(browser(org_a).post("/auth/password/forgot", json={"email": org_a.admin.email}))
    url = mailer.outbox[-1].meta["url"]
    assert urlparse(url).hostname == org_a.host
    token = _token(url)

    weak = browser(org_a).post("/auth/password/reset", json={"token": token, "password": "weak"})
    assert "password" in error(weak)["details"]["fields"]
    assert data(browser(org_a).post("/auth/password/reset", json={"token": token, "password": "Another-Pass-77"})) == {}

    assert signed.get("/me").status_code == 401  # every device signed out
    assert browser(org_a).login(org_a.admin.email, "Another-Pass-77").status_code == 200
    reused = browser(org_a).post("/auth/password/reset", json={"token": token, "password": "Yet-Another-88"})
    assert reused.status_code == 400
    assert error(reused)["message"] == LINK_INVALID


def test_reset_link_lasts_an_hour(root: Api, org_a: Org, mailer: MemoryMailer) -> None:
    clock.freeze(clock.now())
    data(root.post("/auth/password/forgot", json={"email": org_a.admin.email}))
    token = _token(mailer.outbox[-1].meta["url"])
    clock.advance(timedelta(minutes=61))
    response = root.post("/auth/password/reset", json={"token": token, "password": "Another-Pass-77"})
    assert response.status_code == 400 and error(response)["code"] == "invalid_code"


def test_reset_clears_the_lockout(org_a: Org, mailer: MemoryMailer) -> None:
    api = browser(org_a)
    for _ in range(5):
        api.login(org_a.admin.email, "Not-The-Password-1")
    assert api.login(org_a.admin.email).status_code == 429
    data(api.post("/auth/password/forgot", json={"email": org_a.admin.email}))
    data(
        api.post(
            "/auth/password/reset", json={"token": _token(mailer.outbox[-1].meta["url"]), "password": "Another-Pass-77"}
        )
    )
    assert api.login(org_a.admin.email, "Another-Pass-77").status_code == 200


def test_forgot_password_is_rate_limited_per_email(root: Api, org_a: Org) -> None:
    codes = [root.post("/auth/password/forgot", json={"email": org_a.admin.email}).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]
    assert error(root.post("/auth/password/forgot", json={"email": org_a.admin.email}))["code"] == "rate_limited"


def test_magic_link_on_a_workspace_address(org_a: Org, mailer: MemoryMailer) -> None:
    data(browser(org_a).post("/auth/magic-link", json={"email": org_a.member.email}))
    url = mailer.outbox[-1].meta["url"]
    assert urlparse(url).hostname == org_a.host and "/magic-link#token=" in url
    token = _token(url)

    # It works only on the address it was sent for.
    assert Api("app.localhost").post("/auth/magic-link/redeem", json={"token": token}).status_code == 400

    # The failed try above used the token up, so ask again.
    data(browser(org_a).post("/auth/magic-link", json={"email": org_a.member.email}))
    api = browser(org_a)
    reply = data(api.post("/auth/magic-link/redeem", json={"token": _token(mailer.outbox[-1].meta["url"])}))
    assert reply["user"]["email"] == org_a.member.email
    assert reply["organization"]["slug"] == org_a.slug
    assert api.get("/me").status_code == 200


def test_magic_link_for_a_workspace_you_are_not_in_sends_nothing(org_a: Org, org_b: Org, mailer: MemoryMailer) -> None:
    outside = browser(org_a).post("/auth/magic-link", json={"email": org_b.admin.email})
    unknown = browser(org_a).post("/auth/magic-link", json={"email": "nobody@nowhere.example"})
    assert _reply(outside) == _reply(unknown) == {"status": 200, "success": True, "data": {}}
    assert mailer.outbox == []


def test_magic_link_verifies_the_email(root: Api, mailer: MemoryMailer) -> None:
    with platform_session() as db:
        from app.services.accounts import create_workspace

        create_workspace(
            db, organization_name="Fresh Co", slug="fresh-co", email="new@fresh.example", password="Correct-Horse-9",
            first_name="New", last_name="Person", mobile_number=None,
        )  # fmt: skip
        db.commit()
    data(root.post("/auth/magic-link", json={"email": "new@fresh.example"}))
    reply = data(root.post("/auth/magic-link/redeem", json={"token": _token(mailer.outbox[-1].meta["url"])}))
    assert reply["user"]["is_email_verified"] is True
    assert reply["organization"]["slug"] == "fresh-co"


def test_find_workspaces(root: Api, org_a: Org, org_b: Org, mailer: MemoryMailer) -> None:
    with platform_session() as db:
        user = db.get(User, org_a.admin.id)
        organization = db.get(Organization, org_b.id)
        assert user is not None and organization is not None
        add_member(db, organization, user, "member")
        db.commit()
    known = root.post("/auth/find-workspaces", json={"email": org_a.admin.email})
    unknown = root.post("/auth/find-workspaces", json={"email": "nobody@nowhere.example"})
    assert _reply(known) == _reply(unknown)
    assert len(mailer.outbox) == 1
    urls = mailer.outbox[0].meta["urls"]
    assert f"http://{org_a.host}:5173/login" in urls and f"http://{org_b.host}:5173/login" in urls


def test_email_endpoints_check_the_address(root: Api) -> None:
    for path in ("/auth/password/forgot", "/auth/magic-link", "/auth/find-workspaces"):
        response = root.post(path, json={"email": "not-an-email"})
        assert response.status_code == 400
        assert error(response)["details"]["fields"] == {"email": "Enter a valid email address."}
