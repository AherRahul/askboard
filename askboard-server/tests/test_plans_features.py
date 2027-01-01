"""Plan features (plan 12 section 4.5 and 7.4): a feature the plan leaves out answers 403 `plan_feature`, its rights
show `plan_off` (owners and admins included), the Workspace features page gets "Not in your plan", and turning the
feature back on restores what was there, untouched.
"""

from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy import select

from app.alerts import runner
from app.db import platform_session
from app.integrations import senders
from app.models import Alert, AlertDelivery, Organization, ShareLink
from app.plans import operator
from tests.conftest import Api, Org, data, error, signed_in
from tests.mcp_support import enable_connectors, make_key
from tests.test_alerts_api import chart_source
from tests.test_alerts_api import create as create_alert
from tests.test_alerts_runner import payload
from tests.test_datasets import create as create_dataset
from tests.test_datasets import sql_body
from tests.test_mcp_server import mcp
from tests.test_sharing import admin_role, page, published_board, token_of
from tests.test_sharing import create as create_link
from tests.test_sqllab import upload_demo


def set_feature(org: Org, key: str, enabled: bool | None) -> None:
    """Turn a plan feature on or off for the workspace (None: back to the plan's own)."""
    with platform_session() as db:
        organization = db.get(Organization, org.id)
        assert organization is not None
        if enabled is None:
            operator.clear_feature(db, organization, key)
        else:
            operator.set_feature(db, organization, key, enabled)
        db.commit()


def not_in_plan(response: httpx.Response, feature: str) -> dict[str, Any]:
    assert response.status_code == 403, response.text
    body = error(response)
    assert body["code"] == "plan_feature" and body["details"] == {"feature": feature}, body
    return body


def plan_off(api: Api) -> set[str]:
    """The rights GET /permissions marks as left out of the plan."""
    return {
        p["code"]
        for module in data(api.get("/permissions"))["modules"]
        for part in module["submodules"]
        for p in part["permissions"]
        if p["plan_off"]
    }


def test_ai_rights_go_for_everyone_and_come_back(org_a: Org) -> None:
    admin = signed_in(org_a)
    assert plan_off(admin) == set()
    set_feature(org_a, "integration.ai", False)
    assert plan_off(admin) == {"insight_ai.use", "insight_ai.configure"}
    body = not_in_plan(admin.post("/ai/conversations", json={}), "integration.ai")
    assert body["message"] == "Your plan doesn't include AI & LLM services."
    assert data(admin.get("/ai/status"))["enabled"] is False
    me = data(admin.get("/me"))
    assert "insight_ai.use" not in me["permissions"]  # gone from the owner's own rights too

    features = data(admin.get("/workspace/features"))
    ai_module = next(m for m in features["modules"] if m["key"] == "insight_ai")
    assert ai_module["plan_off"] is True and all(p["plan_off"] for p in ai_module["submodules"])
    switch = next(f for f in features["plan_features"] if f["key"] == "integration.ai")
    assert switch == {"key": "integration.ai", "label": "AI & LLM services", "group": "Integrations", "enabled": False}

    set_feature(org_a, "integration.ai", None)
    assert plan_off(admin) == set()
    assert admin.post("/ai/conversations", json={}).status_code != 403  # past the plan check (AI is not set up here)


