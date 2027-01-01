"""Public links and embeds: share options, create, edit, turn off, replace, delete, secrets and "Open as this
viewer" (plan 06 sections 3.3 to 3.9, 4.3, 4.4, 6.2 and 6.3).

A link or embed shows the dashboard to anyone with its address, as its role would see it. Embeds add trusted
sites (enforced by the browser through frame-ancestors) and, optionally, per-viewer rows: the customer's
server signs a token with the embed's secret, and every tile and filter list then shows only that viewer's
rows (app.sharing.viewer).
"""

from __future__ import annotations

import calendar
from collections import Counter
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import audit, clock
from app.core.envelope import ApiError
from app.core.passwords import hash_password
from app.dashboards import service as dashboards
from app.models import Dashboard, DatasetColumn, Role, ShareLink
from app.plans import service as plans
from app.sharing import origins, policy, tokens, viewer

KINDS = ("public", "embed")
FILTER_MODES = ("editable", "locked", "fixed")
EXPIRY_OPTIONS = ("5h", "1d", "5d", "10d", "1m", "never")
_EXPIRY_DAYS: dict[str, float] = {"5h": 5 / 24, "1d": 1, "5d": 5, "10d": 10, "1m": 31}
PASSWORD_MIN = 6
NAME_MAX = 80

LINK_NOT_FOUND = "That link doesn't exist any more."
ROLE_NOT_FOUND = "That role doesn't exist."
ROLE_CANNOT_OPEN = "That role can't open boards. Choose a role with that permission."
ORIGINS_REQUIRED = "Add at least one trusted site."
PASSWORD_TOO_SHORT = "Use at least 6 characters for the password."  # noqa: S105 (a message, not a password)
FILTERS_NOT_SET = "Set some filters on the board first."
EXPIRY_TOO_LONG = "Links in this workspace can last up to {days} days."
EXPIRY_UNKNOWN = "Choose when the link expires."
MODE_UNKNOWN = "Choose how visitors can use the filters."
VIEWER_COLUMNS_REQUIRED = "Choose the column that limits each viewer's rows."
VIEWER_COLUMN_UNKNOWN = "{column} isn't a column of this board's charts."
ROWS_INCOMPLETE = "Enter a value for {column}."
NO_VIEWER_ROWS = "This embed doesn't limit rows by viewer."
TOO_MANY = {"public": "A board can have up to 20 public links.", "embed": "A board can have up to 20 embeds."}
FEATURE_OFF = {
    "public": "Public links are turned off in this workspace.",
    "embed": "Embeds are turned off in this workspace.",
}
FEATURES = {"public": "public_links", "embed": "embeds"}


def _invalid(code: str, message: str, details: dict[str, Any] | None = None) -> ApiError:
    return ApiError(422, code, message, details)


# --- Expiry --------------------------------------------------------------------------------------------------------


def add_month(moment: datetime) -> datetime:
    """The same day and time next month (the 31st becomes the month's last day)."""
    year = moment.year + moment.month // 12
    month = moment.month % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


def expires_at_for(option: str, now: datetime) -> datetime | None:
    if option == "never":
        return None
    if option == "1m":
        return add_month(now)
    return now + timedelta(days=_EXPIRY_DAYS[option])


def allowed_expiry(option: str, max_days: int) -> bool:
    if option == "never":
        return True
    return _EXPIRY_DAYS[option] <= max_days


# --- Share options (6.2) -------------------------------------------------------------------------------------------


def _data_specs(db: Session, row: Dashboard) -> list[dict[str, Any]]:
    """The latest document's data tiles: what an editor sees and is about to share."""
    specs = dashboards.tile_specs(db, dashboards.document_of(db, row))
    return [s for s in specs if s["dataset_id"] is not None and s["kind"] in ("chart", "kpi")]


