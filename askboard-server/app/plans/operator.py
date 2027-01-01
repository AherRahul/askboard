"""What we, the operator, do to a workspace's plan (plan 12 sections 4.7, 4.9 and 4.10).

Plans change, trials are extended and addresses move when a workspace asks ("write to support"). The command
line (`python -m app.cli plans ...`) and the staff-only endpoints (`/platform/...`) both call these functions.

Each one changes the subscription (or an override, or the address), writes a `subscription_events` row and an
entry in the workspace's own audit log with the actor "Askboard support", and drops the cached plan state
(now and again after the commit). The caller commits. Nothing here deletes a workspace's things.

Refusals raise `PlanError` with an error code and a sentence: the CLI prints the sentence, the endpoints answer it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import exists, or_, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import audit, clock
from app.core.hosts import SLUG_RE
from app.core.slug import is_reserved
from app.models import (
    Organization,
    OrganizationFeatureOverride,
    OrganizationLimitOverride,
    OrganizationSlugHistory,
    OrganizationSubscription,
    Plan,
    SubscriptionEvent,
    UserSession,
)
from app.plans import registry
from app.plans import service as plans

SUPPORT_NAME = "Askboard support"
EVENTS_SHOWN = 50
STARTS = ("now", "period_end")
CANCEL_AT = ("now", "period_end")

NO_WORKSPACE = "No workspace with the address {slug!r}."
UNKNOWN_PLAN = "Pick a plan: {plans}."
BAD_PERIOD = "Pick a billing period: monthly or yearly."
BAD_STARTS = "Starts must be now or period_end."
BAD_MEMBERS = "Members must be a whole number, 0 or more."
NEEDS_PAID_PERIOD = "A change at the end of the period needs a paid plan with an end date. Use --starts now."
NOT_ON_TRIAL = "This workspace isn't on the free trial."
BAD_DAYS = "Days must be a whole number from 1 to 365."
NO_END = "This plan has no end date, so there is nothing to renew."
TRIAL_RENEW = "The free trial can't be renewed. Extend it, or assign a plan."
TRIAL_ENDS_BY_ITSELF = "The free trial ends by itself on {date}. Cancel it now to end it today."
NO_END_TO_CANCEL = "This plan has no end date. Cancel it now to end it today."
BAD_AT = "Cancel at now or period_end."
UNKNOWN_LIMIT = "Pick a limit: {keys}."
NOT_A_COUNT = "Only count limits and caps can be set: {key} isn't one."
BAD_MAX = "The limit must be a whole number, 0 or more, or none for no limit."
UNKNOWN_FEATURE = "Pick a feature: {keys}."
BAD_EMAIL = "Enter a valid email address."
BAD_URL = "Enter a web address starting with https:// or http://."
SLUG_FORMAT = "Use 1 to 63 lower-case letters, digits and hyphens, not starting or ending with a hyphen."
SLUG_RESERVED = "That address is reserved. Pick another."
SLUG_TAKEN = "That address is taken, or was used by a workspace before. Pick another."
SLUG_SAME = "That is the workspace's address already."


class PlanError(Exception):
    """A refusal the operator sees: `code` for the API, `message` for people."""

    def __init__(self, code: str, message: str, status: int = 400, field: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.field = field


def _support_actor() -> dict[str, Any]:
    """Who the workspace's audit log names for our changes (4.9): us, not the staff member's own account."""
    return {"actor_type": "system", "name": SUPPORT_NAME}


def _audit(db: Session, organization_id: int, action: str, name: str, before: Any, after: Any) -> None:
    """One audit entry; `name` is the plan's dotted event name (4.9), kept in `after` so a search finds it."""
    entity_type, entity_id = ("organization", organization_id) if name.startswith("workspace.") else ("plan", None)
    audit.write(db, organization_id=organization_id, action=action, entity_type=entity_type, entity_id=entity_id,
                before=before, after={"event": name, **(after or {})}, actor=_support_actor())  # fmt: skip


# --- Finding things ------------------------------------------------------------------------------------------------


def organization_by_slug(db: Session, slug: str) -> Organization:
    found = db.scalar(select(Organization).where(Organization.slug == slug.strip().lower()))
    if found is None:
        raise PlanError("workspace_not_found", NO_WORKSPACE.format(slug=slug), 404)
    return found


