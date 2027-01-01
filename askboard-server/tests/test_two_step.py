"""Two-step sign-in, signed-in devices and the Security & access settings (plan 07 sections 4.12, 4.13, 6.3,
6.9, 6.10 and 8).

TOTP codes depend on the time, so every test that types one freezes the clock first and computes the code the
way an authenticator app would. A code is good once (replay guard), so `fresh_code` moves the clock on a step.
"""

from __future__ import annotations

import re
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
from sqlalchemy import select, update

from app.core import clock
from app.core.mail import MemoryMailer
from app.db import platform_session
from app.governance import totp, two_step
from app.models import AuditEntry, Membership, Organization, User
from app.services import sessions
from app.services.accounts import add_member
from tests.conftest import PASSWORD, Api, Org, browser, data, error, signed_in

RECOVERY_SHAPE = re.compile(r"^[a-z2-9]{4}-[a-z2-9]{4}$")


# --- Helpers -------------------------------------------------------------------------------------------------


def turn_on(api: Api) -> tuple[bytes, list[str]]:
    """Two-step on for the signed-in person (setup, then the first code); returns the key and recovery codes."""
    setup = data(api.post("/me/two-step/setup"))
    key = totp.from_base32(setup["secret"])
    reply = data(api.post("/me/two-step/enable", json={"code": totp.totp(key, clock.now())}))
    return key, reply["recovery_codes"]


def fresh_code(key: bytes) -> str:
    """The next step's code: the last one was used up, so wait a step like a person would."""
    clock.advance(timedelta(seconds=30))
    return totp.totp(key, clock.now())


def wrong_code(key: bytes) -> str:
    """Six digits that match none of the steps the server accepts right now."""
    step = totp.step_at(clock.now())
    good = {totp.hotp(key, s) for s in (step - 1, step, step + 1)}
    return next(c for c in (f"{n:06d}" for n in range(1_000_000)) if c not in good)


def challenge(api: Api, email: str, **extra: object) -> str:
    """Sign in with the password and get the challenge token instead of a session."""
    response = api.login(email, **extra)
    assert response.status_code == 401, response.text
    body = error(response)
    assert body["code"] == "two_step_required" and body["message"] == two_step.CODE_NEEDED
    return str(body["details"]["challenge_token"])


def verify(api: Api, token: str, code: str | None = None, recovery_code: str | None = None) -> httpx.Response:
    """POST /auth/two-step/verify with an app code or a recovery code."""
    return api.post(
        "/auth/two-step/verify", json={"challenge_token": token, "code": code, "recovery_code": recovery_code}
    )


def entries(org: Org, entity_type: str = "user") -> list[AuditEntry]:
    with platform_session() as db:
        return list(
            db.scalars(
                select(AuditEntry)
                .where(AuditEntry.organization_id == org.id, AuditEntry.entity_type == entity_type)
                .order_by(AuditEntry.id)
            )
        )


def actions(org: Org, entity_type: str = "user") -> list[str]:
    return [e.action for e in entries(org, entity_type)]


def put_settings(api: Api, **values: str) -> None:
    data(api.put("/workspace/settings", json=[{"key": k, "value": v} for k, v in values.items()]))


def join(org: Org, user_id: int) -> None:
    """Make an existing person a member of another workspace too."""
    with platform_session() as db:
        user = db.get(User, user_id)
        organization = db.get(Organization, org.id)
        assert user is not None and organization is not None
        add_member(db, organization, user, "member")
        db.commit()


# --- RFC 6238 and the helpers --------------------------------------------------------------------------------


def test_rfc_6238_and_4226_test_vectors() -> None:
    key = b"12345678901234567890"
    # RFC 4226 appendix D (HOTP, 6 digits).
    assert [totp.hotp(key, c) for c in range(3)] == ["755224", "287082", "359152"]
    # RFC 6238 appendix B (SHA-1, 8 digits).
    vectors = {
        59: "94287082",
        1111111109: "07081804",
        1111111111: "14050471",
        1234567890: "89005924",
        2000000000: "69279037",
        20000000000: "65353130",
    }
    for seconds, code in vectors.items():
        assert totp.totp(key, seconds, digits=8) == code, seconds