def column_types(db: Session, dataset_ids: Iterable[int]) -> dict[int, dict[str, str]]:
    wanted = set(dataset_ids)
    out: dict[int, dict[str, str]] = {i: {} for i in wanted}
    if wanted:
        for dataset_id, name, data_type in db.execute(
            select(DatasetColumn.dataset_id, DatasetColumn.column_name, DatasetColumn.data_type).where(
                DatasetColumn.dataset_id.in_(wanted)
            )
        ):
            out[dataset_id][name] = data_type
    return out


def viewer_columns(db: Session, row: Dashboard) -> list[dict[str, Any]]:
    """Every column of the tiles' datasets, with how many charts have it and which charts don't."""
    specs = _data_specs(db, row)
    types = column_types(db, {int(s["dataset_id"]) for s in specs})
    counts: Counter[str] = Counter()
    first_type: dict[str, str] = {}
    for spec in specs:
        for name, data_type in types[int(spec["dataset_id"])].items():
            counts[name] += 1
            first_type.setdefault(name, data_type)
    out = []
    for name in sorted(counts, key=str.lower):
        missing = [
            dashboards.tile_out(s)["title"] or "Untitled chart"
            for s in specs
            if name not in types[int(s["dataset_id"])]
        ]
        out.append({"name": name, "type": first_type[name], "charts": counts[name], "missing": missing})
    return out


def role_out(role: Role) -> dict[str, Any]:
    return {
        "id": role.id,
        "name": role.name,
        "is_system": role.is_system,
        "row_rules": policy.row_rules(role),
        "can_open": policy.role_can_open(role),
    }


def share_options(db: Session, row: Dashboard) -> dict[str, Any]:
    default = policy.default_role(db)
    return {
        "roles": [role_out(r) for r in policy.roles(db)],
        "default_role_id": default.id if default else None,
        "max_expiry_days": policy.max_expiry_days(db),
        "features": {kind: policy.feature_on(db, FEATURES[kind]) for kind in KINDS},
        "viewer": {"chart_count": len(_data_specs(db, row)), "columns": viewer_columns(db, row)},
    }


# --- Reading -------------------------------------------------------------------------------------------------------


def status_of(link: ShareLink, now: datetime) -> str:
    if not link.is_enabled:
        return "off"
    if link.expires_at is not None and link.expires_at <= now:
        return "expired"
    return "active"


def url_of(link: ShareLink) -> str:
    token = tokens.reveal(link.token_encrypted, link.token_key_version)
    return tokens.public_url(token) if link.kind == "public" else tokens.embed_url(token)


def link_out(link: ShareLink, persons: dict[int, dict[str, Any]], roles: dict[int, Role]) -> dict[str, Any]:
    url = url_of(link)
    role = roles.get(link.role_id)
    creator = persons.get(link.created_by) if link.created_by else None
    return {
        "id": link.id,
        "kind": link.kind,
        "name": link.name,
        "url": url,
        "code": tokens.iframe_code(url) if link.kind == "embed" else None,
        "role": {"id": role.id, "name": role.name, "row_rules": policy.row_rules(role)} if role else None,
        "filters_mode": link.filters_mode,
        "filter_state": link.filter_state or {},
        "has_password": link.password_hash is not None,
        "expires_at": link.expires_at,
        "allow_download": link.allow_download,
        "trusted_origins": list(link.trusted_origins or []),
        "viewer_rows": {"enabled": link.viewer_rows_enabled, "columns": list(link.viewer_columns or [])},
        "secret_rotated_at": link.secret_rotated_at,
        "is_enabled": link.is_enabled,
        "status": status_of(link, clock.now()),
        "count_opens": link.count_opens,
        "open_count": link.open_count,
        "last_opened_at": link.last_opened_at,
        "created_by": {"id": creator["id"], "name": creator["name"]} if creator else None,
        "created_at": link.created_at,
        "updated_at": link.updated_at,
    }


def _roles_by_id(db: Session) -> dict[int, Role]:
    return {r.id: r for r in db.scalars(select(Role))}


