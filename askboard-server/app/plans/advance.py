"""`plans.advance`, the Celery beat task every 5 minutes (plan 12 sections 4.6 and 4.7).

The status is worked out from the timestamps on every read (`service.compute`), so this task never decides
anything a request couldn't: it writes the status down, records the events, and does the two things time alone
does to a subscription:

1. a change scheduled for the end of the period (`pending_plan_key`) is applied once `pending_effective_at` passes;
2. in development (`PLANS_AUTO_RENEW`, on by default) a paid period that ended rolls forward, unless it was
   cancelled, so test workspaces don't lock;

then trial -> grace -> locked (and back, when a change by hand reopened a workspace) is written with its event.

Optional reminders (`PLAN_REMINDER_EMAILS`, off by default; our addition, 4.6): one email to the owners and admins
3 days before the trial ends, and one when grace starts. Each is sent once, recorded as a `reminder_sent` event.

Each workspace is its own short transaction, so one bad row never holds up the rest.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from html import escape
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import clock
from app.core.logging import get_logger
from app.core.mail import Mail, send_mail
from app.core.permissions import ADMIN_ROLE
from app.db import platform_session
from app.models import (
    Membership,
    MembershipRole,
    Organization,
    OrganizationSubscription,
    Role,
    SubscriptionEvent,
    User,
)
from app.plans import operator
from app.plans import service as plans
from app.services.emails import _html

log = get_logger("dataviz.plans")

REMIND_BEFORE = timedelta(days=3)
TRIAL_ENDING = "trial_ending"
GRACE_STARTED = "grace_started"


def _due(now: datetime) -> Any:
    """Rows this run may change: something is due, the stored status lags, or a reminder may be owed."""
    sub = OrganizationSubscription
    return or_(
        and_(sub.pending_effective_at.is_not(None), sub.pending_effective_at <= now),
        and_(sub.status == "trialing", sub.trial_ends_at.is_not(None), sub.trial_ends_at <= now + REMIND_BEFORE),
        and_(sub.status == "active", sub.current_period_end.is_not(None), sub.current_period_end <= now),
        and_(sub.status == "grace", or_(sub.grace_ends_at.is_(None), sub.grace_ends_at <= now)),
        sub.status == "locked",  # a lock lifted by hand (an override, a date moved) is written back here
    )


def advance(now: datetime | None = None) -> dict[str, int]:
    """One run over every subscription that may have moved. Returns counts for the log."""
    now = now or clock.now()
    counts = {"checked": 0, "changed": 0, "renewed": 0, "applied": 0, "reminders": 0, "failed": 0}
    with platform_session() as db:
        ids = list(db.scalars(select(OrganizationSubscription.organization_id).where(_due(now))))
    for organization_id in ids:
        counts["checked"] += 1
        try:
            with platform_session() as db:
                _advance_one(db, organization_id, now, counts)
                db.commit()
        except Exception:
            counts["failed"] += 1
            log.exception("plans.advance_failed", organization_id=organization_id)
    return counts


def _advance_one(db: Session, organization_id: int, now: datetime, counts: dict[str, int]) -> None:
    sub = db.scalar(
        select(OrganizationSubscription)
        .where(OrganizationSubscription.organization_id == organization_id)
        .with_for_update(skip_locked=True)
    )
    if sub is None:
        return  # another run has it
    if operator.apply_pending(db, organization_id, sub, now):
        counts["applied"] += 1
    plan = plans._plan(db, sub.plan_key)
    if _auto_renew(db, sub, plan.is_trial, now):
        counts["renewed"] += 1
    computed = plans.compute(sub, plan, now)
    if computed.status != sub.status:
        _write_status(db, sub, computed, now)
        counts["changed"] += 1
    if get_settings().plan_reminder_emails:
        counts["reminders"] += _remind(db, sub, plan.is_trial, computed, now)
    db.flush()


def _auto_renew(db: Session, sub: OrganizationSubscription, is_trial: bool, now: datetime) -> bool:
    """Development only: a paid period that ended rolls forward by whole periods (4.7)."""
    end = sub.current_period_end
    if is_trial or not get_settings().plans_auto_renew or sub.cancel_scheduled or end is None or end > now:
        return False
    start = end
    while plans.add_period(start, sub.billing_period) <= now:
        start = plans.add_period(start, sub.billing_period)
    sub.current_period_start = start
    sub.current_period_end = plans.add_period(start, sub.billing_period)
    plans.record_event(db, sub.organization_id, "period_renewed", from_status=sub.status, to_status=sub.status,
                       data={"current_period_end": sub.current_period_end.isoformat(), "auto": True})  # fmt: skip
    plans.invalidate(sub.organization_id, db)
    return True


def _write_status(db: Session, sub: OrganizationSubscription, computed: plans.Computed, now: datetime) -> None:
    before = sub.status
    if computed.status == "grace":
        plans.record_event(db, sub.organization_id, "grace_started", from_status=before, to_status="grace",
                           data={"grace_ends_at": computed.grace_ends_at.isoformat() if computed.grace_ends_at
                                 else None})  # fmt: skip
    elif computed.status == "locked":
        plans.record_event(
            db,
            sub.organization_id,
            "locked",
            from_status=before,
            to_status="locked",
            data={"locked_at": computed.locked_at.isoformat() if computed.locked_at else None},
        )
    elif before == "locked":
        plans.record_event(db, sub.organization_id, "unlocked", from_status=before, to_status=computed.status)
    sub.status = computed.status
    sub.grace_ends_at = computed.grace_ends_at
    sub.locked_at = computed.locked_at
    plans.invalidate(sub.organization_id, db)


# --- Reminder emails (optional) -------------------------------------------------------------------------------------


def _reminded(db: Session, organization_id: int, kind: str, since: datetime | None) -> bool:
    statement = select(SubscriptionEvent.id).where(
        SubscriptionEvent.organization_id == organization_id,
        SubscriptionEvent.kind == "reminder_sent",
        SubscriptionEvent.data["reminder"].astext == kind,
    )
    if since is not None:
        statement = statement.where(SubscriptionEvent.created_at >= since)
    return db.scalar(statement.limit(1)) is not None


def _remind(db: Session, sub: OrganizationSubscription, is_trial: bool, computed: plans.Computed, now: datetime) -> int:
    kind: str | None = None
    since: datetime | None = None
    if computed.status == "trialing" and is_trial and sub.trial_ends_at and sub.trial_ends_at - REMIND_BEFORE <= now:
        kind, since = TRIAL_ENDING, sub.trial_started_at
    elif computed.status == "grace" and computed.grace_ends_at is not None:
        kind = GRACE_STARTED
        # Once per grace period: grace starts `grace_days` before it ends.
        since = computed.grace_ends_at - timedelta(days=plans._plan(db, sub.plan_key).grace_days)
    if kind is None or _reminded(db, sub.organization_id, kind, since):
        return 0
    organization = db.get(Organization, sub.organization_id)
    if organization is None:
        return 0
    people = admins_of(db, organization.id)
    for user in people:
        send_mail(reminder_mail(kind, user, organization, sub, computed, is_trial))
    plans.record_event(db, organization.id, "reminder_sent", to_status=computed.status,
                       data={"reminder": kind, "recipients": len(people)})  # fmt: skip
    return len(people)


def admins_of(db: Session, organization_id: int) -> list[User]:
    """The owner and every active admin of the workspace (the people who can choose a plan)."""
    admin_ids = (
        select(MembershipRole.membership_id)
        .join(Role, Role.id == MembershipRole.role_id)
        .where(Role.is_system.is_(True), Role.name == ADMIN_ROLE)
    )
    return list(
        db.scalars(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(
                Membership.organization_id == organization_id,
                Membership.is_active.is_(True),
                Membership.removed_at.is_(None),
                User.is_active.is_(True),
                or_(Membership.is_owner.is_(True), Membership.id.in_(admin_ids)),
            )
            .order_by(User.id)
        )
    )


def _day(value: datetime | None) -> str:
    return f"{value.day} {value.strftime('%b %Y')}" if value else "soon"


def reminder_mail(
    kind: str,
    user: User,
    organization: Organization,
    sub: OrganizationSubscription,
    computed: plans.Computed,
    is_trial: bool,
) -> Mail:
    """The trial or plan reminder: when it ends, how long the workspace keeps working, and how to keep going."""
    settings = get_settings()
    brand = settings.brand_name
    pricing = f"{settings.site_url()}/pricing"
    if kind == TRIAL_ENDING:
        subject = f"The free trial of {organization.name} ends on {_day(sub.trial_ends_at)}"
        title = "Your free trial ends soon"
        lines = [
            f"Hi {user.first_name},",
            f"The free trial of the {organization.name} workspace on {brand} ends on {_day(sub.trial_ends_at)}.",
            "After that the workspace keeps working for 7 more days, then it stays locked until a plan is chosen. "
            "Nothing is deleted.",
            f"To keep going, choose a plan or write to {settings.support_email}.",
        ]
    else:
        ended = "free trial" if is_trial else "plan"
        subject = f"The {ended} of {organization.name} has ended"
        title = f"Your {ended} has ended"
        lines = [
            f"Hi {user.first_name},",
            f"The {ended} of the {organization.name} workspace on {brand} has ended. The workspace keeps working "
            f"until {_day(computed.grace_ends_at)}, then it stays locked until a plan is chosen. Nothing is deleted.",
            f"To keep going, choose a plan or write to {settings.support_email}.",
        ]
    return Mail(
        to=user.email,
        subject=subject,
        text="\n\n".join([*lines, f"See the plans: {pricing}"]),
        html=_html(title, [escape(line) for line in lines], button=("See the plans", pricing)),
        meta={"kind": f"plan_{kind}", "organization_id": str(organization.id)},
    )