def test_secret_spellings_and_the_otpauth_address() -> None:
    secret = totp.new_secret()
    assert len(secret) == 20
    written = totp.to_base32(secret)
    assert "=" not in written
    assert totp.from_base32(totp.grouped(written)) == secret
    assert totp.from_base32(written.lower()) == secret
    uri = totp.otpauth_uri(written, "asha@bluebird.example", "Askboard")
    parsed = urlparse(uri)
    assert parsed.scheme == "otpauth" and parsed.netloc == "totp"
    assert parsed.path == "/Askboard:asha%40bluebird.example"
    query = parse_qs(parsed.query)
    assert query == {
        "secret": [written],
        "issuer": ["Askboard"],
        "algorithm": ["SHA1"],
        "digits": ["6"],
        "period": ["30"],
    }


def test_one_step_of_drift_either_way_and_no_replay() -> None:
    key = totp.new_secret()
    now = clock.now()
    step = totp.step_at(now)
    for drift in (-1, 0, 1):
        assert totp.matching_step(key, totp.hotp(key, step + drift), now) == step + drift
    assert totp.matching_step(key, totp.hotp(key, step + 2), now) is None
    assert totp.matching_step(key, totp.hotp(key, step - 2), now) is None
    # People type spaces and dashes.
    code = totp.hotp(key, step)
    assert totp.matching_step(key, f"{code[:3]} {code[3:]}", now) == step
    # A used step (and the ones before it) can't come back.
    assert totp.matching_step(key, code, now, last_used_step=step) is None
    assert totp.matching_step(key, totp.hotp(key, step + 1), now, last_used_step=step) == step + 1


def test_recovery_code_spellings() -> None:
    codes = totp.new_recovery_codes()
    assert len(codes) == 10 == len(set(codes))
    assert all(RECOVERY_SHAPE.match(c) for c in codes)
    assert totp.normalise_recovery_code("K7QM 2XVP") == "k7qm-2xvp"
    assert totp.normalise_recovery_code("k7qm2xvp") == "k7qm-2xvp"
    assert totp.normalise_recovery_code("123456") is None


# --- Setting it up (User Settings) ---------------------------------------------------------------------------


def test_setup_then_the_first_code_turns_it_on(org_a: Org) -> None:
    clock.freeze(clock.now())
    api = signed_in(org_a)
    assert data(api.get("/me/two-step")) == {
        "enabled": False,
        "enabled_at": None,
        "recovery_codes_left": 0,
        "required_by": [],
        "this_session_passed": False,
        "used_recovery_code": False,
        "locked_until": None,
    }
    setup = data(api.post("/me/two-step/setup"))
    assert setup["account"] == org_a.admin.email and setup["issuer"] == "Askboard"
    assert re.fullmatch(r"[A-Z2-7]{4}( [A-Z2-7]{4}){7}", setup["secret"])  # 20 bytes, in groups of 4
    assert setup["otpauth_uri"].startswith("otpauth://totp/Askboard:")
    key = totp.from_base32(setup["secret"])

    wrong = api.post("/me/two-step/enable", json={"code": wrong_code(key)})
    assert wrong.status_code == 400 and error(wrong)["message"] == two_step.SETUP_CODE_WRONG
    assert data(api.get("/me/two-step"))["enabled"] is False
    empty = api.post("/me/two-step/enable", json={"code": ""})
    assert error(empty)["details"]["fields"] == {"code": "This field is required."}

    reply = data(api.post("/me/two-step/enable", json={"code": totp.totp(key, clock.now())}))
    assert reply["enabled"] is True
    assert len(reply["recovery_codes"]) == 10 and all(RECOVERY_SHAPE.match(c) for c in reply["recovery_codes"])
    state = data(api.get("/me/two-step"))
    assert state["enabled"] is True and state["recovery_codes_left"] == 10
    assert state["this_session_passed"] is True  # it just typed a code
    assert api.post("/me/two-step/setup").status_code == 409  # already on
    assert "enable_two_step" in actions(org_a)
    with platform_session() as db:
        user = db.get(User, org_a.admin.id)
        assert user is not None and user.mfa_enabled_at is not None