def list_links(db: Session, row: Dashboard) -> list[dict[str, Any]]:
    links = list(
        db.scalars(
            select(ShareLink)
            .where(ShareLink.dashboard_id == row.id)
            .order_by(ShareLink.created_at.desc(), ShareLink.id.desc())
        )
    )
    persons = dashboards.people(db, (link.created_by for link in links))
    roles = _roles_by_id(db)
    return [link_out(link, persons, roles) for link in links]


def one_out(db: Session, link: ShareLink) -> dict[str, Any]:
    return link_out(link, dashboards.people(db, [link.created_by]), _roles_by_id(db))


def get_link(db: Session, link_id: int) -> ShareLink:
    link = db.get(ShareLink, link_id)
    if link is None:
        raise ApiError(404, "not_found", LINK_NOT_FOUND)
    dashboard = db.get(Dashboard, link.dashboard_id)
    if dashboard is None or dashboard.deleted_at is not None:
        raise ApiError(404, "not_found", LINK_NOT_FOUND)
    return link


# --- Validation ----------------------------------------------------------------------------------------------------


def _role(db: Session, role_id: Any) -> Role:
    role = db.get(Role, role_id) if isinstance(role_id, int) and not isinstance(role_id, bool) else None
    if role is None or not role.is_active:
        raise _invalid("role_not_found", ROLE_NOT_FOUND)
    if not policy.role_can_open(role):
        raise _invalid("role_cannot_open", ROLE_CANNOT_OPEN, {"role": role.name})
    return role


def _filter_state(row: Dashboard, db: Session, raw: Any) -> dict[str, Any]:
    """The locked values, kept only for filters the dashboard has."""
    if not isinstance(raw, dict):
        return {}
    keys = {f["key"] for f in dashboards.document_of(db, row).get("filters") or []}
    return {k: v for k, v in raw.items() if k in keys and v not in (None, "", [], {})}


def _clean(db: Session, row: Dashboard, kind: str, body: dict[str, Any], link: ShareLink | None) -> dict[str, Any]:
    """The columns to store, from the current link (when editing) and the changes. Validates the result."""
    out: dict[str, Any] = {}
    if link is None or "name" in body:
        name = str(body.get("name") or "").strip()[:NAME_MAX]
        out["name"] = name or None
    if link is None or "role_id" in body:
        out["role_id"] = _role(db, body.get("role_id")).id

    mode = body.get("filters_mode", link.filters_mode if link else "editable")
    if mode not in FILTER_MODES or (kind == "embed" and mode == "locked"):
        raise _invalid("filters_mode_invalid", MODE_UNKNOWN)
    out["filters_mode"] = mode
    state = (
        _filter_state(row, db, body["filter_state"])
        if "filter_state" in body
        else (link.filter_state if link else None)
    )
    if mode == "locked":
        if not state:
            raise _invalid("filters_not_set", FILTERS_NOT_SET)
        out["filter_state"] = state
    else:
        out["filter_state"] = None

    if kind == "public" and "password" in body:
        password = body.get("password")
        if password in (None, ""):
            out["password_hash"] = None
        else:
            if len(str(password)) < PASSWORD_MIN:
                raise _invalid("password_too_short", PASSWORD_TOO_SHORT)
            out["password_hash"] = hash_password(str(password))

    if link is None or "expires_in" in body:
        option = body.get("expires_in") or "never"
        if option not in EXPIRY_OPTIONS:
            raise _invalid("expiry_invalid", EXPIRY_UNKNOWN)
        max_days = policy.max_expiry_days(db)
        if not allowed_expiry(option, max_days):
            raise _invalid("expiry_too_long", EXPIRY_TOO_LONG.format(days=max_days))
        out["expires_at"] = expires_at_for(option, clock.now())

    if kind == "public" and "allow_download" in body:
        out["allow_download"] = bool(body.get("allow_download"))

    if kind == "embed":
        if link is None or "trusted_origins" in body:
            raw = body.get("trusted_origins") or []
            lines = raw if isinstance(raw, list) else str(raw).splitlines()
            sites, problem = origins.parse_sites([str(x) for x in lines])
            if problem is not None:
                raise _invalid("origin_invalid", problem.message, {"line": problem.line})
            if not sites:
                raise _invalid("origins_required", ORIGINS_REQUIRED)
            out["trusted_origins"] = sites
        if link is None or "viewer_rows" in body:
            wish = body.get("viewer_rows") or {}
            enabled = bool(wish.get("enabled"))
            columns = [str(c) for c in wish.get("columns") or [] if str(c).strip()]
            if enabled:
                if not columns:
                    raise _invalid("viewer_columns_required", VIEWER_COLUMNS_REQUIRED)
                known = {c["name"] for c in viewer_columns(db, row)}
                for column in columns:
                    if column not in known:
                        raise _invalid(
                            "viewer_column_unknown", VIEWER_COLUMN_UNKNOWN.format(column=column), {"column": column}
                        )
            out["viewer_rows_enabled"] = enabled
            out["viewer_columns"] = list(dict.fromkeys(columns)) if enabled else []
    return out


