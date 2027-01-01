"""Workflows: the stored object and everything done to it but running (plan 10 sections 4.14, 5.4 to 5.10, 6.3).

- The reply object follows the `POST /workflows` reply of 6.3 key for key (`published` mirrors `is_published`,
  `settings` is built from the stored settings and the columns, `graph` is the current version), plus
  `schedule_description` and the publication fields.
- Every save bumps `version`, stores the graph in `workflow_versions` (the last 50 kept) and writes the audit log.
- API-step secrets (bearer token, API key, basic password) never stay in `nodes`: they are sealed into
  `workflow_secrets` on save and the node keeps `"secret_ref": {"configured": true}`.
- `risk` lists the outputs that send or write. Workflows saved by Insight AI or an AI client (MCP) need approval
  before they can be published; a person publishing with `approve: true` gives it.
"""

from __future__ import annotations

import hashlib
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Text, cast, delete, func, or_, select
from sqlalchemy.dialects.postgresql import JSONPATH
from sqlalchemy.orm import Session, object_session

from app.connections import files as connection_files
from app.core import audit, clock
from app.core.envelope import ApiError, not_found, validation_error
from app.datasets import sync as dataset_sync
from app.governance import keys
from app.models import (
    Connection,
    Dataset,
    User,
    Workflow,
    WorkflowFile,
    WorkflowNodeState,
    WorkflowRun,
    WorkflowSecret,
    WorkflowVersion,
)
from app.models.workflows import DEFAULT_SETTINGS
from app.schedules import service as schedules
from app.workflows import catalog, graph

VERSIONS_KEPT = 50
MAX_WORKFLOWS = 100  # "100 when unlimited" (4.12); phase 12 plans may lower it
MAX_NAME = 120
MAX_DESCRIPTION = 1000
ACTIVE_RUN = ("queued", "running", "cancelling")
OVERLAP_POLICIES = ("skip", "queue", "allow")
SENDS = ("email", "slack", "whatsapp")
WRITES = ("store_database",)

VERSION_CONFLICT = "Someone else saved this automation. Reload to see their changes."
RUNNING = "This automation is running. Cancel the run first."
APPROVAL_REQUIRED = (
    "Ask AI or an AI client made or changed this automation, and it sends or writes data. Review its outputs and "
    "approve it to publish."
)
PLAN_LIMIT = f"Your workspace has {MAX_WORKFLOWS} automations, the most it can have. Delete one to make another."
NAME_REQUIRED = "This field is required."
NAME_TOO_LONG = f"Use at most {MAX_NAME} characters."
DESCRIPTION_TOO_LONG = f"Use at most {MAX_DESCRIPTION} characters."
STATUS_DRAFT = "A new automation starts as a draft. Publish it to make it ready."
NOT_PUBLISHED = "Publish this automation first."
INVALID_TO_PUBLISH = "Fix the problems in this automation before you publish it."

# --- Small helpers -----------------------------------------------------------------------------------------------


def iso(value: datetime | None) -> str | None:
    """UTC with microseconds, ending in Z (plan 00 4.13)."""
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ") if value else None


def get_row(db: Session, workflow_id: int) -> Workflow:
    row = db.get(Workflow, workflow_id) if workflow_id > 0 else None
    if row is None or row.organization_id != db.info.get("organization_id"):
        raise not_found()
    return row


def active_run(db: Session, workflow_id: int) -> WorkflowRun | None:
    return db.scalar(
        select(WorkflowRun)
        .where(WorkflowRun.workflow_id == workflow_id, WorkflowRun.status.in_(ACTIVE_RUN),
               WorkflowRun.is_dry_run.is_(False))
        .order_by(WorkflowRun.id.desc())
        .limit(1)
    )  # fmt: skip