def test_an_unfinished_setup_runs_out(org_a: Org) -> None:
    clock.freeze(clock.now())
    api = signed_in(org_a)
    key = totp.from_base32(data(api.post("/me/two-step/setup"))["secret"])
    clock.advance(timedelta(minutes=11))
    late = api.post("/me/two-step/enable", json={"code": totp.totp(key, clock.now())})
    assert late.status_code == 410 and error(late)["code"] == "setup_expired"
    # Enabling with no setup at all says the same.
    assert signed_in(org_a, "member").post("/me/two-step/enable", json={"code": "123456"}).status_code == 410


# --- Signing in ----------------------------------------------------------------------------------------------


def test_sign_in_asks_for_the_code(org_a: Org) -> None:
    clock.freeze(clock.now())
    key, _ = turn_on(signed_in(org_a))
    api = browser(org_a)
    token = challenge(api, org_a.admin.email)
    assert api.get("/me").status_code == 401  # no session yet
    assert api.cookie("dv_refresh") is None

    bad = verify(api, token, wrong_code(key))
    assert bad.status_code == 400 and error(bad)["message"] == two_step.INVALID_CODE
    reply = data(verify(api, token, fresh_code(key)))
    assert reply["organization"]["slug"] == org_a.slug
    assert data(api.get("/me"))["user"]["email"] == org_a.admin.email
    assert data(api.get("/me/two-step"))["this_session_passed"] is True
    # The challenge is used up.
    assert error(verify(api, token, fresh_code(key)))["code"] == "challenge_expired"
    login = [e for e in entries(org_a) if e.action == "login"][-1]
    assert login.after == {"method": "password", "two_step": "totp", "remember": False}


def test_a_code_signs_in_once(org_a: Org) -> None:
    clock.freeze(clock.now())
    key, _ = turn_on(signed_in(org_a))
    # The code that confirmed the setup can't sign anyone in.
    first = browser(org_a)
    used = totp.totp(key, clock.now())
    assert verify(first, challenge(first, org_a.admin.email), used).status_code == 400
    code = fresh_code(key)
    data(verify(first, challenge(first, org_a.admin.email), code))
    second = browser(org_a)
    again = verify(second, challenge(second, org_a.admin.email), code)
    assert again.status_code == 400 and error(again)["code"] == "invalid_code"


def test_a_challenge_belongs_to_its_address_and_runs_out(org_a: Org) -> None:
    clock.freeze(clock.now())
    key, _ = turn_on(signed_in(org_a))
    token = challenge(browser(org_a), org_a.admin.email)
    elsewhere = verify(Api("app.localhost"), token, fresh_code(key))
    assert elsewhere.status_code == 401 and error(elsewhere)["message"] == two_step.CHALLENGE_EXPIRED
    clock.advance(timedelta(minutes=6))
    late = verify(browser(org_a), token, totp.totp(key, clock.now()))
    assert late.status_code == 401 and error(late)["code"] == "challenge_expired"
    assert error(verify(browser(org_a), "made-up", "123456"))["code"] == "challenge_expired"


def test_recovery_codes_work_once_each(org_a: Org) -> None:
    clock.freeze(clock.now())
    _, codes = turn_on(signed_in(org_a))
    api = browser(org_a)
    typed = codes[0].replace("-", " ").upper()  # read off paper
    reply = data(verify(api, challenge(api, org_a.admin.email), recovery_code=typed))
    assert reply["recovery_codes_left"] == 9
    state = data(api.get("/me/two-step"))
    assert state["used_recovery_code"] is True and state["recovery_codes_left"] == 9
    other = browser(org_a)
    reused = verify(other, challenge(other, org_a.admin.email), recovery_code=codes[0])
    assert reused.status_code == 400 and error(reused)["code"] == "invalid_code"
    use = [e for e in entries(org_a) if e.action == "use_recovery_code"]
    assert len(use) == 1 and use[0].after == {"email": org_a.admin.email, "left": 9}


