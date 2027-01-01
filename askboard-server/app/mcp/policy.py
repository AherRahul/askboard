"""The workspace's AI connectors policy (plan 09 sections 3.11 to 3.14, 4.1, 5.1 and 6.2).

One `mcp_settings` row per workspace, created with the defaults (connectors off) the first time the policy
is saved; until then reads return those defaults. Every MCP request reads it again, so a saved change applies to
the next call of every connection; the row is one primary-key read, so there is no cache to drop.

`write_policy` ("When an AI creates or changes something") is read by Insight AI too, since both follow one set of
tools and rules.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, fields
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.ai import activity
from app.core import audit
from app.core.envelope import ApiError
from app.mcp import toolsets
from app.models import McpSettings
from app.models.mcp import ALL_SCOPES

RAW_SQL_MODES = ("off", "policy_gated")
WRITE_POLICIES = ("drafts_direct", "approval_required")
MAX_LIST = 20

# Whole-number fields: (min, max).
RANGES: dict[str, tuple[int, int]] = {
    "daily_tool_call_cap": (0, 1_000_000),
    "pat_max_days": (1, 365),
    "access_token_minutes": (5, 1440),
    "refresh_token_days": (1, 90),
}
BOOLEANS = ("enabled", "allow_loopback_clients", "admin_tools_enabled")

STALE = "Someone else changed this policy. Reload to see their changes."
CHECK_FIELDS = "Check the highlighted fields."
HOSTS_ONLY = "Enter host names only, such as ai.example.com."
DOMAINS_ONLY = "Enter domains only, such as partner.example."
TOO_MANY = f"Enter at most {MAX_LIST}."

_LABEL = r"(?!-)[a-z0-9-]{1,63}(?<!-)"
HOST_RE = re.compile(rf"^{_LABEL}(?:\.{_LABEL})+$")


@dataclass(frozen=True)
class Policy:
    """A read-only copy of the row, safe to keep after the session closes."""

    organization_id: int
    enabled: bool
    allow_loopback_clients: bool
    admin_tools_enabled: bool
    raw_sql_mode: str
    write_policy: str
    allowed_toolsets: tuple[str, ...]
    default_toolsets: tuple[str, ...]
    allowed_scopes: tuple[str, ...]
    allowed_client_hosts: tuple[str, ...]
    report_allowed_domains: tuple[str, ...]
    disabled_tools: tuple[str, ...]
    daily_tool_call_cap: int
    pat_max_days: int
    access_token_minutes: int
    refresh_token_days: int
    version: int

    @property
    def allowed_levels(self) -> tuple[str, ...]:
        return tuple(toolsets.LEVEL_OF_SCOPE[s] for s in ALL_SCOPES if s in self.allowed_scopes)


def _snapshot(row: McpSettings) -> Policy:
    values: dict[str, Any] = {}
    for f in fields(Policy):
        value = getattr(row, f.name)
        values[f.name] = tuple(value) if isinstance(value, list) else value
    return Policy(**values)


def _defaults(organization_id: int) -> Policy:
    """The policy of a workspace that has no row yet: the columns' own defaults (connectors off, version 1)."""
    columns = McpSettings.__table__.c
    values: dict[str, Any] = {"organization_id": organization_id}
    for f in fields(Policy):
        if f.name == "organization_id":
            continue
        default = columns[f.name].default
        assert default is not None and hasattr(default, "arg"), f.name  # every policy column has one
        value = default.arg(None) if callable(default.arg) else default.arg
        values[f.name] = tuple(value) if isinstance(value, list) else value
    return Policy(**values)


def settings_row(db: Session, organization_id: int, *, lock: bool = False) -> McpSettings:
    """The workspace's row, created with the defaults if it has none. Only a save needs the row itself."""
    query = db.query(McpSettings).filter(McpSettings.organization_id == organization_id)
    row = query.with_for_update().one_or_none() if lock else query.one_or_none()
    if row is None:
        db.execute(insert(McpSettings).values(organization_id=organization_id).on_conflict_do_nothing())
        db.flush()
        row = query.with_for_update().one() if lock else query.one()
    return row


def read(db: Session, organization_id: int) -> Policy:
    """The policy as it stands. A workspace without a row reads the defaults and nothing is written: reading
    happens before every tool call (Insight AI included), and an insert there would make two parallel calls wait
    on each other's uncommitted row."""
    row = db.query(McpSettings).filter(McpSettings.organization_id == organization_id).one_or_none()
    return _snapshot(row) if row is not None else _defaults(organization_id)


def as_dict(policy: Policy) -> dict[str, Any]:
    """The `GET /mcp/settings` reply, in field order, with `version` last."""
    return {
        "enabled": policy.enabled,
        "allowed_client_hosts": list(policy.allowed_client_hosts),
        "allow_loopback_clients": policy.allow_loopback_clients,
        "admin_tools_enabled": policy.admin_tools_enabled,
        "raw_sql_mode": policy.raw_sql_mode,
        "default_toolsets": list(policy.default_toolsets),
        "allowed_toolsets": list(policy.allowed_toolsets),
        "allowed_scopes": list(policy.allowed_scopes),
        "disabled_tools": list(policy.disabled_tools),
        "write_policy": policy.write_policy,
        "report_allowed_domains": list(policy.report_allowed_domains),
        "daily_tool_call_cap": policy.daily_tool_call_cap,
        "pat_max_days": policy.pat_max_days,
        "access_token_minutes": policy.access_token_minutes,
        "refresh_token_days": policy.refresh_token_days,
        "version": policy.version,
    }


