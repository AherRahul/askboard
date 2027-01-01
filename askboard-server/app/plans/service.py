"""Plans, trial, grace and the lock (plan 12 sections 4.1 to 4.7 and 6.1 to 6.3).

The core every other phase calls:
- `check_limit(db, org_id, key, adding)` before a create, in the same transaction (403 `plan_limit_reached`).
- `require_plan_feature(key)`, a FastAPI dependency (403 `plan_feature`), and `plan_features(db, org_id)`.
- `effective_caps(db, org_id)` for the settings a cap clamps (Team chat, phase 13).
- `is_locked(db, org_id)` for the request guard and the background jobs (cached in Redis for 60 s).
- `start_trial(db, org)` when a workspace is made (sign-up and every seed command, through `create_workspace`).
- `plan_out(db, org)`: the `GET /workspace/plan` reply.

The status is worked out from the timestamps on every read (`compute`), so a late or missed background run never
leaves a workspace open or closed by mistake; `plans.advance` (the beat task) only writes it down and records the
events. Nothing here ever deletes anything: a smaller limit only refuses new additions.
"""

from __future__ import annotations

import calendar
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import event, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import clock
from app.core.envelope import ApiError
from app.core.redis import get_redis
from app.models import (
    Organization,
    OrganizationFeatureOverride,
    OrganizationLimitOverride,
    OrganizationSubscription,
    Plan,
    PlanFeatureDefault,
    PlanLimitDefault,
    SubscriptionEvent,
)
from app.plans import registry
from app.schemas import PlanLimit, PlanOut, PlanRef, PlanSupport

CACHE_SECONDS = 60
# Worded so they read right for any number and any feature name ("1 boards" and "Public board links isn't" did not).
MEMBERS_FULL = "You've reached your plan's limit for members ({max}). Upgrade to add more."
LIMIT_FULL = "You've reached your plan's limit for {noun} ({max}). Remove one, or upgrade to a bigger plan."
FEATURE_OFF = "Your plan doesn't include {label}."
LOCKED = "This workspace stays locked until a plan is chosen."
CAP_EXCEEDED = "Your plan allows at most {max} {unit}."


def cache_key(organization_id: int) -> str:
    return f"plan:{organization_id}"


def invalidate(organization_id: int, db: Session | None = None) -> None:
    """Every change to a subscription or an override calls this (5.10). With the session that makes the change, the
    entry is dropped again once it commits, so a request that read the old rows in between can't keep them cached."""
    get_redis().delete(cache_key(organization_id))
    if db is not None:
        db.info.setdefault("plans_invalidate", set()).add(organization_id)


@event.listens_for(Session, "after_commit")
def _invalidate_after_commit(session: Session) -> None:
    for organization_id in session.info.pop("plans_invalidate", ()):
        get_redis().delete(cache_key(organization_id))


@event.listens_for(Session, "after_rollback")
def _forget_invalidations(session: Session) -> None:
    session.info.pop("plans_invalidate", None)


def add_period(start: datetime, billing_period: str | None) -> datetime:
    """One billing period after `start`: a calendar month (the day kept where the month has it) or a year."""
    months = 12 if billing_period == "yearly" else 1
    month_index = start.month - 1 + months
    year, month = start.year + month_index // 12, month_index % 12 + 1
    return start.replace(year=year, month=month, day=min(start.day, calendar.monthrange(year, month)[1]))


# --- Reading the subscription ------------------------------------------------------------------------------------


def subscription_of(db: Session, organization_id: int, *, for_update: bool = False) -> OrganizationSubscription | None:
    statement = (
        select(OrganizationSubscription)
        .where(OrganizationSubscription.organization_id == organization_id)
        .execution_options(skip_org_scope=True)
    )
    if for_update:
        statement = statement.with_for_update()
    return db.scalar(statement)


def _plan(db: Session, key: str) -> Plan:
    found = db.get(Plan, key)
    if found is None:  # the migration seeds every key of registry.PLAN_DEFAULTS
        raise RuntimeError(f"plan {key!r} is missing: run the migrations")
    return found


@dataclass(frozen=True)
class Computed:
    """What the timestamps say right now (4.6)."""

    status: str  # trialing, active, grace or locked
    grace_ends_at: datetime | None
    locked_at: datetime | None


def compute(sub: OrganizationSubscription, plan: Plan, now: datetime) -> Computed:
    """The status from the timestamps alone.

    A trial plan runs to `trial_ends_at`; a paid plan to `current_period_end` (none = no end, and in development a
    paid period renews by itself unless it is cancelled, PLANS_AUTO_RENEW). After the end come `grace_days` of grace,
    then the lock.
    """
    if plan.is_trial:
        end, running = sub.trial_ends_at, "trialing"
    else:
        end, running = sub.current_period_end, "active"
        if end is not None and get_settings().plans_auto_renew and not sub.cancel_scheduled:
            end = None
    if end is None or now < end:
        return Computed(running, None, None)
    grace_ends_at = end + timedelta(days=plan.grace_days)
    if now < grace_ends_at:
        return Computed("grace", grace_ends_at, None)
    return Computed("locked", grace_ends_at, sub.locked_at or grace_ends_at)