def test_new_recovery_codes_replace_the_old_ones(org_a: Org) -> None:
    clock.freeze(clock.now())
    admin = signed_in(org_a)
    key, old = turn_on(admin)
    assert admin.post("/me/two-step/recovery-codes", json={"code": wrong_code(key)}).status_code == 400
    new = data(admin.post("/me/two-step/recovery-codes", json={"code": fresh_code(key)}))["recovery_codes"]
    assert len(new) == 10 and not set(new) & set(old)
    api = browser(org_a)
    token = challenge(api, org_a.admin.email)
    assert verify(api, token, recovery_code=old[1]).status_code == 400
    assert data(verify(api, token, recovery_code=new[1]))["recovery_codes_left"] == 9
    assert "regenerate_recovery_codes" in actions(org_a)


def test_five_wrong_codes_lock_code_entry_for_fifteen_minutes(org_a: Org) -> None:
    clock.freeze(clock.now())
    key, codes = turn_on(signed_in(org_a))
    api = browser(org_a)
    token = challenge(api, org_a.admin.email)
    for _ in range(4):
        assert verify(api, token, wrong_code(key)).status_code == 400
    locked = verify(api, token, wrong_code(key))
    assert locked.status_code == 429
    body = error(locked)
    assert body["code"] == "too_many_attempts" and body["message"] == two_step.TOO_MANY
    assert locked.headers["Retry-After"] == str(body["details"]["retry_after"]) == str(15 * 60)
    # Even the right code waits...
    assert verify(api, token, fresh_code(key)).status_code == 429
    # ...but a recovery code still gets in (the message says so).
    data(verify(api, token, recovery_code=codes[0]))
    assert [e.after for e in entries(org_a) if e.action == "login_failed_lockout"] == [
        {"email": org_a.admin.email, "kind": "two_step"}
    ]
    clock.advance(timedelta(minutes=16))
    later = browser(org_a)
    data(verify(later, challenge(later, org_a.admin.email), totp.totp(key, clock.now())))


def test_five_wrong_recovery_codes_end_the_challenge(org_a: Org) -> None:
    clock.freeze(clock.now())
    _, codes = turn_on(signed_in(org_a))
    api = browser(org_a)
    token = challenge(api, org_a.admin.email)
    for _ in range(4):
        assert verify(api, token, recovery_code="aaaa-aaaa").status_code == 400
    assert error(verify(api, token, recovery_code="aaaa-aaaa"))["code"] == "challenge_expired"
    assert verify(api, token, recovery_code=codes[0]).status_code == 401


def test_a_magic_link_asks_for_the_code_too(org_a: Org, mailer: MemoryMailer) -> None:
    clock.freeze(clock.now())
    key, _ = turn_on(signed_in(org_a))
    api = browser(org_a)
    data(api.post("/auth/magic-link", json={"email": org_a.admin.email}))
    link = urlparse(mailer.outbox[-1].meta["url"]).fragment.removeprefix("token=")
    redeemed = api.post("/auth/magic-link/redeem", json={"token": link})
    assert redeemed.status_code == 401 and error(redeemed)["code"] == "two_step_required"
    token = error(redeemed)["details"]["challenge_token"]
    data(verify(api, token, fresh_code(key)))
    # The link itself is used up, so the challenge was the only way on.
    assert api.post("/auth/magic-link/redeem", json={"token": link}).status_code == 400
    assert [e for e in entries(org_a) if e.action == "login"][-1].after["method"] == "magic_link"


def test_the_handoff_does_not_ask_twice(root: Api, org_a: Org) -> None:
    clock.freeze(clock.now())
    key, _ = turn_on(signed_in(org_a))
    token = challenge(root, org_a.admin.email)
    data(verify(root, token, fresh_code(key)))
    url = data(root.post("/auth/handoff", json={"next": "/app/dashboards"}))["url"]
    code = parse_qs(urlparse(url).fragment)["code"][0]
    workspace = browser(org_a)
    data(workspace.post("/auth/handoff/redeem", json={"code": code}))
    assert data(workspace.get("/me/two-step"))["this_session_passed"] is True