def _int_or_none(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return value


def _normalize_ids(nodes: list[dict[str, Any]]) -> None:
    """Ids of connections, datasets and files as numbers, so the dependency searches (JSON containment) find them."""
    for node in nodes:
        config = node["config"]
        for key in ("connection_id", "dataset_id", "file_id"):
            if key in config:
                found = _int_or_none(config[key])
                config[key] = None if found in ("", None) else found


def full_settings(row: Workflow) -> dict[str, Any]:
    stored = {**DEFAULT_SETTINGS, **(row.settings or {})}
    return {
        "timezone": row.timezone,
        "on_failure": stored.get("on_failure"),
        "max_retries": row.max_retries,
        "is_published": row.is_published,
        "overlap_policy": stored.get("overlap_policy", "skip"),
        "timeout_seconds": stored.get("timeout_seconds", 3600),
        "default_node_retries": stored.get("default_node_retries"),
        "retry_interval_seconds": row.retry_interval_seconds,
        "auto_disable_after_failures": stored.get("auto_disable_after_failures", 0),
    }


def schedule_description(row: Workflow) -> str | None:
    if not row.schedule_cron:
        return None
    try:
        return schedules.describe(row.schedule_cron, row.timezone)
    except Exception:
        return None


def out(row: Workflow, *, with_graph: bool = True) -> dict[str, Any]:
    """The workflow object of 6.3, keys in the plan's order."""
    found: dict[str, Any] = {
        "id": row.id,
        "organization_id": row.organization_id,
        "name": row.name,
        "description": row.description,
        "status": row.status,
        "paused_reason": row.paused_reason,
        "risk": row.risk or {"items": [], "required": False, "approved": True},
        "is_published": row.is_published,
        "published": row.is_published,
        "max_retries": row.max_retries,
        "retry_interval_seconds": row.retry_interval_seconds,
        "schedule_cron": row.schedule_cron,
        "timezone": row.timezone,
        "next_run_at": iso(row.next_run_at),
        "last_run_at": iso(row.last_run_at),
        "last_run_status": row.last_run_status,
        "version": row.version,
        "node_count": len(row.nodes or []),
        "edge_count": len(row.edges or []),
        "created_by": row.created_by,
        "created_at": iso(row.created_at),
        "updated_at": iso(row.updated_at),
    }
    nodes = graph.current_nodes(row.nodes or [])
    if with_graph:
        found["nodes"] = nodes
        found["edges"] = row.edges or []
    found["settings"] = full_settings(row)
    found["updated_by"] = row.updated_by
    if with_graph:
        found["graph"] = {"workflow_id": row.id, "version": row.version, "nodes": nodes,
                          "edges": row.edges or []}  # fmt: skip
    found["schedule_description"] = schedule_description(row)
    found["published_at"] = iso(row.published_at)
    found["published_by"] = row.published_by
    found["published_version"] = row.published_version
    if with_graph:
        found["files"] = files_out(row)
    return found


def files_out(row: Workflow) -> list[dict[str, Any]]:
    """The files uploaded for the workflow's Upload steps. A step keeps only `file_id` in its config, so the builder
    reads the file's name and size from here after a reload."""
    db = object_session(row)
    if db is None:
        return []
    stmt = (
        select(WorkflowFile)
        .where(WorkflowFile.workflow_id == row.id, WorkflowFile.organization_id == row.organization_id)
        .order_by(WorkflowFile.id)
        .execution_options(skip_org_scope=True)
    )
    return [
        {"id": f.id, "node_id": f.node_id, "file_name": f.file_name, "size_bytes": f.size_bytes,
         "created_at": iso(f.created_at)}
        for f in db.scalars(stmt)
    ]  # fmt: skip


def list_item(row: Workflow, running: bool) -> dict[str, Any]:
    names = graph.Graph(row.nodes or [], row.edges or []).names_by_layer()
    found = out(row, with_graph=False)
    found["inputs"] = names.get("input", [])
    found["outputs"] = names.get("output", [])
    found["step_count"] = len(names.get("processing", []))
    found["is_running"] = running
    return found


# --- Settings and fields -----------------------------------------------------------------------------------------


def _clean_name(value: Any, fields: dict[str, str], key: str = "name") -> str | None:
    name = " ".join(str(value or "").split())
    if not name:
        fields[key] = NAME_REQUIRED
        return None
    if len(name) > MAX_NAME:
        fields[key] = NAME_TOO_LONG
        return None
    return name


def _clean_description(value: Any, fields: dict[str, str]) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if len(text) > MAX_DESCRIPTION:
        fields["description"] = DESCRIPTION_TOO_LONG
    return text or None


def _bounded(value: Any, low: int, high: int, key: str, fields: dict[str, str], allow_none: bool = False) -> Any:
    if value is None and allow_none:
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        fields[key] = f"Use a whole number from {low} to {high}."
        return None
    if isinstance(value, bool) or number < low or number > high:
        fields[key] = f"Use a whole number from {low} to {high}."
        return None
    return number


def apply_settings(row: Workflow, body: dict[str, Any], fields: dict[str, str]) -> bool:
    """`settings` (and the top-level `max_retries`, `retry_interval_seconds`, `timezone`). True when changed."""
    raw_settings = body.get("settings")
    given: dict[str, Any] = raw_settings if isinstance(raw_settings, dict) else {}
    merged = {**DEFAULT_SETTINGS, **(row.settings or {})}
    before = (dict(merged), row.max_retries, row.retry_interval_seconds, row.timezone)
    if "overlap_policy" in given:
        if given["overlap_policy"] not in OVERLAP_POLICIES:
            fields["settings.overlap_policy"] = "Pick skip, queue or allow."
        else:
            merged["overlap_policy"] = given["overlap_policy"]
    if "timeout_seconds" in given:
        found = _bounded(given["timeout_seconds"], 60, 6 * 3600, "settings.timeout_seconds", fields)
        if found is not None:
            merged["timeout_seconds"] = found
    if "default_node_retries" in given:
        merged["default_node_retries"] = _bounded(given["default_node_retries"], 0, graph.MAX_RETRIES,
                                                  "settings.default_node_retries", fields, allow_none=True)  # fmt: skip
    if "auto_disable_after_failures" in given:
        found = _bounded(given["auto_disable_after_failures"], 0, 100, "settings.auto_disable_after_failures", fields)
        if found is not None:
            merged["auto_disable_after_failures"] = found
    if "on_failure" in given:
        value = given["on_failure"]
        if value not in (None, "", "notify_owner") and not isinstance(value, str):
            fields["settings.on_failure"] = "Pick an output step or notify the owner."
        else:
            merged["on_failure"] = value or None
    row.settings = merged
    for key in ("max_retries", "retry_interval_seconds", "timezone"):
        value = body[key] if key in body else given.get(key)
        if value is None and key not in body and key not in given:
            continue
        if key == "max_retries":
            found = _bounded(value, 0, 10, key, fields)
            if found is not None:
                row.max_retries = found
        elif key == "retry_interval_seconds":
            found = _bounded(value, 10, 86400, key, fields)
            if found is not None:
                row.retry_interval_seconds = found
        else:
            try:
                schedules.zone(str(value or ""))
                row.timezone = str(value)
            except schedules.ScheduleError as error:
                fields["timezone"] = error.message
    return before != (dict(row.settings), row.max_retries, row.retry_interval_seconds, row.timezone)


def compute_risk(nodes: list[dict[str, Any]], *, by_ai: bool, previous: dict[str, Any] | None = None) -> dict[str, Any]:
    items = [
        {
            "node_id": n["id"],
            "name": n["name"],
            "type": n["type"],
            "action": "sends" if n["type"] in SENDS else "writes",
        }
        for n in nodes
        if n["type"] in SENDS or n["type"] in WRITES
    ]
    if not by_ai:
        # A person's save: what they see is what they approve. An AI save that a person changes stays to approve
        # only if it still has risky steps and the approval wasn't given.
        if previous and previous.get("required") and not previous.get("approved") and items:
            return {"items": items, "required": True, "approved": False}
        return {"items": items, "required": False, "approved": True}
    return {"items": items, "required": bool(items), "approved": not items}


# --- Secrets (5.10) ----------------------------------------------------------------------------------------------


def _aad(organization_id: int, workflow_id: int, node_id: str, name: str) -> str:
    return f"workflow_secrets:{organization_id}:{workflow_id}:{node_id}:{name}"


def _secret_rows(db: Session, workflow_id: int) -> dict[tuple[str, str], WorkflowSecret]:
    rows = db.scalars(select(WorkflowSecret).where(WorkflowSecret.workflow_id == workflow_id))
    return {(r.node_id, r.name): r for r in rows}


def store_secrets(db: Session, row: Workflow, nodes: list[dict[str, Any]]) -> None:
    """Move typed secrets into `workflow_secrets`; drop secrets of removed nodes or other auth types."""
    stored = _secret_rows(db, row.id)
    keep: set[tuple[str, str]] = set()
    for node in nodes:
        config = node["config"]
        typed = {name: config.pop(name, None) for name in catalog.secret_fields(node["type"])}
        config.pop("secret_ref", None)
        if node["type"] != "api":
            continue
        name = catalog.AUTH_SECRET.get(str(config.get("auth_type") or "none"))
        if name is None:
            config["secret_ref"] = None
            continue
        value = typed.get(name)
        key = (node["id"], name)
        if isinstance(value, str) and value.strip():
            blob, version = keys.seal(db, row.organization_id, value.strip(), _aad(row.organization_id, row.id, *key))
            secret = stored.get(key)
            if secret is None:
                secret = WorkflowSecret(organization_id=row.organization_id, workflow_id=row.id, node_id=key[0],
                                        name=name, value_encrypted=blob, key_version=version)  # fmt: skip
                db.add(secret)
                stored[key] = secret
            else:
                secret.value_encrypted, secret.key_version = blob, version
        if key in stored:
            keep.add(key)
        config["secret_ref"] = {"configured": True} if key in stored else None
    for key, secret in stored.items():
        if key not in keep:
            db.delete(secret)


def read_secret(db: Session, row: Workflow, node_id: str, name: str) -> str | None:
    secret = db.scalar(
        select(WorkflowSecret).where(WorkflowSecret.workflow_id == row.id, WorkflowSecret.node_id == node_id,
                                     WorkflowSecret.name == name)
    )  # fmt: skip
    if secret is None:
        return None
    return keys.open_sealed(db, row.organization_id, secret.value_encrypted, secret.key_version,
                            _aad(row.organization_id, row.id, node_id, name))  # fmt: skip


def reseal_secret(db: Session, secret: WorkflowSecret) -> None:
    """Seal a stored secret again with the workspace's active data key (phase 07 key rotation)."""
    aad = _aad(secret.organization_id, secret.workflow_id, secret.node_id, secret.name)
    plain = keys.open_sealed(db, secret.organization_id, secret.value_encrypted, secret.key_version, aad)
    secret.value_encrypted, secret.key_version = keys.seal(db, secret.organization_id, plain, aad)


def _copy_secrets(db: Session, source: Workflow, target: Workflow) -> None:
    for (node_id, name), secret in _secret_rows(db, source.id).items():
        plain = keys.open_sealed(db, source.organization_id, secret.value_encrypted, secret.key_version,
                                 _aad(source.organization_id, source.id, node_id, name))  # fmt: skip
        blob, version = keys.seal(
            db, target.organization_id, plain, _aad(target.organization_id, target.id, node_id, name)
        )
        db.add(WorkflowSecret(organization_id=target.organization_id, workflow_id=target.id, node_id=node_id, name=name,
                              value_encrypted=blob, key_version=version))  # fmt: skip


# --- Versions -----------------------------------------------------------------------------------------------------


def _add_version(db: Session, row: Workflow, user_id: int | None) -> None:
    db.add(
        WorkflowVersion(organization_id=row.organization_id, workflow_id=row.id, version=row.version,
                        nodes=row.nodes, edges=row.edges, settings=full_settings(row),
                        is_published=row.is_published, created_by=user_id)
    )  # fmt: skip
    db.flush()
    old = list(
        db.scalars(
            select(WorkflowVersion.id).where(WorkflowVersion.workflow_id == row.id)
            .order_by(WorkflowVersion.version.desc()).offset(VERSIONS_KEPT)
        )
    )  # fmt: skip
    if old:
        db.execute(delete(WorkflowVersion).where(WorkflowVersion.id.in_(old)))


def _audit_view(row: Workflow) -> dict[str, Any]:
    """What the audit log keeps: no secrets (nodes carry only `secret_ref`)."""
    return {"name": row.name, "status": row.status, "version": row.version, "schedule_cron": row.schedule_cron,
            "timezone": row.timezone, "is_published": row.is_published, "node_count": len(row.nodes or []),
            "edge_count": len(row.edges or []), "settings": full_settings(row)}  # fmt: skip


def _audit(db: Session, row: Workflow, action: str, before: dict[str, Any] | None, actor_id: int | None) -> None:
    after = None if action == "delete" else _audit_view(row)
    audit.write(db, organization_id=row.organization_id, action=action, entity_type="workflow", entity_id=row.id,
                before=before, after=after, actor=audit.actor_for(db, actor_id))  # fmt: skip


# --- References from another workspace (import) -----------------------------------------------------------------


def _clear_foreign(db: Session, organization_id: int, nodes: list[dict[str, Any]]) -> None:
    """Import and create: connection and dataset ids that aren't this workspace's are cleared; file ids too
    (files belong to one workflow)."""
    conn_ids = {n["config"].get("connection_id") for n in nodes} - {None}
    data_ids = {n["config"].get("dataset_id") for n in nodes} - {None}
    known_conns = set(db.scalars(select(Connection.id).where(
        Connection.id.in_([i for i in conn_ids if isinstance(i, int)]),
        Connection.organization_id == organization_id))) if conn_ids else set()  # fmt: skip
    known_data = set(db.scalars(select(Dataset.id).where(
        Dataset.id.in_([i for i in data_ids if isinstance(i, int)]),
        Dataset.organization_id == organization_id))) if data_ids else set()  # fmt: skip
    for node in nodes:
        config = node["config"]
        if "connection_id" in config and config["connection_id"] not in known_conns:
            config["connection_id"] = None
        if "dataset_id" in config and config["dataset_id"] not in known_data:
            config["dataset_id"] = None
        if "file_id" in config:
            config["file_id"] = None


# --- Create, update, delete ---------------------------------------------------------------------------------------


def count(db: Session) -> int:
    return int(db.scalar(select(func.count(Workflow.id))) or 0)


def create(db: Session, organization_id: int, user_id: int, body: dict[str, Any], *, by_ai: bool = False) -> Workflow:
    fields: dict[str, str] = {}
    name = _clean_name(body.get("name"), fields)
    description = _clean_description(body.get("description"), fields)
    status = str(body.get("status") or "draft").strip().lower()
    if status != "draft":
        fields["status"] = STATUS_DRAFT
    nodes = graph.clean_nodes(body.get("nodes"))
    edges = graph.clean_edges(body.get("edges"), nodes)
    _normalize_ids(nodes)
    row = Workflow(organization_id=organization_id, name=name or "", description=description, status="draft",
                   created_by=user_id, updated_by=user_id, timezone=schedules.workspace_timezone(db, organization_id),
                   settings=dict(DEFAULT_SETTINGS))  # fmt: skip
    apply_settings(row, body, fields)
    cron = body.get("schedule_cron")
    if fields:
        raise validation_error(fields)
    if cron:
        row.schedule_cron = _resolve_schedule(str(cron), row.timezone)
    if count(db) >= MAX_WORKFLOWS:
        raise ApiError(403, "plan_limit", PLAN_LIMIT)
    _clear_foreign(db, organization_id, nodes)
    db.add(row)
    db.flush()
    store_secrets(db, row, nodes)
    row.nodes, row.edges = nodes, edges
    row.risk = compute_risk(nodes, by_ai=by_ai)
    _add_version(db, row, user_id)
    _audit(db, row, "create", None, user_id)
    db.commit()
    db.refresh(row)
    return row


def _resolve_schedule(text: str, timezone: str) -> str:
    try:
        return schedules.resolve(text, timezone).cron
    except schedules.ScheduleError as error:
        raise ApiError(400, "invalid_schedule", error.message, {"code": error.code}) from error


GRAPH_KEYS = ("nodes", "edges", "settings", "max_retries", "retry_interval_seconds", "timezone")


def update(db: Session, row: Workflow, user_id: int, body: dict[str, Any], *, by_ai: bool = False,
           check_version: bool = True) -> Workflow:  # fmt: skip
    """PUT: saves without validating (drafts may be incomplete). A changed graph puts a published workflow back
    to draft (4.14)."""
    if check_version:
        given = body.get("version")
        if given is None:
            raise validation_error({"version": NAME_REQUIRED})
        if _int_or_none(given) != row.version:
            raise ApiError(409, "version_conflict", VERSION_CONFLICT, {"version": row.version})
    before = _audit_view(row)
    fields: dict[str, str] = {}
    if "name" in body:
        name = _clean_name(body.get("name"), fields)
        if name:
            row.name = name
    if "description" in body:
        row.description = _clean_description(body.get("description"), fields)
    graph_changed = apply_settings(row, body, fields)
    if fields:
        db.rollback()
        raise validation_error(fields)
    if "nodes" in body or "edges" in body:
        nodes = graph.clean_nodes(body.get("nodes", row.nodes))
        edges = graph.clean_edges(body.get("edges", row.edges), nodes)
        _normalize_ids(nodes)
        store_secrets(db, row, nodes)
        if nodes != (row.nodes or []) or edges != (row.edges or []):
            graph_changed = True
        row.nodes, row.edges = nodes, edges
        # A removed step's incremental state goes with it.
        db.execute(
            delete(WorkflowNodeState).where(WorkflowNodeState.workflow_id == row.id,
                                            WorkflowNodeState.node_id.not_in([n["id"] for n in nodes] or [""]))
        )  # fmt: skip
    row.risk = compute_risk(row.nodes or [], by_ai=by_ai, previous=row.risk)
    if graph_changed and (row.is_published or row.status != "draft"):
        row.is_published = False
        row.status = "draft"
        row.paused_reason = None
        row.next_run_at = None
    row.version += 1
    row.updated_by = user_id
    row.updated_at = clock.now()
    _add_version(db, row, user_id)
    _audit(db, row, "update", before, user_id)
    db.commit()
    db.refresh(row)
    return row


def delete_workflow(db: Session, row: Workflow, user_id: int | None) -> None:
    if active_run(db, row.id) is not None:
        raise ApiError(409, "workflow_running", RUNNING)
    before = _audit_view(row)
    organization_id, workflow_id = row.organization_id, row.id
    _audit(db, row, "delete", before, user_id)
    db.delete(row)
    db.commit()
    shutil.rmtree(files_dir(organization_id, workflow_id), ignore_errors=True)


# --- Publish, pause, schedule (4.14) ------------------------------------------------------------------------------


def set_next_run(row: Workflow) -> None:
    if row.status == "ready" and row.schedule_cron:
        try:
            row.next_run_at = schedules.next_run_at(row.schedule_cron, row.timezone)
        except schedules.ScheduleError:
            row.next_run_at = None
    else:
        row.next_run_at = None


def publish(db: Session, row: Workflow, user_id: int, validation: dict[str, Any], *, approve: bool) -> Workflow:
    if not validation["valid"]:
        raise ApiError(400, "validation_error", INVALID_TO_PUBLISH,
                       {"issues": validation["issues"], "warnings": validation["warnings"]})  # fmt: skip
    risk = dict(row.risk or {})
    if risk.get("required") and not risk.get("approved"):
        if not approve:
            raise ApiError(409, "approval_required", APPROVAL_REQUIRED, {"risk": risk})
        risk["approved"] = True
        row.risk = risk
    before = _audit_view(row)
    row.is_published = True
    row.status = "ready"
    row.paused_reason = None
    row.published_at = clock.now()
    row.published_by = user_id
    row.published_version = row.version
    row.consecutive_failures = 0
    set_next_run(row)
    _audit(db, row, "publish", before, user_id)
    db.commit()
    db.refresh(row)
    return row


def unpublish(db: Session, row: Workflow, user_id: int) -> Workflow:
    before = _audit_view(row)
    row.is_published = False
    row.status = "draft"
    row.paused_reason = None
    row.next_run_at = None
    _audit(db, row, "unpublish", before, user_id)
    db.commit()
    db.refresh(row)
    return row


def pause(db: Session, row: Workflow, user_id: int | None, reason: str | None = None) -> Workflow:
    if not row.is_published:
        raise ApiError(409, "not_published", NOT_PUBLISHED)
    before = _audit_view(row)
    row.status = "paused"
    row.paused_reason = reason or "Paused by a person."
    row.next_run_at = None
    _audit(db, row, "pause", before, user_id)
    db.commit()
    db.refresh(row)
    return row


def resume(db: Session, row: Workflow, user_id: int) -> Workflow:
    if not row.is_published:
        raise ApiError(409, "not_published", NOT_PUBLISHED)
    before = _audit_view(row)
    row.status = "ready"
    row.paused_reason = None
    row.consecutive_failures = 0
    set_next_run(row)
    _audit(db, row, "resume", before, user_id)
    db.commit()
    db.refresh(row)
    return row


def set_schedule(db: Session, row: Workflow, user_id: int, body: dict[str, Any]) -> Workflow:
    """`{"enabled", "schedule", "timezone"}`; `enabled: false` (or no schedule) clears it."""
    before = _audit_view(row)
    timezone = str(body.get("timezone") or row.timezone or "UTC")
    try:
        schedules.zone(timezone)
    except schedules.ScheduleError as error:
        raise ApiError(400, "invalid_schedule", error.message, {"code": error.code}) from error
    enabled = body.get("enabled", True) is not False
    text = body.get("schedule") if body.get("schedule") is not None else body.get("schedule_cron")
    if enabled and text:
        row.schedule_cron = _resolve_schedule(str(text), timezone)
    elif enabled and not text:
        raise validation_error({"schedule": NAME_REQUIRED})
    else:
        row.schedule_cron = None
    row.timezone = timezone
    set_next_run(row)
    row.updated_by = user_id
    _audit(db, row, "update", before, user_id)
    db.commit()
    db.refresh(row)
    return row


# --- Duplicate, export -------------------------------------------------------------------------------------------


def duplicate(db: Session, row: Workflow, user_id: int) -> Workflow:
    if count(db) >= MAX_WORKFLOWS:
        raise ApiError(403, "plan_limit", PLAN_LIMIT)
    name = f"{row.name} (copy)"
    if len(name) > MAX_NAME:
        name = f"{row.name[: MAX_NAME - 7].rstrip()} (copy)"
    copy = Workflow(organization_id=row.organization_id, name=name, description=row.description, status="draft",
                    max_retries=row.max_retries, retry_interval_seconds=row.retry_interval_seconds,
                    timezone=row.timezone, settings=dict(row.settings or {}), created_by=user_id, updated_by=user_id,
                    nodes=[], edges=[])  # fmt: skip
    db.add(copy)
    db.flush()
    nodes = [dict(n, config=dict(n.get("config") or {})) for n in (row.nodes or [])]
    # Uploaded files are copied with the workflow, so its Upload steps keep working.
    file_map: dict[int, int] = {}
    for stored in db.scalars(select(WorkflowFile).where(WorkflowFile.workflow_id == row.id)):
        target = files_dir(copy.organization_id, copy.id)
        target.mkdir(parents=True, exist_ok=True)
        new_file = WorkflowFile(organization_id=copy.organization_id, workflow_id=copy.id, node_id=stored.node_id,
                                file_name=stored.file_name, content_type=stored.content_type,
                                size_bytes=stored.size_bytes, sha256=stored.sha256, storage_path="",
                                uploaded_by=user_id)  # fmt: skip
        db.add(new_file)
        db.flush()
        source_path = connection_files.storage_root() / stored.storage_path
        destination = target / f"{new_file.id}{Path(stored.storage_path).suffix}"
        if source_path.exists():
            shutil.copy2(source_path, destination)
        new_file.storage_path = destination.relative_to(connection_files.storage_root()).as_posix()
        file_map[stored.id] = new_file.id
    for node in nodes:
        if node["config"].get("file_id") in file_map:
            node["config"]["file_id"] = file_map[node["config"]["file_id"]]
    copy.nodes, copy.edges = nodes, [dict(e) for e in (row.edges or [])]
    copy.risk = dict(row.risk or {})
    _copy_secrets(db, row, copy)
    _add_version(db, copy, user_id)
    _audit(db, copy, "create", None, user_id)
    db.commit()
    db.refresh(copy)
    return copy


def export(row: Workflow) -> dict[str, Any]:
    """The `{name}.workflow.json` of 3.18: no organization, no secrets, no file ids."""
    settings = full_settings(row)
    settings.pop("is_published", None)
    nodes = []
    for node in row.nodes or []:
        config = {k: v for k, v in (node.get("config") or {}).items()
                  if k != "secret_ref" and k not in catalog.secret_fields(node.get("type"))}  # fmt: skip
        if "file_id" in config:
            config["file_id"] = None
        nodes.append({**node, "config": config})
    return {"name": row.name, "description": row.description, "settings": settings, "nodes": nodes,
            "edges": row.edges or []}  # fmt: skip


def export_name(row: Workflow) -> str:
    safe = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in row.name).strip() or "workflow"
    return f"{safe}.workflow.json"


