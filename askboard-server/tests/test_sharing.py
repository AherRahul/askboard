"""Sharing (plan 06 sections 3.3 to 3.11, 4.1 to 4.6 and 6.1 to 6.4): people with access, public links,
embeds with trusted sites and per-viewer rows, and the public pages they open.

The boards are the two-chart "Sales overview" of test_dashboards (tile "a": revenue per region on the grouped
dataset; tile "b": daily revenue on every row), published, because public pages show the published version.
Only admins can open dashboards until phase 07, so every link uses the admin role.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.core.envelope import ApiError
from app.core.passwords import hash_password
from app.db import platform_session
from app.models import Organization, ShareLink, User
from app.services.accounts import add_member
from app.sharing import links, origins, policy, viewer
from tests.conftest import Api, Org, data, error, signed_in
from tests.test_dashboards import new_dashboard, two_chart_board

SITE = ["https://www.example.com"]
EUROPE = {"region": ["Europe"]}
ASIA = {"region": ["Asia Pacific"]}


def published_board(api: Api) -> int:
    board_id, _, _, _ = two_chart_board(api)
    data(api.patch(f"/dashboards/{board_id}", json={"version": 2, "publish": True}))
    return board_id


def admin_role(api: Api, board_id: int) -> int:
    return int(data(api.get(f"/dashboards/{board_id}/share-options"))["default_role_id"])


def create(api: Api, board_id: int, **body: Any) -> dict[str, Any]:
    body.setdefault("kind", "public")
    body.setdefault("role_id", admin_role(api, board_id))
    response = api.post(f"/dashboards/{board_id}/share-links", json=body)
    assert response.status_code == 201, response.text
    return dict(data(response))


def refused(api: Api, board_id: int, **body: Any) -> dict[str, Any]:
    """The 422 error a link with these settings gets."""
    body.setdefault("kind", "public")
    body.setdefault("role_id", admin_role(api, board_id))
    response = api.post(f"/dashboards/{board_id}/share-links", json=body)
    assert response.status_code == 422, response.text
    return error(response)


def token_of(link: dict[str, Any]) -> str:
    return str(link["url"]).rsplit("/", 1)[1]


def page(visitor: Api, token: str, **headers: str) -> Any:
    return visitor.get(f"/public/dashboards/{token}", headers=headers)


def regions(visitor: Api, token: str, sent: dict[str, Any] | None = None, **headers: str) -> list[str]:
    """The regions tile "a" shows on the public page."""
    response = visitor.post(f"/public/dashboards/{token}/data", json={"filters": sent or {}}, headers=headers)
    tile = {t["key"]: t for t in data(response)["tiles"]}["a"]
    return sorted(r["region"] for r in tile["rows"])


def signed(secret: str, rows: dict[str, Any], **claims: Any) -> dict[str, str]:
    """The header an embedding site's server would send: a viewer token valid for ten minutes."""
    now = int(time.time())
    return {"X-Viewer-Token": viewer.sign(secret, {"rows": rows, "iat": now, "exp": now + 600, **claims})}


# --- Trusted sites (pure) -------------------------------------------------------------------------------------------


def test_sites_are_written_one_way() -> None:
    assert origins.normalize(" HTTPS://WWW.Example.com:443/ ") == "https://www.example.com"
    assert origins.normalize("http://localhost:4100") == "http://localhost:4100"
    assert origins.normalize("https://*.example.org") == "https://*.example.org"
    assert origins.normalize("https://10.0.0.7:8443") == "https://10.0.0.7:8443"
    for bad in ("https://example.com/page", "ftp://example.com", "example.com", "https://*.10.0.0.7",
                "https://300.1.1.1", "https://a.*.example.com", "https://example.com:70000"):  # fmt: skip
        assert origins.normalize(bad) is None, bad


