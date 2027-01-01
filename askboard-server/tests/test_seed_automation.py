"""`python -m app.cli seed-automation SLUG EMAIL` (plan 10 section 5.13): the demo alert, report and workflow."""

from __future__ import annotations

import pytest

from app.examples import automation
from tests.conftest import Org, data, signed_in


def test_seeds_once_and_finds_everything_the_second_time(org_a: Org) -> None:
    first = automation.seed(org_a.slug, org_a.admin.email)
    assert first.found == []
    assert first.made == [
        f"source {automation.CONNECTION}", f"dataset {automation.DATASET}", f"chart {automation.BY_REGION}",
        f"chart {automation.BY_MONTH}", f"alert {automation.ALERT}", f"digest {automation.REPORT}",
        f"automation {automation.WORKFLOW}",
    ]  # fmt: skip
    api = signed_in(org_a)
    listed = {row["name"]: row for row in data(api.get("/alerts?type=alert"))}
    alert = listed[automation.ALERT]
    assert alert["condition"]["expression"] == "revenue < 250000" and alert["recipients"] == [org_a.admin.email]
    [delivery] = data(api.get(f"/alerts/{alert['id']}/deliveries"))
    assert (delivery["status"], delivery["error"]) == ("failed", automation.SMTP_MISSING)
    [report] = data(api.get("/alerts?type=report"))
    assert (report["name"], report["schedule_cron"]) == (automation.REPORT, "0 8 * * 1")
    [workflow] = data(api.get("/workflows"))
    assert (workflow["name"], workflow["status"]) == (automation.WORKFLOW, "draft")
    steps = {n["type"] for n in data(api.get(f"/workflows/{workflow['id']}"))["nodes"]}
    assert steps == {"database", "upload", "visual_transform", "python", "slack", "store_database"}
    # The made-up data gives the alert something to say: West stays under $250k.
    check = data(api.post("/alerts/test", json={"mode": "check", "alert": {**alert, "id": alert["id"]}}))
    assert "It would fire now" in str(check)

    again = automation.seed(org_a.slug, org_a.admin.email)
    assert again.made == [] and len(again.found) == 6


def test_refuses_an_unknown_workspace_or_a_stranger(org_a: Org, org_b: Org) -> None:
    with pytest.raises(automation.SeedError, match="no workspace"):
        automation.seed("no-such-workspace", org_a.admin.email)
    with pytest.raises(automation.SeedError, match="isn't an active member"):
        automation.seed(org_a.slug, org_b.admin.email)
