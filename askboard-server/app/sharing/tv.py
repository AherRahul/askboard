"""TV screens (plan 06 sections 3.14 to 3.17, 4.9 and 6.6): pairing a TV with a code, the playlist it plays,
and the calls it makes with no one signed in.

Pairing: the TV opens /tv, which asks for a 6-character code and a claim secret, then polls the claim. Someone
signed in adds the TV with the code; the server makes the TV's device token and keeps it, encrypted, on the
code's row until the TV's next claim hands it over (once). From then on the TV sends it as
`Authorization: TV {token}`. Removing the TV or "Connect a TV" replaces the stored hash, so the old token gets
401 tv_revoked and that TV shows a pairing code again.

The playlist call is also the TV's heartbeat (once a minute): it is how a pause or an edit reaches the TV
"within a minute", and the TV screens page shows "Offline since ..." after three missed minutes. The TV plays
as the member who last saved its playlist (`configured_by`); when they leave the workspace it stops until
someone saves the playlist again.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core import audit, clock
from app.core.crypto import get_keyring
from app.core.envelope import ApiError
from app.core.security import random_token, sha256
from app.dashboards import service as dashboards
from app.models import Dashboard, Membership, Role, TvPairingCode, TvScreen, TvScreenDashboard, User
from app.plans import service as plans
from app.sharing import policy

CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0, O, 1, I or L: easy to read across a room
CODE_LENGTH = 6
CODE_SECONDS = 600
PAGE_SECONDS = (10, 20, 30, 45, 60, 120, 300)
REFRESH_MINUTES = (5, 10, 15, 30, 60)
OFFLINE_AFTER = timedelta(minutes=3)
NAME_MAX = 60
FEATURE = "tv_screens"
AUTH_SCHEME = "TV"

CODE_INVALID = "That code isn't right or has expired. Check the TV."
CODE_NOT_FOUND = "This code doesn't exist. The TV gets a new one by itself."
CODE_EXPIRED = "This code has expired. The TV gets a new one by itself."
NAME_REQUIRED = "Give the TV a name."
NAME_TOO_LONG = "Use up to 60 characters for the name."
DASHBOARDS_REQUIRED = "Choose at least one board."
TOO_MANY_DASHBOARDS = "A TV can play up to 20 boards."
DASHBOARD_NOT_FOUND = "One of the boards doesn't exist any more."
PAGE_INVALID = "Choose how long each page stays."
REFRESH_TOO_FAST = "A TV reads new numbers every 5 minutes at the fastest."
REFRESH_INVALID = "Choose how often the TV reads new numbers."
ROLE_NOT_FOUND = "That role doesn't exist."
ROLE_CANNOT_OPEN = "That role can't open boards. Choose a role with that permission."
TOO_MANY_TVS = "This workspace can have up to {limit} TV screens."
FEATURE_OFF = "TV screens are turned off in this workspace."
TV_NOT_FOUND = "That TV screen doesn't exist any more."
TV_REVOKED = "This TV was removed. It shows a new code."
TV_NEEDS_SETUP = "This TV needs someone to choose its boards again."
TV_PAUSED = "This TV is paused."
NOT_ON_TV = "This board isn't on this TV."


def _invalid(code: str, message: str) -> ApiError:
    return ApiError(422, code, message)


def _aad() -> str:
    # Bound to the column it lives in, like the share link tokens.
    return "tv_pairing_codes:device_token"


# --- Pairing (3.14, 4.9) ------------------------------------------------------------------------------------------


def _random_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def new_code(db: Session, ip: str | None) -> dict[str, Any]:
    """A code for /tv, unique among the codes still waiting, and the claim secret the TV polls with."""
    now = clock.now()
    db.execute(delete(TvPairingCode).where(TvPairingCode.expires_at < now - timedelta(days=1)))
    while True:
        code = _random_code()
        taken = db.scalar(
            select(TvPairingCode.id).where(TvPairingCode.code == code, TvPairingCode.expires_at > now).limit(1)
        )
        if taken is None:
            break
    claim = random_token(32)
    db.add(
        TvPairingCode(
            code=code, claim_hash=sha256(claim), expires_at=now + timedelta(seconds=CODE_SECONDS), created_ip=ip
        )
    )
    db.commit()
    return {"code": code, "claim": claim, "expires_in": CODE_SECONDS}


def claim(db: Session, secret: str) -> dict[str, Any]:
    """The TV's poll: its device token once someone has added it (handed over once), else null."""
    row = db.scalar(select(TvPairingCode).where(TvPairingCode.claim_hash == sha256(secret.strip())))
    if row is None:
        raise ApiError(404, "code_not_found", CODE_NOT_FOUND)
    if row.device_token_encrypted is not None and row.device_token_key_version is not None:
        token = get_keyring().decrypt(row.device_token_encrypted, row.device_token_key_version, _aad())
        row.device_token_encrypted = None
        row.device_token_key_version = None
        row.claimed_at = clock.now()
        db.commit()
        return {"token": token}
    if row.tv_screen_id is None and row.expires_at <= clock.now():
        raise ApiError(410, "code_expired", CODE_EXPIRED)
    return {"token": None}


