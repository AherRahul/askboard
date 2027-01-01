"""Workspace features, key management, appearance and the danger zone (plan 07 sections 3.20, 6.8, 6.9, 6.11).

- `GET /workspace/features` is readable by any member (the shell hides what is off); PUT needs the
  organization settings manage right.
- `/workspace/keys` needs the key management rights; Rotate Now answers 202 and runs in Celery.
- `GET /workspace/appearance` is readable by any member: every member's app paints with the workspace's theme,
  accent and density, and most members can't read `/workspace/settings`. The values are changed through
  `PUT /workspace/settings` (theme, accent, density, footer) and `PUT /workspace/appearance/logo` (the logo,
  which lives in the phase 00 workspace preferences).
- `/workspace/suspend` and `/workspace/delete` need the membership's danger flags (not catalogue rights).
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require, workspace_auth
from app.core import audit, clock
from app.core.envelope import ERROR_RESPONSES, Envelope, ok, validation_error
from app.governance import danger, features, keys
from app.governance.schemas import (
    DangerIn,
    DangerOut,
    DangerRightsOut,
    FeaturesIn,
    FeaturesOut,
    KeysIn,
    KeysOut,
    RotationOut,
)
from app.models import WorkspacePreferences
from app.schemas import Model
from app.services import sessions
from app.services import workspace as ws

router = APIRouter(tags=["workspace admin"], responses=ERROR_RESPONSES)

SETTINGS_MANAGE = "organization.manage"
KEYS_READ = "key_management.read"
KEYS_MANAGE = "key_management.manage"


# --- Features (3.19, 4.14) -----------------------------------------------------------------------------------------


@router.get("/workspace/features", name="workspace_features", response_model=Envelope[FeaturesOut])
def workspace_features(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(features.features_out(db, auth.org_id))


@router.put("/workspace/features", name="workspace_features_save", response_model=Envelope[FeaturesOut])
def workspace_features_save(
    body: FeaturesIn, auth: Auth = Depends(require(SETTINGS_MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """`{"switches": {"sqllab.query_history": false, "python_lab": false}}`: a module's place sets all its parts.
    The page then calls `POST /auth/refresh` so the shell picks up the new rights at once."""
    features.save(db, auth.org_id, auth.user.id, body.switches or {})
    db.commit()
    return ok(features.features_out(db, auth.org_id))


# --- Key management (3.16, 4.17) -----------------------------------------------------------------------------------


@router.get("/workspace/keys", name="workspace_keys", response_model=Envelope[KeysOut])
def workspace_keys(auth: Auth = Depends(require(KEYS_READ)), db: Session = Depends(get_db)) -> JSONResponse:
    reply = keys.keys_out(db, auth.org_id)
    db.commit()  # the key row is made on first use
    return ok(reply)


@router.put("/workspace/keys", name="workspace_keys_save", response_model=Envelope[KeysOut])
def workspace_keys_save(
    body: KeysIn, auth: Auth = Depends(require(KEYS_MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    keys.update(db, auth.org_id, auth.user.id, body)
    db.commit()
    return ok(keys.keys_out(db, auth.org_id))


@router.post(
    "/workspace/keys/rotate", name="workspace_keys_rotate", response_model=Envelope[RotationOut], status_code=202
)
def workspace_keys_rotate(auth: Auth = Depends(require(KEYS_MANAGE)), db: Session = Depends(get_db)) -> JSONResponse:
    """Starts the rotation; the page polls `GET /workspace/keys` every 2 s until `rotation_state` is idle."""
    job_id = keys.start_rotation(db, auth.org_id, auth.user.id)
    db.commit()
    keys.dispatch(auth.org_id, auth.user.id)
    return ok(RotationOut(job_id=job_id, state="running"), status_code=202)


# --- Appearance (3.20, 4.15) ---------------------------------------------------------------------------------------

LOGO_PROBLEM = "Use an https:// address of an image."
LOGO_MAX = 500
IMAGE_SUFFIXES = (".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".ico")


class AppearanceOut(Model):
    """The look every member's app paints with (the keys' choices are in app/governance/settings.py)."""

    theme: str
    accent: str
    density: str
    report_footer_text: str
    brand_logo_url: str


class LogoIn(BaseModel):
    brand_logo_url: Any = None


def logo_problem(value: Any) -> str | None:
    """None for an empty value or an https:// address whose path ends in an image file (3.20)."""
    if not isinstance(value, str):
        return LOGO_PROBLEM
    if not value:
        return None
    if len(value) > LOGO_MAX:
        return f"Use {LOGO_MAX} characters at most."
    parts = urlsplit(value)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or any(c.isspace() for c in value)
        or not parts.path.lower().endswith(IMAGE_SUFFIXES)
    ):
        return LOGO_PROBLEM
    return None