# --- List and stats --------------------------------------------------------------------------------------------

SORTS = {
    "-updated_at": (Workflow.updated_at.desc(),),
    "updated_at": (Workflow.updated_at.asc(),),
    "name": (func.lower(Workflow.name).asc(),),
    "-name": (func.lower(Workflow.name).desc(),),
    "-last_run_at": (Workflow.last_run_at.desc().nulls_last(),),
    "last_run_at": (Workflow.last_run_at.asc().nulls_last(),),
    "next_run_at": (Workflow.next_run_at.asc().nulls_last(),),
    "-next_run_at": (Workflow.next_run_at.desc().nulls_last(),),
    "-created_at": (Workflow.created_at.desc(),),
}


def _filtered(status: str | None, q: str | None) -> Any:
    query = select(Workflow)
    status = (status or "").strip().lower()
    if status in ("draft", "ready", "paused"):
        query = query.where(Workflow.status == status)
    elif status == "scheduled":
        query = query.where(Workflow.is_published.is_(True), Workflow.schedule_cron.is_not(None))
    elif status == "failed":
        query = query.where(Workflow.last_run_status == "failed")
    text = (q or "").strip()
    if text:
        like = f"%{text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')}%"
        step_names = cast(func.jsonb_path_query_array(Workflow.nodes, cast("$[*].name", JSONPATH)), Text)
        query = query.where(or_(Workflow.name.ilike(like), Workflow.description.ilike(like), step_names.ilike(like)))
    return query