def record_event(
    db: Session,
    organization_id: int,
    kind: str,
    *,
    from_status: str | None = None,
    to_status: str | None = None,
    data: dict[str, Any] | None = None,
    actor_user_id: int | None = None,
) -> None:
    db.add(
        SubscriptionEvent(
            organization_id=organization_id, kind=kind, from_status=from_status, to_status=to_status,
            data=dict(data or {}), actor_user_id=actor_user_id, created_at=clock.now(),
        )
    )  # fmt: skip


# --- Effective limits and features (plan defaults, then the workspace's overrides) --------------------------------


def plan_limit_defaults(db: Session, plan_key: str) -> dict[str, int | None]:
    """A plan's own limits (None = no limit), before any workspace's overrides."""
    limits: dict[str, int | None] = {spec.key: None for spec in registry.LIMITS}
    for row in db.scalars(select(PlanLimitDefault).where(PlanLimitDefault.plan_key == plan_key)):
        if row.limit_key in limits:
            limits[row.limit_key] = row.max
    return limits


def plan_feature_defaults(db: Session, plan_key: str) -> dict[str, bool]:
    """A plan's own feature switches (no row = on), before any workspace's overrides."""
    features = {spec.key: True for spec in registry.PLAN_FEATURES}
    for row in db.scalars(select(PlanFeatureDefault).where(PlanFeatureDefault.plan_key == plan_key)):
        if row.feature_key in features:
            features[row.feature_key] = row.enabled
    return features


def effective_limits(
    db: Session, organization_id: int, sub: OrganizationSubscription | None = None
) -> dict[str, int | None]:
    sub = sub if sub is not None else subscription_of(db, organization_id)
    limits = plan_limit_defaults(db, sub.plan_key if sub else registry.TRIAL_PLAN)
    # A paid plan's members: the members it includes plus those added at a set price (pricing page).
    if sub is not None and sub.members_included is not None:
        limits["members"] = sub.members_included + (sub.extra_members or 0)
    overrides = db.scalars(
        select(OrganizationLimitOverride)
        .where(OrganizationLimitOverride.organization_id == organization_id)
        .execution_options(skip_org_scope=True)
    )
    for override in overrides:
        if override.limit_key in limits:
            limits[override.limit_key] = override.max
    return limits


def plan_features(db: Session, organization_id: int, sub: OrganizationSubscription | None = None) -> dict[str, bool]:
    sub = sub if sub is not None else subscription_of(db, organization_id)
    features = plan_feature_defaults(db, sub.plan_key if sub else registry.TRIAL_PLAN)
    overrides = db.scalars(
        select(OrganizationFeatureOverride)
        .where(OrganizationFeatureOverride.organization_id == organization_id)
        .execution_options(skip_org_scope=True)
    )
    for feature in overrides:
        if feature.feature_key in features:
            features[feature.feature_key] = feature.enabled
    return features


def effective_caps(db: Session, organization_id: int) -> dict[str, int | None]:
    """The cap limits (4.4): a setting they clamp may not go above them; None = no cap."""
    limits = effective_limits(db, organization_id)
    return {spec.key: limits[spec.key] for spec in registry.LIMITS if spec.kind == "cap"}


# --- The cached state (lock check and feature gate on every request) ----------------------------------------------


def _state(db: Session, organization_id: int) -> dict[str, Any]:
    """Status, lock time and features, from Redis when fresh (5.10)."""
    redis = get_redis()
    cached = redis.get(cache_key(organization_id))
    if cached:
        found: dict[str, Any] = json.loads(cached)
        # The cache may be up to a minute old; a status that changes with time is worked out again.
        until = found.get("until")
        if until is None or clock.now().timestamp() < until:
            return found
    sub = subscription_of(db, organization_id)
    if sub is None:
        features = plan_features(db, organization_id)
        state: dict[str, Any] = {"status": "trialing", "locked_at": None, "features": features, "until": None}
    else:
        plan = _plan(db, sub.plan_key)
        now = clock.now()
        computed = compute(sub, plan, now)
        # The next moment the status could change on its own, so the cache never outlives it.
        edges = [t for t in (sub.trial_ends_at, sub.current_period_end, computed.grace_ends_at) if t and t > now]
        state = {
            "status": computed.status,
            "locked_at": computed.locked_at.isoformat() if computed.locked_at else None,
            "features": plan_features(db, organization_id, sub),
            "until": min(edges).timestamp() if edges else None,
        }
    redis.setex(cache_key(organization_id), CACHE_SECONDS, json.dumps(state))
    return state


