"""Members and invitations (plan 07 sections 3.1 to 3.5, 4.6, 4.7, 6.3 and 6.4)."""

from __future__ import annotations

import re
from datetime import timedelta

from sqlalchemy import select, update

from app.core import clock
from app.core.mail import MemoryMailer
from app.db import platform_session
from app.models import AuditEntry, Invitation, Membership
from tests.conftest import PASSWORD, Api, Org, browser, data, error, grant, signed_in

NEW_PASSWORD = "Fresh-Start-2026!"


def role_id(api: Api, name: str) -> int:
    return next(int(r["id"]) for r in data(api.get("/roles")) if r["name"] == name)


def set_domains(api: Api, *domains: str) -> None:
    import json

    data(api.put("/workspace/settings", json=[{"key": "allowed_invite_domains", "value": json.dumps(list(domains))}]))


def token_in(mailer: MemoryMailer) -> str:
    url = mailer.outbox[-1].meta["url"]
    found = re.search(r"#token=(.+)$", url)
    assert found is not None, url
    return found.group(1)


def actions(org: Org, entity_type: str) -> list[str]:
    with platform_session() as db:
        return list(
            db.scalars(
                select(AuditEntry.action)
                .where(AuditEntry.organization_id == org.id, AuditEntry.entity_type == entity_type)
                .order_by(AuditEntry.id)
            )
        )


# --- The list ------------------------------------------------------------------------------------------------------


def test_the_member_list(org_a: Org) -> None:
    admin = signed_in(org_a)
    listed = data(admin.get("/members", params={"page_size": 100}))
    assert [(m["email"], m["is_owner"], m["two_step_enabled"]) for m in listed] == [
        ("vikram@bluebird.example", False, False),  # newest first
        ("asha@bluebird.example", True, False),
    ]
    assert [r["name"] for r in listed[1]["roles"]] == ["admin"]
    assert [m["email"] for m in data(admin.get("/members", params={"q": "ADMIN"}))] == ["asha@bluebird.example"]
    by_name = data(admin.get("/members", params={"sort": "name"}))
    assert by_name[0]["email"] == "asha@bluebird.example"
    assert error(admin.get("/members", params={"sort": "age"}))["code"] == "validation_error"
    assert signed_in(org_a, "member").get("/members").status_code == 403


# --- Create user (3.3) ---------------------------------------------------------------------------------------------


def test_create_a_new_account_shows_the_password_once(org_a: Org, mailer: MemoryMailer) -> None:
    admin = signed_in(org_a)
    member_role = role_id(admin, "member")
    blank = admin.post("/members", json={"full_name": "", "email": "nope", "role_id": member_role})
    assert error(blank)["details"]["fields"] == {
        "full_name": "This field is required.",
        "email": "Enter a valid email address.",
    }
    made = admin.post("/members", json={"full_name": "Jordan Lee", "email": "Jordan@Bluebird.example",
                                        "role_id": member_role})  # fmt: skip
    assert made.status_code == 201, made.text
    reply = data(made)
    assert reply["new_account"] is True and len(reply["temporary_password"]) == 16
    assert reply["sign_in_url"] == "http://bluebird-traders.localhost:5173/login"
    assert (reply["member"]["first_name"], reply["member"]["last_name"]) == ("Jordan", "Lee")
    assert mailer.outbox[-1].meta["kind"] == "added_to_workspace"
    assert reply["temporary_password"] not in mailer.outbox[-1].text
    # The temporary password signs in.
    assert browser(org_a).login("jordan@bluebird.example", reply["temporary_password"]).status_code == 200
    again = admin.post("/members", json={"full_name": "Jordan Lee", "email": "jordan@bluebird.example",
                                         "role_id": member_role})  # fmt: skip
    assert again.status_code == 409 and error(again)["message"] == "jordan@bluebird.example is already a member."
    assert actions(org_a, "member") == ["create"]


def test_the_temporary_password_meets_the_workspace_minimum(org_a: Org) -> None:
    admin = signed_in(org_a)
    data(admin.put("/workspace/settings", json=[{"key": "min_password_length", "value": "24"}]))
    made = data(admin.post("/members", json={"full_name": "Long Pass", "email": "long@bluebird.example",
                                              "role_id": role_id(admin, "member")}))  # fmt: skip
    assert len(made["temporary_password"]) == 24
    assert browser(org_a).login("long@bluebird.example", made["temporary_password"]).status_code == 200


