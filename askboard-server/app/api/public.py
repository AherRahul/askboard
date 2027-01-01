"""Public endpoints every page calls before anyone signs in, and the website's (plan 12 sections 6.5 and 6.6)."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, platform_db
from app.core.envelope import Envelope, ok
from app.core.redis import get_redis
from app.models import Plan, PlatformStatus
from app.plans import newsletter, registry
from app.plans import service as plans
from app.schemas import MaintenanceOut, PublicStatusOut

router = APIRouter(tags=["public"])

PLANS_CACHE_KEY = "public:plans"
PLANS_CACHE_SECONDS = 300  # 5 minutes (6.5)


@router.get("/public/status", name="public_status", response_model=Envelope[PublicStatusOut])
def public_status(db: Session = Depends(platform_db)) -> JSONResponse:
    """The platform maintenance switch (plan 3.23: an amber banner when it is on)."""
    row = db.get(PlatformStatus, 1)
    return ok(
        PublicStatusOut(
            maintenance=MaintenanceOut(
                enabled=bool(row and row.maintenance_enabled),
                message=row.maintenance_message if row else None,
                until=row.maintenance_until if row else None,
            )
        )
    )


# --- The plans (6.5) -------------------------------------------------------------------------------------------------


class PublicPlanLimitOut(BaseModel):
    key: str
    name: str
    max: int | None
    kind: str
    unit: str | None
    group: str | None


class PublicPlanFeatureOut(BaseModel):
    key: str
    label: str
    group: str
    enabled: bool


class PublicPlanOut(BaseModel):
    key: str
    name: str
    is_trial: bool
    trial_days: int | None
    grace_days: int
    limits: list[PublicPlanLimitOut]
    features: list[PublicPlanFeatureOut]


class PublicPlansOut(BaseModel):
    plans: list[PublicPlanOut]


def plans_out(db: Session) -> PublicPlansOut:
    """The public plans in their order. Only the trial lists its limits and features (from the same tables the
    workspaces read); a paid plan's are agreed per workspace, so its lists are empty."""
    out = []
    for plan in db.scalars(select(Plan).where(Plan.is_public.is_(True)).order_by(Plan.sort_order, Plan.key)):
        limits: list[PublicPlanLimitOut] = []
        features: list[PublicPlanFeatureOut] = []
        if plan.is_trial:
            maxima = plans.plan_limit_defaults(db, plan.key)
            limits = [
                PublicPlanLimitOut(
                    key=spec.key, name=spec.name, max=maxima[spec.key], kind=spec.kind, unit=spec.unit, group=spec.group
                )
                for spec in registry.LIMITS
            ]
            switches = plans.plan_feature_defaults(db, plan.key)
            features = [
                PublicPlanFeatureOut(key=spec.key, label=spec.label, group=spec.group, enabled=switches[spec.key])
                for spec in registry.PLAN_FEATURES
            ]
        out.append(
            PublicPlanOut(
                key=plan.key,
                name=plan.name,
                is_trial=plan.is_trial,
                trial_days=plan.trial_days,
                grace_days=plan.grace_days,
                limits=limits,
                features=features,
            )
        )
    return PublicPlansOut(plans=out)


@router.get("/public/plans", name="public_plans", response_model=Envelope[PublicPlansOut])
def public_plans(db: Session = Depends(platform_db)) -> JSONResponse:
    """For the pricing page and the docs; no sign-in. Kept 5 minutes in Redis and in the browser."""
    redis = get_redis()
    cached = redis.get(PLANS_CACHE_KEY)
    if cached:
        data = json.loads(cached)
    else:
        data = plans_out(db).model_dump()
        redis.setex(PLANS_CACHE_KEY, PLANS_CACHE_SECONDS, json.dumps(data))
    response = ok(data)
    response.headers["Cache-Control"] = f"public, max-age={PLANS_CACHE_SECONDS}"
    return response


# --- Newsletter (4.14, 6.6) ------------------------------------------------------------------------------------------


class NewsletterSignupIn(BaseModel):
    email: str | None = None
    source: str | None = None


class NewsletterTokenIn(BaseModel):
    token: str | None = None


class NewsletterStatusOut(BaseModel):
    status: str


@router.post(
    "/public/newsletter", name="public_newsletter", response_model=Envelope[NewsletterStatusOut], status_code=202
)
def public_newsletter(body: NewsletterSignupIn, request: Request, db: Session = Depends(platform_db)) -> JSONResponse:
    """Sign up for product updates: a confirmation email goes out. The reply is `pending` for every address, also
    one already on the list. 400 `validation_error`, 429 `rate_limited` (5 per IP address per hour)."""
    newsletter.subscribe(db, body.email, body.source, client_ip(request))
    return ok({"status": "pending"}, status_code=202)


@router.post(
    "/public/newsletter/confirm", name="public_newsletter_confirm", response_model=Envelope[NewsletterStatusOut]
)
def public_newsletter_confirm(body: NewsletterTokenIn, db: Session = Depends(platform_db)) -> JSONResponse:
    """The site's /newsletter/confirm#token=... page calls this. 400 `invalid_token`."""
    newsletter.confirm(db, body.token)
    return ok({"status": "confirmed"})


@router.post(
    "/public/newsletter/unsubscribe",
    name="public_newsletter_unsubscribe",
    response_model=Envelope[NewsletterStatusOut],
)
def public_newsletter_unsubscribe(body: NewsletterTokenIn, db: Session = Depends(platform_db)) -> JSONResponse:
    """The site's /newsletter/unsubscribe#token=... page calls this. 400 `invalid_token`."""
    newsletter.unsubscribe(db, body.token)
    return ok({"status": "unsubscribed"})
