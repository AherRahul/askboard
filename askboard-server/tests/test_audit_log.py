"""Phase 07: reading the audit log (3.14, 6.7) and its retention purge (4.10)."""

from __future__ import annotations

import csv
import io
from datetime import timedelta

from sqlalchemy import insert, select

from app.core import clock
from app.db import platform_session
from app.governance import audit_log
from app.models import AuditEntry
from tests.conftest import Api, Org, data, error, grant, signed_in


def events(api: Api, **params: object) -> list[dict[str, object]]:
    return list(data(api.get("/audit/events", params=params)))


def old_entry(org: Org, days: int, action: str = "create") -> None:
    """An entry written `days` ago (entries can be inserted and deleted, never changed)."""
    with platform_session() as db:
        db.execute(
            insert(AuditEntry).values(
                organization_id=org.id, action=action, entity_type="dashboard", entity_id="1", actor_type="system",
                search_text="old", created_at=clock.now() - timedelta(days=days),
            )
        )  # fmt: skip
        db.commit()


def test_events_newest_first_with_filters_and_search(org_a: Org) -> None:
    admin = signed_in(org_a)
    made = admin.post("/dashboards", json={"name": "Quarterly plan"})
    assert made.status_code == 201, made.text
    assert admin.post("/roles", json={"name": "Auditors"}).status_code == 201
    listed = admin.get("/audit/events", params={"entity_type": "dashboard"})
    assert listed.json()["meta"] == {"page": 1, "page_size": 25, "total": 1}
    entry = data(listed)[0]
    assert (entry["action"], entry["entity_type"], entry["actor_email"]) == ("create", "dashboard", org_a.admin.email)
    assert entry["after"]["name"] == "Quarterly plan" and entry["before"] is None
    assert entry["ip_hash"] is None  # the test client has no real address

    both = [e["entity_type"] for e in events(admin, action="create")]
    assert both[:2] == ["role", "dashboard"]  # newest first
    assert [e["entity_type"] for e in events(admin, q="quarterly")] == ["dashboard"]
    assert [e["entity_type"] for e in events(admin, q="AUDITORS")] == ["role"]
    assert events(admin, actor_user_id=org_a.member.id) == []
    later = (clock.now() + timedelta(hours=1)).isoformat()
    assert events(admin, **{"from": later}) == []
    backwards = admin.get("/audit/events", params={"from": later, "to": clock.now().isoformat()})
    assert error(backwards)["details"]["fields"] == {"to": "Pick an end after the start."}
    assert len(events(admin, page_size=1)) == 1


def test_facets_list_what_the_log_holds(org_a: Org) -> None:
    admin = signed_in(org_a)
    made = admin.post("/dashboards", json={"name": "Plan"})
    assert made.status_code == 201, made.text
    facets = data(admin.get("/audit/facets"))
    assert "create" in facets["actions"] and "dashboard" in facets["entity_types"]
    assert {"id": org_a.admin.id, "email": org_a.admin.email, "name": "Admin Bluebird"} in facets["actors"]


def test_audit_read_or_roles_read_opens_the_log(org_a: Org) -> None:
    member = signed_in(org_a, "member")
    assert member.get("/audit/events").status_code == 403
    grant(org_a, org_a.member.id, "roles.read", role_name="Role readers")
    assert signed_in(org_a, "member").get("/audit/events").status_code == 200


def test_export_streams_csv_and_is_itself_audited(org_a: Org) -> None:
    admin = signed_in(org_a)
    made = admin.post("/dashboards", json={"name": "Plan, with a comma"})
    assert made.status_code == 201, made.text
    exported = admin.get("/audit/events/export", params={"entity_type": "dashboard"})
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("text/csv")
    name = f"audit-log-{org_a.slug}-{clock.now().date().isoformat()}.csv"
    assert exported.headers["content-disposition"] == f'attachment; filename="{name}"'
    assert exported.text.startswith("\ufeff")
    rows = list(csv.reader(io.StringIO(exported.text.lstrip("\ufeff"))))
    assert rows[0] == list(audit_log.EXPORT_COLUMNS)
    assert len(rows) == 2 and rows[1][4:6] == ["create", "dashboard"]
    assert '"name": "Plan, with a comma"' in rows[1][10]
    logged = events(admin, entity_type="audit_log")
    assert [(e["action"], e["after"]["entity_type"]) for e in logged] == [("export", "dashboard")]


def test_retention_purge_keeps_each_workspaces_window(org_a: Org, org_b: Org) -> None:
    old_entry(org_a, days=400)
    old_entry(org_a, days=40)
    old_entry(org_b, days=40)
    admin = signed_in(org_a)
    data(admin.put("/workspace/settings", json=[{"key": "audit_log_retention_days", "value": "30"}]))
    assert audit_log.purge() == 2  # Bluebird keeps 30 days; Kestrel keeps the default 365
    with platform_session() as db:
        left = db.scalars(select(AuditEntry.organization_id).where(AuditEntry.search_text == "old")).all()
    assert left == [org_b.id]
    too_short = admin.put("/workspace/settings", json=[{"key": "audit_log_retention_days", "value": "7"}])
    assert too_short.status_code == 400


def test_other_workspaces_never_see_these_entries(org_a: Org, org_b: Org) -> None:
    signed_in(org_a).post("/dashboards", json={"name": "Private plan"})
    stranger = signed_in(org_b)
    assert events(stranger, entity_type="dashboard") == []
    assert "Private plan" not in stranger.get("/audit/events/export").text
