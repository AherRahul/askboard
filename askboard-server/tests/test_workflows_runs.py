"""Running workflows (plan 10 sections 4.16 to 4.18): a real run end to end, dry runs, error handling, retries,
overlap, cancel, auto-pause, the schedule tick, incremental reads, writing to Postgres and the API step."""

from __future__ import annotations

import base64
import csv
import io
import json
import time
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import respx
from sqlalchemy import select, text

from app.config import get_settings
from app.connections import guard
from app.core import clock
from app.core.mail import MemoryMailer
from app.core.redis import get_redis
from app.db import get_engine, platform_session
from app.models import PythonLabJob, Workflow, WorkflowNodeState, WorkflowRun, WorkspaceFeatureSwitch
from app.pylab import storage
from app.workflows import engine, executors
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.pylab_support import (  # noqa: F401 - the `inline` and `local` fixtures
    LocalBackend,
    inline_fixture,
    local_fixture,
)
from tests.test_connection_tests import pg_form
from tests.test_workflows_api import complete

DONE = {"succeeded", "failed", "cancelled", "skipped"}


@pytest.fixture(autouse=True)
def later(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, float]]:
    """Retries wait a minute (and queued runs 30 s): recorded here instead of timed, so no timer outlives its
    test and runs another test's run."""
    waiting: list[tuple[int, float]] = []
    original = engine.dispatch

    def dispatch(db: Any, found: WorkflowRun, countdown: float = 0) -> None:
        if countdown:
            waiting.append((found.id, countdown))
            return
        original(db, found, countdown)

    monkeypatch.setattr(engine, "dispatch", dispatch)
    return waiting


