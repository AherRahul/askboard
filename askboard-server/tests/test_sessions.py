"""Sessions: refresh rotation, expiry, one device, handoff, logout, CSRF (plan 7.3 items 6 to 8)."""

from __future__ import annotations

from datetime import timedelta
from urllib.parse import parse_qs, urlparse

from app.core import clock
from app.services.sessions import REFRESH_PATH, SESSION_ENDED, SIGNED_IN_ELSEWHERE
from tests.conftest import PASSWORD, Api, Org, browser, data, error, signed_in


def _with_refresh(host: str, token: str) -> Api:
    """A browser holding only this refresh token."""
    api = Api(host)
    api.client.cookies.set("dv_refresh", token, domain=host, path=REFRESH_PATH)
    return api


def test_refresh_rotates_the_token_and_returns_me(org_a: Org) -> None:
    api = signed_in(org_a)
    first = api.cookie("dv_refresh")
    reply = data(api.post("/auth/refresh"))
    assert reply["me"]["user"]["email"] == org_a.admin.email
    assert reply["me"]["organization"]["slug"] == org_a.slug
    assert reply["csrf_token"]
    assert api.cookie("dv_refresh") not in (None, first)


def test_two_tabs_refreshing_together_are_fine(org_a: Org) -> None:
    clock.freeze(clock.now())
    api = signed_in(org_a)
    old = api.cookie("dv_refresh")
    assert old is not None
    data(api.post("/auth/refresh"))
    clock.advance(timedelta(seconds=10))
    assert _with_refresh(org_a.host, old).post("/auth/refresh").status_code == 200


def test_a_replaced_token_coming_back_later_ends_the_sign_in(org_a: Org) -> None:
    clock.freeze(clock.now())
    api = signed_in(org_a)
    old = api.cookie("dv_refresh")
    assert old is not None
    data(api.post("/auth/refresh"))
    clock.advance(timedelta(seconds=31))
    stolen = _with_refresh(org_a.host, old).post("/auth/refresh")
    assert stolen.status_code == 401
    assert error(stolen)["code"] == "invalid_refresh_token"
    # The real owner is signed out too.
    assert api.post("/auth/refresh").status_code == 401
    assert api.get("/me").status_code == 401


def test_access_cookie_lasts_fifteen_minutes(org_a: Org) -> None:
    clock.freeze(clock.now())
    api = signed_in(org_a)
    clock.advance(timedelta(minutes=14))
    assert api.get("/me").status_code == 200
    clock.advance(timedelta(minutes=2))
    expired = api.get("/me")
    assert expired.status_code == 401 and error(expired)["code"] == "not_authenticated"
    data(api.post("/auth/refresh"))
    assert api.get("/me").status_code == 200


def test_idle_expiry(org_a: Org) -> None:
    clock.freeze(clock.now())
    api = signed_in(org_a)
    clock.advance(timedelta(hours=12, seconds=1))
    response = api.post("/auth/refresh")
    assert response.status_code == 401
    assert error(response)["message"] == SESSION_ENDED


def test_absolute_expiry_even_when_active(org_a: Org) -> None:
    clock.freeze(clock.now())
    api = signed_in(org_a)
    for _ in range(2):
        clock.advance(timedelta(hours=11))
        assert api.post("/auth/refresh").status_code == 200
    clock.advance(timedelta(hours=2, seconds=1))  # 24 h after sign-in
    assert api.post("/auth/refresh").status_code == 401


def test_remember_me_lasts_longer(org_a: Org) -> None:
    clock.freeze(clock.now())
    api = browser(org_a)
    data(api.login(org_a.admin.email, PASSWORD, remember=True))
    clock.advance(timedelta(days=3))
    assert api.post("/auth/refresh").status_code == 200
    clock.advance(timedelta(days=7, seconds=1))
    assert api.post("/auth/refresh").status_code == 401


def test_signing_in_elsewhere_signs_out_the_first_device(org_a: Org) -> None:
    first = signed_in(org_a)
    signed_in(org_a)  # same person, another browser
    me = first.get("/me")
    assert me.status_code == 401
    assert error(me)["code"] == "session_revoked"
    assert error(me)["message"] == SIGNED_IN_ELSEWHERE
    refresh = first.post("/auth/refresh")
    assert error(refresh)["code"] == "session_revoked"


def test_other_people_are_not_signed_out(org_a: Org) -> None:
    admin = signed_in(org_a, "admin")
    signed_in(org_a, "member")
    assert admin.get("/me").status_code == 200


def test_logout(org_a: Org) -> None:
    api = signed_in(org_a)
    refresh_token = api.cookie("dv_refresh")
    assert refresh_token is not None
    response = api.post("/auth/logout")
    assert data(response) == {}
    assert api.cookie("dv_access") is None and api.cookie("dv_refresh") is None
    assert _with_refresh(org_a.host, refresh_token).post("/auth/refresh").status_code == 401