def test_create_adds_an_existing_account_with_its_own_password(org_a: Org, org_b: Org) -> None:
    admin = signed_in(org_a)
    reply = data(admin.post("/members", json={"full_name": "Someone Else", "email": org_b.admin.email,
                                              "role_id": role_id(admin, "member")}))  # fmt: skip
    assert (reply["new_account"], reply["temporary_password"]) == (False, None)
    assert browser(org_a).login(org_b.admin.email, PASSWORD).status_code == 200


def test_allowed_domains_and_the_granting_rule_apply(org_a: Org) -> None:
    admin = signed_in(org_a)
    set_domains(admin, "bluebird.example")
    refused = admin.post("/members", json={"full_name": "Out Sider", "email": "x@sub.bluebird.example",
                                           "role_id": role_id(admin, "member")})  # fmt: skip
    assert refused.status_code == 403
    assert error(refused)["code"] == "access_policy_denied"
    assert error(refused)["message"] == "Invitations to @sub.bluebird.example aren't allowed in this workspace."
    assert error(refused)["details"]["allowed_domains"] == ["bluebird.example"]
    # A member who may manage members can't hand out the admin role they don't hold.
    grant(org_a, org_a.member.id, "members.read", "members.manage", role_name="People")
    people = signed_in(org_a, "member")
    upgrade = people.post("/members", json={"full_name": "New Admin", "email": "boss@bluebird.example",
                                            "role_id": role_id(admin, "admin")})  # fmt: skip
    assert error(upgrade)["code"] == "cannot_grant"


# --- Edit, sign-in off, remove -------------------------------------------------------------------------------------


def test_edit_names_and_roles(org_a: Org) -> None:
    admin = signed_in(org_a)
    analyst = grant(org_a, org_a.admin.id, "charts.read", role_name="Analyst")
    saved = data(admin.patch(f"/members/{org_a.member.id}", json={"full_name": "Vikram  Rao Singh",
                                                                  "role_ids": [analyst]}))  # fmt: skip
    assert (saved["first_name"], saved["last_name"]) == ("Vikram", "Rao Singh")
    assert [r["name"] for r in saved["roles"]] == ["Analyst"]
    none = admin.patch(f"/members/{org_a.member.id}", json={"role_ids": []})
    assert error(none)["details"]["fields"] == {"role_ids": "Give them at least one role."}
    owner = admin.patch(f"/members/{org_a.admin.id}", json={"role_ids": [analyst]})
    assert error(owner)["code"] == "cannot_change_owner"
    assert actions(org_a, "member") == ["update"]


def test_the_last_admin_stays(org_a: Org) -> None:
    with platform_session() as db:
        db.execute(update(Membership).where(Membership.organization_id == org_a.id).values(is_owner=False))
        db.commit()
    admin = signed_in(org_a)
    demote = admin.patch(f"/members/{org_a.admin.id}", json={"role_ids": [role_id(admin, "member")]})
    assert demote.status_code == 409 and error(demote)["code"] == "last_admin"
    assert error(demote)["message"] == "A workspace needs at least one admin. Make someone else an admin first."
    # With a second admin the first can step down.
    data(admin.patch(f"/members/{org_a.member.id}", json={"role_ids": [role_id(admin, "admin")]}))
    assert admin.patch(f"/members/{org_a.admin.id}", json={"role_ids": [role_id(admin, "member")]}).status_code == 200


