"""Phase 07: workspace features (4.14), key management (4.17) and the danger zone (4.16)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select, text

from app.connections import secrets as secret_store
from app.core import clock
from app.core.crypto import get_keyring
from app.db import new_session, platform_session
from app.governance import danger, keys
from app.models import (
    AuditEntry,
    ConnectionSecret,
    Membership,
    Organization,
    OrganizationDeletion,
    WorkspaceDataKey,
    WorkspaceSetting,
)
from app.services import workspace as ws
from tests.conftest import Api, Org, browser, data, error, grant, signed_in
from tests.test_connections import POSTGRES_FORM
from tests.test_signup import sign_up


def entries(org: Org, entity_type: str) -> list[AuditEntry]:
    with platform_session() as db:
        return list(
            db.scalars(
                select(AuditEntry)
                .where(AuditEntry.organization_id == org.id, AuditEntry.entity_type == entity_type)
                .order_by(AuditEntry.id)
            )
        )


# --- Workspace features --------------------------------------------------------------------------------------------


def module(reply: dict[str, Any], place: str) -> dict[str, Any]:
    return next(m for m in reply["modules"] if m["place"] == place)


def test_any_member_reads_the_features_in_order(org_a: Org) -> None:
    reply = data(signed_in(org_a, "member").get("/workspace/features"))
    assert (reply["enforced"], reply["configured"], reply["updated_at"]) == (True, False, None)
    first = reply["modules"][0]
    assert {k: first[k] for k in ("place", "name", "icon", "switch", "on")} == {
        "place": "dashboards", "name": "Boards", "icon": "layout-dashboard", "switch": True, "on": True,
    }  # fmt: skip
    assert first["submodules"][0]["place"] == "dashboards.dashboards"
    users = module(reply, "users")
    members = next(p for p in users["submodules"] if p["place"] == "users.members")
    assert (members["essential"], members["switch"], members["on"]) == (True, False, True)


def test_switching_a_part_off_stops_its_api_and_back_on_restores_it(org_a: Org) -> None:
    grant(org_a, org_a.member.id, "charts.read", role_name="Chart readers")
    admin = signed_in(org_a)
    assert signed_in(org_a, "member").put("/workspace/features", json={"switches": {}}).status_code == 403
    saved = data(admin.put("/workspace/features", json={"switches": {"charts.charts": False}}))
    assert saved["configured"] is True and saved["updated_at"] is not None
    charts = module(saved, "charts")
    assert next(p for p in charts["submodules"] if p["place"] == "charts.charts")["on"] is False

    member = signed_in(org_a, "member")
    off = member.get("/charts")
    assert off.status_code == 403 and error(off)["code"] == "feature_disabled"
    assert data(admin.put("/workspace/features", json={"switches": {"charts.charts": True}}))
    assert member.get("/charts").status_code == 200
    changes = entries(org_a, "workspace_features")
    assert [(e.before, e.after) for e in changes] == [
        ({"charts.charts": True}, {"charts.charts": False}),
        ({"charts.charts": False}, {"charts.charts": True}),
    ]


def test_a_module_switch_sets_its_parts_and_essentials_stay_on(org_a: Org) -> None:
    admin = signed_in(org_a)
    saved = data(admin.put("/workspace/features", json={"switches": {"sqllab": False}}))
    sqllab = module(saved, "sqllab")
    assert sqllab["on"] is False and all(not p["on"] for p in sqllab["submodules"])
    essential = admin.put("/workspace/features", json={"switches": {"users.members": False}})
    assert essential.status_code == 400 and error(essential)["code"] == "feature_essential"
    assert error(essential)["message"] == "Members & Access can't be switched off."
    unknown = admin.put("/workspace/features", json={"switches": {"teleport": False}})
    assert error(unknown)["details"]["fields"] == {"switches": "Pick features from the list."}


# --- Key management ------------------------------------------------------------------------------------------------


def test_the_key_page_reads_the_workspace_key(org_a: Org) -> None:
    admin = signed_in(org_a)
    assert data(admin.post("/connections", json=POSTGRES_FORM))
    reply = data(admin.get("/workspace/keys"))
    assert reply == {
        "provider": "application", "key_id": f"org-{org_a.id}-primary", "rotation_days": 90,
        "last_rotated_at": None, "next_rotation_at": None, "encrypted_connections": 1, "total_connections": 1,
        "status": "healthy", "master_key_configured": True, "managed_material": "external-env",
        "rotation_state": "idle",
    }  # fmt: skip
    assert signed_in(org_a, "member").get("/workspace/keys").status_code == 403


def test_key_settings_only_take_the_application_provider(org_a: Org) -> None:
    admin = signed_in(org_a)
    other = admin.put("/workspace/keys", json={"provider": "aws_kms"})
    assert other.status_code == 400 and error(other)["code"] == "provider_unavailable"
    assert error(admin.put("/workspace/keys", json={"rotation_days": 0}))["details"]["fields"] == {
        "rotation_days": "Use a value from 1 to 3,650."
    }
    saved = data(admin.put("/workspace/keys", json={"rotation_days": 30, "key_id": "bluebird-main"}))
    assert (saved["rotation_days"], saved["key_id"]) == (30, "bluebird-main")
    assert entries(org_a, "workspace_key")[-1].after == {
        "provider": "application", "key_id": "bluebird-main", "rotation_days": 30,
    }  # fmt: skip


def test_rotate_now_reseals_every_secret_with_a_new_data_key(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    queued: list[tuple[int, int | None]] = []
    monkeypatch.setattr(keys, "dispatch", lambda org_id, user_id: queued.append((org_id, user_id)))
    admin = signed_in(org_a)
    created = data(admin.post("/connections", json=POSTGRES_FORM))
    with new_session() as db:
        db.info["organization_id"] = org_a.id
        row = db.get(ConnectionSecret, created["id"])
        assert row is not None and row.data_key_version == 1
        # A secret setting written before this phase: sealed by the key ring directly.
        blob, version = get_keyring().encrypt("smtp-pass", f"workspace_settings:{org_a.id}:smtp_password")
        db.add(WorkspaceSetting(organization_id=org_a.id, key="smtp_password", is_secret=True,
                                value_encrypted=blob, key_version=version))  # fmt: skip
        db.commit()

    started = admin.post("/workspace/keys/rotate")
    assert started.status_code == 202
    assert data(started) == {"job_id": f"keyrot_{org_a.id}_2", "state": "running"}
    assert queued == [(org_a.id, org_a.admin.id)]
    assert data(admin.get("/workspace/keys"))["rotation_state"] == "running"
    again = admin.post("/workspace/keys/rotate")
    assert again.status_code == 409 and error(again)["code"] == "rotation_running"

    assert keys.rotate(org_a.id, org_a.admin.id) == "done"
    with new_session() as db:
        db.info["organization_id"] = org_a.id
        states = dict(db.execute(select(WorkspaceDataKey.version, WorkspaceDataKey.state)).all())
        assert states == {1: "retired", 2: "active"}
        secret = db.get(ConnectionSecret, created["id"])
        assert secret is not None and secret.data_key_version == 2
        assert secret_store.read(db, org_a.id, created["id"])["password"] == POSTGRES_FORM["password"]
        setting = db.get(WorkspaceSetting, (org_a.id, "smtp_password"))
        assert setting is not None and setting.data_key_version == 2
        assert ws.read_secret_row(db, setting) == "smtp-pass"
    reply = data(admin.get("/workspace/keys"))
    assert reply["rotation_state"] == "idle" and reply["status"] == "healthy"
    assert reply["next_rotation_at"] is not None and reply["last_rotated_at"] is not None
    assert entries(org_a, "workspace_key")[-1].after == {"version": 2, "resealed": 2}


def test_a_workspace_past_its_rotation_date_rotates_by_itself(org_a: Org) -> None:
    admin = signed_in(org_a)
    data(admin.get("/workspace/keys"))
    with platform_session() as db:
        db.execute(text("UPDATE workspace_keys SET next_rotation_at = :t"), {"t": clock.now() - timedelta(days=1)})
        db.commit()
    assert data(admin.get("/workspace/keys"))["status"] == "rotation_due"
    assert keys.rotate_due() == 1
    assert data(admin.get("/workspace/keys"))["status"] == "healthy"


# --- Danger zone ---------------------------------------------------------------------------------------------------


def allow_danger(org: Org) -> None:
    with platform_session() as db:
        membership = db.scalar(
            select(Membership).where(Membership.organization_id == org.id, Membership.user_id == org.admin.id)
        )
        assert membership is not None
        membership.can_suspend_organization = membership.can_delete_organization = True
        db.commit()


def test_only_members_with_the_danger_flags_may_suspend_or_delete(org_a: Org) -> None:
    admin = signed_in(org_a)
    assert data(admin.get("/workspace/danger")) == {"can_suspend": False, "can_delete": False}
    body = {"confirm_name": org_a.name, "reason": "Moving to a new workspace"}
    refused = admin.post("/workspace/suspend", json=body)
    assert refused.status_code == 403 and error(refused)["code"] == "danger_not_allowed"
    allow_danger(org_a)
    assert data(admin.get("/workspace/danger")) == {"can_suspend": True, "can_delete": True}
    wrong = admin.post("/workspace/suspend", json={**body, "confirm_name": org_a.name.lower()})
    assert wrong.status_code == 400 and error(wrong)["code"] == "confirmation_mismatch"
    short = admin.post("/workspace/suspend", json={**body, "reason": "why"})
    assert error(short)["details"]["fields"] == {"reason": "Give a reason of 10 to 500 characters."}


def test_suspend_signs_everyone_out_until_support_reactivates(org_a: Org) -> None:
    allow_danger(org_a)
    admin = signed_in(org_a)
    member = signed_in(org_a, "member")
    done = admin.post("/workspace/suspend", json={"confirm_name": org_a.name, "reason": "A security incident"})
    assert data(done) == {"status": "suspended"}
    assert member.get("/me").status_code == 401
    again = browser(org_a).login(org_a.member.email, org_a.member.password)
    assert again.status_code == 403 and error(again)["code"] == "workspace_suspended"
    with platform_session() as db:
        danger.reactivate(db, org_a.slug)
        db.commit()
    assert browser(org_a).login(org_a.member.email, org_a.member.password).status_code == 200
    assert [e.action for e in entries(org_a, "organization")] == ["suspend", "reactivate"]


def test_delete_removes_the_workspace_and_holds_its_slug(
    org_a: Org, org_b: Org, root: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    queued: list[int] = []
    monkeypatch.setattr(danger, "dispatch", queued.append)
    allow_danger(org_a)
    admin = signed_in(org_a)
    data(admin.post("/dashboards", json={"name": "Plan"}))
    data(admin.post("/connections", json=POSTGRES_FORM))
    started = admin.post("/workspace/delete", json={"confirm_name": org_a.name, "reason": "We are closing down"})
    assert started.status_code == 202 and data(started) == {"status": "deleting"}
    assert admin.get("/me").status_code == 401
    # A file in each folder a workspace keeps files in; org_b's AI folder must survive.
    from app.connections.files import storage_root

    folders = [storage_root() / f"org_{org_a.id}", storage_root() / "ai" / str(org_a.id),
               storage_root() / "workflows" / str(org_a.id)]  # fmt: skip
    kept = storage_root() / "ai" / str(org_b.id)
    for folder in [*folders, kept]:
        (folder / "1").mkdir(parents=True, exist_ok=True)
        (folder / "1" / "file.txt").write_text("x")
    assert danger.run_delete(queued[0]) == "done"
    assert [folder.exists() for folder in folders] == [False, False, False] and kept.exists()
    with platform_session() as db:
        assert db.get(Organization, org_a.id) is None
        record = db.get(OrganizationDeletion, queued[0])
        assert record is not None and (record.status, record.slug) == ("done", org_a.slug)
        assert db.get(Organization, org_b.id) is not None
    signup = sign_up(root, organization__name=org_a.name, user__email="sam@new.example")
    assert signup.status_code == 409 and error(signup)["code"] == "slug_taken"


# --- Guardrails (3.17, 4.11) ---------------------------------------------------------------------------------------


def test_guardrails_cap_dataset_and_chart_queries(org_a: Org) -> None:
    from app.charts import service as charts
    from app.datasets import service as datasets
    from app.models import Dataset
    from tests.test_charts import rows_dataset

    admin = signed_in(org_a)
    dataset_id = rows_dataset(admin)
    with new_session() as db:
        db.info["organization_id"] = org_a.id
        dataset = db.get(Dataset, dataset_id)
        assert dataset is not None
        before = datasets.query_timeout(dataset)
        assert charts.row_limit_for(dataset, None, 500) == 500
    limits = [
        {"key": "query_timeout_seconds", "value": "5"},
        {"key": "max_rows_enabled", "value": "true"},
        {"key": "max_rows", "value": "10"},
    ]
    data(admin.put("/workspace/settings", json=limits))
    with new_session() as db:
        db.info["organization_id"] = org_a.id
        dataset = db.get(Dataset, dataset_id)
        assert dataset is not None
        assert datasets.query_timeout(dataset) == min(before, 5)
        assert charts.row_limit_for(dataset, None, 500) == 10


# --- Appearance (3.20, 4.15) ---------------------------------------------------------------------------------------


def test_every_member_reads_the_appearance_and_admins_change_it(org_a: Org) -> None:
    member = signed_in(org_a, "member")
    assert data(member.get("/workspace/appearance")) == {
        "theme": "default", "accent": "default", "density": "balanced", "report_footer_text": "",
        "brand_logo_url": "",
    }  # fmt: skip
    admin = signed_in(org_a)
    look = [
        {"key": "ui_theme", "value": "midnight"},
        {"key": "ui_accent", "value": "violet"},
        {"key": "ui_density", "value": "compact"},
        {"key": "report_footer_text", "value": "Confidential: staff only."},
    ]
    data(admin.put("/workspace/settings", json=look))
    reply = data(member.get("/workspace/appearance"))
    assert (reply["theme"], reply["accent"], reply["density"]) == ("midnight", "violet", "compact")
    assert reply["report_footer_text"] == "Confidential: staff only."
    wrong = admin.put("/workspace/settings", json=[{"key": "ui_theme", "value": "neon"}])
    assert error(wrong)["details"]["fields"] == {"ui_theme": "Pick one of the options."}


def test_the_logo_takes_an_https_image_address(org_a: Org) -> None:
    admin = signed_in(org_a)
    assert signed_in(org_a, "member").put("/workspace/appearance/logo", json={"brand_logo_url": ""}).status_code == 403
    for bad in ("http://cdn.example/logo.svg", "https://cdn.example/logo", "javascript:alert(1)", 42):
        refused = admin.put("/workspace/appearance/logo", json={"brand_logo_url": bad})
        assert error(refused)["details"]["fields"] == {"brand_logo_url": "Use an https:// address of an image."}
    long_url = "https://a.example/" + "x" * 500 + ".png"
    too_long = admin.put("/workspace/appearance/logo", json={"brand_logo_url": long_url})
    assert error(too_long)["details"]["fields"] == {"brand_logo_url": "Use 500 characters at most."}

    url = "https://cdn.example/brand/logo.SVG?v=2"
    assert data(admin.put("/workspace/appearance/logo", json={"brand_logo_url": f"  {url} "}))["brand_logo_url"] == url
    assert data(admin.get("/workspace/preferences"))["brand_logo_url"] == url
    assert data(admin.put("/workspace/appearance/logo", json={"brand_logo_url": ""}))["brand_logo_url"] == ""
    changes = entries(org_a, "workspace_preferences")
    assert [(e.before, e.after) for e in changes] == [
        ({"brand_logo_url": ""}, {"brand_logo_url": url}),
        ({"brand_logo_url": url}, {"brand_logo_url": ""}),
    ]
