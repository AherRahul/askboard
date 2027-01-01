"""Demo alerts, reports and a workflow (plan 10 section 5.13), so each page has something to show.

`python -m app.cli seed-automation SLUG EMAIL` adds to the workspace SLUG, owned by its member EMAIL:

- a CSV connection "demo revenue" with the dataset "Demo revenue" (four regions over six months, made
  up), and two bar charts on it: "Revenue by region" and "Revenue by month";
- the alert "Region revenue below $250k" on "Revenue by region" (`revenue < 250000`, every day at 09:00, email to
  EMAIL), whose last delivery failed with "SMTP is not configured";
- the report "Weekly revenue" on "Revenue by month" (CSV, Mondays at 08:00);
- the workflow "Daily revenue rollup", a draft: Database and Upload inputs, Visual Transform, Python Script, then
  Slack and Store to Database outputs (its steps are left to fill in).

Everything is found again by name, so running it twice adds nothing. Development and demos only: it never runs by
itself, and it refuses a workspace it can't find or a person who isn't a member.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.tools.base import Caller
from app.ai.tools.runner import build_auth
from app.alerts import service as alerts
from app.alerts.schemas import AlertFields
from app.charts import service as chart_service
from app.connections import service as connections
from app.core import clock
from app.datasets import service as datasets
from app.db import new_session, platform_session
from app.models import Alert, AlertDelivery, Chart, Connection, Dataset, Membership, Organization, User, Workflow
from app.workflows import catalog
from app.workflows import service as workflows

CONNECTION = "demo revenue"
FILE_NAME = "demo_revenue.csv"
SQL = "SELECT * FROM demo_revenue"  # a CSV connection's table is named after the connection
DATASET = "Demo revenue"
BY_REGION = "Revenue by region"
BY_MONTH = "Revenue by month"
ALERT = "Region revenue below $250k"
REPORT = "Weekly revenue"
WORKFLOW = "Daily revenue rollup"
SMTP_MISSING = "SMTP is not configured"

MONTHS = ("2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12")
# Monthly revenue per region. West adds up to about $228k over the six months, so the alert has something to say.
REGIONS = {"North": 62_000, "South": 48_000, "East": 55_000, "West": 38_000}


class SeedError(RuntimeError):
    """The workspace or the person can't be used."""


@dataclass
class SeedResult:
    organization_id: int
    made: list[str] = field(default_factory=list)
    found: list[str] = field(default_factory=list)


def csv_bytes() -> bytes:
    lines = ["month,region,revenue"]
    for i, month in enumerate(MONTHS):
        for j, (region, base) in enumerate(REGIONS.items()):
            lines.append(f"{month},{region},{base + ((i * 7 + j * 3) % 5 - 2) * 1_000}")
    return ("\n".join(lines) + "\n").encode()


def seed(slug: str, email: str) -> SeedResult:
    with platform_session() as db:
        org = db.scalar(select(Organization).where(Organization.slug == slug))
        if org is None:
            raise SeedError(f'There is no workspace "{slug}".')
        user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
        member = (
            db.scalar(
                select(Membership).where(
                    Membership.organization_id == org.id, Membership.user_id == user.id, Membership.is_active.is_(True)
                )
            )
            if user is not None
            else None
        )
        if user is None or member is None:
            raise SeedError(f"{email} isn't an active member of {slug}.")
        org_id, user_id, owner_email = org.id, user.id, user.email
    result = SeedResult(org_id)
    db = new_session()
    db.info["organization_id"] = org_id
    try:
        auth, why = build_auth(db, Caller(organization_id=org_id, user_id=user_id))
        if auth is None:
            raise SeedError(why)
        dataset = _dataset(db, org_id, user_id, result)
        by_region = _chart(db, org_id, user_id, dataset, BY_REGION, "region", result)
        by_month = _chart(db, org_id, user_id, dataset, BY_MONTH, "month", result)
        _alert(db, auth, by_region, owner_email, result)
        _report(db, auth, by_month, owner_email, result)
        _workflow(db, org_id, user_id, result)
    finally:
        db.close()
    return result


