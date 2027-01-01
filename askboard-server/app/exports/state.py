"""What an export shows (plan 06 sections 4.7 and 5.3): the dashboard as the requester saw it.

A job stores the version number, the tab, the filter values, the cross-filters, the what-if values (plan 13
part E) and the time zone in its `options.state`, so the file matches the screen even if the dashboard is saved
again while it is being made.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.charts import service as chart_service
from app.dashboards import data
from app.dashboards import service as dashboards
from app.models import Dashboard

MAX_CROSS = 50
MAX_PARAMETERS = 20


def clean(raw: Any) -> dict[str, Any]:
    """A request's state in the stored shape; anything malformed is dropped (it can only narrow, never widen)."""
    raw = raw if isinstance(raw, dict) else {}
    filters = raw.get("filters")
    cross = raw.get("cross_filters")
    tab = raw.get("tab")
    params = raw.get("parameters")
    return {
        "tab": tab if isinstance(tab, str) and tab else None,
        "filters": filters if isinstance(filters, dict) else {},
        "cross_filters": [c for c in cross[:MAX_CROSS] if isinstance(c, dict)] if isinstance(cross, list) else [],
        # Checked against the dashboard's definitions when the tiles run (app/dashboards/parameters.py).
        "parameters": (
            {str(k): v for k, v in list(params.items())[:MAX_PARAMETERS] if not isinstance(v, (dict, list))}
            if isinstance(params, dict)
            else {}
        ),
        "tz": data.valid_zone(raw.get("tz") if isinstance(raw.get("tz"), str) else None),
        # The currency switcher's choice; a code the app doesn't know falls back to the board's own.
        "currency": data.board_currency({}, raw.get("currency") if isinstance(raw.get("currency"), str) else None),
    }


def zone_of(db: Session, state: dict[str, Any]) -> str:
    """The requester's time zone, else the workspace's."""
    return str(state.get("tz") or chart_service.time_prefs(db)[0])


def document_at(db: Session, row: Dashboard, version: int) -> dict[str, Any]:
    """The document of one version (the latest lives in the tables, older ones in dashboard_versions)."""
    if version == row.version:
        return dashboards.document_of(db, row)
    return dashboards.version_document(db, row, version)