def test_sign_in_off_ends_their_sessions_here(org_a: Org) -> None:
    admin = signed_in(org_a)
    member = signed_in(org_a, "member")
    assert admin.patch(f"/members/{org_a.admin.id}", json={"is_active": False}).status_code == 400
    off = data(admin.patch(f"/members/{org_a.member.id}", json={"is_active": False}))
    assert off["is_active"] is False and off["deactivated_at"] is not None
    assert member.get("/me").status_code == 401
    # The right password gets the reason; a wrong one still gets the one answer for everything.
    refused = browser(org_a).login(org_a.member.email)
    assert refused.status_code == 403
    assert (error(refused)["code"], error(refused)["message"]) == (
        "membership_inactive", "Your access to this workspace is switched off. Ask an admin."
    )  # fmt: skip
    assert error(browser(org_a).login(org_a.member.email, "Wrong-Pass-123"))["code"] == "invalid_credentials"
    listed = data(admin.get("/members", params={"status": "inactive"}))
    assert [m["email"] for m in listed] == [org_a.member.email]
    data(admin.patch(f"/members/{org_a.member.id}", json={"is_active": True}))
    assert browser(org_a).login(org_a.member.email).status_code == 200


def test_remove_a_member(org_a: Org, mailer: MemoryMailer) -> None:
    admin = signed_in(org_a)
    member = signed_in(org_a, "member")
    assert error(admin.delete(f"/members/{org_a.admin.id}"))["code"] == "cannot_remove_self"
    assert admin.delete(f"/members/{org_a.member.id}").status_code == 200
    assert member.get("/me").status_code == 401
    assert [m["email"] for m in data(admin.get("/members"))] == [org_a.admin.email]
    assert admin.get(f"/members/{org_a.member.id}").status_code == 404
    # A removed member is not "switched off": they get the plain answer.
    assert error(browser(org_a).login(org_a.member.email))["code"] == "invalid_credentials"
    assert actions(org_a, "member") == ["remove"]
    # Creating them again brings the membership back.
    back = admin.post("/members", json={"full_name": "Vikram Back", "email": org_a.member.email,
                                        "role_id": role_id(admin, "member")})  # fmt: skip
    assert back.status_code == 201 and data(back)["new_account"] is False


def test_what_a_person_can_reach(org_a: Org) -> None:
    admin = signed_in(org_a)
    analyst = grant(org_a, org_a.member.id, "charts.read", "dashboards.read", role_name="Analyst")
    reply = data(admin.get(f"/members/{org_a.member.id}/access"))
    assert (reply["is_owner"], reply["is_admin"]) == (False, False)
    assert [p["key"] for p in reply["permissions"]] == ["dashboards.dashboards.read", "charts.charts.read"]
    assert reply["permissions"][0]["from_roles"] == [analyst]
    assert reply["reach"] == {"database": [], "dataset": [], "chart": "all", "dashboard": "all"}
    assert reply["policies"] == []
    owner = data(admin.get(f"/members/{org_a.admin.id}/access"))
    assert owner["is_owner"] is True and len(owner["permissions"]) == 71


def test_export_members(org_a: Org) -> None:
    admin = signed_in(org_a)
    data(admin.post("/invitations", json={"email": "sam@bluebird.example", "role_id": role_id(admin, "member")}))
    response = admin.get("/members/export", params={"include_invites": "true"})
    assert response.status_code == 200
    assert response.headers["content-disposition"].startswith('attachment; filename="members-bluebird-traders-')
    lines = response.content.decode("utf-8-sig").splitlines()
    assert lines[0] == "Name,Email,Roles,Status,Joined,Last seen,Two-step sign-in"
    assert len(lines) == 4 and lines[-1].startswith(",sam@bluebird.example,member,Pending,")
    assert actions(org_a, "member") == ["export"]


def test_an_admin_sends_a_reset_link_three_times_an_hour(org_a: Org, mailer: MemoryMailer) -> None:
    admin = signed_in(org_a)
    for _ in range(3):
        assert admin.post(f"/members/{org_a.member.id}/password-reset").status_code == 200
    assert mailer.outbox[-1].meta["kind"] == "password_reset"
    assert "bluebird-traders.localhost" in mailer.outbox[-1].meta["url"]
    assert admin.post(f"/members/{org_a.member.id}/password-reset").status_code == 429


# --- Invitations (3.4, 6.4) ----------------------------------------------------------------------------------------


