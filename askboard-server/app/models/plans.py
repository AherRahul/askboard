"""Plans (plan 12 section 5): what a workspace may have and for how long.

Platform tables (no organization):
- `plans`: the three plans we offer (`free_tier`, `team`, `enterprise`).
- `plan_limit_defaults`, `plan_feature_defaults`: each plan's default limits and features, seeded from the registries
  in `app.plans.registry`.
- `newsletter_subscribers`: the site's newsletter list (double opt-in).

Per organization:
- `organization_subscriptions`: one row per workspace: its plan, the trial, the paid period, grace and the lock.
- `organization_limit_overrides`, `organization_feature_overrides`: limits and features we set for one workspace.
- `subscription_events`: everything that happened to the subscription, newest first.
- `organization_slug_history`: addresses a workspace used before; never given to another workspace.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    false,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import CITEXT, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column

PLAN_KEYS = ("free_tier", "team", "enterprise")
SUBSCRIPTION_STATUSES = ("trialing", "active", "grace", "locked")
BILLING_PERIODS = ("monthly", "yearly")
EVENT_KINDS = (
    "trial_started", "grace_started", "locked", "unlocked", "plan_assigned", "plan_change_scheduled", "plan_changed",
    "period_renewed", "cancel_scheduled", "limit_changed", "feature_changed", "trial_extended", "payment_received",
    "payment_failed", "address_changed", "support_changed", "reminder_sent",
)  # fmt: skip
NEWSLETTER_STATUSES = ("pending", "confirmed", "unsubscribed")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


# --- Platform ----------------------------------------------------------------------------------------------------


class Plan(Base):
    __tablename__ = "plans"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    is_trial: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    trial_days: Mapped[int | None] = mapped_column(SmallInteger)
    grace_days: Mapped[int] = mapped_column(SmallInteger, default=7, server_default="7")
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    created_at: Mapped[datetime] = created_at_column()


class PlanLimitDefault(Base):
    __tablename__ = "plan_limit_defaults"

    plan_key: Mapped[str] = mapped_column(String(40), ForeignKey("plans.key", ondelete="CASCADE"), primary_key=True)
    limit_key: Mapped[str] = mapped_column(String(60), primary_key=True)
    max: Mapped[int | None] = mapped_column(Integer)  # null = no limit


class PlanFeatureDefault(Base):
    __tablename__ = "plan_feature_defaults"

    plan_key: Mapped[str] = mapped_column(String(40), ForeignKey("plans.key", ondelete="CASCADE"), primary_key=True)
    feature_key: Mapped[str] = mapped_column(String(60), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean)


class NewsletterSubscriber(Base):
    __tablename__ = "newsletter_subscribers"
    __table_args__ = (CheckConstraint(_in("status", NEWSLETTER_STATUSES), name="status"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    status: Mapped[str] = mapped_column(String(15), default="pending", server_default="pending")
    confirm_token_hash: Mapped[str | None] = mapped_column(String(64))
    unsubscribe_token_hash: Mapped[str] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(40), default="resources", server_default="resources")
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    # When the last confirmation email went out (one per address per 10 minutes, 4.14).
    confirmation_sent_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at_column()
    confirmed_at: Mapped[datetime | None]
    unsubscribed_at: Mapped[datetime | None]


# --- Per organization --------------------------------------------------------------------------------------------


class OrganizationSubscription(OrgScoped, Base):
    __tablename__ = "organization_subscriptions"
    __table_args__ = (
        CheckConstraint(_in("status", SUBSCRIPTION_STATUSES), name="status"),
        CheckConstraint(f"billing_period IS NULL OR {_in('billing_period', BILLING_PERIODS)}", name="billing_period"),
        Index("ix_organization_subscriptions_trial", "status", "trial_ends_at"),
        Index("ix_organization_subscriptions_grace", "status", "grace_ends_at"),
        Index("ix_organization_subscriptions_period", "status", "current_period_end"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), unique=True
    )
    plan_key: Mapped[str] = mapped_column(String(40), ForeignKey("plans.key"))
    status: Mapped[str] = mapped_column(String(20), default="trialing", server_default="trialing")
    trial_started_at: Mapped[datetime | None]
    trial_ends_at: Mapped[datetime | None]
    billing_period: Mapped[str | None] = mapped_column(String(10))
    current_period_start: Mapped[datetime | None]
    current_period_end: Mapped[datetime | None]  # null on an active plan = no end
    members_included: Mapped[int | None] = mapped_column(Integer)
    extra_members: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    grace_ends_at: Mapped[datetime | None]
    locked_at: Mapped[datetime | None]
    cancel_scheduled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    pending_plan_key: Mapped[str | None] = mapped_column(String(40), ForeignKey("plans.key"))
    pending_effective_at: Mapped[datetime | None]
    support_email: Mapped[str | None] = mapped_column(String(254))
    support_url: Mapped[str | None] = mapped_column(Text)
    billing_customer_id: Mapped[str | None] = mapped_column(String(64))
    billing_subscription_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class OrganizationLimitOverride(OrgScoped, Base):
    __tablename__ = "organization_limit_overrides"

    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    limit_key: Mapped[str] = mapped_column(String(60), primary_key=True)
    max: Mapped[int | None] = mapped_column(Integer)  # null = no limit
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class OrganizationFeatureOverride(OrgScoped, Base):
    __tablename__ = "organization_feature_overrides"

    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    feature_key: Mapped[str] = mapped_column(String(60), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean)
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SubscriptionEvent(OrgScoped, Base):
    __tablename__ = "subscription_events"
    __table_args__ = (
        CheckConstraint(_in("kind", EVENT_KINDS), name="kind"),
        Index("ix_subscription_events_org_created", "organization_id", text("created_at DESC")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    organization_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(40))
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str | None] = mapped_column(String(20))
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    actor_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


class OrganizationSlugHistory(OrgScoped, Base):
    __tablename__ = "organization_slug_history"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    slug: Mapped[str] = mapped_column(String(63), unique=True)
    replaced_at: Mapped[datetime] = mapped_column(server_default=func.now())
    replaced_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