def test_turning_it_off(org_a: Org) -> None:
    clock.freeze(clock.now())
    api = signed_in(org_a)
    key, codes = turn_on(api)
    assert api.post("/me/two-step/disable", json={"code": wrong_code(key)}).status_code == 400
    assert data(api.post("/me/two-step/disable", json={"code": fresh_code(key)})) == {"enabled": False}
    state = data(api.get("/me/two-step"))
    assert state["enabled"] is False and state["recovery_codes_left"] == 0
    assert browser(org_a).login(org_a.admin.email).status_code == 200  # no code asked
    # Lost phone: a recovery code turns it off as well.
    api = signed_in(org_a)
    _, codes = turn_on(api)
    data(api.post("/me/two-step/disable", json={"code": codes[3]}))
    assert [e.after for e in entries(org_a) if e.action == "disable_two_step"] == [
        {"email": org_a.admin.email, "proof": "totp"},
        {"email": org_a.admin.email, "proof": "recovery"},
    ]
    assert api.post("/me/two-step/disable", json={"code": "123456"}).status_code == 409  # not on


# --- The workspace policy and the admin's reset --------------------------------------------------------------


def test_policy_needs_the_right_and_two_step_for_yourself(org_a: Org) -> None:
    clock.freeze(clock.now())
    member = signed_in(org_a, "member")
    assert member.get("/workspace/two-step-policy").status_code == 403
    assert member.put("/workspace/two-step-policy", json={"required": True}).status_code == 403
    admin = signed_in(org_a)
    assert data(admin.get("/workspace/two-step-policy")) == {
        "required": False,
        "members": 2,
        "members_with_two_step": 0,
        "you_have_two_step": False,
        "this_session_passed": False,
    }
    first = admin.put("/workspace/two-step-policy", json={"required": True})
    assert first.status_code == 409 and error(first)["message"] == two_step.NEEDED_FIRST
    turn_on(admin)
    policy = data(admin.put("/workspace/two-step-policy", json={"required": True}))
    assert policy["required"] is True and policy["members_with_two_step"] == 1
    # The general settings PUT can't flip it around the checks above.
    sneaky = admin.put("/workspace/settings", json=[{"key": "two_step_required", "value": "false"}])
    assert sneaky.status_code == 400 and "two_step_required" in error(sneaky)["details"]["fields"]
    assert data(admin.put("/workspace/two-step-policy", json={"required": False}))["required"] is False
    changes = [e for e in entries(org_a, "workspace_settings") if "two_step_required" in (e.after or {})]
    assert [e.after for e in changes] == [{"two_step_required": True}, {"two_step_required": False}]


def test_a_required_workspace_makes_members_set_it_up(org_a: Org) -> None:
    clock.freeze(clock.now())
    admin = signed_in(org_a)
    turn_on(admin)
    data(admin.put("/workspace/two-step-policy", json={"required": True}))

    api = browser(org_a)
    response = api.login(org_a.member.email)
    assert response.status_code == 401
    body = error(response)
    assert body["code"] == "two_step_setup_required"
    assert body["message"] == two_step.SETUP_NEEDED.format(workspace=org_a.name)
    assert body["details"]["reason"] == "required" and body["details"]["workspace"] == org_a.name
    token = body["details"]["challenge_token"]
    setup = data(api.post("/auth/two-step/setup", json={"challenge_token": token}))
    assert setup["workspace_name"] == org_a.name and setup["reason"] == "required"
    key = totp.from_base32(setup["secret"])
    bad = api.post("/auth/two-step/enable", json={"challenge_token": token, "code": wrong_code(key)})
    assert bad.status_code == 400
    reply = data(
        api.post("/auth/two-step/enable", json={"challenge_token": token, "code": totp.totp(key, clock.now())})
    )
    assert len(reply["recovery_codes"]) == 10 and reply["organization"]["slug"] == org_a.slug
    state = data(api.get("/me/two-step"))
    assert state["enabled"] and state["this_session_passed"]
    assert state["required_by"] == [{"slug": org_a.slug, "name": org_a.name}]
    # Required here, so it can't be turned off.
    refused = api.post("/me/two-step/disable", json={"code": fresh_code(key)})
    assert refused.status_code == 409 and error(refused)["code"] == "two_step_required_by_workspace"
    assert error(refused)["details"]["required_by"] == [{"slug": org_a.slug, "name": org_a.name}]
    # Next time it's the normal code.
    challenge(browser(org_a), org_a.member.email)


