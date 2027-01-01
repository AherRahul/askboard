"""Sign-in and the lockout (plan 7.3 item 5)."""

from __future__ import annotations

from sqlalchemy import update

from app.core.permissions import ALL_PERMISSIONS
from app.core.ratelimit import LOCKOUT_MESSAGE
from app.db import platform_session
from app.models import Organization, User
from app.services.accounts import add_member
from tests.conftest import Api, Org, browser, data, error


def _same_failure(response: object) -> dict[str, object]:
    body = error(response)  # type: ignore[arg-type]
    return {k: v for k, v in body.items() if k != "request_id"}


INVALID = {"code": "invalid_credentials", "message": "Invalid email or password", "details": {}}


def test_admin_signs_in_on_the_workspace_address(org_a: Org) -> None:
    api = browser(org_a)
    reply = data(api.login(org_a.admin.email.upper()))
    assert reply["organization"]["slug"] == org_a.slug
    assert reply["user"]["email"] == org_a.admin.email
    assert reply["requires_organization_selection"] is False
    assert reply["permissions"] == list(ALL_PERMISSIONS)
    assert [r["name"] for r in reply["roles"]] == ["admin"]
    assert reply["csrf_token"] and reply["session"]["idle_expires_at"].endswith("Z")
    assert api.cookie("dv_access") and api.cookie("dv_refresh") and api.cookie("dv_device")
    assert "password" not in str(reply["user"])


def test_member_has_no_permissions(org_a: Org) -> None:
    reply = data(browser(org_a).login(org_a.member.email))
    assert reply["permissions"] == []
    assert [r["name"] for r in reply["roles"]] == ["member"]


def test_wrong_password_unknown_email_and_wrong_workspace_look_the_same(org_a: Org, org_b: Org) -> None:
    wrong_password = browser(org_a).login(org_a.admin.email, "Not-The-Password-1")
    unknown = browser(org_a).login("nobody@nowhere.example")
    other_workspace = browser(org_a).login(org_b.admin.email)
    for response in (wrong_password, unknown, other_workspace):
        assert response.status_code == 401
        assert _same_failure(response) == INVALID


def test_root_sign_in_with_one_workspace(root: Api, org_a: Org) -> None:
    reply = data(root.login(org_a.admin.email))
    assert reply["organization"]["slug"] == org_a.slug
    assert reply["requires_organization_selection"] is False


def test_root_sign_in_with_several_workspaces_asks_which(root: Api, org_a: Org, org_b: Org) -> None:
    with platform_session() as db:
        user = db.get(User, org_a.admin.id)
        organization = db.get(Organization, org_b.id)
        assert user is not None and organization is not None
        add_member(db, organization, user, "member")
        db.commit()
    reply = data(root.login(org_a.admin.email))
    assert reply["organization"] is None
    assert reply["requires_organization_selection"] is True
    assert sorted(o["slug"] for o in reply["organizations"]) == sorted([org_a.slug, org_b.slug])
    # Naming the workspace on the root host picks it.
    named = data(Api("app.localhost").login(org_a.admin.email, organization_slug=org_b.slug))
    assert named["organization"]["slug"] == org_b.slug


def test_lockout_after_five_wrong_passwords_on_one_device(org_a: Org) -> None:
    api = browser(org_a)
    api.client.cookies.set("dv_device", "device-one", domain=org_a.host)
    for _ in range(5):
        assert api.login(org_a.admin.email, "Not-The-Password-1").status_code == 401
    locked = api.login(org_a.admin.email)  # even the right password
    assert locked.status_code == 429
    body = error(locked)
    assert body["code"] == "too_many_attempts" and body["message"] == LOCKOUT_MESSAGE
    assert 0 < body["details"]["retry_after"] <= 15 * 60
    assert locked.headers["Retry-After"] == str(body["details"]["retry_after"])

    # Another device is not locked out.
    other = browser(org_a)
    other.client.cookies.set("dv_device", "device-two", domain=org_a.host)
    assert other.login(org_a.admin.email).status_code == 200


def test_a_good_sign_in_resets_the_count(org_a: Org) -> None:
    api = browser(org_a)
    api.client.cookies.set("dv_device", "device-one", domain=org_a.host)
    for _ in range(4):
        api.login(org_a.admin.email, "Not-The-Password-1")
    assert api.login(org_a.admin.email).status_code == 200
    for _ in range(4):
        assert api.login(org_a.admin.email, "Not-The-Password-1").status_code == 401
    assert api.login(org_a.admin.email).status_code == 200


def test_suspended_workspace(org_a: Org) -> None:
    with platform_session() as db:
        db.execute(update(Organization).where(Organization.id == org_a.id).values(is_suspended=True))
        db.commit()
    response = browser(org_a).login(org_a.admin.email)
    assert response.status_code == 403
    assert error(response)["code"] == "workspace_suspended"


def test_missing_fields(org_a: Org) -> None:
    body = error(browser(org_a).post("/auth/login", json={}))
    assert body["details"]["fields"] == {"email": "This field is required.", "password": "This field is required."}


def test_workspace_title_for_the_sign_in_page(root: Api, org_a: Org) -> None:
    assert data(browser(org_a).get("/auth/workspace"))["name"] == "Bluebird Traders"
    assert data(root.get("/auth/workspace", params={"slug": org_a.slug}))["slug"] == org_a.slug
    missing = Api("no-such-place.localhost").get("/auth/workspace")
    assert missing.status_code == 404 and error(missing)["code"] == "workspace_not_found"