def status_of(db: Session, organization_id: int) -> str:
    """trialing, active, grace or locked, from the cached state."""
    return str(_state(db, organization_id)["status"])


def is_locked(db: Session, organization_id: int) -> bool:
    return status_of(db, organization_id) == "locked"


def locked_error(db: Session, organization_id: int) -> ApiError:
    return ApiError(403, "workspace_locked", LOCKED, {"locked_at": _state(db, organization_id)["locked_at"]})


def feature_enabled(db: Session, organization_id: int, key: str) -> bool:
    return bool(_state(db, organization_id)["features"].get(key, True))


def feature_error(key: str) -> ApiError:
    label = registry.FEATURES_BY_KEY[key].label
    return ApiError(403, "plan_feature", FEATURE_OFF.format(label=label), {"feature": key})


def check_feature(db: Session, organization_id: int, key: str) -> None:
    """403 `plan_feature` when the workspace's plan doesn't include this feature."""
    if not feature_enabled(db, organization_id, key):
        raise feature_error(key)


def plan_off_codes(db: Session, organization_id: int) -> frozenset[str]:
    """The rights the plan takes away (4.5, `PLAN_FEATURE_RIGHTS`): for everyone, owners and admins included."""
    features = _state(db, organization_id)["features"]
    return frozenset(
        code for key, codes in registry.PLAN_FEATURE_RIGHTS.items() if not features.get(key, True) for code in codes
    )


def jobs_paused(db: Session, organization_id: int, feature: str | None = None) -> bool:
    """For background work (4.6): True when the workspace is locked, or when `feature` is out of its plan. Schedules
    keep their next time and simply skip, so they carry on at their next run once the plan allows them again."""
    if is_locked(db, organization_id):
        return True
    return feature is not None and not feature_enabled(db, organization_id, feature)


def require_plan_feature(key: str) -> Any:
    """Dependency for the endpoints a plan feature gates (4.5).

    Use: `Depends(require_plan_feature("service.public_links"))`.
    """
    from fastapi import Depends

    from app.api.deps import Auth, get_db, workspace_auth

    if key not in registry.FEATURES_BY_KEY:
        raise ValueError(f"unknown plan feature {key!r}")

    def check(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> Auth:
        check_feature(db, auth.org_id, key)
        return auth

    return check


# --- Count limits (4.3) ------------------------------------------------------------------------------------------


def limit_error(key: str, used: int, maximum: int) -> ApiError:
    spec = registry.LIMITS_BY_KEY[key]
    template = MEMBERS_FULL if key == "members" else LIMIT_FULL
    return ApiError(
        403, "plan_limit_reached", template.format(max=maximum, noun=spec.noun),
        {"limit": key, "name": spec.name, "used": used, "max": maximum},
    )  # fmt: skip


def check_limit(db: Session, organization_id: int, key: str, adding: int = 1) -> None:
    """Refuse an addition that would go over a count limit. Call it in the transaction that adds, before the insert.

    A transaction-level advisory lock per (organization, limit) makes two creates at `max - 1` take turns, so only
    one passes. Nothing is ever removed to meet a limit: `used` may be above `max` after a move to a smaller plan,
    and then every addition is refused until enough are removed.
    """
    spec = registry.LIMITS_BY_KEY[key]
    if spec.kind != "count" or spec.counter is None:
        raise ValueError(f"{key!r} isn't a count limit")
    maximum = effective_limits(db, organization_id).get(key)
    if maximum is None or adding <= 0:
        return
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"{organization_id}:{key}"})
    used = spec.counter(db, organization_id)
    if used + adding > maximum:
        raise limit_error(key, used, maximum)


def check_cap(db: Session, organization_id: int, key: str, value: int | None, field: str) -> None:
    """400 when a setting goes above its plan cap (4.4). `value` None or 0 means "no limit" for the setting."""
    cap = effective_caps(db, organization_id).get(key)
    if cap is None:
        return
    spec = registry.LIMITS_BY_KEY[key]
    if value is None or value == 0 or value > cap:
        raise ApiError(400, "validation_error", CAP_EXCEEDED.format(max=cap, unit=spec.unit or ""),
                       {"field": field, "max": cap})  # fmt: skip


# --- The trial (4.6, 4.11) ---------------------------------------------------------------------------------------


