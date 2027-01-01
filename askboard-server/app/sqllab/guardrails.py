"""The workspace guardrails SQL Lab enforces (plan 02 section 4.2; edited in phase 07, section 3.17).

The keys are registered, with their defaults and ranges, in app/governance/settings.py (the Governance &
guardrails screen). This module only reads them, with the same defaults when a workspace never changed them:

| key                           | default | range        |
|-------------------------------|---------|--------------|
| query_timeout_seconds         | 30      | 1 to 3,600   |
| max_rows_enabled / max_rows   | off     | 1 to 1,000,000 (50,000 when switched on) |
| query_history_retention_days  | 90      | 1 to 3,650   |
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import WorkspaceSetting

TIMEOUT_KEY = "query_timeout_seconds"
MAX_ROWS_ENABLED_KEY = "max_rows_enabled"
MAX_ROWS_KEY = "max_rows"
RETENTION_KEY = "query_history_retention_days"

DEFAULT_TIMEOUT = 30
DEFAULT_MAX_ROWS = 50_000
DEFAULT_RETENTION_DAYS = 90


@dataclass(frozen=True)
class Guardrails:
    timeout_seconds: int = DEFAULT_TIMEOUT
    max_rows: int | None = None  # None = no ceiling
    retention_days: int = DEFAULT_RETENTION_DAYS


def _number(value: str | None, default: int, low: int, high: int) -> int:
    """A stored number, clamped to its range; anything unreadable falls back to the default."""
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def read(db: Session) -> Guardrails:
    """The current workspace's guardrails (the session is already scoped to it)."""
    keys = (TIMEOUT_KEY, MAX_ROWS_ENABLED_KEY, MAX_ROWS_KEY, RETENTION_KEY)
    values = {row.key: row.value for row in db.scalars(select(WorkspaceSetting).where(WorkspaceSetting.key.in_(keys)))}
    return _from(values)


def read_for(db: Session, organization_id: int) -> Guardrails:
    """One workspace's guardrails from any session (jobs and platform sessions too)."""
    keys = (TIMEOUT_KEY, MAX_ROWS_ENABLED_KEY, MAX_ROWS_KEY, RETENTION_KEY)
    rows = db.scalars(
        select(WorkspaceSetting)
        .where(WorkspaceSetting.organization_id == organization_id, WorkspaceSetting.key.in_(keys))
        .execution_options(skip_org_scope=True)
    )
    return _from({row.key: row.value for row in rows})


def _from(values: dict[str, str | None]) -> Guardrails:
    enabled = str(values.get(MAX_ROWS_ENABLED_KEY, "")).strip().lower() in ("true", "1", "yes", "on")
    return Guardrails(
        timeout_seconds=_number(values.get(TIMEOUT_KEY), DEFAULT_TIMEOUT, 1, 3600),
        max_rows=_number(values.get(MAX_ROWS_KEY), DEFAULT_MAX_ROWS, 1, 1_000_000) if enabled else None,
        retention_days=_number(values.get(RETENTION_KEY), DEFAULT_RETENTION_DAYS, 1, 3650),
    )
