"""The AI connectors settings API (plan 09 sections 4.1, 4.2, 4.8, 4.9, 4.14 and 6.1 to 6.4): overview, policy,
"Confirm it's you" codes, personal keys and the connections lists.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.ai.tools.runner import org_session
from app.core import clock
from app.core.mail import MemoryMailer
from app.mcp import grants, keys
from app.models import AiActivity, AuditEntry, McpConnection
from tests.conftest import Org, data, error, grant, signed_in
from tests.mcp_support import enable_connectors, make_key


def code_from(mailer: MemoryMailer) -> str:
    mail = mailer.outbox[-1]
    assert mail.meta["kind"] == "confirm_ai_code"
    return mail.meta["code"]


# --- Overview and policy --------------------------------------------------------------------------------------


def test_overview_for_an_admin_and_a_member(org_a: Org) -> None:
    admin = data(signed_in(org_a).get("/mcp/overview"))
    assert admin["enabled"] is False
    assert admin["module_off"] is False
    assert admin["mcp_url"] == f"http://{org_a.host}/mcp"
    assert admin["can_connect"] is True and admin["can_manage"] is True
    assert [t["key"] for t in admin["toolsets"]][:4] == ["core", "charts", "dashboards", "schedules"]
    levels = {lv["key"]: lv for lv in admin["member"]["levels"]}
    assert levels["admin"]["allowed"] is False
    assert levels["admin"]["reason"] == grants.ADMIN_TOOLS_OFF
    assert admin["member"]["email_masked"] == "a•••@bluebird.example"
    assert admin["member"]["code_method"] == "email"

    grant(org_a, org_a.member.id, "mcp.execute")
    member = data(signed_in(org_a, "member").get("/mcp/overview"))
    assert member["can_connect"] is True and member["can_manage"] is False
    levels = {lv["key"]: lv for lv in member["member"]["levels"]}
    assert levels["read"]["allowed"] is True
    assert levels["write"]["reason"] == grants.ROLE_LACKS
    sets = {t["key"]: t for t in member["member"]["toolsets"]}
    assert sets["core"]["allowed"] is True and sets["charts"]["reason"] == grants.ROLE_LACKS
    assert member["member"]["defaults"] == {"access": ["read"], "toolsets": ["core"]}


def test_policy_needs_manage_and_saves_with_a_version(org_a: Org) -> None:
    grant(org_a, org_a.member.id, "mcp.execute")
    assert signed_in(org_a, "member").get("/mcp/settings").status_code == 403
    api = signed_in(org_a)
    found = data(api.get("/mcp/settings"))
    assert found["enabled"] is False and found["version"] == 1
    assert found["allowed_scopes"] == ["aidv:read", "aidv:write", "aidv:admin"]
    saved = data(api.put("/mcp/settings", json={"enabled": True, "daily_tool_call_cap": 500, "version": 1}))
    assert saved["enabled"] is True and saved["daily_tool_call_cap"] == 500 and saved["version"] == 2
    stale = api.put("/mcp/settings", json={"enabled": False, "version": 1})
    assert stale.status_code == 409 and error(stale)["code"] == "stale_settings"
    bad = api.put("/mcp/settings", json={"allowed_client_hosts": ["https://x.example/path"], "pat_max_days": 0})
    assert bad.status_code == 422
    assert set(error(bad)["details"]["fields"]) == {"allowed_client_hosts", "pat_max_days"}
    with org_session(org_a.id) as db:
        assert db.scalar(select(AuditEntry).where(AuditEntry.action == "mcp.policy.update")) is not None
        row = db.scalar(select(AiActivity).where(AiActivity.kind == "settings"))
        assert row is not None and row.summary == "Changed the AI connectors policy"


# --- Codes and keys --------------------------------------------------------------------------------------------


def test_a_code_is_emailed_masked_and_resent_after_60_seconds(org_a: Org, mailer: MemoryMailer) -> None:
    enable_connectors(org_a)
    api = signed_in(org_a)
    sent = data(api.post("/mcp/verification-code", json={"purpose": "api_key", "name": "Laptop"}))
    assert sent == {"method": "email", "sent_to": "a•••@bluebird.example", "resend_in": 60}
    mail = mailer.outbox[-1]
    assert mail.subject == f"Your Askboard code: {mail.meta['code']}"
    assert 'create the personal API key "Laptop" in Bluebird Traders' in mail.text
    again = api.post("/mcp/verification-code", json={"purpose": "api_key"})
    assert again.status_code == 429 and error(again)["code"] == "code_rate_limited"


def test_creating_a_key(org_a: Org, mailer: MemoryMailer) -> None:
    api = signed_in(org_a)
    off = api.post("/mcp/keys", json={"name": "Laptop", "expires_in_days": 30, "code": "000000"})
    assert off.status_code == 409 and error(off)["code"] == "connectors_off"
    enable_connectors(org_a, pat_max_days=60)
    data(api.post("/mcp/verification-code", json={"purpose": "api_key"}))
    too_long = api.post("/mcp/keys", json={"name": "Laptop", "expires_in_days": 90, "code": code_from(mailer)})
    assert too_long.status_code == 422
    assert error(too_long)["message"] == "This workspace allows keys for up to 60 days."
    wrong = api.post("/mcp/keys", json={"name": "Laptop", "expires_in_days": 30, "code": "000000"})
    assert wrong.status_code == 400 and error(wrong)["code"] == "invalid_code"
    admin_level = api.post(
        "/mcp/keys", json={"name": "Laptop", "expires_in_days": 30, "access": ["admin"], "code": code_from(mailer)}
    )
    assert admin_level.status_code == 422 and error(admin_level)["details"] == {"field": "access", "key": "admin"}

    made = api.post(
        "/mcp/keys",
        json={"name": "  Laptop  ", "expires_in_days": 30, "access": ["write"], "toolsets": ["charts"],
              "code": code_from(mailer)},
    )  # fmt: skip
    assert made.status_code == 201, made.text
    found = data(made)
    key = found["key"]
    assert key.startswith("aidv_pat_") and len(key) == len("aidv_pat_") + 40
    assert found["connection"]["name"] == "Laptop"
    assert found["connection"]["key_prefix"] == key[:13]
    assert found["connection"]["access"] == ["read", "write"]  # Read and Core always come along
    assert found["connection"]["toolsets"] == ["core", "charts"]
    assert found["claude_code_command"] == (
        f'claude mcp add --transport http askboard http://{org_a.host}/mcp \\\n  --header "Authorization: Bearer {key}"'
    )
    reused = api.post("/mcp/keys", json={"name": "Again", "expires_in_days": 30, "code": code_from(mailer)})
    assert reused.status_code == 400  # a code is used up by the key it confirmed
    with org_session(org_a.id) as db:
        row = db.get(McpConnection, found["connection"]["id"])
        assert row is not None and row.key_hash is not None and key not in str(row.key_hash)
        assert db.scalar(select(AuditEntry).where(AuditEntry.action == "mcp.key.create")) is not None


def test_twenty_active_keys_at_most(org_a: Org, mailer: MemoryMailer) -> None:
    enable_connectors(org_a)
    for n in range(keys.MAX_ACTIVE_KEYS):
        make_key(org_a, name=f"Key {n}")
    api = signed_in(org_a)
    data(api.post("/mcp/verification-code", json={"purpose": "api_key"}))
    response = api.post("/mcp/keys", json={"name": "One more", "expires_in_days": 30, "code": code_from(mailer)})
    assert response.status_code == 409 and error(response)["message"] == keys.TOO_MANY_KEYS


# --- Connections -----------------------------------------------------------------------------------------------


def test_lists_narrowing_and_revoking(org_a: Org, mailer: MemoryMailer) -> None:
    enable_connectors(org_a)
    grant(org_a, org_a.member.id, "mcp.execute", "mcp.toolsets.use_charts", "mcp.scopes.allow_write")
    mine_id, _ = make_key(org_a, name="Admin laptop")
    theirs_id, _ = make_key(
        org_a, "member", name="Member laptop", access=("read", "write"), toolsets=("core", "charts")
    )
    member = signed_in(org_a, "member")
    own = member.get("/mcp/connections")
    assert [r["name"] for r in data(own)] == ["Member laptop"]
    assert "user" not in data(own)[0] or data(own)[0]["user"] is None
    assert member.get("/mcp/connections?scope=all").status_code == 403

    narrowed = data(member.patch(f"/mcp/connections/{theirs_id}", json={"access": ["read"], "toolsets": ["core"]}))
    assert narrowed["access"] == ["read"] and narrowed["toolsets"] == ["core"]
    wider = member.patch(f"/mcp/connections/{theirs_id}", json={"toolsets": ["core", "charts"]})
    assert wider.status_code == 422 and error(wider)["message"] == keys.CANNOT_WIDEN
    assert member.patch(f"/mcp/connections/{mine_id}", json={"access": ["read"]}).status_code == 404
    assert member.delete(f"/mcp/connections/{mine_id}").status_code == 404  # not yours, and not a manager

    admin = signed_in(org_a)
    everyone = admin.get("/mcp/connections?scope=all")
    rows = data(everyone)
    assert {r["name"] for r in rows} == {"Admin laptop", "Member laptop"}
    assert everyone.json()["meta"]["active"] == 2 and everyone.json()["meta"]["members"] == 2
    assert all("calls_30d" in r and r["user"] for r in rows)

    stopped = data(admin.delete(f"/mcp/connections/{theirs_id}"))
    assert stopped == {"ended": True, "message": 'Revoked "Member laptop". Clients using it stop working now.'}
    assert mailer.outbox[-1].to == org_a.member.email
    assert mailer.outbox[-1].subject == 'An admin stopped your AI connection "Member laptop"'
    again = admin.delete(f"/mcp/connections/{theirs_id}")
    assert again.status_code == 409 and error(again)["code"] == "already_ended"
    assert data(member.get("/mcp/connections")) == []
    ended = data(member.get("/mcp/connections?include_ended=true"))
    assert ended[0]["ended_reason"] == "revoked_by_admin" and ended[0]["ended_by"]["email"] == org_a.admin.email


def test_removing_a_member_or_turning_off_their_sign_in_ends_their_connections(org_a: Org) -> None:
    enable_connectors(org_a)
    grant(org_a, org_a.member.id, "mcp.execute")
    key_id, _ = make_key(org_a, "member", access=("read",), toolsets=("core",))
    admin = signed_in(org_a)
    assert admin.patch(f"/members/{org_a.member.id}", json={"is_active": False}).status_code == 200
    with org_session(org_a.id) as db:
        row = db.get(McpConnection, key_id)
        assert row is not None and row.ended_reason == "member_removed"
    assert admin.patch(f"/members/{org_a.member.id}", json={"is_active": True}).status_code == 200
    second_id, _ = make_key(org_a, "member", access=("read",), toolsets=("core",))
    assert admin.delete(f"/members/{org_a.member.id}").status_code == 200
    with org_session(org_a.id) as db:
        row = db.get(McpConnection, second_id)
        assert row is not None and row.ended_reason == "member_removed"


def test_expired_keys_read_as_ended_before_the_sweep(org_a: Org) -> None:
    enable_connectors(org_a)
    make_key(org_a, name="Week", days=7)
    api = signed_in(org_a)
    assert [r["name"] for r in data(api.get("/mcp/connections"))] == ["Week"]
    clock.freeze(clock.now() + timedelta(days=8))
    api = signed_in(org_a)
    assert data(api.get("/mcp/connections")) == []
    assert [r["name"] for r in data(api.get("/mcp/connections?include_ended=true"))] == ["Week"]