def _pairing(db: Session, code: Any) -> TvPairingCode:
    """The waiting code someone typed (any case, spaces ignored)."""
    text = "".join(str(code or "").split()).upper()
    row = None
    if len(text) == CODE_LENGTH:
        row = db.scalar(
            select(TvPairingCode)
            .where(
                TvPairingCode.code == text,
                TvPairingCode.tv_screen_id.is_(None),
                TvPairingCode.expires_at > clock.now(),
            )
            .order_by(TvPairingCode.id.desc())
            .limit(1)
        )
    if row is None:
        raise _invalid("code_invalid", CODE_INVALID)
    return row


def _pair(screen: TvScreen, pairing: TvPairingCode) -> None:
    """A new device token for the TV showing this code; the screen's old token stops working."""
    token = random_token(32)
    now = clock.now()
    screen.device_token_hash = sha256(token)
    screen.paired_at = now
    screen.last_seen_at = None
    pairing.tv_screen_id = screen.id
    pairing.organization_id = screen.organization_id
    pairing.device_token_encrypted, pairing.device_token_key_version = get_keyring().encrypt(token, _aad())


# --- Managing TV screens (3.16, 3.17, 6.6) -------------------------------------------------------------------------


def _need_feature(db: Session) -> None:
    if not policy.feature_on(db, FEATURE):
        raise ApiError(403, "feature_off", FEATURE_OFF)


def _role(db: Session, role_id: Any) -> Role:
    role = db.get(Role, role_id) if isinstance(role_id, int) and not isinstance(role_id, bool) else None
    if role is None or not role.is_active:
        raise _invalid("role_not_found", ROLE_NOT_FOUND)
    if not policy.role_can_open(role):
        raise _invalid("role_cannot_open", ROLE_CANNOT_OPEN)
    return role


def _dashboard_ids(db: Session, raw: Any) -> list[int]:
    ids: list[int] = []
    for value in raw if isinstance(raw, list) else []:
        if isinstance(value, int) and not isinstance(value, bool) and value not in ids:
            ids.append(value)
    if not ids:
        raise _invalid("dashboards_required", DASHBOARDS_REQUIRED)
    if len(ids) > policy.LIMITS["tv_dashboards"]:
        raise _invalid("too_many_dashboards", TOO_MANY_DASHBOARDS)
    found = set(
        db.scalars(
            select(Dashboard.id).where(
                Dashboard.id.in_(ids), Dashboard.deleted_at.is_(None), Dashboard.is_archived.is_(False)
            )
        )
    )
    if found != set(ids):
        raise _invalid("dashboard_not_found", DASHBOARD_NOT_FOUND)
    return ids