def _dataset(db: Session, org_id: int, user_id: int, result: SeedResult) -> Dataset:
    connection = db.scalar(select(Connection).where(func.lower(Connection.name) == CONNECTION.lower()))
    if connection is None:
        content = csv_bytes()
        connection = connections.create_from_upload(
            db, org_id, user_id, name=CONNECTION, db_type="csv", stream=io.BytesIO(content), file_name=FILE_NAME,
            declared_size=len(content), metadata_json=None, extra_json=None, secure_extra=None,
        )  # fmt: skip
        result.made.append(f"source {CONNECTION}")
    dataset = db.scalar(select(Dataset).where(func.lower(Dataset.name) == DATASET.lower()))
    if dataset is not None:
        result.found.append(f"dataset {DATASET}")
        return dataset
    body = {"name": DATASET, "description": "Made-up revenue by month and region.", "connection_id": connection.id,
            "source_type": "sql", "sql_text": SQL, "query_mode": "direct_query"}  # fmt: skip
    dataset, _ = datasets.create(db, org_id, user_id, True, body)
    result.made.append(f"dataset {DATASET}")
    return dataset


def _chart(db: Session, org_id: int, user_id: int, dataset: Dataset, name: str, x: str, result: SeedResult) -> Chart:
    row = db.scalar(select(Chart).where(Chart.dataset_id == dataset.id, Chart.name == name).order_by(Chart.id))
    if row is not None:
        result.found.append(f"chart {name}")
        return row
    config = {"x": x, "y": ["revenue"], "metricAggregations": {"revenue": "sum"}}
    made = chart_service.create(db, org_id, user_id, {"name": name, "chart_type": "bar", "dataset_id": dataset.id,
                                                      "config": config})  # fmt: skip
    result.made.append(f"chart {name}")
    return made


def _existing(db: Session, name: str) -> Alert | None:
    return db.scalar(select(Alert).where(Alert.name == name).order_by(Alert.id).limit(1))


def _alert(db: Session, auth: Any, chart: Chart, owner_email: str, result: SeedResult) -> None:
    if _existing(db, ALERT) is not None:
        result.found.append(f"alert {ALERT}")
        return
    fields = AlertFields(
        name=ALERT, type="alert", chart_id=chart.id, channel="email", recipients=[owner_email], format="csv",
        condition={"expression": "revenue < 250000", "mode": "text", "rows": []}, schedule_cron="0 9 * * *",
    )  # fmt: skip
    row = alerts.create(db, auth, fields)
    # Its last run: no mail server, so the delivery failed.
    ran = clock.now() - timedelta(hours=3)
    db.add(
        AlertDelivery(
            organization_id=row.organization_id, alert_id=row.id, trigger="schedule", is_test=False,
            status="failed", channel="email", recipients=[owner_email], error=SMTP_MISSING, started_at=ran,
            finished_at=ran + timedelta(seconds=2),
        )
    )  # fmt: skip
    row.last_run_at, row.last_status, row.last_error = ran, "failed", SMTP_MISSING
    db.commit()
    result.made.append(f"alert {ALERT}")


def _report(db: Session, auth: Any, chart: Chart, owner_email: str, result: SeedResult) -> None:
    if _existing(db, REPORT) is not None:
        result.found.append(f"digest {REPORT}")
        return
    fields = AlertFields(
        name=REPORT, type="report", chart_id=chart.id, channel="email", recipients=[owner_email], format="csv",
        schedule_cron="0 8 * * 1",
    )  # fmt: skip
    alerts.create(db, auth, fields)
    result.made.append(f"digest {REPORT}")


def _node(node_id: str, step_type: str, x: int, y: int, **config: Any) -> dict[str, Any]:
    step = catalog.get(step_type)
    assert step is not None, step_type
    return {"id": node_id, "type": step_type, "name": step.name, "position": {"x": x, "y": y},
            "config": {**step.defaults(), **config}}  # fmt: skip


def _workflow(db: Session, org_id: int, user_id: int, result: SeedResult) -> None:
    if db.scalar(select(Workflow).where(Workflow.name == WORKFLOW).limit(1)) is not None:
        result.found.append(f"automation {WORKFLOW}")
        return
    # Two lanes (a processing step takes one incoming link; only Join takes two): the database rows are shaped
    # and posted to Slack, the uploaded file is cleaned by the script and stored.
    nodes = [
        _node("database", "database", 0, 0),
        _node("upload", "upload", 0, 200),
        _node("transform", "visual_transform", 320, 0),
        _node("python", "python", 320, 200),
        _node("slack", "slack", 640, 0, channel="#data-ops"),
        _node("store", "store_database", 640, 200),
    ]
    edges = [
        {"id": "e1", "source": "database", "target": "transform"},
        {"id": "e2", "source": "transform", "target": "slack"},
        {"id": "e3", "source": "upload", "target": "python"},
        {"id": "e4", "source": "python", "target": "store"},
    ]
    body = {"name": WORKFLOW, "description": "Rolls up yesterday's revenue and shares it.", "nodes": nodes,
            "edges": edges}  # fmt: skip
    workflows.create(db, org_id, user_id, body)
    result.made.append(f"automation {WORKFLOW}")