def test_the_site_list_is_checked_line_by_line() -> None:
    sites, problem = origins.parse_sites(["https://a.example", "", "HTTPS://A.EXAMPLE/", "http://localhost:4100"])
    assert (sites, problem) == (["https://a.example", "http://localhost:4100"], None)
    _, bad = origins.parse_sites(["https://a.example", "not a site"])
    assert bad is not None and (bad.line, bad.message) == (2, origins.LINE_PROBLEM.format(line=2))
    _, plain = origins.parse_sites(["http://shop.example"])
    assert plain is not None and plain.line == 1 and "localhost only" in plain.message
    assert origins.parse_sites(["http://app.localhost:5173"])[1] is None
    _, many = origins.parse_sites([f"https://s{n}.example" for n in range(21)])
    assert many is not None and many.message == origins.TOO_MANY


def test_wildcards_match_subdomains_only() -> None:
    assert origins.matches("https://shop.example.org", "https://*.example.org")
    assert origins.matches("https://a.b.example.org", "https://*.example.org")
    assert not origins.matches("https://example.org", "https://*.example.org")
    assert not origins.matches("https://evil-example.org", "https://*.example.org")
    assert not origins.matches("http://shop.example.org", "https://*.example.org")
    assert origins.matches("https://www.example.com:443", "https://www.example.com")
    assert not origins.matches("https://www.example.com:8443", "https://www.example.com")
    assert origins.frame_ancestors(["https://a.example"]) == "frame-ancestors 'self' https://a.example"


# --- Viewer tokens (pure) -------------------------------------------------------------------------------------------

SECRET = "test-secret-for-viewer-tokens"
REGION = {"region": "object"}


def code_of(token: str | None, columns: dict[str, str | None] = REGION, now: int | None = None) -> str:
    with pytest.raises(ApiError) as caught:
        viewer.verify(token, SECRET, columns, now or int(time.time()))
    assert caught.value.status == 401
    return caught.value.code


def test_a_valid_token_gives_the_viewers_rows() -> None:
    now = int(time.time())
    one = viewer.verify(viewer.sign(SECRET, {"rows": {"region": "Europe"}, "exp": now + 60}), SECRET, REGION, now)
    assert one.rows == {"region": ["Europe"]} and one.filters == {} and one.expires_at == now + 60
    token = viewer.sign(SECRET, {"rows": {"id": [42, 57], "region": "Europe"}, "iat": now, "exp": now + 3600,
                                 "filters": EUROPE})  # fmt: skip
    both = viewer.verify(token, SECRET, {"id": "int64"}, now)
    assert both.rows == {"id": [42, 57]} and both.filters == EUROPE  # only the embed's columns are kept


def test_bad_tokens_are_refused() -> None:
    now = int(time.time())
    good = viewer.sign(SECRET, {"rows": {"region": "Europe"}, "iat": now, "exp": now + 600})
    head, body, signature = good.split(".")

    assert code_of(None) == "viewer_token_missing"
    assert code_of("") == "viewer_token_missing"
    assert code_of("not.a-token") == "viewer_token_invalid"
    assert code_of(viewer.sign("another-secret", {"rows": {"region": "Europe"}, "exp": now + 600})) == (
        "viewer_token_invalid"
    )
    other_body = viewer.sign(SECRET, {"rows": {"region": "Africa"}, "exp": now + 600}).split(".")[1]
    assert code_of(f"{head}.{other_body}.{signature}") == "viewer_token_invalid"  # an edited payload
    none_head = viewer._b64(b'{"alg":"none","typ":"JWT"}')
    assert code_of(f"{none_head}.{body}.") == "viewer_token_invalid"
    assert code_of(f"{none_head}.{body}.{signature}") == "viewer_token_invalid"

    def claims(**values: Any) -> str:
        return viewer.sign(SECRET, values)

    assert code_of(claims(rows={"region": "Europe"})) == "viewer_token_invalid"  # no exp
    assert code_of(claims(rows={"region": "Europe"}, exp=now - 1, iat=now - 600)) == "viewer_token_expired"
    assert code_of(claims(rows={"region": "Europe"}, exp=now + 25 * 3600)) == "viewer_token_invalid"
    assert code_of(claims(rows={"region": "Europe"}, iat=now, exp=now + 25 * 3600)) == "viewer_token_invalid"
    assert code_of(claims(rows={"store": "Europe"}, exp=now + 60)) == "viewer_token_invalid"  # column missing
    assert code_of(claims(rows={"region": []}, exp=now + 60)) == "viewer_token_invalid"
    assert code_of(claims(rows={"region": [str(n) for n in range(1001)]}, exp=now + 60)) == "viewer_token_invalid"
    assert code_of(claims(rows={"region": {"$ne": 1}}, exp=now + 60)) == "viewer_token_invalid"
    assert code_of(claims(rows={"region": "Europe"}, exp=now + 60, filters=["x"])) == "viewer_token_invalid"
    assert code_of(claims(rows={"id": "42"}, exp=now + 60), {"id": "int64"}) == "viewer_token_invalid"
    assert code_of(claims(rows={"id": True}, exp=now + 60), {"id": "int64"}) == "viewer_token_invalid"