def _subscription(db: Session, organization: Organization) -> OrganizationSubscription:
    """The workspace's subscription, locked for the change; a workspace the migration missed starts its trial."""
    sub = plans.subscription_of(db, organization.id, for_update=True)
    if sub is None:
        plans.start_trial(db, organization, now=organization.created_at)
        sub = plans.subscription_of(db, organization.id, for_update=True)
    assert sub is not None
    return sub


def _plan(db: Session, key: str) -> Plan:
    found = db.get(Plan, key)
    if found is None:
        raise PlanError("unknown_plan", UNKNOWN_PLAN.format(plans=", ".join(registry.PLAN_DEFAULTS)), field="plan_key")
    return found


def _status(db: Session, sub: OrganizationSubscription, now: datetime) -> str:
    return plans.compute(sub, plans._plan(db, sub.plan_key), now).status


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _state(sub: OrganizationSubscription) -> dict[str, Any]:
    """The subscription fields an audit entry shows before and after."""
    return {
        "plan": sub.plan_key, "billing_period": sub.billing_period, "trial_ends_at": _iso(sub.trial_ends_at),
        "current_period_end": _iso(sub.current_period_end), "members_included": sub.members_included,
        "extra_members": sub.extra_members, "cancel_scheduled": sub.cancel_scheduled,
        "pending_plan": sub.pending_plan_key, "pending_effective_at": _iso(sub.pending_effective_at),
    }  # fmt: skip