def test_an_admin_resets_a_lost_phone(org_a: Org) -> None:
    clock.freeze(clock.now())
    member = signed_in(org_a, "member")
    turn_on(member)
    admin = signed_in(org_a)
    assert member.post(f"/members/{org_a.admin.id}/two-step/reset").status_code == 403
    assert data(admin.post(f"/members/{org_a.member.id}/two-step/reset")) == {}
    assert member.get("/me").status_code == 401  # signed out there
    again = admin.post(f"/members/{org_a.member.id}/two-step/reset")
    assert again.status_code == 409 and error(again)["code"] == "two_step_not_on"
    assert admin.post("/members/999999/two-step/reset").status_code == 404

    api = browser(org_a)
    response = api.login(org_a.member.email)
    body = error(response)
    assert body["code"] == "two_step_setup_required" and body["message"] == two_step.RESET_SETUP
    token = body["details"]["challenge_token"]
    key = totp.from_base32(data(api.post("/auth/two-step/setup", json={"challenge_token": token}))["secret"])
    data(api.post("/auth/two-step/enable", json={"challenge_token": token, "code": totp.totp(key, clock.now())}))
    with platform_session() as db:
        row = db.scalar(
            select(Membership).where(Membership.user_id == org_a.member.id).execution_options(skip_org_scope=True)
        )
        assert row is not None and row.two_step_reset_at is None
    assert "reset_two_step" in actions(org_a)


# --- Other Security & access settings ------------------------------------------------------------------------


def test_wrong_passwords_lockout_goes_to_the_audit_log(org_a: Org) -> None:
    api = browser(org_a)
    for _ in range(5):
        assert api.login(org_a.admin.email, "Not-The-Password-1").status_code == 401
    assert [e.after for e in entries(org_a) if e.action == "login_failed_lockout"] == [
        {"event": "user.login_failed_lockout", "user_id": org_a.admin.id, "kind": "password"}
    ]


def test_minimum_password_length(org_a: Org, org_b: Org, mailer: MemoryMailer) -> None:
    admin = signed_in(org_a)
    put_settings(admin, min_password_length="16")
    short = admin.post("/me/password", json={"current_password": PASSWORD, "new_password": "Short-Pass-12"})
    assert error(short)["details"]["fields"]["new_password"].startswith("At least 16 characters")
    # Someone in two workspaces meets the stricter one.
    join(org_b, org_a.admin.id)
    put_settings(signed_in(org_b), min_password_length="20")
    admin = signed_in(org_a)
    mid = admin.post("/me/password", json={"current_password": PASSWORD, "new_password": "Sixteen-Chars-26"})
    assert error(mid)["details"]["fields"]["new_password"].startswith("At least 20 characters")
    data(admin.post("/me/password", json={"current_password": PASSWORD, "new_password": "Twenty-Characters-2026"}))
    # The reset link checks it too.
    data(Api("app.localhost").post("/auth/password/forgot", json={"email": org_a.admin.email}))
    link = urlparse(mailer.outbox[-1].meta["url"]).fragment.removeprefix("token=")
    reset = Api("app.localhost").post("/auth/password/reset", json={"token": link, "password": "Sixteen-Chars-26"})
    assert error(reset)["details"]["fields"]["password"].startswith("At least 20 characters")
    assert "change_password" in actions(org_a)
    # The setting's own range (12 to 128) still applies.
    low = admin.put("/workspace/settings", json=[{"key": "min_password_length", "value": "8"}])
    assert set(error(low)["details"]["fields"]) == {"min_password_length"}