def wait(api: Api, workflow_id: int, run_id: int, timeout: float = 60.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        found = dict(data(api.get(f"/workflows/{workflow_id}/runs/{run_id}")))
        if found["status"] in DONE:
            return found
        assert time.monotonic() < deadline, found
        time.sleep(0.2)


def run(api: Api, workflow_id: int, **payload: Any) -> dict[str, Any]:
    started = api.post(f"/workflows/{workflow_id}/run", json=payload)
    assert started.status_code == 202, started.text
    reply = data(started)
    assert list(reply) == ["run_id", "number", "status"] and reply["status"] == "queued"
    return wait(api, workflow_id, reply["run_id"])


def steps(found: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["node_id"]: s for s in found["steps"]}


def attachments(mail: Any) -> dict[str, bytes]:
    names = json.loads(mail.meta.get("attachments", "[]"))
    return {n: base64.b64decode(mail.meta[f"attachment:{n}"]) for n in names}


def save(api: Api, workflow: dict[str, Any], **changes: Any) -> dict[str, Any]:
    response = api.put(f"/workflows/{workflow['id']}", json={"version": workflow["version"], **changes})
    assert response.status_code == 200, response.text
    return dict(data(response))


def with_nodes(workflow: dict[str, Any], change: dict[str, dict[str, Any]],
               extra_nodes: list[dict[str, Any]] | None = None,
               extra_edges: list[dict[str, Any]] | None = None) -> dict[str, Any]:  # fmt: skip
    """The saved graph with some steps' settings changed (and steps or links added)."""
    nodes = []
    for item in workflow["nodes"]:
        patch = change.get(item["id"], {})
        nodes.append({**item, **{k: v for k, v in patch.items() if k != "config"},
                      "config": {**item["config"], **patch.get("config", {})}})  # fmt: skip
    return {"nodes": [*nodes, *(extra_nodes or [])], "edges": [*workflow["edges"], *(extra_edges or [])]}


BAD_METRIC = {"agg": {"config": {"metrics": [{"fn": "sum", "column": "colour", "as": "total"}]}}}


# --- A run, end to end ---------------------------------------------------------------------------------------------


def test_a_run_aggregates_the_upload_and_emails_the_result(org_a: Org, mailer: MemoryMailer) -> None:
    api = signed_in(org_a)
    workflow = complete(api)
    found = run(api, workflow["id"])
    assert found["status"] == "succeeded", found
    assert found["number"] == 1 and found["trigger"] == "manual" and found["is_dry_run"] is False
    assert found["trigger_label"] == "Manual by Admin Bluebird"
    assert found["error"] is None and found["failed_step"] is None and found["duration_ms"] is not None
    by_node = steps(found)
    assert [s["node_id"] for s in found["steps"]] == ["in", "agg", "out"]
    assert {s["status"] for s in found["steps"]} == {"succeeded"}
    assert (by_node["in"]["rows_out"], by_node["agg"]["rows_in"], by_node["agg"]["rows_out"]) == (3, 3, 2)
    assert "sample" not in by_node["agg"]

    [mail] = mailer.outbox
    assert mail.to == "team@example.com" and mail.subject == "Daily sales: succeeded"
    assert f"/app/workflows/{workflow['id']}?run={found['id']}" in mail.text
    sent = attachments(mail)["Daily-sales.csv"].decode()
    assert list(csv.reader(io.StringIO(sent))) == [["region", "total"], ["North", "40"], ["South", "20"]]

    saved = data(api.get(f"/workflows/{workflow['id']}"))
    assert saved["last_run_status"] == "succeeded" and saved["last_run_at"] is not None
    listed = api.get(f"/workflows/{workflow['id']}/runs").json()
    assert listed["meta"] == {"next_cursor": None, "total": 1, "count": 1}
    assert "steps" not in listed["data"][0]
    assert data(api.get(f"/workflows/{workflow['id']}/runs?q=fail")) == []


def test_a_dry_run_reads_and_shows_samples_but_sends_nothing(org_a: Org, mailer: MemoryMailer) -> None:
    api = signed_in(org_a)
    workflow = complete(api)
    found = run(api, workflow["id"], dry_run=True)
    assert found["status"] == "succeeded" and found["is_dry_run"] is True
    assert found["trigger_label"] == "Dry run by Admin Bluebird"
    out = steps(found)["out"]
    assert (out["status"], out["skip_reason"]) == ("skipped", "Skipped in a dry run")
    assert (out["rows_in"], out["rows_out"]) == (2, None)  # what it would have sent: the 2 aggregated rows
    assert mailer.outbox == []
    sampled = steps(data(api.get(f"/workflows/{workflow['id']}/runs/{found['id']}?include=sample")))
    assert sampled["agg"]["has_sample"] is True
    assert sampled["agg"]["sample"] == {"columns": ["region", "total"], "rows": [["North", 40], ["South", 20]]}
    assert data(api.get(f"/workflows/{workflow['id']}"))["last_run_status"] is None  # dry runs don't count

    # Someone who can only read workflows may dry run, and cancel their own dry run, but not run for real.
    grant(org_a, org_a.member.id, "workflows.read", role_name="Workflow reader")
    member = signed_in(org_a, "member")
    assert member.post(f"/workflows/{workflow['id']}/run", json={}).status_code == 403
    mine = run(member, workflow["id"], dry_run=True)
    assert mine["trigger_label"] == "Dry run by Member Bluebird" and mine["status"] == "succeeded"


# --- Errors ----------------------------------------------------------------------------------------------------------


def test_a_failing_step_fails_the_run_and_failure_outputs_still_send(org_a: Org, mailer: MemoryMailer) -> None:
    api = signed_in(org_a)
    workflow = complete(api)
    alarm = {"id": "alarm", "type": "email", "name": "Tell me", "config": {"recipients": "ops@example.com",
                                                                            "trigger": "failure"}}  # fmt: skip
    workflow = save(api, workflow, **with_nodes(workflow, BAD_METRIC, [alarm],
                                                [{"source": "agg", "target": "alarm"}]))  # fmt: skip
    found = run(api, workflow["id"])
    assert found["status"] == "failed"
    assert found["error"] == "By region: colour isn't in the data that arrives at this step."
    assert found["failed_step"] == {"node_id": "agg", "name": "By region",
                                    "error": "colour isn't in the data that arrives at this step."}  # fmt: skip
    by_node = steps(found)
    assert by_node["agg"]["has_sample"] is True  # the rows it was given, to see what went wrong
    assert (by_node["out"]["status"], by_node["out"]["skip_reason"]) == ("skipped", "Runs on success only")
    assert by_node["alarm"]["status"] == "succeeded"
    assert [(m.to, m.subject) for m in mailer.outbox] == [("ops@example.com", "Daily sales: failed")]
    assert data(api.get(f"/workflows/{workflow['id']}/runs?q=fail"))[0]["id"] == found["id"]


@pytest.mark.parametrize(("handling", "agg_status", "out_status"), [("skip", "skipped", "skipped"),
                                                                     ("empty", "succeeded", "succeeded")])  # fmt: skip
def test_error_handling_skip_and_empty(org_a: Org, mailer: MemoryMailer, handling: str, agg_status: str,
                                       out_status: str) -> None:  # fmt: skip
    api = signed_in(org_a)
    workflow = complete(api)
    change = {"agg": {**BAD_METRIC["agg"], "error_handling": handling}}
    workflow = save(api, workflow, **with_nodes(workflow, change))
    found = run(api, workflow["id"])
    assert found["status"] == "succeeded", found
    by_node = steps(found)
    assert by_node["agg"]["status"] == agg_status and by_node["agg"]["error"]
    assert by_node["out"]["status"] == out_status
    if handling == "skip":
        assert by_node["agg"]["skip_reason"] == "Failed and skipped"
        assert by_node["out"]["skip_reason"] == "Upstream step skipped"
        assert mailer.outbox == []
    else:
        assert by_node["agg"]["rows_out"] == 0
        assert len(mailer.outbox) == 1


ROLLING = (
    "import pandas as pd\n"
    "\n"
    "def transform(input_df):\n"
    "    df = input_df.copy()\n"
    '    df["rolling_avg"] = df["amount"].rolling(2, min_periods=1).mean()\n'
    "    return df\n"
)


def with_python(api: Api, workflow: dict[str, Any], script: str, timeout_seconds: int = 60) -> dict[str, Any]:
    """Upload -> Python Script -> Email."""
    python = {"id": "py", "type": "python", "name": "Rolling average", "position": {"x": 240, "y": 0},
              "config": {"runtime": "python-3.12", "script": script, "timeout_seconds": timeout_seconds}}  # fmt: skip
    nodes = [workflow["nodes"][0], python, workflow["nodes"][2]]
    edges = [{"source": "in", "target": "py"}, {"source": "py", "target": "out"}]
    return save(api, workflow, nodes=nodes, edges=edges)


def test_a_python_step_runs_in_the_sandbox_and_passes_its_table_on(
    org_a: Org, mailer: MemoryMailer, local: LocalBackend
) -> None:
    api = signed_in(org_a)
    workflow = with_python(api, complete(api), ROLLING)
    found = run(api, workflow["id"])
    assert found["status"] == "succeeded", found
    step = steps(found)["py"]
    assert (step["rows_in"], step["rows_out"]) == (3, 3)
    assert step["python_job_id"] and step["python_job_id"].startswith("job_")
    [mail] = mailer.outbox
    sent = attachments(mail)["Daily-sales.csv"].decode().splitlines()
    assert sent[0] == "region,amount,rolling_avg"
    assert [line.split(",")[2] for line in sent[1:]] == ["10.0", "15.0", "25.0"]

    job = data(api.get(f"/python-lab/jobs/{step['python_job_id']}"))
    assert job["status"] == "succeeded" and job["script_name"] == "Daily sales - Rolling average"
    assert job["parameters"] == {"workflow_id": workflow["id"], "run_id": found["id"], "node_id": "py"}
    assert [i["alias"] for i in job["inputs"]] == ["input_df"]
    with platform_session() as db:
        assert db.get(PythonLabJob, step["python_job_id"]).source == "workflow"  # type: ignore[union-attr]
    staged = storage.path_of(f"org_{org_a.id}/workflows/runs/{found['id']}")
    assert not staged.exists()  # the step's input file is removed once the job has read it


def test_a_python_step_reports_the_scripts_error_and_line(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    script = "def transform(input_df):\n    raise ValueError('no rows for East')\n"
    workflow = with_python(api, complete(api), script)
    found = run(api, workflow["id"])
    assert found["status"] == "failed"
    step = steps(found)["py"]
    assert step["error"] == "ValueError: no rows for East (line 2)"
    assert step["python_job_id"].startswith("job_")


def test_a_python_step_must_return_a_dataframe(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    workflow = with_python(api, complete(api), "def transform(input_df):\n    return len(input_df)\n")
    found = run(api, workflow["id"])
    assert found["status"] == "failed"
    assert steps(found)["py"]["error"] == executors.PYTHON_NOT_A_TABLE


def test_a_python_step_fails_while_python_lab_is_switched_off(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    workflow = with_python(api, complete(api), ROLLING)
    with platform_session() as db:
        db.add(WorkspaceFeatureSwitch(organization_id=org_a.id, place="python_lab.run", is_on=False))
        db.commit()
    found = run(api, workflow["id"])
    assert found["status"] == "failed"
    step = steps(found)["py"]
    assert step["error"] == executors.PYTHON_OFF and step["python_job_id"] is None


def test_a_python_step_is_stopped_at_its_own_timeout(org_a: Org, local: LocalBackend) -> None:
    api = signed_in(org_a)
    script = "import time\n\ndef transform(input_df):\n    time.sleep(30)\n    return input_df\n"
    workflow = with_python(api, complete(api), script, timeout_seconds=1)
    found = run(api, workflow["id"])
    assert found["status"] == "failed"
    step = steps(found)["py"]
    assert step["error"] == executors.PYTHON_TOO_SLOW.format(seconds=1)
    job = data(api.get(f"/python-lab/jobs/{step['python_job_id']}"))
    assert job["cancel_requested"] is True


def test_a_failed_run_is_retried_later(org_a: Org, later: list[tuple[int, float]]) -> None:
    api = signed_in(org_a)
    workflow = complete(api, max_retries=1, retry_interval_seconds=10)
    workflow = save(api, workflow, **with_nodes(workflow, BAD_METRIC))
    first = run(api, workflow["id"])
    assert first["status"] == "failed"
    deadline = time.monotonic() + 10
    while not later and time.monotonic() < deadline:
        time.sleep(0.1)
    [(retry_id, countdown)] = later
    assert countdown == 10
    retry = data(api.get(f"/workflows/{workflow['id']}/runs/{retry_id}"))
    assert (retry["trigger"], retry["attempt"], retry["retry_of_run_id"]) == ("retry", 2, first["id"])
    assert retry["trigger_label"] == "Retry 1 of 1" and retry["status"] == "queued"
    assert retry["run_as_user_id"] == org_a.admin.id and retry["started_by"] is None
    # The retry runs as it would from the queue, fails again, and isn't retried a second time.
    engine.run_task({"run_id": retry_id})
    assert data(api.get(f"/workflows/{workflow['id']}/runs/{retry_id}"))["status"] == "failed"
    assert len(later) == 1


def test_running_it_again_replaces_a_waiting_retry(org_a: Org, later: list[tuple[int, float]]) -> None:
    api = signed_in(org_a)
    workflow = complete(api)
    workflow = save(api, workflow, **with_nodes(workflow, BAD_METRIC))
    first = run(api, workflow["id"])
    deadline = time.monotonic() + 10
    while not later and time.monotonic() < deadline:
        time.sleep(0.1)
    [(retry_id, countdown)] = later
    assert countdown == 60  # the default interval
    second = run(api, workflow["id"])  # not refused: the waiting retry isn't running
    assert second["number"] == first["number"] + 2
    replaced = data(api.get(f"/workflows/{workflow['id']}/runs/{retry_id}"))
    assert (replaced["status"], replaced["skip_reason"]) == ("skipped", "replaced")
    engine.run_task({"run_id": retry_id})  # when its timer fires, it does nothing
    assert data(api.get(f"/workflows/{workflow['id']}/runs/{retry_id}"))["steps"] == []


def test_a_final_failure_tells_the_owner_and_runs_keep_last_modified(
    org_a: Org, mailer: MemoryMailer, later: list[tuple[int, float]]
) -> None:
    api = signed_in(org_a)
    workflow = complete(api, max_retries=0, settings={"on_failure": "notify_owner"})
    workflow = save(api, workflow, **with_nodes(workflow, BAD_METRIC))
    assert run(api, workflow["id"])["status"] == "failed"
    after = data(api.get(f"/workflows/{workflow['id']}"))
    # A run isn't an edit: "Last modified" stays the save's time.
    assert after["last_run_status"] == "failed" and after["updated_at"] == workflow["updated_at"]
    deadline = time.monotonic() + 10  # the email follows the run's last commit
    while not [m for m in mailer.outbox if m.meta.get("kind") == "workflow_failed"] and time.monotonic() < deadline:
        time.sleep(0.1)
    [mail] = [m for m in mailer.outbox if m.meta.get("kind") == "workflow_failed"]
    assert mail.to == org_a.admin.email and mail.subject == f'Your automation "{workflow["name"]}" failed'
    assert f"/app/workflows/{workflow['id']}" in mail.text and later == []


def test_failed_runs_in_a_row_pause_a_published_workflow(org_a: Org) -> None:
    api = signed_in(org_a)
    workflow = complete(api, settings={"auto_disable_after_failures": 2})
    workflow = save(api, workflow, **with_nodes(workflow, BAD_METRIC))
    data(api.post(f"/workflows/{workflow['id']}/publish"))
    assert run(api, workflow["id"])["status"] == "failed"
    assert data(api.get(f"/workflows/{workflow['id']}"))["status"] == "ready"
    assert run(api, workflow["id"])["status"] == "failed"
    paused = data(api.get(f"/workflows/{workflow['id']}"))
    assert paused["status"] == "paused" and paused["paused_reason"] == "Paused after 2 failed runs in a row."
    assert data(api.get("/workflows/stats"))["last_run_failed"] == 1


# --- Overlap, cancel, delete -----------------------------------------------------------------------------------------


def add_run(org: Org, workflow_id: int, status: str, number: int) -> int:
    with platform_session() as db:
        found = WorkflowRun(organization_id=org.id, workflow_id=workflow_id, number=number, version=1,
                            trigger="manual", status=status, run_as_user_id=org.admin.id, started_by=org.admin.id,
                            started_at=clock.now() if status == "running" else None)  # fmt: skip
        db.add(found)
        db.commit()
        return found.id


def test_overlap_cancel_and_delete_while_running(org_a: Org) -> None:
    api = signed_in(org_a)
    workflow = complete(api)
    workflow_id = workflow["id"]
    running = add_run(org_a, workflow_id, "running", 1)
    assert data(api.get("/workflows"))[0]["is_running"] is True

    refused = api.post(f"/workflows/{workflow_id}/run", json={})
    assert refused.status_code == 409 and error(refused)["code"] == "workflow_running"
    assert error(refused)["message"] == "This automation is already running. Wait for that run to finish or cancel it."
    assert run(api, workflow_id, dry_run=True)["status"] == "succeeded"  # a dry run doesn't wait
    deleting = api.delete(f"/workflows/{workflow_id}")
    assert deleting.status_code == 409
    assert error(deleting)["message"] == "This automation is running. Cancel the run first."

    cancelling = api.post(f"/workflows/{workflow_id}/runs/{running}/cancel")
    assert cancelling.status_code == 202 and data(cancelling) == {"run_id": running, "status": "cancelling"}
    assert get_redis().get(engine.cancel_key(running))

    queued = add_run(org_a, workflow_id, "queued", 3)
    assert data(api.post(f"/workflows/{workflow_id}/runs/{queued}/cancel"))["status"] == "cancelled"
    again = api.post(f"/workflows/{workflow_id}/runs/{queued}/cancel")
    assert again.status_code == 409 and error(again)["code"] == "run_finished"
    assert error(again)["message"] == "This run has already finished."
    engine.run_task({"run_id": queued})  # a cancelled run that reaches a worker does nothing
    assert data(api.get(f"/workflows/{workflow_id}/runs/{queued}"))["steps"] == []

    # Once nothing runs, it can be deleted.
    with platform_session() as db:
        row = db.get(WorkflowRun, running)
        assert row is not None
        row.status = "failed"
        db.commit()
    assert api.delete(f"/workflows/{workflow_id}").status_code == 200


def test_cancelling_a_run_in_progress_stops_it(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    workflow = complete(api)
    original = executors.run_upload

    def upload_then_cancel(ctx: Any, node: dict[str, Any]) -> Any:
        found = original(ctx, node)
        get_redis().set(engine.cancel_key(ctx.run.id), "1")  # the person pressed Cancel during this step
        return found

    monkeypatch.setattr(executors, "run_upload", upload_then_cancel)
    found = run(api, workflow["id"])
    assert found["status"] == "cancelled" and found["error"] is None
    by_node = steps(found)
    assert by_node["in"]["status"] == "succeeded"
    assert (by_node["agg"]["status"], by_node["agg"]["skip_reason"]) == ("skipped", "Cancelled")


def test_stopped_after_words() -> None:
    assert engine.stopped_after(3600) == "Stopped after 60 minutes."
    assert engine.stopped_after(60) == "Stopped after 1 minute."
    assert engine.stopped_after(90) == "Stopped after 90 seconds."


def test_a_run_past_its_timeout_stops(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    workflow = complete(api, settings={"timeout_seconds": 60})
    original = executors.run_upload
    late = {"now": False}

    def late_upload(ctx: Any, node: dict[str, Any]) -> Any:
        found = original(ctx, node)
        late["now"] = True  # the minute runs out while this step finishes
        return found

    monkeypatch.setattr(executors, "run_upload", late_upload)
    monkeypatch.setattr(engine.Run, "remaining", lambda self: -1.0 if late["now"] else 60.0)
    found = run(api, workflow["id"])
    assert found["status"] == "failed" and found["error"] == "Stopped after 1 minute."


# --- The schedule --------------------------------------------------------------------------------------------------


def test_the_tick_runs_due_workflows_and_moves_the_next_run(org_a: Org, mailer: MemoryMailer) -> None:
    api = signed_in(org_a)
    workflow = complete(api)
    data(api.post(f"/workflows/{workflow['id']}/publish"))
    data(api.put(f"/workflows/{workflow['id']}/schedule", json={"schedule": "0 2 * * *", "timezone": "UTC"}))
    with platform_session() as db:
        row = db.get(Workflow, workflow["id"])
        assert row is not None
        row.next_run_at = clock.now().replace(year=2020)
        db.commit()
    assert engine.schedule_tick() == 1
    assert engine.schedule_tick() == 0  # not due again
    [listed] = data(api.get(f"/workflows/{workflow['id']}/runs"))
    assert listed["trigger"] == "schedule" and listed["trigger_label"] == "Schedule"
    assert listed["run_as_user_id"] == org_a.admin.id  # the person who published it
    assert wait(api, workflow["id"], listed["id"])["status"] == "succeeded"
    assert len(mailer.outbox) == 1
    after = data(api.get(f"/workflows/{workflow['id']}"))
    assert after["next_run_at"] > clock.now().isoformat()[:19]


def test_cleanup_fails_runs_stuck_for_hours(org_a: Org) -> None:
    api = signed_in(org_a)
    workflow = complete(api)
    stuck = add_run(org_a, workflow["id"], "running", 1)
    with platform_session() as db:
        row = db.get(WorkflowRun, stuck)
        assert row is not None
        row.started_at = clock.now().replace(year=2020)
        db.commit()
    engine.cleanup()
    found = data(api.get(f"/workflows/{workflow['id']}/runs/{stuck}"))
    assert found["status"] == "failed" and found["error"] == "Stopped after 60 minutes."


# --- Postgres in and out -------------------------------------------------------------------------------------------


@pytest.fixture
def private_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "allow_private_networks", True)


@pytest.fixture
def source() -> Iterator[None]:
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS wf_src CASCADE"))
        conn.execute(text("CREATE SCHEMA wf_src"))
        conn.execute(text("CREATE TABLE wf_src.orders (id int, store int, amount float, updated_at timestamp); "
                          "INSERT INTO wf_src.orders VALUES (1, 1, 10, '2026-01-01'), (2, 1, 20, '2026-01-02'), "
                          "(3, 2, 5, '2026-01-03'), (4, 2, 5, '2026-01-04'), (5, 3, 1, '2026-01-05'); "
                          "CREATE TABLE wf_src.totals (store int PRIMARY KEY, total float)"))  # fmt: skip
    yield
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS wf_src CASCADE"))


def connection(api: Api, writes: bool = True) -> int:
    form = pg_form(name="Writable" if writes else "Read only",
                   metadata_json={"expose_in_sqllab": True, "allow_ddl_dml": writes})  # fmt: skip
    response = api.post("/connections", json=form)
    assert response.status_code == 201, response.text
    return int(data(response)["id"])


def pg_workflow(api: Api, connection_id: int) -> dict[str, Any]:
    nodes = [
        {"id": "in", "type": "database", "name": "Orders", "config": {
            "connection_id": connection_id, "schema": "wf_src", "table": "orders", "read_mode": "incremental",
            "watermark_column": "id"}},
        {"id": "agg", "type": "aggregate", "name": "By store", "config": {
            "group_by": ["store"], "metrics": [{"fn": "sum", "column": "amount", "as": "total"}]}},
        {"id": "totals", "type": "store_database", "name": "Totals", "config": {
            "connection_id": connection_id, "table": "wf_src.totals", "write_mode": "upsert", "primary_key": "store"}},
        {"id": "copy", "type": "store_database", "name": "Copy", "config": {
            "connection_id": connection_id, "table": "wf_src.order_copy", "write_mode": "create"}},
    ]  # fmt: skip
    edges = [{"source": "in", "target": "agg"}, {"source": "agg", "target": "totals"},
             {"source": "in", "target": "copy"}]  # fmt: skip
    response = api.post("/workflows", json={"name": "Store totals", "nodes": nodes, "edges": edges})
    assert response.status_code == 201, response.text
    return dict(data(response))


def query(sql: str) -> list[tuple[Any, ...]]:
    with get_engine().connect() as conn:
        return [tuple(r) for r in conn.execute(text(sql))]


def test_database_in_store_out_incremental_and_upsert(org_a: Org, private_allowed: None, source: None) -> None:
    api = signed_in(org_a)
    workflow = pg_workflow(api, connection(api))
    assert data(api.post(f"/workflows/{workflow['id']}/validate"))["valid"] is True

    dry = run(api, workflow["id"], dry_run=True)
    assert dry["status"] == "succeeded" and steps(dry)["totals"]["skip_reason"] == "Skipped in a dry run"
    assert query("SELECT count(*) FROM wf_src.totals") == [(0,)]
    with platform_session() as db:
        assert db.scalars(select(WorkflowNodeState)).all() == []  # a dry run keeps no watermark

    first = run(api, workflow["id"])
    assert first["status"] == "succeeded", first
    assert steps(first)["in"]["rows_out"] == 5 and first["rows_written"] == 3 + 5
    assert query("SELECT store, total FROM wf_src.totals ORDER BY store") == [(1, 30.0), (2, 10.0), (3, 1.0)]
    assert query("SELECT count(*) FROM wf_src.order_copy") == [(5,)]
    with platform_session() as db:
        state = db.get(WorkflowNodeState, (workflow["id"], "in"))
        assert state is not None and (state.watermark_value, state.watermark_type) == ("5", "number")

    with get_engine().begin() as conn:
        conn.execute(text("INSERT INTO wf_src.orders VALUES (6, 1, 100, '2026-02-01'), (7, 4, 7, '2026-02-02')"))
    second = run(api, workflow["id"])
    assert steps(second)["in"]["rows_out"] == 2  # only the rows past the watermark
    assert query("SELECT store, total FROM wf_src.totals ORDER BY store") == [
        (1, 100.0), (2, 10.0), (3, 1.0), (4, 7.0)]  # fmt: skip
    assert query("SELECT count(*) FROM wf_src.order_copy") == [(7,)]

    third = run(api, workflow["id"])
    assert steps(third)["in"]["rows_out"] == 0
    assert data(api.post(f"/workflows/{workflow['id']}/state/reset", json={"node_id": "in"})) == {"reset": 1}
    assert steps(run(api, workflow["id"]))["in"]["rows_out"] == 7


def test_a_write_needs_a_connection_that_allows_writing(org_a: Org, private_allowed: None, source: None) -> None:
    api = signed_in(org_a)
    workflow = pg_workflow(api, connection(api, writes=False))
    checked = data(api.post(f"/workflows/{workflow['id']}/validate"))
    refused = {(i["node_id"], i["field"], i["code"]) for i in checked["issues"]}
    assert ("totals", "connection_id", "NOT_ALLOWED") in refused
    message = next(i["message"] for i in checked["issues"] if i["node_id"] == "totals")
    assert message == ('Totals: This source only allows reading. Turn on "Allow DDL and DML" in its settings to '
                       "write to it.")  # fmt: skip
    started = api.post(f"/workflows/{workflow['id']}/run", json={})
    assert started.status_code == 400 and error(started)["code"] == "validation_error"


def test_append_to_a_missing_table_says_to_create_it(org_a: Org, private_allowed: None, source: None) -> None:
    api = signed_in(org_a)
    workflow = pg_workflow(api, connection(api))
    change = {"copy": {"config": {"write_mode": "append"}}}
    workflow = save(api, workflow, **with_nodes(workflow, change))
    found = run(api, workflow["id"])
    assert found["status"] == "failed"
    assert steps(found)["copy"]["error"] == (
        "The table wf_src.order_copy doesn't exist. Choose Create if missing to make it."
    )
    with platform_session() as db:
        assert db.scalars(select(WorkflowNodeState)).all() == []  # a failed run keeps no watermark


# --- The API step ----------------------------------------------------------------------------------------------------


def test_the_api_step_pages_through_the_checked_address(org_a: Org, monkeypatch: pytest.MonkeyPatch,
                                                        mailer: MemoryMailer) -> None:  # fmt: skip
    pinned = guard.Resolved(host="api.example.com", address="93.184.216.34")
    monkeypatch.setattr(executors.guard, "resolve", lambda host, port: pinned)
    api = signed_in(org_a)
    nodes = [
        {"id": "in", "type": "api", "name": "Items", "config": {
            "url": "https://api.example.com/items", "auth_type": "bearer", "bearer_token": "tok-123",
            "records_path": "data", "pagination": "page", "max_pages": 5}},
        {"id": "out", "type": "email", "name": "Mail", "config": {"recipients": "team@example.com"}},
    ]  # fmt: skip
    edges = [{"source": "in", "target": "out"}]
    created = api.post("/workflows", json={"name": "Items", "nodes": nodes, "edges": edges})
    workflow_id = data(created)["id"]
    pages = {"1": [{"id": 1, "tags": ["a"], "meta": {"size": 2}}], "2": [{"id": 2, "meta": {"size": 3}}], "3": []}
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"data": pages[request.url.params["page"]]})

    with respx.mock(assert_all_called=True) as mock:
        mock.get(url__startswith="https://93.184.216.34/items").mock(side_effect=answer)
        found = run(api, workflow_id)
    assert found["status"] == "succeeded", found
    assert steps(found)["in"]["rows_out"] == 2
    assert [r.headers["host"] for r in seen] == ["api.example.com"] * 3
    assert {r.headers["authorization"] for r in seen} == {"Bearer tok-123"}
    assert mailer.outbox[0].subject == "Items: succeeded"


def test_the_api_step_refuses_private_addresses(org_a: Org) -> None:
    api = signed_in(org_a)
    nodes = [{"id": "in", "type": "api", "config": {"url": "https://10.0.0.1/items"}},
             {"id": "out", "type": "email", "config": {"recipients": "team@example.com"}}]  # fmt: skip
    edges = [{"source": "in", "target": "out"}]
    created = api.post("/workflows", json={"name": "Inside", "nodes": nodes, "edges": edges})
    found = run(api, data(created)["id"])
    assert found["status"] == "failed" and steps(found)["in"]["error"]
    assert "phase" not in steps(found)["in"]["error"].lower()