def _whole(value: Any, message: str, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise PlanError("validation_error", message, field=field)
    return value


# --- Assign, schedule, extend, renew, cancel (4.7) -----------------------------------------------------------------


def assign(
    db: Session,
    organization: Organization,
    plan_key: str,
    *,
    billing_period: str | None = "monthly",
    members_included: int | None = None,
    extra_members: int = 0,
    starts: str = "now",
    actor_user_id: int | None = None,
    now: datetime | None = None,
) -> OrganizationSubscription:
    """`plans assign` (4.7). `now`: the plan starts at once and runs one billing period (Enterprise with no period
    has no end). `period_end`: from an active paid plan only, the change waits for the end of the current period
    (`pending_plan_key`), and `plans.advance` applies it then."""
    now = now or clock.now()
    plan = _plan(db, plan_key)
    if starts not in STARTS:
        raise PlanError("validation_error", BAD_STARTS, field="starts")
    if billing_period is not None and billing_period not in registry.BILLING_PERIODS:
        raise PlanError("validation_error", BAD_PERIOD, field="billing_period")
    if members_included is not None:
        _whole(members_included, BAD_MEMBERS, "members_included")
    _whole(extra_members, BAD_MEMBERS, "extra_members")
    sub = _subscription(db, organization)
    before = _state(sub)

    if starts == "period_end":
        current = plans._plan(db, sub.plan_key)
        if current.is_trial or sub.current_period_end is None or _status(db, sub, now) != "active":
            raise PlanError("no_period_end", NEEDS_PAID_PERIOD, 409, field="starts")
        sub.pending_plan_key = plan.key
        sub.pending_effective_at = sub.current_period_end
        sub.cancel_scheduled = False
        wish = {"plan": plan.key, "billing_period": billing_period, "members_included": members_included,
                "extra_members": extra_members}  # fmt: skip
        plans.record_event(db, organization.id, "plan_change_scheduled", from_status=sub.status, to_status=sub.status,
                           data={**wish, "effective_at": _iso(sub.pending_effective_at)},
                           actor_user_id=actor_user_id)  # fmt: skip
        _audit(db, organization.id, "schedule_change", "plan.changed", before, _state(sub))
        db.flush()
        plans.invalidate(organization.id, db)
        return sub

    period = None if plan.is_trial else billing_period
    period_end = None if plan.is_trial or period is None else plans.add_period(now, period)
    plans.assign_plan(db, organization.id, plan.key, period_end=period_end, billing_period=period,
                      members_included=members_included, extra_members=extra_members,
                      actor_user_id=actor_user_id, now=now)  # fmt: skip
    sub = _subscription(db, organization)
    _audit(db, organization.id, "assign", "plan.assigned", before, _state(sub))
    return sub


def pending_wish(db: Session, organization_id: int) -> dict[str, Any]:
    """What the scheduled change asked for (billing period and members), from its event."""
    event = db.scalar(
        select(SubscriptionEvent)
        .where(SubscriptionEvent.organization_id == organization_id, SubscriptionEvent.kind == "plan_change_scheduled")
        .order_by(SubscriptionEvent.id.desc())
        .limit(1)
        .execution_options(skip_org_scope=True)
    )
    return dict(event.data) if event is not None else {}


def apply_pending(db: Session, organization_id: int, sub: OrganizationSubscription, now: datetime) -> bool:
    """The change scheduled for the end of the period, once that time has come (`plans.advance`). The new plan's
    period starts where the old one ended."""
    if sub.pending_plan_key is None or sub.pending_effective_at is None or sub.pending_effective_at > now:
        return False
    before = _state(sub)
    wish = pending_wish(db, organization_id)
    plan = plans._plan(db, sub.pending_plan_key)
    start = sub.pending_effective_at
    period = wish.get("billing_period", sub.billing_period) if not plan.is_trial else None
    sub.plan_key = plan.key
    sub.status = "trialing" if plan.is_trial else "active"
    sub.billing_period = period
    sub.current_period_start = start
    sub.current_period_end = plans.add_period(start, period) if period else None
    if "members_included" in wish:
        sub.members_included = wish["members_included"]
        sub.extra_members = int(wish.get("extra_members") or 0)
    sub.pending_plan_key = sub.pending_effective_at = None
    sub.grace_ends_at = sub.locked_at = None
    plans.record_event(db, organization_id, "plan_changed", from_status=before["plan"], to_status=sub.status,
                       data={"from": before["plan"], "to": plan.key})  # fmt: skip
    _audit(db, organization_id, "change", "plan.changed", before, _state(sub))
    plans.invalidate(organization_id, db)
    return True


def extend_trial(
    db: Session, organization: Organization, days: int, *, actor_user_id: int | None = None, now: datetime | None = None
) -> OrganizationSubscription:
    """Move the end of the free trial `days` later; a trial that already ended runs `days` from now. Grace and the
    lock clear at once."""
    now = now or clock.now()
    if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 365:
        raise PlanError("validation_error", BAD_DAYS, field="days")
    sub = _subscription(db, organization)
    if not plans._plan(db, sub.plan_key).is_trial:
        raise PlanError("not_on_trial", NOT_ON_TRIAL, 409)
    before, was = _state(sub), _status(db, sub, now)
    start = sub.trial_ends_at if sub.trial_ends_at and sub.trial_ends_at > now else now
    sub.trial_ends_at = start + timedelta(days=days)
    sub.status = "trialing"
    sub.grace_ends_at = sub.locked_at = None
    plans.record_event(db, organization.id, "trial_extended", from_status=was, to_status="trialing",
                       data={"days": days, "trial_ends_at": _iso(sub.trial_ends_at)},
                       actor_user_id=actor_user_id)  # fmt: skip
    if was == "locked":
        plans.record_event(db, organization.id, "unlocked", from_status=was, to_status="trialing",
                           actor_user_id=actor_user_id)  # fmt: skip
    _audit(db, organization.id, "extend_trial", "plan.trial_extended", before, _state(sub))
    db.flush()
    plans.invalidate(organization.id, db)
    return sub


def renew(
    db: Session, organization: Organization, *, actor_user_id: int | None = None, now: datetime | None = None
) -> OrganizationSubscription:
    """Move a paid period forward by one billing period (4.7: no charging in development). The new period starts
    where the old one ended, or now when that would still leave it in the past. A scheduled cancel is lifted."""
    now = now or clock.now()
    sub = _subscription(db, organization)
    if plans._plan(db, sub.plan_key).is_trial:
        raise PlanError("not_renewable", TRIAL_RENEW, 409)
    if sub.current_period_end is None:
        raise PlanError("no_period_end", NO_END, 409)
    before, was = _state(sub), _status(db, sub, now)
    period = sub.billing_period or "monthly"
    start = sub.current_period_end
    if plans.add_period(start, period) <= now:
        start = now
    sub.current_period_start = start
    sub.current_period_end = plans.add_period(start, period)
    sub.status = "active"
    sub.cancel_scheduled = False
    sub.grace_ends_at = sub.locked_at = None
    plans.record_event(db, organization.id, "period_renewed", from_status=was, to_status="active",
                       data={"current_period_end": _iso(sub.current_period_end)},
                       actor_user_id=actor_user_id)  # fmt: skip
    if was == "locked":
        plans.record_event(db, organization.id, "unlocked", from_status=was, to_status="active",
                           actor_user_id=actor_user_id)  # fmt: skip
    _audit(db, organization.id, "renew", "plan.renewed", before, _state(sub))
    db.flush()
    plans.invalidate(organization.id, db)
    return sub


def cancel(
    db: Session,
    organization: Organization,
    *,
    at: str = "period_end",
    actor_user_id: int | None = None,
    now: datetime | None = None,
) -> OrganizationSubscription:
    """`period_end`: the plan stops renewing and the workspace goes to grace when the period ends (then the lock).
    `now`: the period (or the trial) ends now, so grace starts at once. A scheduled change is dropped."""
    now = now or clock.now()
    if at not in CANCEL_AT:
        raise PlanError("validation_error", BAD_AT, field="at")
    sub = _subscription(db, organization)
    plan = plans._plan(db, sub.plan_key)
    before, was = _state(sub), _status(db, sub, now)
    if at == "period_end":
        if plan.is_trial:
            ends = sub.trial_ends_at.date().isoformat() if sub.trial_ends_at else "its end date"
            raise PlanError("trial_ends_by_itself", TRIAL_ENDS_BY_ITSELF.format(date=ends), 409)
        if sub.current_period_end is None:
            raise PlanError("no_period_end", NO_END_TO_CANCEL, 409)
    elif plan.is_trial:
        if sub.trial_ends_at is None or sub.trial_ends_at > now:
            sub.trial_ends_at = now
    elif sub.current_period_end is None or sub.current_period_end > now:
        sub.current_period_end = now
    sub.cancel_scheduled = True
    sub.pending_plan_key = sub.pending_effective_at = None
    to = plans.compute(sub, plan, now).status
    plans.record_event(db, organization.id, "cancel_scheduled", from_status=was, to_status=to,
                       data={"at": at, "ends_at": _iso(sub.trial_ends_at if plan.is_trial else sub.current_period_end)},
                       actor_user_id=actor_user_id)  # fmt: skip
    _audit(db, organization.id, "cancel", "plan.cancelled", before, _state(sub))
    db.flush()
    plans.invalidate(organization.id, db)
    return sub


# --- Overrides and the support contact (4.1, 4.9) ------------------------------------------------------------------


def _limit_spec(key: str) -> registry.LimitSpec:
    spec = registry.LIMITS_BY_KEY.get(key)
    if spec is None:
        raise PlanError("unknown_limit", UNKNOWN_LIMIT.format(keys=", ".join(registry.LIMITS_BY_KEY)), 404)
    return spec


def _feature_spec(key: str) -> registry.FeatureSpec:
    spec = registry.FEATURES_BY_KEY.get(key)
    if spec is None:
        raise PlanError("unknown_feature", UNKNOWN_FEATURE.format(keys=", ".join(registry.FEATURES_BY_KEY)), 404)
    return spec


def _limit_row(db: Session, organization_id: int, key: str) -> OrganizationLimitOverride | None:
    return db.scalar(
        select(OrganizationLimitOverride)
        .where(OrganizationLimitOverride.organization_id == organization_id, OrganizationLimitOverride.limit_key == key)
        .execution_options(skip_org_scope=True)
    )


def _feature_row(db: Session, organization_id: int, key: str) -> OrganizationFeatureOverride | None:
    return db.scalar(
        select(OrganizationFeatureOverride)
        .where(
            OrganizationFeatureOverride.organization_id == organization_id,
            OrganizationFeatureOverride.feature_key == key,
        )
        .execution_options(skip_org_scope=True)
    )


def set_limit(
    db: Session, organization: Organization, key: str, maximum: int | None, *, actor_user_id: int | None = None
) -> None:
    """This workspace's own limit (None = no limit). Lowering it below what the workspace has deletes nothing: only
    new additions are refused (4.3)."""
    _limit_spec(key)
    if maximum is not None:
        _whole(maximum, BAD_MAX, "max")
    before = plans.effective_limits(db, organization.id).get(key)
    row = _limit_row(db, organization.id, key)
    if row is None:
        row = OrganizationLimitOverride(organization_id=organization.id, limit_key=key)
        db.add(row)
    row.max = maximum
    row.updated_by = actor_user_id
    row.updated_at = clock.now()
    db.flush()
    plans.record_event(db, organization.id, "limit_changed", data={"limit": key, "from": before, "to": maximum,
                                                                   "override": True},
                       actor_user_id=actor_user_id)  # fmt: skip
    _audit(db, organization.id, "change_limit", "plan.limit_changed", {key: before}, {key: maximum})
    plans.invalidate(organization.id, db)


def clear_limit(db: Session, organization: Organization, key: str, *, actor_user_id: int | None = None) -> None:
    """Back to the plan's own limit."""
    _limit_spec(key)
    row = _limit_row(db, organization.id, key)
    before = plans.effective_limits(db, organization.id).get(key)
    if row is not None:
        db.delete(row)
        db.flush()
    after = plans.effective_limits(db, organization.id).get(key)
    plans.record_event(db, organization.id, "limit_changed", data={"limit": key, "from": before, "to": after,
                                                                   "override": False},
                       actor_user_id=actor_user_id)  # fmt: skip
    _audit(db, organization.id, "change_limit", "plan.limit_changed", {key: before}, {key: after, "cleared": True})
    plans.invalidate(organization.id, db)


def set_feature(
    db: Session, organization: Organization, key: str, enabled: bool, *, actor_user_id: int | None = None
) -> None:
    """Switch one plan feature on or off for this workspace. Off never deletes what the feature made (4.5)."""
    _feature_spec(key)
    before = plans.plan_features(db, organization.id).get(key, True)
    row = _feature_row(db, organization.id, key)
    if row is None:
        row = OrganizationFeatureOverride(organization_id=organization.id, feature_key=key)
        db.add(row)
    row.enabled = bool(enabled)
    row.updated_by = actor_user_id
    row.updated_at = clock.now()
    db.flush()
    plans.record_event(db, organization.id, "feature_changed", data={"feature": key, "from": before,
                                                                     "to": bool(enabled), "override": True},
                       actor_user_id=actor_user_id)  # fmt: skip
    _audit(db, organization.id, "change_feature", "plan.feature_changed", {key: before}, {key: bool(enabled)})
    plans.invalidate(organization.id, db)


def clear_feature(db: Session, organization: Organization, key: str, *, actor_user_id: int | None = None) -> None:
    _feature_spec(key)
    before = plans.plan_features(db, organization.id).get(key, True)
    row = _feature_row(db, organization.id, key)
    if row is not None:
        db.delete(row)
        db.flush()
    after = plans.plan_features(db, organization.id).get(key, True)
    plans.record_event(db, organization.id, "feature_changed", data={"feature": key, "from": before, "to": after,
                                                                     "override": False},
                       actor_user_id=actor_user_id)  # fmt: skip
    _audit(db, organization.id, "change_feature", "plan.feature_changed", {key: before}, {key: after, "cleared": True})
    plans.invalidate(organization.id, db)


def set_support(
    db: Session,
    organization: Organization,
    email: str | None,
    url: str | None,
    *,
    actor_user_id: int | None = None,
) -> OrganizationSubscription:
    """The contact the plan card shows ("Questions about your plan?"); empty values clear it."""
    from app.core.validation import EMAIL_RE

    email = (email or "").strip().lower() or None
    url = (url or "").strip() or None
    if email is not None and (len(email) > 254 or not EMAIL_RE.match(email)):
        raise PlanError("validation_error", BAD_EMAIL, field="email")
    if url is not None and (len(url) > 2000 or not url.startswith(("https://", "http://"))):
        raise PlanError("validation_error", BAD_URL, field="url")
    sub = _subscription(db, organization)
    before = {"email": sub.support_email, "url": sub.support_url}
    sub.support_email, sub.support_url = email, url
    plans.record_event(db, organization.id, "support_changed", data={"from": before, "to": {"email": email,
                                                                                         "url": url}},
                       actor_user_id=actor_user_id)  # fmt: skip
    _audit(db, organization.id, "change_support", "plan.support_changed", before, {"email": email, "url": url})
    db.flush()
    plans.invalidate(organization.id, db)
    return sub


# --- The workspace address (4.10) ----------------------------------------------------------------------------------


def slug_used_before(db: Session, slug: str) -> bool:
    """An address some workspace had before: never given to another one (5.7)."""
    return bool(db.scalar(select(exists().where(OrganizationSlugHistory.slug == slug)).execution_options(
        skip_org_scope=True)))  # fmt: skip


def moved_to(db: Session, old_slug: str) -> Organization | None:
    """The workspace that used to live at `old_slug`, for GET /auth/workspace on an old address."""
    org_id = db.scalar(
        select(OrganizationSlugHistory.organization_id)
        .where(OrganizationSlugHistory.slug == old_slug)
        .execution_options(skip_org_scope=True)
    )
    return db.get(Organization, org_id) if org_id is not None else None


def move_address(
    db: Session, organization: Organization, new_slug: str, *, actor_user_id: int | None = None
) -> Organization:
    """Give the workspace a new address in one transaction: the new slug passes the sign-up rules (format, reserved
    words, not in use, never used before, not held after a deletion), the old one goes to the history for good, and
    every session of the workspace ends (cookies belong to one host, so people sign in again at the new address)."""
    from app.governance.danger import slug_on_hold  # a deleted workspace's slug is held for 30 days (07 4.16)

    slug = (new_slug or "").strip().lower()
    if not SLUG_RE.match(slug):
        raise PlanError("validation_error", SLUG_FORMAT, field="slug")
    if slug == organization.slug:
        raise PlanError("validation_error", SLUG_SAME, field="slug")
    if is_reserved(slug):
        raise PlanError("slug_reserved", SLUG_RESERVED, 400, field="slug")
    taken = db.scalar(select(exists().where(Organization.slug == slug)))
    if taken or slug_used_before(db, slug) or slug_on_hold(db, slug):
        raise PlanError("slug_taken", SLUG_TAKEN, 409, field="slug")
    old = organization.slug
    now = clock.now()
    db.add(OrganizationSlugHistory(organization_id=organization.id, slug=old, replaced_at=now,
                                   replaced_by=actor_user_id))  # fmt: skip
    organization.slug = slug
    db.execute(
        update(UserSession)
        .where(UserSession.organization_id == organization.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now, revoke_reason="address_changed")
        .execution_options(skip_org_scope=True)
    )
    plans.record_event(db, organization.id, "address_changed", data={"from": old, "to": slug},
                       actor_user_id=actor_user_id)  # fmt: skip
    _audit(db, organization.id, "change_address", "workspace.address_changed", {"slug": old},
           {"slug": slug, "url": get_settings().workspace_url(slug)})  # fmt: skip
    db.flush()
    return organization


# --- Reading it all back (staff GET and `plans show`) --------------------------------------------------------------


@dataclass
class Detail:
    organization: Organization
    subscription: OrganizationSubscription
    computed: plans.Computed
    limits: dict[str, int | None]
    features: dict[str, bool]
    limit_overrides: dict[str, int | None]
    feature_overrides: dict[str, bool]
    events: list[SubscriptionEvent]


def detail(db: Session, organization: Organization) -> Detail:
    sub = plans.subscription_of(db, organization.id)
    if sub is None:
        sub = plans.start_trial(db, organization, now=organization.created_at)
    plan = plans._plan(db, sub.plan_key)
    limit_rows = db.scalars(
        select(OrganizationLimitOverride)
        .where(OrganizationLimitOverride.organization_id == organization.id)
        .execution_options(skip_org_scope=True)
    )
    feature_rows = db.scalars(
        select(OrganizationFeatureOverride)
        .where(OrganizationFeatureOverride.organization_id == organization.id)
        .execution_options(skip_org_scope=True)
    )
    events = db.scalars(
        select(SubscriptionEvent)
        .where(SubscriptionEvent.organization_id == organization.id)
        .order_by(SubscriptionEvent.created_at.desc(), SubscriptionEvent.id.desc())
        .limit(EVENTS_SHOWN)
        .execution_options(skip_org_scope=True)
    )
    return Detail(
        organization=organization,
        subscription=sub,
        computed=plans.compute(sub, plan, clock.now()),
        limits=plans.effective_limits(db, organization.id, sub),
        features=plans.plan_features(db, organization.id, sub),
        limit_overrides={row.limit_key: row.max for row in limit_rows},
        feature_overrides={row.feature_key: row.enabled for row in feature_rows},
        events=list(events),
    )


def search(db: Session, q: str | None, limit: int = 50) -> list[Organization]:
    """Workspaces by name or address (staff search), newest first."""
    statement = select(Organization).order_by(Organization.created_at.desc()).limit(limit)
    text = (q or "").strip()
    if text:
        pattern = f"%{text.replace('%', '').replace('_', '')}%"
        statement = statement.where(or_(Organization.name.ilike(pattern), Organization.slug.ilike(pattern)))
    return list(db.scalars(statement))
