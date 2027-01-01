"""Signed-in devices: the sessions a person can review and end (plan 07 sections 4.12 and 6.10).

One row per sign-in. A sign-in is a session family: the root-host session and the workspace sessions its
handoffs made share a `family_id`, live in the same browser, and end together, so the list shows the family
(its newest browser and address, when it was last active, which workspaces it reached) and "Sign out" ends
all of it. Revoking sets `revoke_reason 'logout'`, as signing out does.

Phase 00 already signs out every other device at each new sign-in, so the list is usually short; it still
shows a sign-in left open elsewhere until it expires, and the sessions of every host.
"""

from __future__ import annotations

import re
import uuid
from collections import defaultdict

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import Auth, current_auth, get_db
from app.core import audit, clock
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, not_found, ok
from app.governance.two_step_schemas import SignedInDeviceOut
from app.models import Organization, UserSession

router = APIRouter(tags=["me"], responses=ERROR_RESPONSES)

THIS_DEVICE = "This is the device you're using. Sign out from the account menu instead."

# (pattern, name), most specific first: Edge and Opera say "Chrome" too, Chrome says "Safari".
BROWSERS = [
    (r"Edg(e|A|iOS)?/", "Edge"),
    (r"OPR/|Opera", "Opera"),
    (r"Firefox/|FxiOS/", "Firefox"),
    (r"Chrome/|CriOS/|Chromium/", "Chrome"),
    (r"Safari/", "Safari"),
]
SYSTEMS = [
    (r"iPhone|iPad|iPod", "iOS"),
    (r"Android", "Android"),
    (r"CrOS", "ChromeOS"),
    (r"Windows", "Windows"),
    (r"Mac OS X|Macintosh", "macOS"),
    (r"Linux", "Linux"),
]


def device_name(user_agent: str | None) -> str:
    """ "Chrome on Windows" from a user agent; "Unknown device" when it says nothing we know."""
    agent = user_agent or ""
    browser = next((name for pattern, name in BROWSERS if re.search(pattern, agent)), None)
    system = next((name for pattern, name in SYSTEMS if re.search(pattern, agent)), None)
    if browser and system:
        return f"{browser} on {system}"
    return browser or system or "Unknown device"


def _live_sessions(db: Session, user_id: int) -> list[UserSession]:
    now = clock.now()
    return list(
        db.scalars(
            select(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
                UserSession.idle_expires_at > now,
                UserSession.absolute_expires_at > now,
            )
            .order_by(UserSession.last_seen_at.desc())
        )
    )


def _families(db: Session, auth: Auth) -> dict[uuid.UUID, list[UserSession]]:
    grouped: dict[uuid.UUID, list[UserSession]] = defaultdict(list)
    for row in _live_sessions(db, auth.user.id):
        grouped[row.family_id].append(row)
    return grouped


def _revoke_families(db: Session, auth: Auth, families: dict[uuid.UUID, list[UserSession]]) -> None:
    """End these sign-ins on every host, with one audit entry per workspace each had reached."""
    if not families:
        return
    db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == auth.user.id,
            UserSession.family_id.in_(list(families)),
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=clock.now(), revoke_reason="logout")
    )
    for family_id, rows in families.items():
        for organization_id in {r.organization_id for r in rows if r.organization_id is not None}:
            audit.write(
                db, organization_id=organization_id, action="logout", entity_type="session",
                entity_id=str(family_id), after={"device": device_name(rows[0].user_agent), "by": "signed_in_devices"},
            )  # fmt: skip


@router.get("/me/sessions", name="me_sessions_list", response_model=Envelope[list[SignedInDeviceOut]])
def me_sessions(auth: Auth = Depends(current_auth), db: Session = Depends(get_db)) -> JSONResponse:
    """This device first, then the most recently active."""
    families = _families(db, auth)
    org_ids = {r.organization_id for rows in families.values() for r in rows if r.organization_id is not None}
    names: dict[int, str] = {}
    if org_ids:
        for org_id, name in db.execute(select(Organization.id, Organization.name).where(Organization.id.in_(org_ids))):
            names[org_id] = name
    out: list[SignedInDeviceOut] = []
    for family_id, rows in families.items():
        newest = rows[0]  # ordered by last activity
        workspaces = sorted({names[r.organization_id] for r in rows if r.organization_id in names})
        out.append(
            SignedInDeviceOut(
                id=str(family_id),
                device=device_name(newest.user_agent),
                ip=str(newest.ip) if newest.ip else None,
                last_seen_at=max(r.last_seen_at for r in rows),
                signed_in_at=min(r.created_at for r in rows),
                current=family_id == auth.session.family_id,
                workspaces=workspaces,
            )
        )
    out.sort(key=lambda d: (not d.current, -d.last_seen_at.timestamp()))
    return ok(out)


@router.delete("/me/sessions/{session_id}", name="me_session_revoke", response_model=Envelope[dict[str, int]])
def me_session_revoke(
    session_id: str, auth: Auth = Depends(current_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """Sign one other device out (the id is the sign-in's id from the list)."""
    try:
        family_id = uuid.UUID(session_id)
    except ValueError:
        raise not_found() from None
    if family_id == auth.session.family_id:
        raise ApiError(400, "current_session", THIS_DEVICE)
    families = _families(db, auth)
    if family_id not in families:
        raise not_found()
    _revoke_families(db, auth, {family_id: families[family_id]})
    db.commit()
    return ok({"revoked": 1})


@router.post("/me/sessions/revoke-others", name="me_sessions_revoke_others", response_model=Envelope[dict[str, int]])
def me_sessions_revoke_others(auth: Auth = Depends(current_auth), db: Session = Depends(get_db)) -> JSONResponse:
    """ "Sign out everywhere else": every sign-in but this one."""
    others = {k: v for k, v in _families(db, auth).items() if k != auth.session.family_id}
    _revoke_families(db, auth, others)
    db.commit()
    return ok({"revoked": len(others)})