def _clean(db: Session, body: dict[str, Any]) -> dict[str, Any]:
    """The playlist fields present in `body`, checked."""
    out: dict[str, Any] = {}
    if "name" in body:
        name = str(body.get("name") or "").strip()
        if not name:
            raise _invalid("name_required", NAME_REQUIRED)
        if len(name) > NAME_MAX:
            raise _invalid("name_too_long", NAME_TOO_LONG)
        out["name"] = name
    if "dashboard_ids" in body:
        out["dashboard_ids"] = _dashboard_ids(db, body.get("dashboard_ids"))
    if "page_seconds" in body:
        if body.get("page_seconds") not in PAGE_SECONDS:
            raise _invalid("page_seconds_invalid", PAGE_INVALID)
        out["page_seconds"] = body["page_seconds"]
    if "refresh_minutes" in body:
        minutes = body.get("refresh_minutes")
        if isinstance(minutes, int) and not isinstance(minutes, bool) and minutes < REFRESH_MINUTES[0]:
            raise _invalid("refresh_too_fast", REFRESH_TOO_FAST)
        if minutes not in REFRESH_MINUTES:
            raise _invalid("refresh_invalid", REFRESH_INVALID)
        out["refresh_minutes"] = minutes
    if "role_id" in body:
        out["role_id"] = _role(db, body.get("role_id")).id
    return out


def _set_dashboards(db: Session, screen: TvScreen, ids: list[int]) -> None:
    db.execute(delete(TvScreenDashboard).where(TvScreenDashboard.tv_screen_id == screen.id))
    for order, dashboard_id in enumerate(ids):
        db.add(
            TvScreenDashboard(
                organization_id=screen.organization_id,
                tv_screen_id=screen.id,
                dashboard_id=dashboard_id,
                sort_order=order,
            )
        )


def get_screen(db: Session, screen_id: int) -> TvScreen:
    screen = db.get(TvScreen, screen_id)
    if screen is None:
        raise ApiError(404, "tv_not_found", TV_NOT_FOUND)
    return screen


def create(db: Session, org_id: int, user_id: int, body: dict[str, Any]) -> TvScreen:
    """Add a TV: the code on its screen, a name and a playlist. The TV starts within seconds (its next claim)."""
    _need_feature(db)
    limit = policy.LIMITS["tv_screens"]
    if (db.scalar(select(func.count(TvScreen.id))) or 0) >= limit:
        raise _invalid("too_many_tvs", TOO_MANY_TVS.format(limit=limit))
    pairing = _pairing(db, body.get("code"))
    fields = _clean(db, {"name": body.get("name"), "dashboard_ids": body.get("dashboard_ids"), **_playlist(body)})
    if "role_id" not in fields:
        role = policy.default_role(db)
        fields["role_id"] = _role(db, role.id if role else None).id
    ids = fields.pop("dashboard_ids")
    screen = TvScreen(organization_id=org_id, configured_by=user_id, created_by=user_id, **fields)
    db.add(screen)
    db.flush()
    _set_dashboards(db, screen, ids)
    _pair(screen, pairing)
    db.commit()
    audit.record("tv.added", organization_id=org_id, actor_id=user_id, tv_screen_id=screen.id, dashboards=len(ids))
    return screen


def _playlist(body: dict[str, Any]) -> dict[str, Any]:
    """The optional settings a new TV may leave out (they keep their defaults)."""
    return {key: body[key] for key in ("page_seconds", "refresh_minutes", "role_id") if body.get(key) is not None}


def update(db: Session, screen: TvScreen, user_id: int, body: dict[str, Any]) -> TvScreen:
    """Edit the name or playlist, or pause and resume. Saving the playlist makes this member its chooser."""
    _need_feature(db)
    fields = _clean(db, {k: v for k, v in body.items() if k != "is_enabled" and v is not None})
    ids = fields.pop("dashboard_ids", None)
    for key, value in fields.items():
        setattr(screen, key, value)
    if ids is not None:
        _set_dashboards(db, screen, ids)
        screen.configured_by = user_id
    paused: bool | None = None
    if body.get("is_enabled") is not None and bool(body["is_enabled"]) != screen.is_enabled:
        screen.is_enabled = bool(body["is_enabled"])
        paused = not screen.is_enabled
    db.commit()
    if fields or ids is not None:
        audit.record("tv.updated", organization_id=screen.organization_id, actor_id=user_id, tv_screen_id=screen.id)
    if paused is not None:
        audit.record(
            "tv.paused", organization_id=screen.organization_id, actor_id=user_id, tv_screen_id=screen.id, paused=paused
        )
    return screen


