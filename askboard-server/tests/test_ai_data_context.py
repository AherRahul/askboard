"""Data Context (plan 08 sections 3.17 to 3.19, 4.13 and 6.10): the tables list and readiness, Read Columns &
Sample Values (values kept or only counted, personal data never sampled, re-reads keep the text), saving,
the rights, the audit rows, other workspaces, and what the Knows snapshot reads (`knows_inputs`)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.ai import context
from app.ai.tools.base import Caller
from app.ai.tools.runner import build_auth, org_session
from app.db import platform_session
from app.models import AuditEntry, DataContextColumn
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.test_sqllab import CATEGORIES, REGIONS, upload_demo

DEMO_TABLE = "demo_sales"


def tables(api: Api, connection_id: int) -> dict[str, Any]:
    return dict(data(api.get(f"/connections/{connection_id}/context/tables")))


def detail(api: Api, connection_id: int, table: str = DEMO_TABLE) -> dict[str, Any]:
    return dict(data(api.get(f"/connections/{connection_id}/context/tables/{table}")))


def sync(api: Api, connection_id: int, table: str = DEMO_TABLE) -> dict[str, Any]:
    response = api.post(f"/connections/{connection_id}/context/tables/{table}/sync")
    assert response.status_code == 200, response.text
    return dict(data(response))


def save(api: Api, connection_id: int, body: dict[str, Any], table: str = DEMO_TABLE) -> Any:
    return api.put(f"/connections/{connection_id}/context/tables/{table}", json=body)


def by_name(table: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["name"]: c for c in table["columns"]}


def upload_people(api: Api) -> int:
    """A file with personal data: two columns named like it, one whose values are all email addresses."""
    lines = ["id,customer_email,phone,contact,region"]
    for i in range(30):
        lines.append(f"{i + 1},person{i}@example.com,+91 98765 4{i:04d},someone{i}@mail.example,{REGIONS[i % 3]}")
    response = api.post(
        "/connections/upload",
        data={"name": "people", "db_type": "csv"},
        files={"file": ("people.csv", ("\n".join(lines) + "\n").encode(), "text/csv")},
    )
    assert response.status_code == 201, response.text
    return int(data(response)["id"])


def knows(org: Org, who: str = "admin", scope: int | None = None) -> dict[str, Any]:
    with org_session(org.id) as db:
        auth, why = build_auth(db, Caller(organization_id=org.id, user_id=getattr(org, who).id))
        assert auth is not None, why
        return context.knows_inputs(db, auth, scope)


# --- The tables list and readiness --------------------------------------------------------------------------------


def test_the_tables_list_is_the_live_list_with_readiness(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    listed = tables(api, connection_id)
    assert [(t["schema"], t["table"]) for t in listed["tables"]] == [(None, DEMO_TABLE)]
    [table] = listed["tables"]
    assert table["described"] is False and table["columns_read"] is False and table["total_columns"] == 0
    assert listed["readiness"] == {
        "total": 1,
        "described": 0,
        "percent": 0,
        "need_context": 1,
        "level": "needs_context",
    }

    empty = detail(api, connection_id)
    assert empty["columns"] == [] and empty["description"] is None and empty["columns_read_at"] is None
    assert empty["connection_name"] == "demo sales"

    missing = api.get(f"/connections/{connection_id}/context/tables/nope")
    assert missing.status_code == 404
    assert "nope" in error(missing)["message"]


def test_readiness_levels() -> None:
    assert context.readiness(0, 0)["level"] == "needs_context"
    assert context.readiness(4, 1)["level"] == "needs_context"
    assert context.readiness(4, 2) == {
        "total": 4,
        "described": 2,
        "percent": 50,
        "need_context": 2,
        "level": "partially_grounded",
    }
    assert context.readiness(3, 3)["level"] == "production_ready"


# --- Read Columns & Sample Values -----------------------------------------------------------------------------


def test_reading_keeps_values_or_only_counts_them(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    assert sync(api, connection_id) == {"columns": 5, "sampled": 200}

    table = detail(api, connection_id)
    assert [c["name"] for c in table["columns"]] == ["category", "id", "region", "revenue", "sold_on"]
    assert table["sampled"] == 200 and table["columns_read_at"].endswith("Z")
    columns = by_name(table)
    # The first 200 rows hold every category and region; most frequent first, then first seen.
    assert columns["category"]["values"] == CATEGORIES
    assert columns["region"]["values"] == REGIONS
    assert columns["category"]["distinct_values"] is None
    assert columns["sold_on"]["values"] == ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"]
    # Past 20 distinct values only the count is kept.
    assert columns["id"]["values"] is None and columns["id"]["distinct_values"] == 200
    assert columns["revenue"]["values"] is None and columns["revenue"]["distinct_values"] > 20
    assert all(c["is_pii"] is False and c["documented"] is False for c in table["columns"])
    assert columns["region"]["type"] == "VARCHAR"

    listed = tables(api, connection_id)["tables"][0]
    assert listed["columns_read"] is True and listed["total_columns"] == 5 and listed["documented_columns"] == 0


def test_personal_data_is_never_sampled(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_people(api)
    sync(api, connection_id, "people")
    columns = by_name(detail(api, connection_id, "people"))
    for name in ("customer_email", "phone", "contact"):  # two by name, one by its values
        assert columns[name]["is_pii"] is True, name
        assert columns[name]["values"] is None and columns[name]["distinct_values"] is None
    assert columns["region"]["is_pii"] is False and columns["region"]["values"] == REGIONS[:3]
    with platform_session() as db:
        stored = {c.name: c for c in db.scalars(select(DataContextColumn).where(DataContextColumn.is_pii.is_(True)))}
        assert set(stored) == {"customer_email", "phone", "contact"}
        assert all(c.sample_values is None and c.distinct_values is None for c in stored.values())

    # The Knows snapshot carries no values for them either.
    save(
        api, connection_id, {"description": "People", "columns": [{"name": "phone", "description": "Mobile"}]}, "people"
    )
    [database] = knows(org_a)["databases"]
    [table] = database["tables"]
    values = {c["name"]: c["values"] for c in table["columns"]}
    assert values["phone"] is None and values["contact"] is None and values["region"] == REGIONS[:3]


def test_saving_and_re_reading_keeps_the_text(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    sync(api, connection_id)
    body = {
        "description": "One row per product category, region and day.",
        "columns": [
            {"name": "region", "label": "Sales region", "description": "Where the sale was booked."},
            {"name": "revenue", "label": "Revenue", "description": ""},  # a label alone isn't documented
        ],
    }
    response = save(api, connection_id, body)
    assert response.status_code == 200, response.text
    saved = data(response)
    assert saved["description"] == body["description"] and saved["documented_columns"] == 1
    assert by_name(saved)["region"]["label"] == "Sales region"
    assert by_name(saved)["revenue"]["description"] is None and by_name(saved)["revenue"]["documented"] is False

    listed = tables(api, connection_id)
    assert listed["tables"][0]["described"] is True and listed["tables"][0]["documented_columns"] == 1
    assert listed["readiness"]["level"] == "production_ready" and listed["readiness"]["percent"] == 100

    sync(api, connection_id)  # Re-sync Columns
    again = by_name(detail(api, connection_id))
    assert again["region"]["label"] == "Sales region"
    assert again["region"]["description"] == "Where the sale was booked."
    assert again["region"]["values"] == REGIONS

    # Leaving a field out keeps it; sending an empty one clears it.
    data(save(api, connection_id, {"columns": [{"name": "region", "description": "Booking region."}]}))
    kept = detail(api, connection_id)
    assert kept["description"] == body["description"]
    assert by_name(kept)["region"]["label"] == "Sales region"
    assert by_name(kept)["region"]["description"] == "Booking region."
    cleared = data(save(api, connection_id, {"description": "  "}))
    assert cleared["description"] is None


def test_saving_checks_the_columns_and_lengths(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    # Before a read there are no columns to describe; the description alone saves.
    unread = save(api, connection_id, {"columns": [{"name": "region", "description": "Where"}]})
    assert unread.status_code == 400 and error(unread)["code"] == "validation_error"
    assert data(save(api, connection_id, {"description": "Sales"}))["description"] == "Sales"

    sync(api, connection_id)
    unknown = save(api, connection_id, {"columns": [{"name": "nope", "description": "x"}]})
    assert unknown.status_code == 400
    assert "nope" in str(error(unknown)["details"])
    long = save(api, connection_id, {"description": "x" * (context.DESCRIPTION_MAX + 1)})
    assert long.status_code == 400 and "description" in error(long)["details"]["fields"]


def test_reads_and_saves_write_the_audit_log(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    sync(api, connection_id)
    data(save(api, connection_id, {"description": "Sales", "columns": [{"name": "region", "label": "Region"}]}))
    with platform_session() as db:
        rows = list(
            db.scalars(
                select(AuditEntry)
                .where(AuditEntry.organization_id == org_a.id, AuditEntry.entity_type == "data_context_table")
                .order_by(AuditEntry.id)
            )
        )
    assert [r.action for r in rows] == ["update", "update"]
    assert rows[0].after is not None and rows[0].after["sampled"] == 200
    assert rows[1].after is not None and rows[1].after["description"] == "Sales"
    assert rows[1].after["columns"]["region"]["label"] == "Region"


# --- Rights and other workspaces ------------------------------------------------------------------------------


def test_reading_needs_the_read_right_and_changes_the_manage_right(org_a: Org) -> None:
    connection_id = upload_demo(signed_in(org_a))
    grant(org_a, org_a.member.id, "sqllab.execute", role_name="Runner")
    nobody = signed_in(org_a, "member")
    assert nobody.get(f"/connections/{connection_id}/context/tables").status_code == 403

    grant(org_a, org_a.member.id, "databases.read", role_name="Reader")
    reader = signed_in(org_a, "member")
    assert tables(reader, connection_id)["tables"][0]["table"] == DEMO_TABLE
    assert reader.post(f"/connections/{connection_id}/context/tables/{DEMO_TABLE}/sync").status_code == 403
    assert save(reader, connection_id, {"description": "x"}).status_code == 403


def test_another_workspaces_connection_is_not_found(org_a: Org, org_b: Org) -> None:
    theirs = upload_demo(signed_in(org_b))
    api = signed_in(org_a)
    assert api.get(f"/connections/{theirs}/context/tables").status_code == 404
    assert api.get(f"/connections/{theirs}/context/tables/{DEMO_TABLE}").status_code == 404
    assert api.post(f"/connections/{theirs}/context/tables/{DEMO_TABLE}/sync").status_code == 404
    assert save(api, theirs, {"description": "x"}).status_code == 404


# --- The Knows snapshot (contract 2) ---------------------------------------------------------------------------


def test_knows_inputs_lists_described_tables_in_reach(org_a: Org) -> None:
    api = signed_in(org_a)
    first = upload_demo(api, "first sales")
    second = upload_demo(api, "second sales")
    sync(api, first, "first_sales")  # a file's one table is named after its connection
    text = {"description": "Daily sales.", "columns": [{"name": "region", "description": "Where"}]}
    data(save(api, first, text, "first_sales"))

    found = knows(org_a)
    assert found["documented_columns"] == 1
    assert [(d["connection_id"], d["name"], d["described"], d["total"]) for d in found["databases"]] == [
        (first, "first sales", 1, 1),
        (second, "second sales", 0, 1),
    ]
    [table] = found["databases"][0]["tables"]
    assert table["schema"] is None and table["table"] == "first_sales" and table["description"] == "Daily sales."
    region = next(c for c in table["columns"] if c["name"] == "region")
    assert region == {"name": "region", "type": "VARCHAR", "label": None, "meaning": "Where", "values": REGIONS}
    assert found["databases"][1]["tables"] == []

    # A scoped chat sees its database only; a member without databases.read sees none.
    assert [d["connection_id"] for d in knows(org_a, scope=second)["databases"]] == [second]
    grant(org_a, org_a.member.id, "insight_ai.use", role_name="Asker")
    assert knows(org_a, "member") == {"databases": [], "documented_columns": 0}
