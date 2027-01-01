"""The Workflows API (plan 10 section 6.3): catalogue, CRUD, validation, publishing, schedules, files, columns,
export and import, secrets, rights, the feature switch and other workspaces."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import select

from app.db import platform_session
from app.models import AuditEntry, WorkflowSecret, WorkspaceFeatureSwitch
from app.workflows import service, uploads
from tests.conftest import Api, Org, data, error, grant, signed_in

CSV = b"region,amount\nNorth,10\nSouth,20\nNorth,30\n"


def body(file_id: int | None = None, **extra: Any) -> dict[str, Any]:
    nodes = [
        {"id": "in", "type": "upload", "name": "Sales file", "position": {"x": 0, "y": 0},
         "config": {"file_id": file_id}},
        {"id": "agg", "type": "aggregate", "name": "By region", "position": {"x": 240, "y": 0},
         "config": {"group_by": ["region"], "metrics": [{"fn": "sum", "column": "amount", "as": "total"}]}},
        {"id": "out", "type": "email", "name": "Email team", "position": {"x": 480, "y": 0},
         "config": {"recipients": "team@example.com", "attachment": "csv"}},
    ]  # fmt: skip
    edges = [{"id": "e1", "source": "in", "target": "agg"}, {"id": "e2", "source": "agg", "target": "out"}]
    return {"name": "Daily sales", "description": "Totals by region", "nodes": nodes, "edges": edges, **extra}


def create(api: Api, **extra: Any) -> dict[str, Any]:
    response = api.post("/workflows", json=body(**extra))
    assert response.status_code == 201, response.text
    return dict(data(response))


def upload(api: Api, workflow_id: int, content: bytes = CSV, name: str = "sales.csv", node_id: str = "in") -> Any:
    return api.post(f"/workflows/{workflow_id}/files", data={"node_id": node_id},
                    files={"file": (name, content, "text/csv")})  # fmt: skip


def complete(api: Api, **extra: Any) -> dict[str, Any]:
    """A saved workflow that validates: Upload (a CSV) -> Aggregate -> Email."""
    created = create(api, **extra)
    file_id = data(upload(api, created["id"]))["file_id"]
    saved = api.put(f"/workflows/{created['id']}", json={**body(file_id), "version": created["version"]})
    assert saved.status_code == 200, saved.text
    return dict(data(saved))


# --- The palette ---------------------------------------------------------------------------------------------------


def test_catalogue_lists_the_steps_with_shared_fields_in_meta(org_a: Org) -> None:
    reply = signed_in(org_a).get("/workflows/catalog").json()
    assert len(reply["data"]) == 17
    assert {s["layer"] for s in reply["data"]} == {"input", "processing", "output"}
    assert set(reply["meta"]) == {"layers", "node_fields", "error_handling", "template_variables"}


# --- Create, list, get, update, delete -----------------------------------------------------------------------------


def test_create_list_stats_get_update_and_delete(org_a: Org) -> None:
    api = signed_in(org_a)
    created = create(api)
    assert list(created)[:5] == ["id", "organization_id", "name", "description", "status"]
    assert created["status"] == "draft" and created["is_published"] is False and created["version"] == 1
    assert created["node_count"] == 3 and created["edge_count"] == 2
    assert created["graph"]["nodes"] == created["nodes"]
    assert created["settings"]["overlap_policy"] == "skip"
    assert created["nodes"][0]["config"]["file_id"] is None  # files belong to one workflow

    listed = api.get("/workflows").json()
    assert listed["meta"] == {"page": 1, "page_size": 20, "total": 1}
    item = listed["data"][0]
    assert item["inputs"] == ["Sales file"] and item["outputs"] == ["Email team"]
    assert item["is_running"] is False and "nodes" not in item
    assert data(api.get("/workflows?q=by region"))[0]["id"] == created["id"]  # step names are searched
    assert data(api.get("/workflows?status=scheduled")) == []
    assert data(api.get("/workflows/stats")) == {"total": 1, "production_ready": 0, "scheduled": 0,
                                                 "last_run_failed": 0}  # fmt: skip

    workflow_id = created["id"]
    assert data(api.get(f"/workflows/{workflow_id}"))["name"] == "Daily sales"
    stale = api.put(f"/workflows/{workflow_id}", json={"name": "Renamed", "version": 7})
    assert stale.status_code == 409 and error(stale)["code"] == "version_conflict"
    assert error(stale)["message"] == "Someone else saved this automation. Reload to see their changes."
    renamed = data(api.put(f"/workflows/{workflow_id}", json={"name": "Renamed", "version": 1}))
    assert renamed["name"] == "Renamed" and renamed["version"] == 2
    assert api.put(f"/workflows/{workflow_id}", json={"name": "No version"}).status_code == 400

    deleted = api.delete(f"/workflows/{workflow_id}")
    assert data(deleted) == {"id": workflow_id, "deleted": True}
    assert api.get(f"/workflows/{workflow_id}").status_code == 404
    with platform_session() as db:
        actions = db.scalars(select(AuditEntry.action).where(AuditEntry.entity_type == "workflow")).all()
    assert {"create", "update", "delete"} <= set(actions)


def test_create_refuses_bad_input(org_a: Org) -> None:
    api = signed_in(org_a)
    ready = api.post("/workflows", json=body(status="ready"))
    assert ready.status_code == 400 and "status" in error(ready)["details"]["fields"]
    unnamed = api.post("/workflows", json=body(name=""))
    assert unnamed.status_code == 400 and "name" in error(unnamed)["details"]["fields"]
    unknown = api.post("/workflows", json={**body(), "nodes": [{"id": "a", "type": "teleport"}], "edges": []})
    assert error(unknown)["details"]["fields"] == {"nodes.0.type": "Pick one of the step types."}
    bad_link = api.post("/workflows", json={**body(), "edges": [{"source": "in", "target": "nowhere"}]})
    assert error(bad_link)["details"]["fields"] == {"edges.0.target": "There's no step with the id nowhere."}
    timeout = api.post("/workflows", json=body(settings={"timeout_seconds": 5}))
    assert "settings.timeout_seconds" in error(timeout)["details"]["fields"]
    schedule = api.post("/workflows", json=body(schedule_cron="whenever"))
    assert schedule.status_code == 400 and error(schedule)["code"] == "invalid_schedule"


# --- Validation ----------------------------------------------------------------------------------------------------


def test_validate_unsaved_and_saved(org_a: Org) -> None:
    api = signed_in(org_a)
    empty = data(api.post("/workflows/validate", json={"nodes": [], "edges": []}))
    assert empty == {"valid": False, "warnings": [], "issues": [
        {"node_id": None, "field": None, "code": "NO_INPUT_OR_OUTPUT",
         "message": "An automation needs at least one input step and one output step"}]}  # fmt: skip
    created = create(api)
    saved = data(api.post(f"/workflows/{created['id']}/validate"))
    assert saved["valid"] is False
    assert [(i["node_id"], i["field"], i["code"]) for i in saved["issues"]] == [("in", "file_id", "FIELD_REQUIRED")]
    workflow = complete(api)
    assert data(api.post(f"/workflows/{workflow['id']}/validate")) == {"valid": True, "issues": [], "warnings": []}


def test_email_steps_keep_to_the_allowed_domains(org_a: Org) -> None:
    api = signed_in(org_a)
    workflow = complete(api)  # emails team@example.com
    data(api.put("/workspace/settings", json=[{"key": "allowed_invite_domains", "value": '["bluebird.example"]'}]))
    checked = data(api.post(f"/workflows/{workflow['id']}/validate"))
    assert [(i["node_id"], i["field"], i["code"]) for i in checked["issues"]] == [
        ("out", "recipients", "DOMAIN_NOT_ALLOWED")
    ]
    assert "team@example.com is outside the workspace's allowed domains." in checked["issues"][0]["message"]
    data(api.put("/workspace/settings", json=[{"key": "allowed_invite_domains", "value": '["example.com"]'}]))
    assert data(api.post(f"/workflows/{workflow['id']}/validate"))["valid"] is True


def test_a_file_from_another_workflow_is_not_accepted(org_a: Org) -> None:
    api = signed_in(org_a)
    first = complete(api)
    other = create(api, name="Other")
    file_id = first["nodes"][0]["config"]["file_id"]
    data(api.put(f"/workflows/{other['id']}", json={**body(file_id), "version": other["version"]}))
    checked = data(api.post(f"/workflows/{other['id']}/validate"))
    assert [(i["field"], i["code"]) for i in checked["issues"]] == [("file_id", "NOT_FOUND")]


# --- Files and columns ---------------------------------------------------------------------------------------------


def test_upload_a_file_and_read_its_columns(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    workflow_id = create(api)["id"]
    found = upload(api, workflow_id)
    assert found.status_code == 201
    reply = data(found)
    assert list(reply) == ["file_id", "file_name", "size_bytes", "columns"]
    assert reply["file_name"] == "sales.csv" and reply["size_bytes"] == len(CSV)
    assert [c["name"] for c in reply["columns"]] == ["region", "amount"]

    # The step keeps only the file id, so the workflow lists its files for the builder to name them after a reload.
    files = data(api.get(f"/workflows/{workflow_id}"))["files"]
    assert [(f["id"], f["node_id"], f["file_name"], f["size_bytes"]) for f in files] == [
        (reply["file_id"], "in", "sales.csv", len(CSV))
    ]
    assert "files" not in data(api.get("/workflows"))[0]

    wrong = upload(api, workflow_id, name="notes.pdf")
    assert wrong.status_code == 400 and error(wrong)["details"]["fields"]["file"] == uploads.WRONG_TYPE
    assert upload(api, workflow_id, content=b"").status_code == 400
    monkeypatch.setattr(uploads, "MAX_BYTES", 10)
    big = upload(api, workflow_id)
    assert big.status_code == 413 and error(big)["code"] == "file_too_large"
    assert "The most you can upload is 100 MB." in error(big)["message"]


def test_columns_arriving_at_each_step(org_a: Org) -> None:
    api = signed_in(org_a)
    workflow = complete(api)
    columns = data(api.post(f"/workflows/{workflow['id']}/columns", json={"node_id": "out"}))
    assert columns["node_id"] == "out"
    assert [c["name"] for c in columns["columns"]] == ["region", "total"]
    assert columns["inputs"][0]["node_id"] == "agg" and columns["inputs"][0]["known"] is True
    first = data(api.post(f"/workflows/{workflow['id']}/columns", json={"node_id": "agg"}))
    assert [c["name"] for c in first["columns"]] == ["region", "amount"]
    assert api.post(f"/workflows/{workflow['id']}/columns", json={}).status_code == 400


# --- Publish, pause, schedule --------------------------------------------------------------------------------------


def test_publish_pause_resume_schedule_and_unpublish(org_a: Org) -> None:
    api = signed_in(org_a)
    draft = create(api)
    refused = api.post(f"/workflows/{draft['id']}/publish")
    assert refused.status_code == 400 and error(refused)["code"] == "validation_error"
    assert error(refused)["message"] == "Fix the problems in this automation before you publish it."
    assert error(refused)["details"]["issues"][0]["code"] == "FIELD_REQUIRED"
    assert api.post(f"/workflows/{draft['id']}/pause").status_code == 409

    workflow = complete(api)
    workflow_id = workflow["id"]
    published = data(api.post(f"/workflows/{workflow_id}/publish"))
    assert published["status"] == "ready" and published["is_published"] is True
    assert published["published_version"] == published["version"] and published["published_by"] == org_a.admin.id
    scheduled = data(api.put(f"/workflows/{workflow_id}/schedule", json={"enabled": True, "schedule": "0 2 * * *",
                                                                          "timezone": "Asia/Kolkata"}))  # fmt: skip
    assert scheduled["schedule_cron"] == "0 2 * * *" and scheduled["timezone"] == "Asia/Kolkata"
    assert scheduled["next_run_at"] is not None and scheduled["schedule_description"]
    assert data(api.get("/workflows/stats"))["scheduled"] == 1
    bad = api.put(f"/workflows/{workflow_id}/schedule", json={"schedule": "sometimes"})
    assert bad.status_code == 400 and error(bad)["code"] == "invalid_schedule"

    paused = data(api.post(f"/workflows/{workflow_id}/pause"))
    assert paused["status"] == "paused" and paused["next_run_at"] is None
    resumed = data(api.post(f"/workflows/{workflow_id}/resume"))
    assert resumed["status"] == "ready" and resumed["next_run_at"] is not None

    # Changing the graph puts it back to draft.
    edited = data(api.put(f"/workflows/{workflow_id}", json={"version": resumed["version"],
                                                              "settings": {"timeout_seconds": 120}}))  # fmt: skip
    assert edited["status"] == "draft" and edited["is_published"] is False
    data(api.post(f"/workflows/{workflow_id}/publish"))
    unpublished = data(api.post(f"/workflows/{workflow_id}/unpublish"))
    assert unpublished["status"] == "draft" and unpublished["is_published"] is False
    cleared = data(api.put(f"/workflows/{workflow_id}/schedule", json={"enabled": False}))
    assert cleared["schedule_cron"] is None and cleared["next_run_at"] is None


def test_an_ai_made_workflow_that_sends_needs_approval(org_a: Org) -> None:
    api = signed_in(org_a)
    workflow = complete(api)
    with platform_session() as db:
        db.info["organization_id"] = org_a.id
        row = service.get_row(db, workflow["id"])
        service.update(db, row, org_a.admin.id, {"name": "Made by AI"}, by_ai=True, check_version=False)
    risk = data(api.get(f"/workflows/{workflow['id']}"))["risk"]
    assert risk["required"] is True and risk["approved"] is False
    refused = api.post(f"/workflows/{workflow['id']}/publish")
    assert refused.status_code == 409 and error(refused)["code"] == "approval_required"
    assert error(refused)["details"]["risk"]["items"]
    approved = data(api.post(f"/workflows/{workflow['id']}/publish", json={"approve": True}))
    assert approved["status"] == "ready" and approved["risk"]["approved"] is True


# --- Secrets, export, import, duplicate ----------------------------------------------------------------------------


def api_body() -> dict[str, Any]:
    nodes = [
        {"id": "in", "type": "api", "config": {"url": "https://api.example.com/items", "auth_type": "bearer",
                                               "bearer_token": "s3cret-token"}},
        {"id": "out", "type": "slack", "config": {"channel": "#sales"}},
    ]  # fmt: skip
    return {"name": "From the API", "nodes": nodes, "edges": [{"source": "in", "target": "out"}]}


def test_secrets_are_stored_sealed_and_never_returned(org_a: Org) -> None:
    api = signed_in(org_a)
    created = api.post("/workflows", json=api_body())
    assert created.status_code == 201, created.text
    reply = data(created)
    config = reply["nodes"][0]["config"]
    assert "bearer_token" not in config and config["secret_ref"] == {"configured": True}
    assert "s3cret-token" not in created.text
    with platform_session() as db:
        secrets = db.scalars(select(WorkflowSecret).where(WorkflowSecret.workflow_id == reply["id"])).all()
        assert [s.name for s in secrets] == ["bearer_token"]
        assert b"s3cret-token" not in bytes(secrets[0].value_encrypted)
        db.info["organization_id"] = org_a.id
        row = service.get_row(db, reply["id"])
        assert service.read_secret(db, row, "in", "bearer_token") == "s3cret-token"
    # Saving the node back without the secret keeps it; the export never has it.
    kept = data(api.put(f"/workflows/{reply['id']}", json={"version": reply["version"], "nodes": reply["nodes"],
                                                            "edges": reply["edges"]}))  # fmt: skip
    assert kept["nodes"][0]["config"]["secret_ref"] == {"configured": True}
    exported = api.get(f"/workflows/{reply['id']}/export")
    assert "s3cret-token" not in exported.text and "secret_ref" not in exported.text
    for response in (api.get(f"/workflows/{reply['id']}"), api.get("/workflows")):
        assert "s3cret-token" not in response.text


def test_key_rotation_reseals_step_secrets(org_a: Org) -> None:
    from app.governance import keys

    reply = data(signed_in(org_a).post("/workflows", json=api_body()))
    assert keys.rotate(org_a.id, org_a.admin.id) == "done"
    with platform_session() as db:
        [secret] = db.scalars(select(WorkflowSecret).where(WorkflowSecret.workflow_id == reply["id"])).all()
        assert secret.key_version == 2  # the new data key
        db.info["organization_id"] = org_a.id
        assert service.read_secret(db, service.get_row(db, reply["id"]), "in", "bearer_token") == "s3cret-token"


def test_export_import_and_duplicate(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    workflow = complete(api)
    exported = api.get(f"/workflows/{workflow['id']}/export")
    assert exported.status_code == 200
    assert exported.headers["content-disposition"] == 'attachment; filename="Daily-sales.workflow.json"' or (
        "attachment;" in exported.headers["content-disposition"]
    )
    document = json.loads(exported.text)
    assert {"name", "description", "settings", "nodes", "edges"} <= set(document)
    assert "organization_id" not in document

    imported = signed_in(org_b).post("/workflows", json=document)
    assert imported.status_code == 201, imported.text
    copy = data(imported)
    assert copy["organization_id"] == org_b.id and copy["nodes"][0]["config"]["file_id"] is None

    duplicated = api.post(f"/workflows/{workflow['id']}/duplicate")
    assert duplicated.status_code == 201
    twin = data(duplicated)
    assert twin["name"] == "Daily sales (copy)" and twin["status"] == "draft" and twin["id"] != workflow["id"]
    assert data(api.post(f"/workflows/{twin['id']}/validate"))["valid"] is True  # its file came along


# --- Rights, the feature switch, other workspaces ------------------------------------------------------------------


def test_rights_feature_switch_and_other_workspaces(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    workflow = complete(api)
    workflow_id = workflow["id"]

    member = signed_in(org_a, "member")
    assert member.get("/workflows").status_code == 403
    grant(org_a, org_a.member.id, "workflows.read", role_name="Workflow reader")
    assert member.get("/workflows").status_code == 200
    assert member.get(f"/workflows/{workflow_id}").status_code == 200
    assert member.post("/workflows", json=body()).status_code == 403
    assert member.put(f"/workflows/{workflow_id}", json={"version": 1, "name": "x"}).status_code == 403
    assert member.post(f"/workflows/{workflow_id}/publish").status_code == 403
    assert member.delete(f"/workflows/{workflow_id}").status_code == 403
    assert member.post(f"/workflows/{workflow_id}/run", json={}).status_code == 403  # a real run needs manage

    other = signed_in(org_b)
    for response in (
        other.get(f"/workflows/{workflow_id}"),
        other.put(f"/workflows/{workflow_id}", json={"version": 1, "name": "x"}),
        other.delete(f"/workflows/{workflow_id}"),
        other.post(f"/workflows/{workflow_id}/run", json={"dry_run": True}),
        other.get(f"/workflows/{workflow_id}/runs"),
        other.get(f"/workflows/{workflow_id}/export"),
    ):
        assert response.status_code == 404
    assert data(other.get("/workflows")) == []

    with platform_session() as db:
        db.add(WorkspaceFeatureSwitch(organization_id=org_a.id, place="workflows.workflows", is_on=False))
        db.commit()
    off = api.get("/workflows")
    assert off.status_code == 403 and error(off)["code"] == "feature_disabled"
    assert api.get("/workflows/catalog").status_code == 403
    assert api.post(f"/workflows/{workflow_id}/run", json={}).status_code == 403