def connect(db: Session, screen: TvScreen, user_id: int, code: Any) -> TvScreen:
    """Pair a different TV with this screen's playlist; the TV that had it goes back to a code."""
    _need_feature(db)
    _pair(screen, _pairing(db, code))
    db.commit()
    audit.record("tv.connected", organization_id=screen.organization_id, actor_id=user_id, tv_screen_id=screen.id)
    return screen


def remove(db: Session, screen: TvScreen, user_id: int) -> None:
    screen_id, org_id = screen.id, screen.organization_id
    db.delete(screen)
    db.commit()
    audit.record("tv.removed", organization_id=org_id, actor_id=user_id, tv_screen_id=screen_id)


# --- What the TV screens page shows ---------------------------------------------------------------------------------


def _chooser_active(db: Session, screen: TvScreen) -> bool:
    if screen.configured_by is None:
        return False
    return (
        db.scalar(
            select(Membership.id).where(Membership.user_id == screen.configured_by, Membership.is_active.is_(True))
        )
        is not None
    )


def status_of(screen: TvScreen, chooser_active: bool, now: datetime) -> str:
    """waiting (no TV yet), paused, needs_setup (the chooser left), offline (3 missed minutes) or playing."""
    if screen.device_token_hash is None:
        return "waiting"
    if not screen.is_enabled:
        return "paused"
    if not chooser_active:
        return "needs_setup"
    seen = screen.last_seen_at or screen.paired_at
    if seen is None or now - seen > OFFLINE_AFTER:
        return "offline"
    return "playing"