def test_invite_then_list_link_resend_and_cancel(org_a: Org, mailer: MemoryMailer) -> None:
    admin = signed_in(org_a)
    member_role = role_id(admin, "member")
    made = admin.post("/invitations", json={"email": "sam@bluebird.example", "role_id": member_role})
    assert made.status_code == 201, made.text
    invite = data(made)
    assert invite["status"] == "pending" and invite["email_sent"] is True
    assert invite["invite_url"].startswith("http://bluebird-traders.localhost:5173/invite#token=")
    assert mailer.outbox[-1].meta["url"] == invite["invite_url"]
    assert data(admin.get(f"/invitations/{invite['id']}/link"))["invite_url"] == invite["invite_url"]
    twice = admin.post("/invitations", json={"email": "SAM@bluebird.example", "role_id": member_role})
    assert twice.status_code == 409
    assert error(twice)["message"] == "sam@bluebird.example already has an open invite. Resend it from the list."
    member = admin.post("/invitations", json={"email": org_a.member.email, "role_id": member_role})
    assert error(member)["code"] == "already_member"

    for _ in range(5):
        assert admin.post(f"/invitations/{invite['id']}/resend").status_code == 200
    assert admin.post(f"/invitations/{invite['id']}/resend").status_code == 429
    assert data(admin.get("/invitations"))[0]["send_count"] == 6

    assert admin.delete(f"/invitations/{invite['id']}").status_code == 200
    assert data(admin.get("/invitations")) == []
    assert data(admin.get("/invitations", params={"status": "cancelled"}))[0]["email"] == "sam@bluebird.example"
    assert actions(org_a, "invitation") == ["invite", "resend", "resend", "resend", "resend", "resend", "cancel"]


def test_accept_as_a_new_account(org_a: Org, mailer: MemoryMailer) -> None:
    admin = signed_in(org_a)
    analyst = grant(org_a, org_a.admin.id, "charts.read", role_name="Analyst")
    data(admin.post("/invitations", json={"email": "sam@bluebird.example", "role_id": analyst}))
    token = token_in(mailer)
    visitor = browser(org_a)
    seen = data(visitor.post("/auth/invitations/inspect", json={"token": token}))
    assert seen == {
        "workspace": {"name": "Bluebird Traders", "slug": "bluebird-traders"},
        "email": "sam@bluebird.example",
        "role": "Analyst",
        "invited_by": "Admin Bluebird",
        "account_exists": False,
        "signed_in_as_invitee": False,
        "mobile_required": False,
        "email_verification_required": True,
        "min_password_length": 12,
    }
    weak = visitor.post("/auth/invitations/accept", json={"token": token, "first_name": "Sam", "last_name": "Iyer",
                                                          "password": "short"})  # fmt: skip
    assert set(error(weak)["details"]["fields"]) == {"password", "accept_terms"}
    answer = {"token": token, "first_name": "Sam", "last_name": "Iyer", "password": NEW_PASSWORD, "accept_terms": True}
    joined = visitor.post("/auth/invitations/accept", json=answer)
    assert joined.status_code == 200, joined.text
    reply = data(joined)
    assert reply["organization"]["slug"] == "bluebird-traders"
    assert [r["name"] for r in reply["roles"]] == ["Analyst"]
    assert reply["permissions"] == ["charts.read"]
    assert data(visitor.get("/me"))["user"]["email"] == "sam@bluebird.example"
    # The link worked once.
    used = browser(org_a).post("/auth/invitations/inspect", json={"token": token})
    assert used.status_code == 410
    assert error(used)["message"] == "This invite no longer works. Ask an admin of Bluebird Traders for a new one."
    with platform_session() as db:
        entry = db.scalar(select(AuditEntry).where(AuditEntry.action == "accept"))
        assert entry is not None and entry.actor_email == "sam@bluebird.example"


def test_accept_with_an_existing_account(org_a: Org, org_b: Org, mailer: MemoryMailer) -> None:
    admin = signed_in(org_a)
    data(admin.post("/invitations", json={"email": org_b.member.email, "role_id": role_id(admin, "member")}))
    token = token_in(mailer)
    visitor = browser(org_a)
    assert data(visitor.post("/auth/invitations/inspect", json={"token": token}))["account_exists"] is True
    wrong = visitor.post("/auth/invitations/accept", json={"token": token, "password": "Not-The-One-1"})
    assert wrong.status_code == 401
    assert visitor.post("/auth/invitations/accept", json={"token": token, "password": PASSWORD}).status_code == 200
    # They still belong to their own workspace.
    assert browser(org_b).login(org_b.member.email).status_code == 200