def _count(db: Session, row: Dashboard, kind: str) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(ShareLink).where(ShareLink.dashboard_id == row.id, ShareLink.kind == kind)
        )
        or 0
    )


def _need_feature(db: Session, kind: str) -> None:
    if not policy.feature_on(db, FEATURES[kind]):
        plan_feature = policy.PLAN_FEATURES.get(FEATURES[kind])
        if plan_feature is not None:  # phase 12: left out of the plan
            raise plans.feature_error(plan_feature)
        raise ApiError(403, "feature_off", FEATURE_OFF[kind])


# --- Changes -------------------------------------------------------------------------------------------------------


def _give_secret(link: ShareLink) -> str:
    secret, encrypted, version = tokens.new_secret()
    link.embed_secret_encrypted = encrypted
    link.embed_secret_key_version = version
    link.secret_rotated_at = clock.now()
    return secret


def create(db: Session, row: Dashboard, user_id: int, body: dict[str, Any]) -> tuple[ShareLink, str | None]:
    """A new link or embed, and the embed's secret when it limits rows by viewer (shown at once)."""
    kind = body.get("kind")
    if kind not in KINDS:
        raise _invalid("kind_invalid", "Choose a public link or an embed.")
    _need_feature(db, kind)
    if _count(db, row, kind) >= policy.LIMITS[kind]:
        raise _invalid("too_many_links", TOO_MANY[kind])
    fields = _clean(db, row, kind, {**body}, None)
    token = tokens.new_token()
    link = ShareLink(
        organization_id=row.organization_id,
        dashboard_id=row.id,
        kind=kind,
        token_hash=token.token_hash,
        token_encrypted=token.encrypted,
        token_key_version=token.key_version,
        created_by=user_id,
        updated_by=user_id,
        **fields,
    )
    secret = _give_secret(link) if link.viewer_rows_enabled else None
    db.add(link)
    db.commit()
    audit.record(
        "share_link.created", organization_id=row.organization_id, actor_id=user_id, link_id=link.id, kind=kind,
        dashboard_id=row.id, role_id=link.role_id,
    )  # fmt: skip
    return link, secret


def update(db: Session, link: ShareLink, user_id: int, body: dict[str, Any]) -> tuple[ShareLink, str | None]:
    row = db.get(Dashboard, link.dashboard_id)
    assert row is not None
    changes = {k: v for k, v in body.items() if k != "is_enabled"}
    secret: str | None = None
    if changes:
        fields = _clean(db, row, link.kind, changes, link)
        for key, value in fields.items():
            setattr(link, key, value)
        if link.viewer_rows_enabled and link.embed_secret_encrypted is None:
            secret = _give_secret(link)
        if not link.viewer_rows_enabled:
            link.embed_secret_encrypted = None
            link.embed_secret_key_version = None
    toggled = "is_enabled" in body and bool(body["is_enabled"]) != link.is_enabled
    if "is_enabled" in body:
        link.is_enabled = bool(body["is_enabled"])
    link.updated_by = user_id
    db.commit()
    if changes:
        audit.record("share_link.updated", organization_id=link.organization_id, actor_id=user_id, link_id=link.id)
    if toggled:
        event = "share_link.enabled" if link.is_enabled else "share_link.disabled"
        audit.record(event, organization_id=link.organization_id, actor_id=user_id, link_id=link.id)
    return link, secret