def start_trial(db: Session, organization: Organization, now: datetime | None = None) -> OrganizationSubscription:
    """Start the 14-day free trial from `now` (sign-up time). Idempotent: one subscription per workspace."""
    found = subscription_of(db, organization.id)
    if found is not None:
        return found
    plan = _plan(db, registry.TRIAL_PLAN)
    started = now or clock.now()
    sub = OrganizationSubscription(
        organization_id=organization.id,
        plan_key=plan.key,
        status="trialing",
        trial_started_at=started,
        trial_ends_at=started + timedelta(days=plan.trial_days or get_settings().trial_days),
    )
    db.add(sub)
    record_event(db, organization.id, "trial_started", to_status="trialing",
                 data={"trial_ends_at": sub.trial_ends_at.isoformat() if sub.trial_ends_at else None})  # fmt: skip
    db.flush()
    return sub


def assign_plan(
    db: Session,
    organization_id: int,
    plan_key: str,
    *,
    period_end: datetime | None = None,
    billing_period: str | None = None,
    members_included: int | None = None,
    extra_members: int = 0,
    actor_user_id: int | None = None,
    now: datetime | None = None,
) -> OrganizationSubscription:
    """Put the workspace on a plan from now (4.9 `plans assign`, the staff endpoint, the examples seed).

    A paid plan runs to `period_end` (none = no end); the trial plan restarts its trial. Any grace or lock clears and
    a scheduled change is dropped. The caller commits; the cached state is invalidated here and after the commit.
    `app.plans.operator.assign` is the operator's way in: it works out the period and writes the audit entry.
    """
    now = now or clock.now()
    plan = _plan(db, plan_key)
    sub = subscription_of(db, organization_id, for_update=True)
    # What the timestamps say now (the stored status may not have caught up yet: `plans.advance` writes it).
    before = compute(sub, _plan(db, sub.plan_key), now).status if sub is not None else None
    if sub is None:
        sub = OrganizationSubscription(organization_id=organization_id, plan_key=plan.key)
        db.add(sub)
    sub.plan_key = plan.key
    if plan.is_trial:
        sub.status = "trialing"
        sub.trial_started_at = now
        sub.trial_ends_at = now + timedelta(days=plan.trial_days or get_settings().trial_days)
        sub.current_period_start = sub.current_period_end = None
        sub.billing_period = None
    else:
        sub.status = "active"
        sub.current_period_start = now
        sub.current_period_end = period_end
        sub.billing_period = billing_period
    sub.members_included = None if plan.is_trial else members_included
    sub.extra_members = 0 if plan.is_trial else extra_members
    sub.grace_ends_at = sub.locked_at = None
    sub.cancel_scheduled = False
    sub.pending_plan_key = sub.pending_effective_at = None
    record_event(db, organization_id, "plan_assigned", from_status=before, to_status=sub.status,
                 data={"plan": plan.key, "period_end": period_end.isoformat() if period_end else None,
                       "billing_period": billing_period, "members_included": sub.members_included,
                       "extra_members": sub.extra_members},
                 actor_user_id=actor_user_id)  # fmt: skip
    if before == "locked":
        record_event(db, organization_id, "unlocked", from_status=before, to_status=sub.status,
                     actor_user_id=actor_user_id)  # fmt: skip
    db.flush()
    invalidate(organization_id, db)
    return sub


# --- GET /workspace/plan (6.1) -----------------------------------------------------------------------------------


def plan_out(db: Session, organization: Organization) -> PlanOut:
    sub = subscription_of(db, organization.id)
    if sub is None:  # a workspace the migration missed: its trial runs from the day it was made, as there
        sub = start_trial(db, organization, now=organization.created_at)
        db.commit()
    plan = _plan(db, sub.plan_key)
    computed = compute(sub, plan, clock.now())
    limits = effective_limits(db, organization.id, sub)
    pending = db.get(Plan, sub.pending_plan_key) if sub.pending_plan_key else None
    tiles = []
    for spec in registry.LIMITS:
        used = spec.counter(db, organization.id) if spec.kind == "count" and spec.counter else None
        tiles.append(PlanLimit(key=spec.key, name=spec.name, used=used, max=limits[spec.key], kind=spec.kind,
                               unit=spec.unit, group=spec.group))  # fmt: skip
    return PlanOut(
        plan=PlanRef(key=plan.key, name=plan.name),
        status=computed.status,
        trialing=computed.status == "trialing",
        free_tier=plan.key == registry.TRIAL_PLAN,
        trial_ends_at=sub.trial_ends_at,
        current_period_end=sub.current_period_end,
        grace_ends_at=computed.grace_ends_at,
        locked=computed.status == "locked",
        locked_at=computed.locked_at,
        cancel_scheduled=sub.cancel_scheduled,
        pending_plan_name=pending.name if pending else None,
        support=PlanSupport(email=sub.support_email, url=sub.support_url),
        limits=tiles,
        features=plan_features(db, organization.id, sub),
        grace_days=plan.grace_days,
        pending_effective_at=sub.pending_effective_at,
        members_included=sub.members_included,
        extra_members=sub.extra_members,
        billing_period=sub.billing_period,
    )