def test_numeric_types_are_known() -> None:
    for kind in ("int64", "float64", "uint8", "INTEGER", "BIGINT", "numeric(10,2)", "Decimal", "REAL"):
        assert viewer.is_numeric(kind), kind
    for kind in ("object", "string", "datetime64[ns]", "bool", None):
        assert not viewer.is_numeric(kind), kind


def test_expiry_options() -> None:
    assert links.add_month(datetime(2026, 1, 31, 10, tzinfo=UTC)) == datetime(2026, 2, 28, 10, tzinfo=UTC)
    assert links.add_month(datetime(2026, 12, 15, tzinfo=UTC)) == datetime(2027, 1, 15, tzinfo=UTC)
    start = datetime(2026, 3, 1, tzinfo=UTC)
    assert links.expires_at_for("5h", start) == start + timedelta(hours=5)
    assert links.expires_at_for("10d", start) == start + timedelta(days=10)
    assert links.expires_at_for("never", start) is None
    assert links.allowed_expiry("10d", 30) and links.allowed_expiry("never", 1)
    assert not links.allowed_expiry("1m", 30)


# --- Public links ---------------------------------------------------------------------------------------------------


def test_a_public_link_from_create_to_delete(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    options = data(api.get(f"/dashboards/{board_id}/share-options"))
    roles = {r["name"]: r for r in options["roles"]}
    assert (roles["admin"]["can_open"], roles["member"]["can_open"]) == (True, False)
    assert options["default_role_id"] == roles["admin"]["id"]
    assert options["features"] == {"public": True, "embed": True}

    link = create(api, board_id, name="  For the board  ")
    assert (link["name"], link["status"], link["filters_mode"], link["has_password"]) == (
        "For the board", "active", "editable", False,
    )  # fmt: skip
    assert "/s/" in link["url"] and link["code"] is None and link["secret"] is None
    assert (link["open_count"], link["role"]["name"], link["created_by"]["id"]) == (0, "admin", org_a.admin.id)
    token = token_of(link)
    visitor = Api("app.localhost")
    shown = data(page(visitor, token))
    assert (shown["kind"], shown["share"]["id"], shown["embed"]) == ("public", link["id"], None)
    assert [x["id"] for x in data(api.get(f"/dashboards/{board_id}/share-links"))] == [link["id"]]

    renamed = data(api.patch(f"/share-links/{link['id']}", json={"name": "Renamed"}))
    assert (renamed["name"], renamed["url"]) == ("Renamed", link["url"])

    assert data(api.patch(f"/share-links/{link['id']}", json={"is_enabled": False}))["status"] == "off"
    off = page(visitor, token)
    assert off.status_code == 404 and error(off)["code"] == "link_not_found"
    data(api.patch(f"/share-links/{link['id']}", json={"is_enabled": True}))
    assert page(visitor, token).status_code == 200

    fresh = data(api.post(f"/share-links/{link['id']}/replace"))
    assert fresh["url"] != link["url"] and fresh["name"] == "Renamed"
    assert page(visitor, token).status_code == 404  # the old address stops at once
    assert page(visitor, token_of(fresh)).status_code == 200

    outsider = signed_in(org_b)
    assert outsider.patch(f"/share-links/{link['id']}", json={"name": "Mine"}).status_code == 404
    assert outsider.get(f"/dashboards/{board_id}/share-links").status_code == 404
    assert signed_in(org_a, "member").get(f"/dashboards/{board_id}/share-links").status_code == 403

    assert data(api.delete(f"/share-links/{link['id']}")) == {"id": link["id"], "deleted": True}
    assert page(visitor, token_of(fresh)).status_code == 404
    assert data(api.get(f"/dashboards/{board_id}/share-links")) == []
    assert api.delete(f"/share-links/{link['id']}").status_code == 404


def test_link_settings_are_checked(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    roles = {r["name"]: r["id"] for r in data(api.get(f"/dashboards/{board_id}/share-options"))["roles"]}

    def code(**body: Any) -> str:
        return str(refused(api, board_id, **body)["code"])

    assert code(role_id=roles["member"]) == "role_cannot_open"
    assert code(role_id=999_999) == "role_not_found"
    assert code(filters_mode="locked") == "filters_not_set"
    assert code(filters_mode="locked", filter_state={"nope": ["x"]}) == "filters_not_set"
    assert code(password="short") == "password_too_short"
    assert code(kind="embed", filters_mode="locked", filter_state=EUROPE, trusted_origins=SITE) == (
        "filters_mode_invalid"
    )
    monkeypatch.setattr(policy, "max_expiry_days", lambda db: 7)
    assert code(expires_in="10d") == "expiry_too_long"
    monkeypatch.setitem(policy.LIMITS, "public", 1)
    create(api, board_id)
    assert code() == "too_many_links"


def test_filter_modes(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    visitor = Api("app.localhost")

    editable = token_of(create(api, board_id))
    assert len(regions(visitor, editable)) == 6 and regions(visitor, editable, EUROPE) == ["Europe"]

    locked_link = create(api, board_id, filters_mode="locked", filter_state={**EUROPE, "nope": ["x"]})
    assert locked_link["filter_state"] == EUROPE  # only the dashboard's own filters are kept
    locked = token_of(locked_link)
    shown = data(page(visitor, locked))
    assert (shown["filters_mode"], shown["fixed_values"]) == ("locked", EUROPE)
    assert regions(visitor, locked) == ["Europe"]
    assert regions(visitor, locked, ASIA) == ["Europe"]  # what the visitor sends is ignored

    fixed = token_of(create(api, board_id, filters_mode="fixed"))
    assert len(regions(visitor, fixed, EUROPE)) == 6  # the dashboard's defaults, whatever is sent


def test_a_password_protects_the_link(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    link = create(api, board_id, password="open-sesame")
    assert link["has_password"] is True
    token = token_of(link)
    visitor = Api("app.localhost")

    locked = data(page(visitor, token))
    assert locked["requires_password"] is True and locked["tiles"] == [] and locked["filters"] == []
    assert locked["dashboard"]["name"] == "Sales overview"
    blocked = visitor.post(f"/public/dashboards/{token}/data", json={})
    assert blocked.status_code == 401 and error(blocked)["code"] == "password_required"
    wrong = visitor.post(f"/public/dashboards/{token}/unlock", json={"password": "guess"})
    assert wrong.status_code == 401 and error(wrong)["code"] == "password_wrong"

    assert data(visitor.post(f"/public/dashboards/{token}/unlock", json={"password": "open-sesame"})) == {
        "unlocked": True
    }
    assert visitor.cookie("dv_unlock")
    opened = data(page(visitor, token))
    assert opened["requires_password"] is False and len(opened["tiles"]) == 2
    assert len(regions(visitor, token)) == 6

    # A new password ends every unlock at once; removing it opens the link to everyone.
    data(api.patch(f"/share-links/{link['id']}", json={"password": "new-sesame"}))
    assert data(page(visitor, token))["requires_password"] is True
    assert data(api.patch(f"/share-links/{link['id']}", json={"password": None}))["has_password"] is False
    assert data(page(Api("app.localhost"), token))["requires_password"] is False


def test_too_many_password_tries_wait_15_minutes(org_a: Org) -> None:
    api = signed_in(org_a)
    token = token_of(create(api, published_board(api), password="open-sesame"))
    stranger = Api("app.localhost")
    for _ in range(5):
        assert stranger.post(f"/public/dashboards/{token}/unlock", json={"password": "guess"}).status_code == 401
    stopped = stranger.post(f"/public/dashboards/{token}/unlock", json={"password": "open-sesame"})
    assert stopped.status_code == 429 and error(stopped)["code"] == "too_many_attempts"
    assert int(stopped.headers["Retry-After"]) > 0


def test_an_expired_link_says_so(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    link = create(api, board_id, expires_in="5h")
    expires = datetime.fromisoformat(link["expires_at"])
    assert timedelta(hours=4, minutes=59) < expires - datetime.now(UTC) <= timedelta(hours=5)
    token = token_of(link)
    visitor = Api("app.localhost")
    assert page(visitor, token).status_code == 200

    with platform_session() as db:
        row = db.get(ShareLink, link["id"])
        assert row is not None
        row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    expired = page(visitor, token)
    assert expired.status_code == 410 and error(expired)["code"] == "link_expired"
    assert data(api.get(f"/dashboards/{board_id}/share-links"))[0]["status"] == "expired"
    assert data(api.patch(f"/share-links/{link['id']}", json={"expires_in": "never"}))["status"] == "active"
    assert page(visitor, token).status_code == 200


def test_archived_and_deleted_dashboards_close_their_links(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    token = token_of(create(api, board_id))
    visitor = Api("app.localhost")
    data(api.patch(f"/dashboards/{board_id}", json={"is_archived": True}))
    assert error(page(visitor, token))["code"] == "link_not_found"
    data(api.patch(f"/dashboards/{board_id}", json={"is_archived": False}))
    assert page(visitor, token).status_code == 200
    api.delete(f"/dashboards/{board_id}")
    assert page(visitor, token).status_code == 404


def test_opens_count_once_per_visitor_per_half_hour(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    token = token_of(create(api, board_id))
    visitor = Api("app.localhost")

    def opened(who: str, link_token: str = token) -> bool:
        reply = visitor.post(f"/public/dashboards/{link_token}/opens", json={"visitor_id": who})
        return bool(data(reply)["counted"])

    assert [opened("v-1"), opened("v-1"), opened("v-2"), opened("  ")] == [True, False, True, False]
    listed = data(api.get(f"/dashboards/{board_id}/share-links"))[0]
    assert listed["open_count"] == 2 and listed["last_opened_at"] is not None
    protected = token_of(create(api, board_id, password="open-sesame"))
    assert opened("v-1", protected) is False  # not until the visitor unlocks it


# --- Embeds ---------------------------------------------------------------------------------------------------------


def test_embeds_trust_only_their_sites(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    assert refused(api, board_id, kind="embed")["code"] == "origins_required"
    bad = refused(api, board_id, kind="embed", trusted_origins=["https://ok.example", "not a site"])
    assert (bad["code"], bad["details"]["line"]) == ("origin_invalid", 2)
    assert refused(api, board_id, kind="embed", trusted_origins=["http://shop.example"])["details"]["line"] == 1

    embed = create(
        api, board_id, kind="embed", password="ignored-here",
        trusted_origins=["https://www.example.com", "", "http://localhost:4100", "HTTPS://WWW.EXAMPLE.COM/"],
    )  # fmt: skip
    assert embed["trusted_origins"] == ["https://www.example.com", "http://localhost:4100"]
    assert embed["has_password"] is False and "/embed/dashboards/" in embed["url"]
    assert embed["code"].startswith(f'<iframe src="{embed["url"]}"')
    token = token_of(embed)
    frame = "frame-ancestors 'self' https://www.example.com http://localhost:4100"
    visitor = Api("app.localhost")
    shown = page(visitor, token)
    assert shown.headers["Content-Security-Policy"] == frame
    assert data(shown)["embed"] == {
        "viewer_rows": False, "filters_fixed": False,
        "trusted_origins": ["https://www.example.com", "http://localhost:4100"],
    }  # fmt: skip
    assert data(visitor.get(f"/public/embeds/{token}/frame-policy"))["policy"] == frame
    assert data(visitor.get("/public/embeds/nothing/frame-policy"))["policy"] == "frame-ancestors 'self'"
    public = token_of(create(api, board_id))
    assert data(visitor.get(f"/public/embeds/{public}/frame-policy"))["policy"] == "frame-ancestors 'self'"

    # An embed with fixed filters keeps what its host page sends: the viewer token is the boundary.
    fixed = token_of(create(api, board_id, kind="embed", filters_mode="fixed", trusted_origins=SITE))
    assert data(page(visitor, fixed))["embed"]["filters_fixed"] is True
    assert regions(visitor, fixed, EUROPE) == ["Europe"]


def test_per_viewer_rows(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    choices = data(api.get(f"/dashboards/{board_id}/share-options"))["viewer"]
    columns = {c["name"]: c for c in choices["columns"]}
    assert choices["chart_count"] == 2
    assert (columns["region"]["charts"], columns["region"]["missing"]) == (2, [])
    assert (columns["id"]["charts"], columns["id"]["missing"]) == (1, ["Revenue by region"])

    def wish(*names: str) -> dict[str, Any]:
        return {"kind": "embed", "trusted_origins": SITE, "viewer_rows": {"enabled": True, "columns": list(names)}}

    assert refused(api, board_id, **wish())["code"] == "viewer_columns_required"
    assert refused(api, board_id, **wish("store_id"))["code"] == "viewer_column_unknown"
    embed = create(api, board_id, **wish("region"))
    secret = embed["secret"]
    assert secret and embed["viewer_rows"] == {"enabled": True, "columns": ["region"]}
    assert data(api.get(f"/share-links/{embed['id']}/secret"))["secret"] == secret
    token = token_of(embed)
    visitor = Api("app.localhost")

    nobody = page(visitor, token)
    assert nobody.status_code == 401 and error(nobody)["code"] == "viewer_token_missing"
    europe = signed(secret, {"region": "Europe"})
    assert data(page(visitor, token, **europe))["embed"]["viewer_rows"] is True
    assert regions(visitor, token, **europe) == ["Europe"]
    assert regions(visitor, token, ASIA, **europe) == []  # a filter never widens the viewer's rows
    two = signed(secret, {"region": ["Europe", "Africa"]})
    assert regions(visitor, token, **two) == ["Africa", "Europe"]
    options = data(visitor.post(f"/public/dashboards/{token}/filters/region/options", json={}, headers=two))
    assert sorted(o["value"] for o in options["options"]) == ["Africa", "Europe"]
    pinned = signed(secret, {"region": "Europe"}, filters=EUROPE)
    assert data(page(visitor, token, **pinned))["fixed_values"] == EUROPE

    head, _, signature = europe["X-Viewer-Token"].split(".")
    forged = viewer.sign("guess", {"rows": {"region": "Asia Pacific"}, "exp": int(time.time()) + 60}).split(".")[1]
    edited = page(visitor, token, **{"X-Viewer-Token": f"{head}.{forged}.{signature}"})
    assert edited.status_code == 401 and error(edited)["code"] == "viewer_token_invalid"
    now = int(time.time())
    late = page(visitor, token, **signed(secret, {"region": "Europe"}, iat=now - 700, exp=now - 60))
    assert late.status_code == 401 and error(late)["code"] == "viewer_token_expired"

    # "Open as this viewer" signs a ten-minute token here.
    incomplete = api.post(f"/share-links/{embed['id']}/preview-viewer", json={"rows": {}})
    assert incomplete.status_code == 422 and error(incomplete)["code"] == "rows_incomplete"
    url = data(api.post(f"/share-links/{embed['id']}/preview-viewer", json={"rows": {"region": "Europe"}}))["url"]
    assert url.startswith(f"{embed['url']}#viewer=")
    assert regions(visitor, token, **{"X-Viewer-Token": url.split("#viewer=", 1)[1]}) == ["Europe"]

    # A new secret ends the old tokens at once.
    rotated = data(api.post(f"/share-links/{embed['id']}/secret"))
    assert rotated["secret"] != secret and rotated["rotated_at"]
    assert page(visitor, token, **europe).status_code == 401
    assert page(visitor, token, **signed(rotated["secret"], {"region": "Europe"})).status_code == 200

    # Turning the rows off drops the secret, and the embed opens for anyone on its sites.
    data(api.patch(f"/share-links/{embed['id']}", json={"viewer_rows": {"enabled": False, "columns": []}}))
    assert api.get(f"/share-links/{embed['id']}/secret").status_code == 404
    assert page(visitor, token).status_code == 200


def test_a_chart_without_the_viewer_column_shows_nothing(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id = published_board(api)
    embed = create(
        api, board_id, kind="embed", trusted_origins=SITE, viewer_rows={"enabled": True, "columns": ["id"]}
    )  # fmt: skip
    token, visitor = token_of(embed), Api("app.localhost")
    headers = signed(embed["secret"], {"id": [1, 2, 3]})
    reply = visitor.post(f"/public/dashboards/{token}/data", json={}, headers=headers)
    tiles = {t["key"]: t for t in data(reply)["tiles"]}
    assert (tiles["a"]["status"], tiles["a"]["rows"]) == ("no_viewer_column", [])
    assert tiles["b"]["status"] == "ok" and tiles["b"]["rows"]
    # The region filter reads the grouped dataset, which has no id column either.
    options = data(visitor.post(f"/public/dashboards/{token}/filters/region/options", json={}, headers=headers))
    assert options["options"] == []
    text = page(visitor, token, **signed(embed["secret"], {"id": "1"}))  # id holds numbers
    assert text.status_code == 401 and error(text)["code"] == "viewer_token_invalid"
    typed = data(api.post(f"/share-links/{embed['id']}/preview-viewer", json={"rows": {"id": "42"}}))["url"]
    assert page(visitor, token, **{"X-Viewer-Token": typed.split("#viewer=", 1)[1]}).status_code == 200


# --- People with access ---------------------------------------------------------------------------------------------


def second_admin(org: Org) -> int:
    with platform_session() as db:
        organization = db.get(Organization, org.id)
        assert organization is not None
        user = User(
            email="nila@bluebird.example", first_name="Nila", last_name="Rao",
            password_hash=hash_password("Correct-Horse-9"), is_email_verified=True,
        )  # fmt: skip
        db.add(user)
        db.flush()
        add_member(db, organization, user, "admin")
        db.commit()
        return int(user.id)


def test_people_with_access(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    board_id = new_dashboard(api)["id"]
    access = data(api.get(f"/dashboards/{board_id}/access"))
    assert access["owner"]["user_id"] == org_a.admin.id and access["users"] == []
    assert [r["name"] for r in access["inherited"]] == ["admin"]

    found = data(api.get(f"/dashboards/{board_id}/access/candidates?q=vikram"))
    assert [p["user_id"] for p in found] == [org_a.member.id] and found[0]["role_can_open"] is False
    members_only = api.put(f"/dashboards/{board_id}/access/users/{org_a.member.id}", json={"level": "view"})
    assert members_only.status_code == 422 and error(members_only)["code"] == "role_cannot_open"
    owner = api.put(f"/dashboards/{board_id}/access/users/{org_a.admin.id}", json={"level": "view"})
    assert owner.status_code == 422 and error(owner)["code"] == "is_owner"
    keep = api.delete(f"/dashboards/{board_id}/access/users/{org_a.admin.id}")
    assert keep.status_code == 409 and error(keep)["code"] == "cannot_remove_owner"
    elsewhere = api.put(f"/dashboards/{board_id}/access/users/{org_b.admin.id}", json={"level": "view"})
    assert elsewhere.status_code == 404

    nila = second_admin(org_a)
    granted = data(api.put(f"/dashboards/{board_id}/access/users/{nila}", json={"level": "edit"}))
    assert (granted["user_id"], granted["level"], granted["role_can_edit"]) == (nila, "edit", True)
    data(api.put(f"/dashboards/{board_id}/access/users/{nila}", json={"level": "view"}))
    listed = data(api.get(f"/dashboards/{board_id}/access"))["users"]
    assert [(p["user_id"], p["level"]) for p in listed] == [(nila, "view")]
    assert data(api.get(f"/dashboards/{board_id}/access/candidates?q=nila"))[0]["level"] == "view"

    assert api.delete(f"/dashboards/{board_id}/access/users/{nila}").status_code == 200
    assert data(api.get(f"/dashboards/{board_id}/access"))["users"] == []
