"""The example dashboards (plan 05 sections 3.37 and 4.13).

Seeding twice changes nothing, the examples workspace has nobody in it, every tile of every example loads
through its public link without signing in (from the cache the seed warmed), filters work on the public page,
and the next month's refresh moves the dates forward without adding anything.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select

from app.core import clock
from app.db import Base, get_engine, platform_session
from app.examples.seed import EXAMPLE_LINK_TOKENS, EXAMPLES_ORG_SLUG, refresh, seed
from app.examples.specs import EXAMPLES
from app.models import Dashboard, Membership, Organization, WorkspacePreferences
from tests.conftest import Api, data

SEED_DAY = datetime(2026, 12, 23, 9, 30, tzinfo=UTC)
TOKENS = {slug: token for token, slug in EXAMPLE_LINK_TOKENS.items()}
TILES = {
    "Sales pipeline (sample)": 10,
    "SaaS metrics (sample)": 8,
    "Online store (sample)": 9,
    "Budget vs actual (sample)": 9,
    "Marketing campaigns (sample)": 9,
    "Customer support (sample)": 9,
    "Inventory and stock (sample)": 9,
}


def row_counts() -> dict[str, int]:
    """Rows in every table, to show a second seed adds and removes nothing."""
    with get_engine().connect() as conn:
        return {
            table.name: int(conn.execute(select(func.count()).select_from(table)).scalar_one())
            for table in Base.metadata.sorted_tables
        }


def tiles_of(visitor: Api, token: str, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    response = visitor.post(f"/public/dashboards/{token}/data", json={"filters": filters or {}})
    assert response.status_code == 200, response.text
    tiles: list[dict[str, Any]] = data(response)["tiles"]
    return tiles


def failures(tiles: list[dict[str, Any]]) -> list[str]:
    return [f"{t['key']}: {t.get('error')}" for t in tiles if t["status"] != "ok"]


def test_seeding_twice_changes_nothing_and_every_tile_opens_without_signing_in() -> None:
    clock.freeze(SEED_DAY)
    first = seed()
    assert first is not None and first.tile_errors == [], first and first.tile_errors
    assert first.end_month == date(2026, 11, 1)  # the last full month before the seed day
    assert [e.name for e in first.examples] == list(TILES)
    assert first.tiles_ok == sum(TILES.values()) == 63
    for example in first.examples:
        assert TOKENS[example.slug] == example.token and example.rows > 0
    counts = row_counts()

    again = seed()
    assert again is not None and again.tile_errors == []
    assert [e.changes for e in again.examples] == [[]] * len(EXAMPLES)
    assert row_counts() == counts

    with platform_session() as db:
        org = db.scalar(select(Organization).where(Organization.slug == EXAMPLES_ORG_SLUG))
        assert org is not None and org.name == "AlgoInsight Examples"
        members = db.scalar(select(func.count()).select_from(Membership).where(Membership.organization_id == org.id))
        assert members == 0  # nobody can sign in to it
        prefs = db.get(WorkspacePreferences, org.id)
        assert prefs is not None and prefs.locale == "en-IN"
        boards = db.scalars(select(Dashboard).where(Dashboard.organization_id == org.id)).all()
        assert sorted(b.slug for b in boards) == sorted(EXAMPLE_LINK_TOKENS.values())
        assert {b.publish_state for b in boards} == {"published"} and {b.created_by for b in boards} == {None}

    visitor = Api("app.localhost")  # no session at all
    for example in EXAMPLES:
        token = TOKENS[example.slug]
        page = visitor.get(f"/public/dashboards/{token}")
        assert page.status_code == 200, page.text
        shown = data(page)
        assert shown["dashboard"]["name"] == example.name
        assert len(shown["tiles"]) == TILES[example.name]
        tiles = tiles_of(visitor, token)
        assert len(tiles) == TILES[example.name]
        assert failures(tiles) == [], example.name
        assert all(t["cached"] for t in tiles), example.name  # the seed warmed every tile
        assert all(t["row_count"] > 0 for t in tiles), example.name


def test_filters_work_on_the_public_page() -> None:
    clock.freeze(SEED_DAY)
    seed()
    visitor = Api("app.localhost")
    token = TOKENS["online-store-sample"]
    options = data(visitor.post(f"/public/dashboards/{token}/filters/category/options", json={}))["options"]
    assert len(options) >= 2
    picked = options[0]["value"]
    everything = {t["key"]: t for t in tiles_of(visitor, token)}
    narrowed = {t["key"]: t for t in tiles_of(visitor, token, {"category": [picked]})}
    assert failures(list(narrowed.values())) == []
    assert all(t["filtered"] for t in narrowed.values())
    assert narrowed["revenue"]["rows"] != everything["revenue"]["rows"]
    # A date range on every example that has one: the tiles still load.
    for example in EXAMPLES:
        dated = [f for f in example.filters if f.kind == "date_range"]
        for f in dated:
            tiles = tiles_of(visitor, TOKENS[example.slug], {f.key: {"from": "2026-01-01", "to": "2026-06-30"}})
            assert failures(tiles) == [], example.name


def test_the_monthly_refresh_rolls_the_dates_forward() -> None:
    assert refresh() is None  # nothing to refresh where the examples were never seeded
    clock.freeze(SEED_DAY)
    seed()
    counts = row_counts()
    visitor = Api("app.localhost")
    token = TOKENS["online-store-sample"]

    def newest_month() -> str:
        trend = next(t for t in tiles_of(visitor, token) if t["key"] == "trend")
        return max(str(row["order_month"])[:7] for row in trend["rows"])

    assert newest_month() == "2026-11"

    clock.freeze(datetime(2027, 1, 1, 0, 30, tzinfo=UTC))  # the beat's run on the 1st
    summary = refresh()
    assert summary is not None and summary["end_month"] == "2026-12-01" and summary["tile_errors"] == []
    assert summary["changed"] == [e.name for e in EXAMPLES]
    after = row_counts()
    # New files and dataset versions only: no new datasets, charts or dashboard versions.
    assert {k: v for k, v in after.items() if after[k] != counts[k]} == {}
    assert newest_month() == "2026-12"
    clock.advance(timedelta(days=3))
    assert refresh() == {"end_month": "2026-12-01", "changed": [], "tile_errors": []}  # same month: unchanged
