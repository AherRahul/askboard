"""Staff-only endpoints for plans and addresses (plan 12 sections 4.9 and 6.7).

The same operations as `python -m app.cli plans ...`, for a staff console later (no staff UI in this phase). Only a
signed-in user with `is_platform_staff` on the root app host may call them; everyone else, and every workspace
host, gets 404 so the endpoints can't be discovered. Changes go through `app.plans.operator`, so each writes a
subscription event and an audit entry in the workspace's log ("Askboard support"). Every change replies
with the subscription detail of `GET /platform/organizations/{id}/subscription`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import Auth, current_auth, get_db, host_info
from app.config import get_settings
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, ok
from app.core.hosts import HostInfo
from app.models import Organization
from app.plans import operator, registry
from app.plans import service as plans
from app.schemas import UtcDatetime

router = APIRouter(prefix="/platform", tags=["platform"], responses=ERROR_RESPONSES)

NOT_FOUND = "Not found."


def _hidden() -> ApiError:
    return ApiError(404, "not_found", NOT_FOUND)


def staff_auth(request: Request, db: Session = Depends(get_db), host: HostInfo = Depends(host_info)) -> Auth:
    """Root app host, signed in, platform staff; anything else is a 404 (not 401 or 403)."""
    if host.kind != "root":
        raise _hidden()
    try:
        auth = current_auth(request, db, host)
    except ApiError:
        raise _hidden() from None
    if not auth.user.is_platform_staff:
        raise _hidden()
    # Staff work across workspaces: the session is not scoped to the staff member's own one.
    db.info.pop("organization_id", None)
    db.info["platform"] = True
    return auth


# --- Shapes ----------------------------------------------------------------------------------------------------------


class StaffOrganizationOut(BaseModel):
    id: int
    name: str
    slug: str
    url: str
    status: str
    is_suspended: bool
    created_at: UtcDatetime


class StaffLimitOut(BaseModel):
    key: str
    name: str
    kind: str
    max: int | None
    override: bool


class StaffFeatureOut(BaseModel):
    key: str
    label: str
    enabled: bool
    override: bool


class StaffEventOut(BaseModel):
    id: int
    kind: str
    from_status: str | None
    to_status: str | None
    data: dict[str, Any]
    actor_user_id: int | None
    created_at: UtcDatetime


class StaffSubscriptionOut(BaseModel):
    organization: StaffOrganizationOut
    plan_key: str
    status: str
    trial_started_at: UtcDatetime | None
    trial_ends_at: UtcDatetime | None
    current_period_start: UtcDatetime | None
    current_period_end: UtcDatetime | None
    billing_period: str | None
    grace_ends_at: UtcDatetime | None
    locked_at: UtcDatetime | None
    cancel_scheduled: bool
    pending_plan_key: str | None
    pending_effective_at: UtcDatetime | None
    members_included: int | None
    extra_members: int
    support_email: str | None
    support_url: str | None
    limits: list[StaffLimitOut]
    features: list[StaffFeatureOut]
    events: list[StaffEventOut]


class StaffAssignIn(BaseModel):
    plan_key: str
    billing_period: str | None = "monthly"
    members_included: int | None = None
    extra_members: int = 0
    starts: str = "now"


class StaffExtendTrialIn(BaseModel):
    days: int


class StaffCancelIn(BaseModel):
    at: str = "period_end"


class StaffLimitIn(BaseModel):
    max: int | None = Field(default=None)


class StaffFeatureIn(BaseModel):
    enabled: bool


class StaffSupportIn(BaseModel):
    email: str | None = None
    url: str | None = None


class StaffAddressIn(BaseModel):
    slug: str


# --- Helpers ---------------------------------------------------------------------------------------------------------


def _organization_out(db: Session, organization: Organization, status: str | None = None) -> StaffOrganizationOut:
    if status is None:
        status = plans.status_of(db, organization.id)
    return StaffOrganizationOut(
        id=organization.id,
        name=organization.name,
        slug=organization.slug,
        url=get_settings().workspace_url(organization.slug),
        status=status,
        is_suspended=organization.is_suspended,
        created_at=organization.created_at,
    )


def subscription_out(db: Session, organization: Organization) -> StaffSubscriptionOut:
    found = operator.detail(db, organization)
    sub = found.subscription
    return StaffSubscriptionOut(
        organization=_organization_out(db, organization, found.computed.status),
        plan_key=sub.plan_key,
        status=found.computed.status,
        trial_started_at=sub.trial_started_at,
        trial_ends_at=sub.trial_ends_at,
        current_period_start=sub.current_period_start,
        current_period_end=sub.current_period_end,
        billing_period=sub.billing_period,
        grace_ends_at=found.computed.grace_ends_at,
        locked_at=found.computed.locked_at,
        cancel_scheduled=sub.cancel_scheduled,
        pending_plan_key=sub.pending_plan_key,
        pending_effective_at=sub.pending_effective_at,
        members_included=sub.members_included,
        extra_members=sub.extra_members or 0,
        support_email=sub.support_email,
        support_url=sub.support_url,
        limits=[
            StaffLimitOut(
                key=spec.key,
                name=spec.name,
                kind=spec.kind,
                max=found.limits[spec.key],
                override=spec.key in found.limit_overrides,
            )
            for spec in registry.LIMITS
        ],
        features=[
            StaffFeatureOut(
                key=spec.key,
                label=spec.label,
                enabled=found.features[spec.key],
                override=spec.key in found.feature_overrides,
            )
            for spec in registry.PLAN_FEATURES
        ],
        events=[
            StaffEventOut(
                id=e.id,
                kind=e.kind,
                from_status=e.from_status,
                to_status=e.to_status,
                data=dict(e.data),
                actor_user_id=e.actor_user_id,
                created_at=e.created_at,
            )
            for e in found.events
        ],
    )


def _organization(db: Session, organization_id: int) -> Organization:
    found = db.get(Organization, organization_id)
    if found is None:
        raise ApiError(404, "workspace_not_found", "No workspace with that id.")
    return found


def _change(db: Session, auth: Auth, organization_id: int, make: Callable[[Organization, int], Any]) -> JSONResponse:
    """Run one operator change, commit, and reply with the subscription; a refusal becomes the error envelope."""
    organization = _organization(db, organization_id)
    try:
        make(organization, auth.user.id)
    except operator.PlanError as error:
        db.rollback()
        details = {"fields": {error.field: error.message}} if error.field else None
        raise ApiError(error.status, error.code, error.message, details) from None
    db.commit()
    return ok(subscription_out(db, organization))


# --- Routes ----------------------------------------------------------------------------------------------------------


@router.get("/organizations", name="platform_organizations", response_model=Envelope[list[StaffOrganizationOut]])
def platform_organizations(
    q: str | None = Query(None, max_length=120), _: Auth = Depends(staff_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """Workspaces by name or address, newest first (at most 50)."""
    return ok([_organization_out(db, org) for org in operator.search(db, q)])


@router.get(
    "/organizations/{organization_id}/subscription",
    name="platform_subscription",
    response_model=Envelope[StaffSubscriptionOut],
)
def platform_subscription(
    organization_id: int, _: Auth = Depends(staff_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """The full subscription, overrides and the last 50 events."""
    return ok(subscription_out(db, _organization(db, organization_id)))


@router.post(
    "/organizations/{organization_id}/subscription/assign",
    name="platform_subscription_assign",
    response_model=Envelope[StaffSubscriptionOut],
)
def platform_subscription_assign(
    organization_id: int, body: StaffAssignIn, auth: Auth = Depends(staff_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    return _change(
        db,
        auth,
        organization_id,
        lambda org, actor: operator.assign(
            db,
            org,
            body.plan_key,
            billing_period=body.billing_period,
            members_included=body.members_included,
            extra_members=body.extra_members,
            starts=body.starts,
            actor_user_id=actor,
        ),
    )


@router.post(
    "/organizations/{organization_id}/subscription/extend-trial",
    name="platform_subscription_extend_trial",
    response_model=Envelope[StaffSubscriptionOut],
)
def platform_subscription_extend_trial(
    organization_id: int, body: StaffExtendTrialIn, auth: Auth = Depends(staff_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    return _change(
        db, auth, organization_id, lambda org, actor: operator.extend_trial(db, org, body.days, actor_user_id=actor)
    )


@router.post(
    "/organizations/{organization_id}/subscription/renew",
    name="platform_subscription_renew",
    response_model=Envelope[StaffSubscriptionOut],
)
def platform_subscription_renew(
    organization_id: int, auth: Auth = Depends(staff_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    return _change(db, auth, organization_id, lambda org, actor: operator.renew(db, org, actor_user_id=actor))


@router.post(
    "/organizations/{organization_id}/subscription/cancel",
    name="platform_subscription_cancel",
    response_model=Envelope[StaffSubscriptionOut],
)
def platform_subscription_cancel(
    organization_id: int, body: StaffCancelIn, auth: Auth = Depends(staff_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    return _change(
        db, auth, organization_id, lambda org, actor: operator.cancel(db, org, at=body.at, actor_user_id=actor)
    )


@router.put(
    "/organizations/{organization_id}/limits/{key}",
    name="platform_limit_set",
    response_model=Envelope[StaffSubscriptionOut],
)
def platform_limit_set(
    organization_id: int,
    key: str,
    body: StaffLimitIn,
    auth: Auth = Depends(staff_auth),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """`{"max": 10}`, or `{"max": null}` for no limit."""
    return _change(
        db, auth, organization_id, lambda org, actor: operator.set_limit(db, org, key, body.max, actor_user_id=actor)
    )


@router.delete(
    "/organizations/{organization_id}/limits/{key}",
    name="platform_limit_clear",
    response_model=Envelope[StaffSubscriptionOut],
)
def platform_limit_clear(
    organization_id: int, key: str, auth: Auth = Depends(staff_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    return _change(
        db, auth, organization_id, lambda org, actor: operator.clear_limit(db, org, key, actor_user_id=actor)
    )


@router.put(
    "/organizations/{organization_id}/features/{key}",
    name="platform_feature_set",
    response_model=Envelope[StaffSubscriptionOut],
)
def platform_feature_set(
    organization_id: int,
    key: str,
    body: StaffFeatureIn,
    auth: Auth = Depends(staff_auth),
    db: Session = Depends(get_db),
) -> JSONResponse:
    return _change(
        db,
        auth,
        organization_id,
        lambda org, actor: operator.set_feature(db, org, key, body.enabled, actor_user_id=actor),
    )


@router.delete(
    "/organizations/{organization_id}/features/{key}",
    name="platform_feature_clear",
    response_model=Envelope[StaffSubscriptionOut],
)
def platform_feature_clear(
    organization_id: int, key: str, auth: Auth = Depends(staff_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    return _change(
        db, auth, organization_id, lambda org, actor: operator.clear_feature(db, org, key, actor_user_id=actor)
    )


@router.put(
    "/organizations/{organization_id}/support",
    name="platform_support_set",
    response_model=Envelope[StaffSubscriptionOut],
)
def platform_support_set(
    organization_id: int, body: StaffSupportIn, auth: Auth = Depends(staff_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    return _change(
        db,
        auth,
        organization_id,
        lambda org, actor: operator.set_support(db, org, body.email, body.url, actor_user_id=actor),
    )


@router.post(
    "/organizations/{organization_id}/address",
    name="platform_address_change",
    response_model=Envelope[StaffSubscriptionOut],
)
def platform_address_change(
    organization_id: int, body: StaffAddressIn, auth: Auth = Depends(staff_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """A new address for the workspace; every session of it ends. Errors `slug_taken`, `slug_reserved`,
    `validation_error`."""
    return _change(
        db, auth, organization_id, lambda org, actor: operator.move_address(db, org, body.slug, actor_user_id=actor)
    )