def test_invites_expire_after_7_days_and_on_the_wrong_host(org_a: Org, org_b: Org, mailer: MemoryMailer) -> None:
    admin = signed_in(org_a)
    data(admin.post("/invitations", json={"email": "sam@bluebird.example", "role_id": role_id(admin, "member")}))
    token = token_in(mailer)
    elsewhere = browser(org_b).post("/auth/invitations/inspect", json={"token": token})
    assert elsewhere.status_code == 410
    clock.freeze(clock.now() + timedelta(days=7, minutes=1))
    assert browser(org_a).post("/auth/invitations/inspect", json={"token": token}).status_code == 410
    admin = signed_in(org_a)  # a week later the old session has ended
    assert data(admin.get("/invitations"))[0]["status"] == "expired"
    # A new invite to the same email is allowed once the old one has run out.
    assert admin.post("/invitations", json={"email": "sam@bluebird.example",
                                            "role_id": role_id(admin, "member")}).status_code == 201  # fmt: skip


def test_accept_rechecks_domains_and_the_inviters_rights(org_a: Org, mailer: MemoryMailer) -> None:
    admin = signed_in(org_a)
    data(admin.post("/invitations", json={"email": "sam@elsewhere.example", "role_id": role_id(admin, "member")}))
    token = token_in(mailer)
    set_domains(admin, "bluebird.example")
    refused = browser(org_a).post("/auth/invitations/inspect", json={"token": token})
    assert refused.status_code == 403 and error(refused)["code"] == "access_policy_denied"

    set_domains(admin)
    grant(org_a, org_a.member.id, "members.read", "members.manage", "charts.read", role_name="People")
    keeper = signed_in(org_a, "member")
    readers = data(admin.post("/roles", json={"name": "Readers", "permission_ids": [12]}))
    data(keeper.post("/invitations", json={"email": "kim@bluebird.example", "role_id": readers["id"]}))
    kim_token = token_in(mailer)
    # The inviter can no longer give the role (their sign-in was switched off): the invite stops working.
    with platform_session() as db:
        db.execute(update(Membership).where(Membership.user_id == org_a.member.id).values(is_active=False))
        db.commit()
    assert browser(org_a).post("/auth/invitations/accept", json={
        "token": kim_token, "first_name": "Kim", "last_name": "Ng", "password": NEW_PASSWORD, "accept_terms": True,
    }).status_code == 410  # fmt: skip


def test_my_invitations_on_the_root_host(org_a: Org, org_b: Org, root: Api) -> None:
    admin = signed_in(org_a)
    data(admin.post("/invitations", json={"email": org_b.admin.email, "role_id": role_id(admin, "member")}))
    assert root.login(org_b.admin.email).status_code == 200
    mine = data(root.get("/me/invitations"))
    assert [(i["workspace"]["slug"], i["role"], i["invited_by"]) for i in mine] == [
        ("bluebird-traders", "member", "Admin Bluebird")
    ]
    joined = data(root.post(f"/me/invitations/{mine[0]['id']}/accept"))
    assert joined["workspace"]["slug"] == "bluebird-traders"
    assert data(root.get("/me/invitations")) == []
    with platform_session() as db:
        invitation = db.scalar(select(Invitation))
        assert invitation is not None and invitation.status == "accepted"


def test_other_workspaces_never_see_these_members_or_invites(org_a: Org, org_b: Org) -> None:
    admin = signed_in(org_a)
    invite = data(admin.post("/invitations", json={"email": "sam@bluebird.example",
                                                   "role_id": role_id(admin, "member")}))  # fmt: skip
    stranger = signed_in(org_b)
    assert stranger.get(f"/members/{org_a.member.id}").status_code == 404
    assert stranger.patch(f"/members/{org_a.member.id}", json={"is_active": False}).status_code == 404
    assert stranger.delete(f"/members/{org_a.member.id}").status_code == 404
    assert stranger.get(f"/invitations/{invite['id']}/link").status_code == 404
    assert stranger.delete(f"/invitations/{invite['id']}").status_code == 404
    assert data(stranger.get("/invitations")) == []
