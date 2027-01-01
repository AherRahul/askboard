"""Chart cards (plan 13 sections 4.5 and 6.10; build task 8).

A card stores `{dashboard_id, item_key, chart_id, filters, title}`, sealed with the message; never data. Readers draw
it with the Phase 05 data call for that one tile and the stored filters, run as themselves, so their rights, row rules
and column rules apply (`GET /chat/messages/{message_id}/card`). Statuses:

- `ok`: the tile and its data;
- `gone`: the dashboard or the tile is gone ("This chart is no longer available.");
- `no_access`: the reader can't open the dashboard ("You don't have access to this chart.");
- `off`: chart cards are switched off; the browser shows a link to the dashboard.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Auth
from app.chat import access, keys, settings
from app.core.envelope import ApiError, not_found, validation_error
from app.dashboards import data as dash_data
from app.dashboards import service as dash_service
from app.models import ChatMessage, Dashboard

CARDS_OFF = "Chart cards are switched off in this workspace."
NO_DASHBOARD = "You can't open that board."
NO_TILE = "That chart isn't on the board any more."
FILTERS_TOO_BIG = "The filters are too large."
CANDIDATES_MAX = 20
SCAN_MAX = 200
FILTERS_MAX_BYTES = 10_000
TITLE_MAX = 200


def cards_on(db: Session, organization_id: int) -> bool:
    return bool(settings.config(db, organization_id)["chart_cards_enabled"])


def require_on(db: Session, organization_id: int) -> None:
    if not cards_on(db, organization_id):
        raise ApiError(403, "chart_cards_off", CARDS_OFF)


def _document(db: Session, auth: Auth, board: Dashboard) -> dict[str, Any] | None:
    """The dashboard as this person sees it (the published version for readers)."""
    try:
        document, _, _ = dash_service.shown_document(db, board, can_edit=auth.can(access.DASHBOARDS_MANAGE))
    except ApiError:
        return None
    return document


def _tiles(db: Session, document: dict[str, Any]) -> list[dict[str, Any]]:
    """Chart and number tiles that still have their chart."""
    return [s for s in dash_service.tile_specs(db, document) if s["kind"] in ("chart", "kpi") and not s["missing"]]


def _title(spec: dict[str, Any]) -> str:
    return str(dash_service.tile_out(spec)["title"] or "Chart")[:TITLE_MAX]


def validate(db: Session, auth: Auth, card: dict[str, Any]) -> dict[str, Any]:
    """The card to store: the tile must be on a dashboard the author can open; the title is a snapshot."""
    require_on(db, auth.org_id)
    board = access.dashboard_for(db, auth, int(card.get("dashboard_id") or 0))
    document = _document(db, auth, board) if board is not None else None
    if board is None or document is None:
        raise validation_error({"card": NO_DASHBOARD})
    spec = next((s for s in _tiles(db, document) if s["key"] == card.get("item_key")), None)
    if spec is None:
        raise validation_error({"card": NO_TILE})
    filters = card.get("filters") or {}
    if not isinstance(filters, dict) or len(json.dumps(filters, default=str)) > FILTERS_MAX_BYTES:
        raise validation_error({"card": FILTERS_TOO_BIG})
    return {
        "dashboard_id": board.id,
        "item_key": spec["key"],
        "chart_id": spec["chart_id"],
        "filters": filters,
        "title": _title(spec),
    }


def candidates(db: Session, auth: Auth, q: str | None) -> list[dict[str, Any]]:
    """The "#" picker: dashboards the person can open (20 at most) with their chart tiles; q matches the dashboard's
    name (all its tiles) or a tile's title."""
    require_on(db, auth.org_id)
    if not auth.can(access.DASHBOARDS_READ):
        return []
    query = (q or "").strip().lower()
    rows = db.scalars(
        select(Dashboard)
        .where(Dashboard.deleted_at.is_(None))
        .order_by(Dashboard.updated_at.desc(), Dashboard.id.desc())
        .limit(SCAN_MAX)
    )
    out: list[dict[str, Any]] = []
    for board in rows:
        if len(out) >= CANDIDATES_MAX:
            break
        if access.dashboard_for(db, auth, board.id) is None:
            continue
        document = _document(db, auth, board)
        if document is None:
            continue
        tiles = [
            {"item_key": s["key"], "chart_id": s["chart_id"], "title": _title(s), "chart_type": s["chart_type"]}
            for s in _tiles(db, document)
        ]
        if query and query not in board.name.lower():
            tiles = [t for t in tiles if query in t["title"].lower()]
        if tiles:
            out.append(
                {"dashboard_id": board.id, "dashboard_name": board.name, "dashboard_slug": board.slug, "tiles": tiles}
            )
    return out


def view(db: Session, auth: Auth, message: ChatMessage) -> dict[str, Any]:
    """A card drawn for this reader."""
    card = keys.open_card(db, message) if message.deleted_at is None else None
    if card is None:
        raise not_found()
    out: dict[str, Any] = {
        "status": "gone", "card": card, "dashboard_name": None, "dashboard_slug": None, "tile": None, "data": None,
    }  # fmt: skip
    board = access.dashboard_for(db, auth, int(card.get("dashboard_id") or 0))
    if board is not None:
        out["dashboard_name"], out["dashboard_slug"] = board.name, board.slug
    if not cards_on(db, auth.org_id):
        out["status"] = "off"
        return out
    raw = db.get(Dashboard, card.get("dashboard_id"))
    if raw is None or raw.deleted_at is not None:
        return out
    if board is None:
        out["status"] = "no_access"
        return out
    document = _document(db, auth, board)
    spec = next((s for s in _tiles(db, document) if s["key"] == card.get("item_key")), None) if document else None
    if document is None or spec is None:
        return out
    filters = card.get("filters") if isinstance(card.get("filters"), dict) else {}
    out["tile"] = dash_service.tile_out(spec)
    out["data"] = dash_data.run_tiles(
        db, auth.user.id, document, values=filters or {}, cross_filters=[], tile_keys=[spec["key"]],
        force_refresh=False, tz=None, detail=False,
    )  # fmt: skip
    out["status"] = "ok"
    return out