def _appearance(db: Session, organization_id: int) -> AppearanceOut:
    preferences = db.get(WorkspacePreferences, organization_id)
    return AppearanceOut(
        theme=ws.get_value(db, organization_id, "ui_theme"),
        accent=ws.get_value(db, organization_id, "ui_accent"),
        density=ws.get_value(db, organization_id, "ui_density"),
        report_footer_text=ws.get_value(db, organization_id, "report_footer_text"),
        brand_logo_url=preferences.brand_logo_url if preferences is not None else "",
    )


@router.get("/workspace/appearance", name="workspace_appearance", response_model=Envelope[AppearanceOut])
def workspace_appearance(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    """Any member: the shell applies these as theme tokens on every page load."""
    return ok(_appearance(db, auth.org_id))


@router.put("/workspace/appearance/logo", name="workspace_logo_save", response_model=Envelope[AppearanceOut])
def workspace_logo_save(
    body: LogoIn, auth: Auth = Depends(require(SETTINGS_MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """`{"brand_logo_url": "https://example.com/logo.svg"}`; an empty string brings our own logo back."""
    value = body.brand_logo_url.strip() if isinstance(body.brand_logo_url, str) else body.brand_logo_url
    problem = logo_problem(value)
    if problem:
        raise validation_error({"brand_logo_url": problem})
    row = db.get(WorkspacePreferences, auth.org_id)
    if row is None:  # made at sign-up; this only covers workspaces made by hand
        row = WorkspacePreferences(organization_id=auth.org_id)
        db.add(row)
        db.flush()
    if row.brand_logo_url != value:
        audit.write(
            db, organization_id=auth.org_id, action="update", entity_type="workspace_preferences",
            entity_id=auth.org_id, before={"brand_logo_url": row.brand_logo_url}, after={"brand_logo_url": value},
        )  # fmt: skip
        row.brand_logo_url = value
        row.updated_by = auth.user.id
        row.updated_at = clock.now()
    db.commit()
    return ok(_appearance(db, auth.org_id))


# --- Danger zone (3.21, 4.16) --------------------------------------------------------------------------------------


@router.get("/workspace/danger", name="workspace_danger", response_model=Envelope[DangerRightsOut])
def workspace_danger(auth: Auth = Depends(workspace_auth)) -> JSONResponse:
    """Whether this member may suspend or delete (the buttons are disabled otherwise)."""
    return ok(danger.rights(auth))


@router.post("/workspace/suspend", name="workspace_suspend", response_model=Envelope[DangerOut])
def workspace_suspend(
    body: DangerIn, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """Signs everyone out, this person included; only support can reactivate the workspace."""
    danger.suspend(db, auth, body)
    db.commit()
    response = ok(DangerOut(status="suspended"))
    sessions.clear_cookies(response)
    return response


@router.post("/workspace/delete", name="workspace_delete", response_model=Envelope[DangerOut], status_code=202)
def workspace_delete(
    body: DangerIn, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """Marks the workspace `deleting`, signs everyone out and leaves the deleting to a background job."""
    record = danger.request_delete(db, auth, body)
    db.commit()
    danger.dispatch(record.id)
    response = ok(DangerOut(status="deleting"), status_code=202)
    sessions.clear_cookies(response)
    return response