def replace(db: Session, link: ShareLink, user_id: int) -> ShareLink:
    """A new address; the old one stops at once. Settings and opens are kept."""
    token = tokens.new_token()
    link.token_hash = token.token_hash
    link.token_encrypted = token.encrypted
    link.token_key_version = token.key_version
    link.replaced_at = clock.now()
    link.updated_by = user_id
    db.commit()
    audit.record("share_link.replaced", organization_id=link.organization_id, actor_id=user_id, link_id=link.id)
    return link


def delete(db: Session, link: ShareLink, user_id: int) -> None:
    org_id, link_id = link.organization_id, link.id
    db.delete(link)
    db.commit()
    audit.record("share_link.deleted", organization_id=org_id, actor_id=user_id, link_id=link_id)


# --- Embed secrets and "Open as this viewer" ---------------------------------------------------------------------


def secret_of(link: ShareLink) -> str:
    if not link.viewer_rows_enabled or link.embed_secret_encrypted is None or link.embed_secret_key_version is None:
        raise ApiError(404, "not_found", NO_VIEWER_ROWS)
    return tokens.reveal_secret(link.embed_secret_encrypted, link.embed_secret_key_version)


def rotate_secret(db: Session, link: ShareLink, user_id: int) -> dict[str, Any]:
    if not link.viewer_rows_enabled:
        raise ApiError(404, "not_found", NO_VIEWER_ROWS)
    secret = _give_secret(link)
    link.updated_by = user_id
    db.commit()
    audit.record("embed.secret_rotated", organization_id=link.organization_id, actor_id=user_id, link_id=link.id)
    return {"secret": secret, "rotated_at": link.secret_rotated_at}


def limited_columns(db: Session, link: ShareLink) -> dict[str, str | None]:
    """The embed's limited columns with a data type for each (from the first dataset that has the column)."""
    row = db.get(Dashboard, link.dashboard_id)
    known = {c["name"]: c["type"] for c in viewer_columns(db, row)} if row else {}
    return {column: known.get(column) for column in link.viewer_columns or []}


def _typed(value: Any, data_type: str | None) -> Any:
    """A typed-in preview value: numbers for number columns, text otherwise."""
    if isinstance(value, list):
        return [_typed(v, data_type) for v in value]
    if viewer.is_numeric(data_type) and isinstance(value, str):
        try:
            number = float(value)
        except ValueError:
            return value
        return int(number) if number.is_integer() else number
    return value


def preview_viewer(db: Session, link: ShareLink, user_id: int, rows: dict[str, Any]) -> dict[str, Any]:
    """The embed address with a 10-minute viewer token signed here, for the typed values."""
    secret = secret_of(link)
    columns = limited_columns(db, link)
    claims_rows: dict[str, Any] = {}
    for column, data_type in columns.items():
        value = rows.get(column)
        if value in (None, "", []):
            raise _invalid("rows_incomplete", ROWS_INCOMPLETE.format(column=column), {"column": column})
        claims_rows[column] = _typed(value, data_type)
    now = int(clock.now().timestamp())
    token = viewer.sign(secret, {"rows": claims_rows, "iat": now, "exp": now + viewer.PREVIEW_LIFETIME_S})
    audit.record(
        "embed.viewer_preview", organization_id=link.organization_id, actor_id=user_id, link_id=link.id,
        rows=claims_rows,
    )  # fmt: skip
    return {"url": f"{url_of(link)}#viewer={token}"}
