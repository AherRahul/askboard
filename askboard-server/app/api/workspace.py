"""The current workspace: preferences, settings, Home numbers, announcements, plan card (plan 6.2)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require, workspace_auth
from app.core import audit, clock
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, forbidden, ok
from app.core.validation import FieldErrors
from app.data import regional
from app.data.currencies import ORDERED
from app.governance.security_settings import setting_problem
from app.integrations.settings import value_problem as integration_problem
from app.models import Announcement, WorkspacePreferences
from app.plans import service as plans
from app.schemas import (
    AnnouncementOut,
    CurrencyOption,
    LocaleOption,
    NumberedOption,
    PlanOut,
    PreferenceOptionsOut,
    PreferencesIn,
    PreferencesOut,
    SettingIn,
    SettingOut,
    StatsOut,
)
from app.services import workspace as ws

router = APIRouter(prefix="/workspace", tags=["workspace"], responses=ERROR_RESPONSES)

# Integration settings a plan feature covers (phase 12, 4.5): saving them needs the feature in the plan. What is
# stored already stays, and works again when the plan has the feature.
SETTING_PLAN_FEATURES = {"smtp": "integration.smtp", "slack": "integration.slack", "whatsapp": "integration.whatsapp"}

NOT_A_CHOICE = "Choose one of the listed values."


def _preferences(db: Session, organization_id: int) -> WorkspacePreferences:
    row = db.get(WorkspacePreferences, organization_id)
    if row is None:  # created at sign-up; this only covers workspaces made by hand
        row = WorkspacePreferences(organization_id=organization_id)
        db.add(row)
        db.flush()
    return row


@router.get("/preferences", name="workspace_preferences_get", response_model=Envelope[PreferencesOut])
def preferences_get(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(PreferencesOut.model_validate(_preferences(db, auth.org_id)))


@router.put("/preferences", name="workspace_preferences_update", response_model=Envelope[PreferencesOut])
def preferences_update(
    body: PreferencesIn, auth: Auth = Depends(require("organization.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    """Any subset of the fields; replies with the whole object (plan 6.2)."""
    sent = body.model_fields_set
    errors = FieldErrors()
    checks = {
        "timezone": lambda v: isinstance(v, str) and v in regional.timezones(),
        "week_start": lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 6,
        "fiscal_start": lambda v: isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 12,
        "currency": lambda v: isinstance(v, str) and v in regional.CURRENCY_CODES,
        "locale": lambda v: isinstance(v, str) and v in regional.LOCALE_CODES,
        "default_dataset_mode": lambda v: v in regional.DATASET_MODES,
    }
    for field, check in checks.items():
        if field in sent and not check(getattr(body, field)):
            errors.add(field, NOT_A_CHOICE)
    errors.raise_if_any()
    row = _preferences(db, auth.org_id)
    for field in checks:
        if field in sent:
            setattr(row, field, getattr(body, field))
    row.updated_by = auth.user.id
    row.updated_at = clock.now()
    db.commit()
    return ok(PreferencesOut.model_validate(row))


@router.get("/preferences/options", name="workspace_preference_options", response_model=Envelope[PreferenceOptionsOut])
def preference_options(auth: Auth = Depends(workspace_auth)) -> JSONResponse:
    """The choices for the General & regional selects."""
    return ok(
        PreferenceOptionsOut(
            timezones=list(regional.timezones()),
            currencies=[
                CurrencyOption(code=c, symbol=s, name=n, label=regional.currency_label(c, s, n), minor_units=m)
                for c, s, n, m in ORDERED
            ],
            locales=[LocaleOption(code=c, name=n) for c, n in regional.LOCALES],
            fiscal_months=[NumberedOption(value=i + 1, label=m) for i, m in enumerate(regional.MONTHS)],
            week_days=[NumberedOption(value=i, label=d) for i, d in enumerate(regional.WEEK_DAYS)],
        )
    )


@router.get("/settings", name="workspace_settings_get", response_model=Envelope[list[SettingOut]])
def settings_get(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    """Keys with a `read_permission` (the Integrations keys, the AI key override) only for members who have it."""
    return ok(ws.settings_out(db, auth.can))


@router.put("/settings", name="workspace_settings_update", response_model=Envelope[list[SettingOut]])
def settings_update(
    body: list[SettingIn], auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """[{key, value}] for registered keys; each key names the permission needed to change it, and its type
    and range (phase 07 5.12). One audit entry holds the old and new values (secrets masked)."""
    for item in body:
        if item.key not in ws.SETTINGS:
            raise ApiError(400, "unknown_setting", f"{item.key} isn't a setting.")
    if any(not auth.can(ws.SETTINGS[item.key].write_permission) for item in body):
        raise forbidden()
    for item in body:
        feature = SETTING_PLAN_FEATURES.get(item.key.split(".", 1)[0])
        if feature is not None:
            plans.check_feature(db, auth.org_id, feature)
    errors = FieldErrors()
    for item in body:
        # Keys with their own endpoint (two_step_required: PUT /workspace/two-step-policy checks more).
        if ws.SETTINGS[item.key].extra.get("own_endpoint"):
            errors.add(item.key, "Change this with Require two-step sign-in (PUT /workspace/two-step-policy).")
            continue
        message = (
            ws.check_value(ws.SETTINGS[item.key], item.value)
            or setting_problem(item.key, item.value)
            or integration_problem(item.key, item.value)
        )
        if message:
            errors.add(item.key, message)
    errors.raise_if_any()
    before: dict[str, object] = {}
    after: dict[str, object] = {}
    for item in body:
        spec = ws.SETTINGS[item.key]
        old = ws.get_value(db, auth.org_id, item.key) if not spec.is_secret else audit.MASK
        new = ws.parse_value(spec, item.value) if not spec.is_secret else audit.MASK
        if old != new or spec.is_secret:
            before[item.key], after[item.key] = old, new
        ws.put_setting(db, auth.org_id, auth.user.id, item.key, item.value)
    if after:
        audit.write(
            db, organization_id=auth.org_id, action="update", entity_type="workspace_settings",
            entity_id=auth.org_id, before=before, after=after,
        )  # fmt: skip
    db.commit()
    return ok(ws.settings_out(db, auth.can))


@router.get("/stats", name="workspace_stats", response_model=Envelope[StatsOut])
def stats(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    """Home: counts and 30 days of query activity (plan 4.12). Cached 60 s per workspace."""
    return ok(ws.cached_stats(db, auth.org_id))


@router.get("/announcements", name="workspace_announcements", response_model=Envelope[list[AnnouncementOut]])
def announcements(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    now = clock.now()
    rows = db.scalars(
        select(Announcement)
        .where(
            or_(Announcement.organization_id == auth.org_id, Announcement.organization_id.is_(None)),
            Announcement.starts_at <= now,
            or_(Announcement.ends_at.is_(None), Announcement.ends_at > now),
        )
        .order_by(Announcement.starts_at.desc())
    )
    return ok([AnnouncementOut.model_validate(r) for r in rows])


@router.get("/plan", name="workspace_plan", response_model=Envelope[PlanOut])
def plan(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    assert auth.organization is not None
    return ok(plans.plan_out(db, auth.organization))