# --- Saving -----------------------------------------------------------------------------------------------------


def _names(value: Any, field: str, problems: dict[str, str], pattern: re.Pattern[str], message: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        problems[field] = message
        return []
    cleaned: list[str] = []
    for item in value:
        name = item.strip().lower().rstrip(".")
        if not name:
            continue
        if not pattern.match(name):
            problems[field] = message
            return []
        if name not in cleaned:
            cleaned.append(name)
    if len(cleaned) > MAX_LIST:
        problems[field] = TOO_MANY
    return cleaned


def _whole(value: Any, field: str, problems: dict[str, str]) -> int:
    low, high = RANGES[field]
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        problems[field] = f"Enter a whole number from {low:,} to {high:,}."
        return low
    return value


def validate(current: Policy, body: dict[str, Any], tool_names: set[str]) -> dict[str, Any]:
    """The changed fields, cleaned, or a 422 with every problem under `details.fields`. Core and Read are always
    kept, and a default toolset the policy doesn't allow is dropped from the defaults."""
    problems: dict[str, str] = {}
    out: dict[str, Any] = {}
    for key in BOOLEANS:
        if key in body:
            if not isinstance(body[key], bool):
                problems[key] = "Choose on or off."
            else:
                out[key] = body[key]
    if "raw_sql_mode" in body:
        if body["raw_sql_mode"] not in RAW_SQL_MODES:
            problems["raw_sql_mode"] = "Choose Off or Policy-gated."
        else:
            out["raw_sql_mode"] = body["raw_sql_mode"]
    if "write_policy" in body:
        if body["write_policy"] not in WRITE_POLICIES:
            problems["write_policy"] = "Choose one of the options."
        else:
            out["write_policy"] = body["write_policy"]
    for key in ("allowed_toolsets", "default_toolsets"):
        if key in body:
            value = body[key]
            if not isinstance(value, list) or any(v not in toolsets.KEYS for v in value):
                problems[key] = "Choose toolsets from the list."
            else:
                out[key] = toolsets.ordered(["core", *value])
    if "allowed_scopes" in body:
        value = body["allowed_scopes"]
        if not isinstance(value, list) or any(v not in ALL_SCOPES for v in value):
            problems["allowed_scopes"] = "Choose access levels from the list."
        else:
            out["allowed_scopes"] = [s for s in ALL_SCOPES if s == "aidv:read" or s in value]
    if "allowed_client_hosts" in body:
        out["allowed_client_hosts"] = _names(
            body["allowed_client_hosts"], "allowed_client_hosts", problems, HOST_RE, HOSTS_ONLY
        )
    if "report_allowed_domains" in body:
        out["report_allowed_domains"] = _names(
            body["report_allowed_domains"], "report_allowed_domains", problems, HOST_RE, DOMAINS_ONLY
        )
    if "disabled_tools" in body:
        value = body["disabled_tools"]
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            problems["disabled_tools"] = "Enter tool names, comma-separated."
        else:
            names: list[str] = []
            for raw in value:
                name = raw.strip()
                if not name:
                    continue
                if name not in tool_names:
                    problems["disabled_tools"] = f"Unknown tool: {name}."
                    break
                if name not in names:
                    names.append(name)
            out["disabled_tools"] = names
    for key in RANGES:
        if key in body:
            out[key] = _whole(body[key], key, problems)
    if problems:
        raise ApiError(422, "validation_error", CHECK_FIELDS, {"fields": problems})
    allowed = out.get("allowed_toolsets", list(current.allowed_toolsets))
    defaults = out.get("default_toolsets", list(current.default_toolsets))
    kept = [t for t in defaults if t in allowed]
    if "allowed_toolsets" in out or "default_toolsets" in out:
        out["default_toolsets"] = kept
    return out


def update(
    db: Session, organization_id: int, user_id: int, body: dict[str, Any], tool_names: set[str]
) -> tuple[Policy, dict[str, Any]]:
    """Save a subset of the fields. `body["version"]`, when sent, must be the stored version (409 otherwise).
    Returns the saved policy and the fields that changed (before, after). The caller commits."""
    row = settings_row(db, organization_id, lock=True)
    current = _snapshot(row)
    sent_version = body.get("version")
    if sent_version is not None and sent_version != current.version:
        raise ApiError(409, "stale_settings", STALE)
    cleaned = validate(current, body, tool_names)
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    for key, value in cleaned.items():
        old = getattr(current, key)
        old_value = list(old) if isinstance(old, tuple) else old
        if old_value != value:
            before[key], after[key] = old_value, value
            setattr(row, key, value)
    if after:
        row.version = current.version + 1
        row.updated_by = user_id
        activity.record(
            db,
            organization_id=organization_id,
            kind="settings",
            result="ok",
            summary="Changed the AI connectors policy",
            through="mcp",
            user_id=user_id,
            actor_user_id=user_id,
            arguments={"before": before, "after": after},
        )
        audit.write(
            db,
            organization_id=organization_id,
            action="mcp.policy.update",
            entity_type="mcp_settings",
            entity_id=organization_id,
            before=before,
            after=after,
        )
    db.flush()
    return _snapshot(row), after