def _playlists(db: Session, screen_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    rows = db.execute(
        select(TvScreenDashboard.tv_screen_id, Dashboard.id, Dashboard.name, Dashboard.slug)
        .join(Dashboard, Dashboard.id == TvScreenDashboard.dashboard_id)
        .where(TvScreenDashboard.tv_screen_id.in_(screen_ids), Dashboard.deleted_at.is_(None))
        .order_by(TvScreenDashboard.tv_screen_id, TvScreenDashboard.sort_order)
    ).all()
    out: dict[int, list[dict[str, Any]]] = {}
    for screen_id, dashboard_id, name, slug in rows:
        out.setdefault(screen_id, []).append({"id": dashboard_id, "name": name, "slug": slug})
    return out


def _screens_out(db: Session, screens: list[TvScreen]) -> list[dict[str, Any]]:
    now = clock.now()
    playlists = _playlists(db, [s.id for s in screens])
    roles = {r.id: r for r in db.scalars(select(Role))}
    choosers = {s.configured_by for s in screens if s.configured_by is not None}
    active = set(
        db.scalars(select(Membership.user_id).where(Membership.user_id.in_(choosers), Membership.is_active.is_(True)))
    )
    names = {u.id: f"{u.first_name or ''} {u.last_name or ''}".strip() or u.email for u in _users(db, choosers)}
    out = []
    for screen in screens:
        role = roles.get(screen.role_id)
        out.append(
            {
                "id": screen.id,
                "name": screen.name,
                "status": status_of(screen, screen.configured_by in active, now),
                "is_enabled": screen.is_enabled,
                "role": {"id": role.id, "name": role.name} if role else None,
                "page_seconds": screen.page_seconds,
                "refresh_minutes": screen.refresh_minutes,
                "dashboards": playlists.get(screen.id, []),
                "configured_by": (
                    {"id": screen.configured_by, "name": names.get(screen.configured_by, "")}
                    if screen.configured_by
                    else None
                ),
                "last_seen_at": screen.last_seen_at,
                "paired_at": screen.paired_at,
                "created_at": screen.created_at,
            }
        )
    return out


def _users(db: Session, ids: set[int]) -> list[User]:
    return list(db.scalars(select(User).where(User.id.in_(ids)))) if ids else []


def list_screens(db: Session) -> list[dict[str, Any]]:
    _need_feature(db)
    return _screens_out(db, list(db.scalars(select(TvScreen).order_by(TvScreen.name, TvScreen.id))))


def screen_out(db: Session, screen: TvScreen) -> dict[str, Any]:
    return _screens_out(db, [screen])[0]


def options(db: Session) -> dict[str, Any]:
    """What the "Add a TV" dialog offers."""
    _need_feature(db)
    default = policy.default_role(db)
    return {
        "roles": [
            {"id": r.id, "name": r.name, "is_system": r.is_system, "can_open": policy.role_can_open(r)}
            for r in policy.roles(db)
        ],
        "default_role_id": default.id if default else None,
        "page_seconds": list(PAGE_SECONDS),
        "refresh_minutes": list(REFRESH_MINUTES),
        "default_page_seconds": 30,
        "default_refresh_minutes": 5,
        "max_dashboards": policy.LIMITS["tv_dashboards"],
        "max_screens": policy.LIMITS["tv_screens"],
        "screens": db.scalar(select(func.count(TvScreen.id))) or 0,
    }


# --- The TV's own calls (3.15, 6.6) ---------------------------------------------------------------------------------


def device(db: Session, authorization: str | None) -> TvScreen:
    """The screen a device token belongs to (looked up across workspaces; the session is then scoped to it)."""
    scheme, _, token = (authorization or "").partition(" ")
    screen = None
    if scheme == AUTH_SCHEME and token.strip():
        screen = db.scalar(select(TvScreen).where(TvScreen.device_token_hash == sha256(token.strip())))
    if screen is None:
        raise ApiError(401, "tv_revoked", TV_REVOKED)
    db.info.pop("platform", None)
    db.info["organization_id"] = screen.organization_id
    if not policy.feature_on(db, FEATURE):
        raise ApiError(403, "feature_off", FEATURE_OFF)
    if plans.is_locked(db, screen.organization_id):  # phase 12: the screen stays paired and shows again later
        raise plans.locked_error(db, screen.organization_id)
    return screen


def _ready(db: Session, screen: TvScreen) -> None:
    if not _chooser_active(db, screen):
        raise ApiError(409, "tv_needs_setup", TV_NEEDS_SETUP)


def _playlist_rows(db: Session, screen: TvScreen) -> list[Dashboard]:
    return list(
        db.scalars(
            select(Dashboard)
            .join(TvScreenDashboard, TvScreenDashboard.dashboard_id == Dashboard.id)
            .where(
                TvScreenDashboard.tv_screen_id == screen.id,
                Dashboard.deleted_at.is_(None),
                Dashboard.is_archived.is_(False),
            )
            .order_by(TvScreenDashboard.sort_order)
        )
    )


def playlist(db: Session, screen: TvScreen, locale_currency: tuple[str, str]) -> dict[str, Any]:
    """The heartbeat: marks the TV seen and returns what it plays (nothing while paused)."""
    now = clock.now()
    screen.last_seen_at = now
    db.commit()
    _ready(db, screen)
    items = []
    if screen.is_enabled:
        for row in _playlist_rows(db, screen):
            document, version = dashboards.public_document(db, row)
            specs = dashboards.tile_specs(db, document)
            items.append(
                {
                    "id": row.id,
                    "dashboard": dashboards.view_info(document, version),
                    "tiles": [dashboards.tile_out(s) for s in specs],
                    "filters": dashboards.filters_out(document, specs, dashboards.Columns(db)),
                }
            )
    locale, currency = locale_currency
    return {
        "screen": {
            "name": screen.name,
            "is_enabled": screen.is_enabled,
            "page_seconds": screen.page_seconds,
            "refresh_minutes": screen.refresh_minutes,
        },
        "locale": locale,
        "currency": currency,
        "dashboards": items,
        "server_time": now,
    }


def dashboard_for(db: Session, screen: TvScreen, dashboard_id: int) -> Dashboard:
    """A dashboard on this TV's playlist, for its data call."""
    _ready(db, screen)
    if not screen.is_enabled:
        raise ApiError(409, "tv_paused", TV_PAUSED)
    row = next((r for r in _playlist_rows(db, screen) if r.id == dashboard_id), None)
    if row is None:
        raise ApiError(404, "not_on_tv", NOT_ON_TV)
    return row
