"""TV screens (plan 06 sections 3.14 to 3.17, 4.9 and 6.6): pairing with a code, the playlist and the TV's own
calls with its device token, pause, "Connect a TV", removal, and the chooser leaving the workspace.

The board is the two-chart "Sales overview" of test_dashboards (tile "a": revenue per region; tile "b": daily
revenue), published.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import select, update

from app.core import clock
from app.core.passwords import hash_password
from app.db import platform_session
from app.models import Membership, Organization, TvPairingCode, TvScreen, User
from app.services.accounts import add_member
from app.sharing import policy, tv
from tests.conftest import Api, Org, data, error, signed_in
from tests.test_dashboards import new_dashboard
from tests.test_sharing import published_board


def new_code(visitor: Api) -> dict[str, Any]:
    response = visitor.post("/public/tv/code")
    assert response.status_code == 201, response.text
    return dict(data(response))


def claim(visitor: Api, secret: str) -> Any:
    return visitor.post("/public/tv/claim", json={"claim": secret})


def add_tv(api: Api, code: str, dashboard_ids: list[int], **body: Any) -> Any:
    return api.post("/tv-screens", json={"code": code, "name": "Reception", "dashboard_ids": dashboard_ids, **body})


def as_tv(token: str) -> dict[str, str]:
    return {"Authorization": f"TV {token}"}


def paired(api: Api, visitor: Api, dashboard_ids: list[int], **body: Any) -> tuple[dict[str, Any], str]:
    """A TV added with a fresh code; its device token from the claim."""
    code = new_code(visitor)
    response = add_tv(api, code["code"], dashboard_ids, **body)
    assert response.status_code == 201, response.text
    token = data(claim(visitor, code["claim"]))["token"]
    assert isinstance(token, str) and len(token) == 43
    return dict(data(response)), token


# --- Codes (pure) ----------------------------------------------------------------------------------------------------


def test_codes_avoid_look_alikes() -> None:
    for _ in range(200):
        code = tv._random_code()
        assert len(code) == 6
        assert not set(code) & set("0O1IL"), code


# --- Pairing ----------------------------------------------------------------------------------------------------------


def test_a_tv_pairs_with_its_code(org_a: Org, root: Api) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)

    code = new_code(root)
    assert len(code["code"]) == 6 and len(code["claim"]) == 43 and code["expires_in"] == 600
    # Nobody has added it yet.
    assert data(claim(root, code["claim"])) == {"token": None}

    # A wrong code is refused with the dialog's message; any case and spaces are fine for the right one.
    refused = add_tv(api, "ZZZZZZ", [board_id])
    assert refused.status_code == 422
    assert (error(refused)["code"], error(refused)["message"]) == ("code_invalid", tv.CODE_INVALID)
    typed = f" {code['code'][:3].lower()} {code['code'][3:]} "
    response = add_tv(api, typed, [board_id])
    assert response.status_code == 201, response.text
    screen = data(response)
    assert screen["name"] == "Reception" and screen["page_seconds"] == 30 and screen["refresh_minutes"] == 5
    assert screen["dashboards"] == [{"id": board_id, "name": "Sales overview", "slug": screen["dashboards"][0]["slug"]}]
    assert screen["role"]["name"] == "admin"
    assert screen["configured_by"]["id"] == org_a.admin.id

    # The next claim hands over the device token, once.
    token = data(claim(root, code["claim"]))["token"]
    assert isinstance(token, str)
    assert data(claim(root, code["claim"])) == {"token": None}
    # The code is single use.
    assert error(add_tv(api, code["code"], [board_id]))["code"] == "code_invalid"

    # The TV plays the board as published, and marks itself seen.
    playlist = data(root.get("/public/tv/playlist", headers=as_tv(token)))
    assert playlist["screen"] == {"name": "Reception", "is_enabled": True, "page_seconds": 30, "refresh_minutes": 5}
    assert [d["id"] for d in playlist["dashboards"]] == [board_id]
    assert {t["key"] for t in playlist["dashboards"][0]["tiles"]} == {"a", "b"}
    reply = root.post(f"/public/tv/dashboards/{board_id}/data", json={}, headers=as_tv(token))
    tiles = {t["key"]: t for t in data(reply)["tiles"]}
    assert tiles["a"]["rows"]
    listed = data(api.get("/tv-screens"))
    assert [(s["name"], s["status"]) for s in listed] == [("Reception", "playing")]


def test_codes_expire(org_a: Org, root: Api) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    code = new_code(root)
    with platform_session() as db:
        db.execute(
            update(TvPairingCode)
            .where(TvPairingCode.code == code["code"])
            .values(expires_at=clock.now() - timedelta(seconds=1))
        )
        db.commit()
    expired = claim(root, code["claim"])
    assert expired.status_code == 410 and error(expired)["code"] == "code_expired"
    assert error(add_tv(api, code["code"], [board_id]))["code"] == "code_invalid"
    assert error(claim(root, "not-a-claim"))["code"] == "code_not_found"


def test_the_playlist_is_checked(org_a: Org, org_b: Org, root: Api, monkeypatch: Any) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    other = new_dashboard(signed_in(org_b), name="Not theirs")["id"]
    code = new_code(root)["code"]

    def refused(**body: Any) -> str:
        response = api.post(
            "/tv-screens", json={"code": code, "name": "Reception", "dashboard_ids": [board_id], **body}
        )
        assert response.status_code == 422, response.text
        return str(error(response)["code"])

    assert refused(name="  ") == "name_required"
    assert refused(name="x" * 61) == "name_too_long"
    assert refused(dashboard_ids=[]) == "dashboards_required"
    assert refused(dashboard_ids=list(range(1, 22))) == "too_many_dashboards"
    assert refused(dashboard_ids=[other]) == "dashboard_not_found"  # another workspace's board
    assert refused(page_seconds=7) == "page_seconds_invalid"
    assert refused(refresh_minutes=1) == "refresh_too_fast"
    assert refused(refresh_minutes=7) == "refresh_invalid"
    member_role = next(r["id"] for r in data(api.get("/tv-screens/options"))["roles"] if r["name"] == "member")
    assert refused(role_id=member_role) == "role_cannot_open"

    options = data(api.get("/tv-screens/options"))
    assert options["page_seconds"] == [10, 20, 30, 45, 60, 120, 300]
    assert options["refresh_minutes"] == [5, 10, 15, 30, 60]
    assert options["max_dashboards"] == 20 and options["screens"] == 0

    # The workspace's limit.
    monkeypatch.setitem(policy.LIMITS, "tv_screens", 1)
    paired(api, root, [board_id])
    assert error(add_tv(api, new_code(root)["code"], [board_id]))["code"] == "too_many_tvs"


def test_members_and_other_workspaces_cannot_manage_tvs(org_a: Org, org_b: Org, root: Api) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    screen, _ = paired(api, root, [board_id])
    member = signed_in(org_a, "member")
    assert member.get("/tv-screens").status_code == 403
    assert add_tv(member, new_code(root)["code"], [board_id]).status_code == 403
    stranger = signed_in(org_b)
    assert data(stranger.get("/tv-screens")) == []
    assert stranger.patch(f"/tv-screens/{screen['id']}", json={"name": "Mine"}).status_code == 404
    assert stranger.delete(f"/tv-screens/{screen['id']}").status_code == 404


# --- Device calls -----------------------------------------------------------------------------------------------------


def test_the_tv_needs_its_own_token(org_a: Org, root: Api) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    other_board = new_dashboard(api, name="Not on the TV")["id"]
    _, token = paired(api, root, [board_id])
    for headers in ({}, {"Authorization": "TV nope"}, {"Authorization": f"Bearer {token}"}):
        response = root.get("/public/tv/playlist", headers=headers)
        assert response.status_code == 401 and error(response)["code"] == "tv_revoked"
    off_list = root.post(f"/public/tv/dashboards/{other_board}/data", json={}, headers=as_tv(token))
    assert off_list.status_code == 404 and error(off_list)["code"] == "not_on_tv"


def test_pause_edit_connect_and_remove(org_a: Org, root: Api) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    second = new_dashboard(api, name="Second board")["id"]
    screen, token = paired(api, root, [board_id])

    # Pause: the playlist empties, data calls stop, the page says "paused".
    paused = data(api.patch(f"/tv-screens/{screen['id']}", json={"is_enabled": False}))
    assert paused["status"] == "paused"
    playlist = data(root.get("/public/tv/playlist", headers=as_tv(token)))
    assert playlist["screen"]["is_enabled"] is False and playlist["dashboards"] == []
    stopped = root.post(f"/public/tv/dashboards/{board_id}/data", json={}, headers=as_tv(token))
    assert stopped.status_code == 409 and error(stopped)["code"] == "tv_paused"
    data(api.patch(f"/tv-screens/{screen['id']}", json={"is_enabled": True}))

    # Edit: a new order, page time and refresh reach the TV on its next heartbeat.
    edited = data(
        api.patch(
            f"/tv-screens/{screen['id']}",
            json={"name": "Lobby", "dashboard_ids": [second, board_id], "page_seconds": 60, "refresh_minutes": 15},
        )
    )
    assert edited["name"] == "Lobby" and [d["id"] for d in edited["dashboards"]] == [second, board_id]
    playlist = data(root.get("/public/tv/playlist", headers=as_tv(token)))
    assert [d["id"] for d in playlist["dashboards"]] == [second, board_id]
    assert playlist["screen"]["page_seconds"] == 60 and playlist["screen"]["refresh_minutes"] == 15

    # A dashboard deleted later just drops out of the playlist.
    data(api.delete(f"/dashboards/{second}"))
    playlist = data(root.get("/public/tv/playlist", headers=as_tv(token)))
    assert [d["id"] for d in playlist["dashboards"]] == [board_id]

    # Connect a TV: the new TV gets the playlist, the old one goes back to a code.
    code = new_code(root)
    connected = data(api.post(f"/tv-screens/{screen['id']}/connect", json={"code": code["code"]}))
    assert connected["status"] == "playing"
    new_token = data(claim(root, code["claim"]))["token"]
    assert root.get("/public/tv/playlist", headers=as_tv(token)).status_code == 401
    assert root.get("/public/tv/playlist", headers=as_tv(new_token)).status_code == 200

    # Remove: the TV's token stops working.
    assert data(api.delete(f"/tv-screens/{screen['id']}")) == {"id": screen["id"], "deleted": True}
    assert root.get("/public/tv/playlist", headers=as_tv(new_token)).status_code == 401
    assert data(api.get("/tv-screens")) == []


def test_status_offline_and_waiting() -> None:
    now = clock.now()
    screen = TvScreen(name="Reception", role_id=1, is_enabled=True)
    assert tv.status_of(screen, True, now) == "waiting"
    screen.device_token_hash = b"x"
    screen.paired_at = now - timedelta(minutes=10)
    assert tv.status_of(screen, True, now) == "offline"
    screen.last_seen_at = now - timedelta(minutes=2)
    assert tv.status_of(screen, True, now) == "playing"
    screen.last_seen_at = now - timedelta(minutes=4)
    assert tv.status_of(screen, True, now) == "offline"
    assert tv.status_of(screen, False, now) == "needs_setup"
    screen.is_enabled = False
    assert tv.status_of(screen, True, now) == "paused"


def test_the_tv_stops_when_its_chooser_leaves(org_a: Org, root: Api) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    screen, token = paired(api, root, [board_id])

    # Another admin saves the playlist: they become its chooser.
    with platform_session() as db:
        organization = db.get(Organization, org_a.id)
        assert organization is not None
        user = User(
            email="nila@bluebird.example", first_name="Nila", last_name="Rao",
            password_hash=hash_password("Correct-Horse-9"), is_email_verified=True,
        )  # fmt: skip
        db.add(user)
        db.flush()
        add_member(db, organization, user, "admin")
        db.commit()
        nila = int(user.id)
    other = Api(org_a.host)
    assert other.login("nila@bluebird.example", "Correct-Horse-9").status_code == 200
    saved = data(other.patch(f"/tv-screens/{screen['id']}", json={"dashboard_ids": [board_id]}))
    assert saved["configured_by"] == {"id": nila, "name": "Nila Rao"}

    # They leave the workspace: the TV stops until someone saves the playlist again.
    with platform_session() as db:
        membership = db.scalar(select(Membership).where(Membership.user_id == nila))
        assert membership is not None
        membership.is_active = False
        db.commit()
    stopped = root.get("/public/tv/playlist", headers=as_tv(token))
    assert stopped.status_code == 409 and error(stopped)["code"] == "tv_needs_setup"
    assert data(api.get("/tv-screens"))[0]["status"] == "needs_setup"
    data(api.patch(f"/tv-screens/{screen['id']}", json={"dashboard_ids": [board_id]}))
    assert root.get("/public/tv/playlist", headers=as_tv(token)).status_code == 200


def test_no_dashboard_takes_the_tv_screens_address(org_a: Org) -> None:
    # /app/dashboards/tv is the TV screens page, so a dashboard called "TV" gets another address.
    assert new_dashboard(signed_in(org_a), name="TV")["slug"] == "tv-2"