def test_pdf_export(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id = published_board(admin)
    set_feature(org_a, "service.pdf_export", False)
    assert plan_off(admin) == {"dashboards.export.pdf"}
    body = not_in_plan(admin.post(f"/dashboards/{board_id}/exports/pdf", json={}), "service.pdf_export")
    assert body["message"] == "Your plan doesn't include PDF export."
    link = create_link(admin, board_id, allow_download=True)
    visitor = Api("app.localhost")
    not_in_plan(visitor.post(f"/public/dashboards/{token_of(link)}/exports/pdf", json={}), "service.pdf_export")
    dashboards = next(m for m in data(admin.get("/workspace/features"))["modules"] if m["key"] == "dashboards")
    assert dashboards["plan_off"] is False  # the part keeps its other rights


def test_public_links_and_embeds_stay_stored_and_open_again(org_a: Org) -> None:
    admin = signed_in(org_a)
    board_id = published_board(admin)
    link = create_link(admin, board_id)
    visitor = Api("app.localhost")
    assert page(visitor, token_of(link)).status_code == 200

    set_feature(org_a, "service.public_links", False)
    role_id = admin_role(admin, board_id)
    body = not_in_plan(admin.post(f"/dashboards/{board_id}/share-links", json={"kind": "public", "role_id": role_id}),
                       "service.public_links")  # fmt: skip
    assert body["message"] == "Your plan doesn't include Public board links."
    shown = page(visitor, token_of(link))
    assert shown.status_code == 404 and error(shown)["code"] == "link_not_found"
    assert data(admin.get(f"/dashboards/{board_id}/share-options"))["features"] == {"public": False, "embed": True}

    set_feature(org_a, "service.embedding", False)
    not_in_plan(admin.post(f"/dashboards/{board_id}/share-links", json={"kind": "embed", "role_id": role_id}),
                "service.embedding")  # fmt: skip

    set_feature(org_a, "service.public_links", None)
    assert page(visitor, token_of(link)).status_code == 200  # the same link, untouched
    with platform_session() as db:
        assert len(list(db.scalars(select(ShareLink).execution_options(skip_org_scope=True)))) == 1


def test_integrations_smtp_slack_and_whatsapp(org_a: Org) -> None:
    admin = signed_in(org_a)
    smtp = [{"key": "smtp.host", "value": "smtp.bluebird.example"}, {"key": "smtp.user", "value": "mailer"}]
    data(admin.put("/workspace/settings", json=smtp))
    set_feature(org_a, "integration.smtp", False)
    not_in_plan(admin.post("/integrations/smtp/test", json={"host": "smtp.bluebird.example"}), "integration.smtp")
    not_in_plan(admin.put("/workspace/settings", json=smtp), "integration.smtp")
    with platform_session() as db:
        db.info["organization_id"] = org_a.id
        assert senders.own_smtp(db, org_a.id) is None  # mail goes through our sender; the settings stay stored
        assert senders.email_from(db, org_a.id) != "mailer"
    set_feature(org_a, "integration.smtp", None)
    with platform_session() as db:
        db.info["organization_id"] = org_a.id
        assert senders.own_smtp(db, org_a.id) is not None

    set_feature(org_a, "integration.slack", False)
    set_feature(org_a, "integration.whatsapp", False)
    not_in_plan(admin.post("/integrations/slack/test", json={}), "integration.slack")
    not_in_plan(admin.post("/integrations/whatsapp/test", json={}), "integration.whatsapp")
    not_in_plan(admin.put("/workspace/settings", json=[{"key": "slack.webhook_url", "value": "https://hooks.slack.com/x"}]),
                "integration.slack")  # fmt: skip
    channels = {c["channel"]: c["configured"] for c in data(admin.get("/alerts/channels"))}
    assert (channels["slack"], channels["whatsapp"]) == (False, False)
    alert = admin.post("/alerts", json={"name": "x", "type": "alert", "channel": "slack", "recipients": ["#ops"]})
    not_in_plan(alert, "integration.slack")


def test_scheduled_reports_pause_and_carry_on(org_a: Org) -> None:
    admin = signed_in(org_a)
    chart_id = chart_source(admin)
    report = create_alert(admin, name="Daily revenue", type="report", chart_id=chart_id, condition={})
    set_feature(org_a, "service.scheduled_reports", False)
    weekly = {"name": "Weekly", "type": "report", "chart_id": chart_id, "condition": {},
              "recipients": ["ops@bluebird.example"]}  # fmt: skip
    not_in_plan(admin.post("/alerts", json=weekly), "service.scheduled_reports")
    not_in_plan(admin.post(f"/alerts/{report['id']}/send-now"), "service.scheduled_reports")
    runner.run_task(payload(org_a, report["id"]))
    with platform_session() as db:
        logged = list(db.scalars(select(AlertDelivery).execution_options(skip_org_scope=True)))
        assert [(d.status, d.skip_reason) for d in logged] == [("skipped", "feature_off")]
        row = db.scalar(select(Alert).where(Alert.id == report["id"]).execution_options(skip_org_scope=True))
        assert row is not None and row.active and row.status == "active"  # the report itself is untouched
    set_feature(org_a, "service.scheduled_reports", None)
    runner.run_task(payload(org_a, report["id"]))
    with platform_session() as db:
        statuses = [d.status for d in db.scalars(select(AlertDelivery).execution_options(skip_org_scope=True))]
    assert statuses == ["skipped", "sent"]


def test_file_uploads_and_imported_datasets(org_a: Org) -> None:
    admin = signed_in(org_a)
    connection_id = upload_demo(admin)
    set_feature(org_a, "service.file_uploads", False)
    files = {"file": ("more.csv", b"a,b\n1,2\n", "text/csv")}
    not_in_plan(admin.post("/connections/upload", data={"name": "more", "db_type": "csv"}, files=files),
                "service.file_uploads")  # fmt: skip
    not_in_plan(admin.post("/connections/test/upload", data={"db_type": "csv"}, files=files), "service.file_uploads")
    not_in_plan(admin.post(f"/connections/{connection_id}/upload", files=files), "service.file_uploads")

    set_feature(org_a, "service.imported_datasets", False)
    not_in_plan(admin.post("/datasets", json=sql_body(connection_id, query_mode="import")), "service.imported_datasets")
    dataset_id = create_dataset(admin, sql_body(connection_id))["id"]  # direct queries still work
    not_in_plan(admin.patch(f"/datasets/{dataset_id}", json={"query_mode": "import"}), "service.imported_datasets")


def test_personal_api_keys(org_a: Org) -> None:
    admin = signed_in(org_a)
    enable_connectors(org_a)
    _, key = make_key(org_a)
    assert mcp(org_a, key, "tools/list").status_code == 200
    set_feature(org_a, "service.api_keys", False)
    refused = mcp(org_a, key, "tools/list")
    assert refused.status_code == 403 and refused.json()["error"] == "plan_feature"
    not_in_plan(admin.post("/mcp/keys", json={"name": "Laptop", "expires_in_days": 30, "code": "000000"}),
                "service.api_keys")  # fmt: skip
    set_feature(org_a, "service.api_keys", None)
    assert mcp(org_a, key, "tools/list").status_code == 200  # the key was never ended