def test_idle_timeout_is_the_strictest_of_your_workspaces(org_a: Org, org_b: Org) -> None:
    join(org_b, org_a.admin.id)
    put_settings(signed_in(org_b), idle_timeout_minutes="30")
    clock.freeze(clock.now())
    api = signed_in(org_a)
    clock.advance(timedelta(minutes=29))
    data(api.post("/auth/refresh"))  # activity moves the limit on
    clock.advance(timedelta(minutes=29))
    data(api.post("/auth/refresh"))
    clock.advance(timedelta(minutes=31))
    assert api.post("/auth/refresh").status_code == 401


def test_email_verification_reminder_follows_the_setting(org_a: Org) -> None:
    with platform_session() as db:
        db.execute(update(User).where(User.id == org_a.member.id).values(is_email_verified=False))
        db.commit()
    member = signed_in(org_a, "member")
    assert data(member.get("/me"))["requires_email_verification"] is True
    put_settings(signed_in(org_a), require_email_verification="false")
    assert data(member.get("/me"))["requires_email_verification"] is False
    assert data(signed_in(org_a).get("/me"))["requires_email_verification"] is False  # verified anyway


def test_allowed_invite_domains_are_checked(org_a: Org) -> None:
    admin = signed_in(org_a)
    put_settings(admin, allowed_invite_domains='["acme-retail.com", "bluebird.example"]')
    for bad, message in (
        ('["@acme.com"]', "That doesn't look like a domain, such as acme-retail.com."),
        ('["acme.com", "acme.com"]', "Each domain can be listed once."),
        ('["' + '", "'.join(f"d{n}.example" for n in range(51)) + '"]', "Use 50 domains at most."),
    ):
        response = admin.put("/workspace/settings", json=[{"key": "allowed_invite_domains", "value": bad}])
        assert error(response)["details"]["fields"] == {"allowed_invite_domains": message}, bad


# --- Signed-in devices ---------------------------------------------------------------------------------------


def other_device(org: Org, user_id: int, user_agent: str) -> None:
    """A sign-in from another device (the phase 00 rule signs others out at each new sign-in, so tests make
    the second one directly)."""
    with platform_session() as db:
        sessions.start_session(
            db, user_id=user_id, organization_id=org.id, host=org.host, remember=False, device_id=None, ip=None,
            user_agent=user_agent,
        )  # fmt: skip
        db.commit()


MAC_SAFARI = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Safari/605.1"
ANDROID_CHROME = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari"


def test_signed_in_devices(org_a: Org) -> None:
    api = signed_in(org_a)
    other_device(org_a, org_a.admin.id, MAC_SAFARI)
    devices = data(api.get("/me/sessions"))
    assert len(devices) == 2
    assert devices[0]["current"] is True and devices[1]["current"] is False
    assert devices[1]["device"] == "Safari on macOS" and devices[1]["workspaces"] == [org_a.name]

    this = api.delete(f"/me/sessions/{devices[0]['id']}")
    assert this.status_code == 400 and error(this)["code"] == "current_session"
    assert api.delete("/me/sessions/not-a-uuid").status_code == 404
    assert api.delete("/me/sessions/00000000-0000-0000-0000-000000000000").status_code == 404
    assert data(api.delete(f"/me/sessions/{devices[1]['id']}")) == {"revoked": 1}
    assert len(data(api.get("/me/sessions"))) == 1

    other_device(org_a, org_a.admin.id, MAC_SAFARI)
    other_device(org_a, org_a.admin.id, ANDROID_CHROME)
    assert data(api.post("/me/sessions/revoke-others")) == {"revoked": 2}
    assert [d["current"] for d in data(api.get("/me/sessions"))] == [True]
    assert api.get("/me").status_code == 200
    assert len([e for e in entries(org_a, "session") if e.action == "logout"]) == 3
    # Someone else's sign-ins aren't yours to end.
    member = signed_in(org_a, "member")
    member_device = data(member.get("/me/sessions"))[0]["id"]
    assert api.delete(f"/me/sessions/{member_device}").status_code == 404
