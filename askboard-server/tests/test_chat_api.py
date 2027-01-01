"""Team chat: setup, rights, isolation, channels, DMs and groups, settings (plan 13 sections 4.1, 4.2, 6.1 to 6.3,
6.5, 6.6 and 6.9; tests of 7.3 for chat).

Helpers here are shared by the other `test_chat_*` files.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from sqlalchemy import select

from app.db import platform_session
from app.models import AuditEntry, ChatConversation, ChatKey, Organization, User, WorkspaceSetting
from app.plans import operator
from app.services.accounts import add_member
from tests.conftest import PASSWORD, Api, Org, Person, data, error, grant, signed_in

CHATTER = ("chat.read", "chat.post")
ME_KEYS = {"user_id", "organization_id", "support_session", "can", "settings", "member_count", "stream"}
CONVERSATION_KEYS = {
    "id", "kind", "name", "slug", "title", "topic", "is_private", "resource_type", "resource_id", "archived",
    "member_count", "last_seq", "last_message_at", "people", "me", "unread", "mentions",
    "is_default", "created_by", "created_at", "archived_at", "resource_slug",
}  # fmt: skip


# --- Helpers --------------------------------------------------------------------------------------------------------


def add_person(org: Org, email: str, first: str, *codes: str) -> Person:
    """Another member of the workspace, holding `codes` through their own role."""
    from app.core.passwords import hash_password

    with platform_session() as db:
        organization = db.get(Organization, org.id)
        assert organization is not None
        user = User(email=email, first_name=first, last_name="Tester", password_hash=hash_password(PASSWORD),
                    is_email_verified=True)  # fmt: skip
        db.add(user)
        db.flush()
        add_member(db, organization, user, "member")
        db.commit()
        person = Person(user.id, email)
    if codes:
        grant(org, person.id, *codes, role_name=f"{first} role")
    return person


def as_person(org: Org, person: Person) -> Api:
    api = Api(org.host)
    assert api.login(person.email, person.password).status_code == 200
    return api


def chat_admin(org: Org) -> Api:
    """The owner, with chat set up."""
    api = signed_in(org)
    data(api.get("/chat/me"))
    return api


def chatter(org: Org, *extra: str) -> Api:
    """The member with Read and Post in Chat (plus `extra`), chat set up and the default channels joined."""
    grant(org, org.member.id, *CHATTER, *extra, role_name="Chatter")
    api = signed_in(org, "member")
    data(api.get("/chat/me"))
    return api


def general(api: Api) -> int:
    return int(next(c["id"] for c in data(api.get("/chat/conversations")) if c["name"] == "general"))


def post(api: Api, conversation_id: int, text: str, **extra: Any) -> dict[str, Any]:
    response = api.post(f"/chat/conversations/{conversation_id}/messages", json={"text": text, **extra})
    assert response.status_code == 201, response.text
    return dict(data(response))


def channel(api: Api, name: str, **extra: Any) -> dict[str, Any]:
    response = api.post("/chat/channels", json={"name": name, **extra})
    assert response.status_code == 201, response.text
    return dict(data(response))


def put_settings(api: Api, **values: Any) -> dict[str, Any]:
    response = api.put("/chat/settings", json=values)
    assert response.status_code == 200, response.text
    return dict(data(response))


# --- Setup on the first call (4.2) --------------------------------------------------------------------------------


def test_the_first_call_sets_chat_up_once_even_when_two_arrive_together(org_a: Org) -> None:
    grant(org_a, org_a.member.id, *CHATTER)
    admin, member = signed_in(org_a), signed_in(org_a, "member")
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda api: api.get("/chat/me"), [admin, member]))
    assert [r.status_code for r in replies] == [200, 200], [r.text for r in replies]

    with platform_session() as db:
        channels = db.scalars(select(ChatConversation).where(ChatConversation.organization_id == org_a.id)).all()
        assert [(c.kind, c.name, c.topic, c.is_private) for c in channels] == [
            ("channel", "general", "Everyone in the workspace", False)
        ]
        assert [k.version for k in db.scalars(select(ChatKey).where(ChatKey.organization_id == org_a.id))] == [1]
        stored = {
            s.key: s.value
            for s in db.scalars(select(WorkspaceSetting).where(WorkspaceSetting.organization_id == org_a.id))
        }
        assert stored["chat_setup_done"] == "true"
        assert stored["chat_default_channels"] == str(channels[0].id)

    me = data(admin.get("/chat/me"))
    assert set(me) == ME_KEYS
    assert me["can"] == {"read": True, "post": True, "create_channels": True, "mention_all": True, "manage": True}
    assert me["settings"] == {
        "allow_dms": True, "allow_group_dms": True, "group_dm_max_members": 8, "edit_window_minutes": 15,
        "allow_delete_own": True, "chart_cards_enabled": True,
    }  # fmt: skip
    assert (me["support_session"], me["member_count"], me["stream"]) == (False, 2, {"available": True})

    # Both joined the default channel; the list has the plan's keys plus the additional ones.
    for api in (admin, member):
        [item] = data(api.get("/chat/conversations"))
        assert set(item) == CONVERSATION_KEYS
        assert (item["title"], item["is_default"], item["me"]["joined"], item["me"]["notify_level"]) == (
            "#general", True, True, "mentions",
        )  # fmt: skip
        assert (item["last_seq"], item["unread"], item["mentions"], item["member_count"]) == (0, 0, 0, 2)


def test_rights_and_the_team_chat_switch(org_a: Org) -> None:
    admin = chat_admin(org_a)
    general_id = general(admin)
    post(admin, general_id, "Kept while chat is off")

    # No chat rights: 403, but the shell's unread poll answers zeros.
    member = signed_in(org_a, "member")
    assert error(member.get("/chat/me"))["code"] == "forbidden"
    assert data(member.get("/chat/unread-summary")) == {"conversations": [], "badge": 0, "mentions": 0}

    # Read only: reading works, posting doesn't.
    grant(org_a, org_a.member.id, "chat.read", role_name="Readers")
    reader = signed_in(org_a, "member")
    assert data(reader.get("/chat/me"))["can"]["post"] is False
    assert [m["text"] for m in data(reader.get(f"/chat/conversations/{general_id}/messages"))["items"]] == [
        "Kept while chat is off"
    ]
    refused = reader.post(f"/chat/conversations/{general_id}/messages", json={"text": "hi"})
    assert refused.status_code == 403 and error(refused)["code"] == "forbidden"
    assert reader.post("/chat/channels", json={"name": "x"}).status_code == 403
    assert reader.get("/chat/settings").status_code == 403

    # Switched off: every chat call says so (owners too); nothing is deleted.
    assert admin.put("/workspace/features", json={"switches": {"chat.chat": False}}).status_code == 200
    off = admin.get("/chat/me")
    assert off.status_code == 403 and error(off)["code"] == "feature_disabled"
    assert error(off)["message"] == "An admin has switched Team chat off for this workspace."
    assert admin.get(f"/chat/conversations/{general_id}/messages").status_code == 403
    assert data(admin.get("/chat/unread-summary")) == {"conversations": [], "badge": 0, "mentions": 0}
    assert admin.put("/workspace/features", json={"switches": {"chat.chat": True}}).status_code == 200
    items = data(admin.get(f"/chat/conversations/{general_id}/messages"))["items"]
    assert [m["text"] for m in items] == ["Kept while chat is off"]


def test_another_workspaces_ids_answer_404(org_a: Org, org_b: Org) -> None:
    admin = chat_admin(org_a)
    general_id = general(admin)
    message = post(admin, general_id, "Bluebird only")
    stranger = chat_admin(org_b)
    for method, path, body in [
        ("GET", f"/chat/conversations/{general_id}", None),
        ("PATCH", f"/chat/conversations/{general_id}", {"topic": "x"}),
        ("GET", f"/chat/conversations/{general_id}/members", None),
        ("GET", f"/chat/conversations/{general_id}/messages", None),
        ("POST", f"/chat/conversations/{general_id}/messages", {"text": "hi"}),
        ("POST", f"/chat/conversations/{general_id}/read", {"seq": 1}),
        ("POST", f"/chat/conversations/{general_id}/members", {"user_ids": [org_b.member.id]}),
        ("POST", f"/chat/channels/{general_id}/join", None),
        ("POST", f"/chat/channels/{general_id}/leave", None),
        ("POST", f"/chat/channels/{general_id}/archive", None),
        ("POST", f"/chat/channels/{general_id}/unarchive", None),
        ("PATCH", f"/chat/messages/{message['id']}", {"text": "x"}),
        ("DELETE", f"/chat/messages/{message['id']}", None),
        ("GET", f"/chat/messages/{message['id']}/card", None),
        ("GET", f"/chat/mention-candidates?conversation_id={general_id}", None),
    ]:
        response = stranger.request(method, path, json=body) if body is not None else stranger.request(method, path)
        assert response.status_code == 404, f"{method} {path} -> {response.status_code}"
    # People of another workspace can't be added to anything.
    refused = stranger.post("/chat/dms", json={"user_ids": [org_a.member.id]})
    assert refused.status_code == 404
    assert "Bluebird only" not in stranger.get("/chat/notifications").text


# --- Channels (4.2, 6.5) --------------------------------------------------------------------------------------------


def test_channels_names_topics_joining_and_leaving(org_a: Org) -> None:
    admin = chat_admin(org_a)
    member = chatter(org_a)
    created = channel(admin, "  Sales Weekly! ", topic="Numbers every Monday")
    assert (created["name"], created["slug"], created["title"], created["can_admin"]) == (
        "sales-weekly", "sales-weekly", "#sales-weekly", True,
    )  # fmt: skip
    assert created["me"]["role"] == "admin" and created["created_by"]["id"] == org_a.admin.id

    taken = admin.post("/chat/channels", json={"name": "SALES weekly"})
    assert taken.status_code == 409 and error(taken)["code"] == "name_taken"
    assert error(admin.post("/chat/channels", json={"name": "!!!"}))["details"]["fields"]["name"] == (
        "Use 1 to 80 letters, digits, hyphens or underscores."
    )
    assert error(admin.post("/chat/channels", json={"name": "x", "topic": "t" * 251}))["details"]["fields"] == {
        "topic": "Use 250 characters at most."
    }

    # Browse, join (no history counted as unread), leave; the default channel can't be left.
    listed = data(member.get("/chat/channels"))
    assert [(c["name"], c["joined"]) for c in listed] == [("general", True), ("sales-weekly", False)]
    post(admin, created["id"], "Before you joined")
    joined = data(member.post(f"/chat/channels/{created['id']}/join"))
    assert (joined["me"]["joined"], joined["unread"], joined["member_count"]) == (True, 0, 2)
    assert data(member.post(f"/chat/channels/{created['id']}/leave")) == {"left": True}
    stay = member.post(f"/chat/channels/{general(member)}/leave")
    assert stay.status_code == 409 and error(stay)["message"] == "Everyone stays in default channels."
    # A member who isn't its admin can't rename it.
    assert member.patch(f"/chat/conversations/{created['id']}", json={"name": "mine"}).status_code == 403
    renamed = data(admin.patch(f"/chat/conversations/{created['id']}", json={"name": "Sales", "topic": "Weekly"}))
    assert (renamed["name"], renamed["topic"]) == ("sales", "Weekly")


def test_the_plan_limits_channels_archived_ones_included(org_a: Org) -> None:
    admin = chat_admin(org_a)
    first = channel(admin, "one")
    data(admin.post(f"/chat/channels/{first['id']}/archive"))
    with platform_session() as db:
        organization = db.get(Organization, org_a.id)
        assert organization is not None
        operator.set_limit(db, organization, "chat_channels", 2)  # general + the archived one
        db.commit()
    refused = admin.post("/chat/channels", json={"name": "three"})
    assert refused.status_code == 403 and error(refused)["code"] == "plan_limit_reached"
    assert error(refused)["details"]["limit"] == "chat_channels"
    # An archived channel's name stays taken.
    with platform_session() as db:
        organization = db.get(Organization, org_a.id)
        assert organization is not None
        operator.set_limit(db, organization, "chat_channels", None)
        db.commit()
    assert error(admin.post("/chat/channels", json={"name": "one"}))["code"] == "name_taken"


def test_private_channels_dont_leak(org_a: Org) -> None:
    admin = chat_admin(org_a)
    member = chatter(org_a)
    secret = channel(admin, "board-room", is_private=True)
    post(admin, secret["id"], f"Pay rises <@{org_a.member.id}> next week")

    # The member isn't in it: not listed, not browsable, not openable, no notification, no candidates.
    assert [c["name"] for c in data(member.get("/chat/conversations"))] == ["general"]
    assert [c["name"] for c in data(member.get("/chat/channels"))] == ["general"]
    for path in (
        f"/chat/conversations/{secret['id']}",
        f"/chat/conversations/{secret['id']}/messages",
        f"/chat/conversations/{secret['id']}/members",
        f"/chat/mention-candidates?conversation_id={secret['id']}",
    ):
        assert member.get(path).status_code == 404, path
    assert member.post(f"/chat/channels/{secret['id']}/join").status_code == 404
    assert member.post(f"/chat/conversations/{secret['id']}/messages", json={"text": "hi"}).status_code == 404
    assert data(member.get("/chat/notifications")) == []
    assert data(member.get("/chat/unread-summary"))["mentions"] == 0
    # Manage Chat lists it on the settings page.
    assert "board-room" in [c["name"] for c in data(admin.get("/chat/settings"))["channels"]]

    # Added: now it is theirs, history included.
    data(admin.post(f"/chat/conversations/{secret['id']}/members", json={"user_ids": [org_a.member.id]}))
    assert [m["text"] for m in data(member.get(f"/chat/conversations/{secret['id']}/messages"))["items"]] == [
        f"Pay rises <@{org_a.member.id}> next week"
    ]
    # The last one out archives a private channel.
    data(admin.post(f"/chat/channels/{secret['id']}/leave"))
    data(member.post(f"/chat/channels/{secret['id']}/leave"))
    archived = [c for c in data(admin.get("/chat/settings"))["channels"] if c["name"] == "board-room"]
    assert archived[0]["archived"] is True


# --- DMs and groups (6.6) -------------------------------------------------------------------------------------------


def test_dms_and_groups_are_unique_by_their_people(org_a: Org) -> None:
    admin = chat_admin(org_a)
    member = chatter(org_a)
    third = add_person(org_a, "ravi@bluebird.example", "Ravi", *CHATTER)
    fourth = add_person(org_a, "sara@bluebird.example", "Sara", *CHATTER)

    opened = admin.post("/chat/dms", json={"user_ids": [org_a.member.id]})
    assert opened.status_code == 201
    dm = data(opened)
    assert (dm["kind"], dm["title"], [p["user_id"] for p in dm["people"]]) == (
        "dm", "Member Bluebird", [org_a.member.id],
    )  # fmt: skip
    again = member.post("/chat/dms", json={"user_ids": [org_a.admin.id]})
    assert again.status_code == 200 and data(again)["id"] == dm["id"]

    group = data(admin.post("/chat/dms", json={"user_ids": [third.id, org_a.member.id]}))
    assert group["kind"] == "group" and group["id"] != dm["id"]
    same = as_person(org_a, third).post("/chat/dms", json={"user_ids": [org_a.member.id, org_a.admin.id]})
    assert same.status_code == 200 and data(same)["id"] == group["id"]

    # A DM stays two people; adding a group's missing person can't copy another group.
    fixed = admin.post(f"/chat/conversations/{dm['id']}/members", json={"user_ids": [third.id]})
    assert fixed.status_code == 409 and error(fixed)["code"] == "dm_fixed"
    other = data(admin.post("/chat/dms", json={"user_ids": [third.id, org_a.member.id, fourth.id]}))
    clash = admin.post(f"/chat/conversations/{group['id']}/members", json={"user_ids": [fourth.id]})
    assert clash.status_code == 409 and error(clash)["details"]["conversation_id"] == other["id"]

    # Sizes and switches.
    put_settings(admin, group_dm_max_members=3)
    too_big = admin.post("/chat/dms", json={"user_ids": [org_a.member.id, third.id, fourth.id]})
    assert too_big.status_code == 400 and error(too_big)["code"] == "group_too_large"
    assert error(too_big)["message"] == "A group message can have up to 3 people."
    assert error(admin.post("/chat/dms", json={"user_ids": []}))["details"]["fields"] == {
        "user_ids": "Pick at least one person."
    }
    put_settings(admin, allow_dms=False)
    assert error(admin.post("/chat/dms", json={"user_ids": [fourth.id]}))["code"] == "dms_off"
    assert error(admin.post(f"/chat/conversations/{dm['id']}/messages", json={"text": "hi"}))["code"] == "dms_off"
    put_settings(admin, allow_group_dms=False)
    assert error(admin.post("/chat/dms", json={"user_ids": [third.id, fourth.id]}))["code"] == "group_dms_off"


# --- Settings and archiving (6.9) -------------------------------------------------------------------------------------


def test_settings_page_shapes_ranges_and_archiving(org_a: Org) -> None:
    admin = chat_admin(org_a)
    member = chatter(org_a)
    reply = data(admin.get("/chat/settings"))
    assert set(reply) == {"settings", "effective", "plan", "channels", "key", "usage"}
    assert reply["plan"] == {
        "history_days": None, "all_mentions_per_day": None, "group_dm_max_members": None, "email": True, "push": True,
    }  # fmt: skip
    assert (reply["key"]["current_version"], reply["key"]["rotating"], reply["key"]["progress"]) == (1, False, None)
    assert (reply["usage"]["days"], len(reply["usage"]["series"])) == (30, 30)

    bad = admin.put("/chat/settings", json={"edit_window_minutes": 2000})
    assert bad.status_code == 400
    assert error(bad)["details"] == {
        "field": "edit_window_minutes", "fields": {"edit_window_minutes": "Enter a number from 0 to 1,440."},
    }  # fmt: skip
    secret = channel(admin, "secret", is_private=True)
    refused = admin.put("/chat/settings", json={"default_channels": [secret["id"]]})
    assert error(refused)["details"]["fields"] == {"default_channels": "Default channels must be public channels."}

    # Archive: read-only for everyone; a default channel stops being one; unarchive is Manage Chat's.
    news = channel(admin, "news")
    put_settings(admin, default_channels=[general(admin), news["id"]])
    data(member.get("/chat/me"))  # joins the new default channel
    row = data(admin.post(f"/chat/channels/{news['id']}/archive"))
    assert (row["archived"], row["default"]) == (True, False)
    closed = member.post(f"/chat/conversations/{news['id']}/messages", json={"text": "hi"})
    assert closed.status_code == 409 and error(closed)["message"] == (
        "This channel is archived. It can be read but not written in."
    )
    assert member.post(f"/chat/channels/{news['id']}/unarchive").status_code == 403
    assert data(admin.post(f"/chat/channels/{news['id']}/unarchive"))["archived"] is False
    assert data(admin.get("/chat/settings"))["settings"]["default_channels"] == [general(admin)]

    # The audit trail of plan 13 4.14 (entries of this workspace only; the setup's own writes aren't audited).
    with platform_session() as db:
        trail = [
            (e.entity_type, e.action, e.entity_id)
            for e in db.scalars(
                select(AuditEntry)
                .where(AuditEntry.organization_id == org_a.id, AuditEntry.entity_type.like("chat%"))
                .order_by(AuditEntry.id)
            )
        ]
    assert trail == [
        ("chat_channel", "create", str(secret["id"])),
        ("chat_channel", "create", str(news["id"])),
        ("chat_settings", "update", trail[2][2]),
        ("chat_channel", "archive", str(news["id"])),
        ("chat_channel", "unarchive", str(news["id"])),
    ]