def test_logout_needs_the_csrf_header_while_signed_in(org_a: Org) -> None:
    api = signed_in(org_a)
    response = api.post("/auth/logout", headers={"X-CSRF-Token": "forged"})
    assert response.status_code == 403
    assert api.get("/me").status_code == 200


def test_csrf_on_unsafe_methods(org_a: Org) -> None:
    api = signed_in(org_a)
    missing = api.client.patch("/api/v2/me", json={"first_name": "X"})
    assert missing.status_code == 403
    assert error(missing) | {"request_id": None} == {
        "code": "csrf_failed", "message": "Your session needs refreshing. Reload the page.", "details": {},
        "request_id": None,
    }  # fmt: skip
    wrong = api.patch("/me", json={"first_name": "X"}, headers={"X-CSRF-Token": "x" * 43})
    assert wrong.status_code == 403
    assert api.patch("/me", json={"first_name": "X"}).status_code == 200
    assert api.client.get("/api/v2/me").status_code == 200  # reads need no header


def test_pre_session_posts_need_our_origin(org_a: Org) -> None:
    api = browser(org_a)
    for origin in ("https://evil.example", None):
        headers = {"Origin": origin} if origin else {}
        if origin is None:
            api.client.headers.pop("Origin", None)
        response = api.post("/auth/login", json={"email": org_a.admin.email, "password": PASSWORD}, headers=headers)
        assert response.status_code == 403
        assert error(response)["code"] == "csrf_failed"


def test_password_change(org_a: Org) -> None:
    api = signed_in(org_a)
    wrong = api.post("/me/password", json={"current_password": "nope", "new_password": "Brand-New-Pass-1"})
    assert wrong.status_code == 400
    assert error(wrong)["details"]["fields"] == {"current_password": "That isn't your current password."}
    weak = api.post("/me/password", json={"current_password": PASSWORD, "new_password": "weak"})
    assert "new_password" in error(weak)["details"]["fields"]
    assert data(api.post("/me/password", json={"current_password": PASSWORD, "new_password": "Brand-New-Pass-1"})) == {}
    assert api.get("/me").status_code == 200  # this device stays signed in
    assert browser(org_a).login(org_a.admin.email).status_code == 401
    assert browser(org_a).login(org_a.admin.email, "Brand-New-Pass-1").status_code == 200


# --- Handoff from the root address to the workspace address ------------------------------------


def _handoff(root: Api, org: Org, next_path: str = "/app/dashboards") -> str:
    data(root.login(org.admin.email))
    url = data(root.post("/auth/handoff", json={"next": next_path}))["url"]
    parsed = urlparse(url)
    assert parsed.hostname == org.host and parsed.path == "/continue"
    fragment = parse_qs(parsed.fragment)
    assert fragment["next"] == [next_path]
    return fragment["code"][0]


def test_handoff_continues_the_same_sign_in(root: Api, org_a: Org) -> None:
    code = _handoff(root, org_a)
    workspace = browser(org_a)
    reply = data(workspace.post("/auth/handoff/redeem", json={"code": code}))
    assert reply["organization"]["slug"] == org_a.slug
    assert workspace.get("/workspace/preferences").status_code == 200
    # Not a new sign-in: the root session is still alive.
    assert root.get("/me").status_code == 200
    # One use only.
    again = browser(org_a).post("/auth/handoff/redeem", json={"code": code})
    assert again.status_code == 400 and error(again)["code"] == "invalid_code"


def test_handoff_code_lasts_sixty_seconds(root: Api, org_a: Org) -> None:
    clock.freeze(clock.now())
    code = _handoff(root, org_a)
    clock.advance(timedelta(seconds=61))
    assert browser(org_a).post("/auth/handoff/redeem", json={"code": code}).status_code == 400


def test_handoff_only_works_on_its_own_workspace(root: Api, org_a: Org, org_b: Org) -> None:
    code = _handoff(root, org_a)
    assert browser(org_b).post("/auth/handoff/redeem", json={"code": code}).status_code == 400
    assert Api("app.localhost").post("/auth/handoff/redeem", json={"code": code}).status_code == 400


def test_handoff_only_goes_to_app_pages(root: Api, org_a: Org) -> None:
    data(root.login(org_a.admin.email))
    for bad in ("//evil.example/app", "https://evil.example", "/login", "/app\\..\\x", "/apple"):
        response = root.post("/auth/handoff", json={"next": bad})
        assert response.status_code == 400, bad
        assert "next" in error(response)["details"]["fields"]


def test_logout_ends_the_handed_off_session_too(root: Api, org_a: Org) -> None:
    code = _handoff(root, org_a)
    workspace = browser(org_a)
    data(workspace.post("/auth/handoff/redeem", json={"code": code}))
    data(workspace.post("/auth/logout"))
    assert root.get("/me").status_code == 401