def listing(db: Session, *, status: str | None, q: str | None, sort: str | None, page: int,
            page_size: int) -> tuple[list[dict[str, Any]], int]:  # fmt: skip
    query = _filtered(status, q)
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    order = SORTS.get(sort or "-updated_at", SORTS["-updated_at"])
    rows = list(db.scalars(query.order_by(*order, Workflow.id.desc()).offset((page - 1) * page_size).limit(page_size)))
    running = set(
        db.scalars(
            select(WorkflowRun.workflow_id).where(WorkflowRun.workflow_id.in_([r.id for r in rows]),
                                                  WorkflowRun.status.in_(ACTIVE_RUN))
        )
    ) if rows else set()  # fmt: skip
    return [list_item(r, r.id in running) for r in rows], total


def stats(db: Session) -> dict[str, int]:
    """The four stat cards (3.15), for workspaces with more workflows than one page."""
    total = count(db)
    ready = db.scalar(select(func.count(Workflow.id)).where(Workflow.is_published.is_(True)))
    scheduled = db.scalar(
        select(func.count(Workflow.id)).where(Workflow.is_published.is_(True), Workflow.schedule_cron.is_not(None))
    )
    failed = db.scalar(select(func.count(Workflow.id)).where(Workflow.last_run_status == "failed"))
    return {"total": total, "production_ready": int(ready or 0), "scheduled": int(scheduled or 0),
            "last_run_failed": int(failed or 0)}  # fmt: skip


# --- Uploaded files (5.9) ---------------------------------------------------------------------------------------


def files_dir(organization_id: int, workflow_id: int) -> Path:
    return connection_files.storage_root() / "workflows" / str(organization_id) / str(workflow_id)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


# --- Incremental state ------------------------------------------------------------------------------------------


def reset_state(db: Session, row: Workflow, node_id: str | None) -> int:
    query = delete(WorkflowNodeState).where(WorkflowNodeState.workflow_id == row.id)
    if node_id:
        query = query.where(WorkflowNodeState.node_id == node_id)
    result = db.execute(query)
    db.commit()
    return int(getattr(result, "rowcount", 0) or 0)


# --- Dependency finders (phase 03 4.13) -------------------------------------------------------------------------


def using_dataset(db: Session, dataset_id: int) -> list[dict[str, Any]]:
    """Workflows whose Dataset input or Store to Database target is this dataset (blocks deleting it)."""
    rows = db.scalars(
        select(Workflow).where(Workflow.nodes.contains([{"config": {"dataset_id": dataset_id}}])).order_by(Workflow.id)
    )
    out_ = []
    for row in rows:
        for node in row.nodes or []:
            if (
                node.get("type") in ("dataset", "store_database")
                and (node.get("config") or {}).get("dataset_id") == dataset_id
            ):
                out_.append({"id": row.id, "name": row.name})
                break
    # The dataset a Store to Database step made on its first run is remembered in the step's state.
    made = db.scalars(
        select(WorkflowNodeState.workflow_id)
        .where(WorkflowNodeState.watermark_type == "dataset", WorkflowNodeState.watermark_value == str(dataset_id))
    )  # fmt: skip
    seen = {item["id"] for item in out_}
    for workflow_id in made:
        if workflow_id not in seen:
            found = db.get(Workflow, workflow_id)
            if found is not None:
                out_.append({"id": found.id, "name": found.name})
                seen.add(found.id)
    return out_


def user_name(db: Session, user_id: int | None) -> str | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if user is None:
        return None
    return f"{user.first_name or ''} {user.last_name or ''}".strip() or str(user.email)


# Phase 03's dependency reply lists these workflows, and they block deleting the dataset (4.13).
dataset_sync.register_finder("workflows", using_dataset)
