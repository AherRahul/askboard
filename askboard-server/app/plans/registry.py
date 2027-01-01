"""What a plan can limit and switch off (plan 12 sections 4.1, 4.2 and 4.5), in one place.

The order of `LIMITS` is the order of `limits` in `GET /workspace/plan` and of the tiles on the plan card;
`PLAN_FEATURES` follows the pricing page's list. The migration that seeds the plan tables (0015) holds a frozen copy
of `PLAN_DEFAULTS`; change both together.

Each count limit has a counter that runs in any session (it filters by organization itself), so `check_limit` can
count inside the transaction that is about to add one more.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import Chart, Connection, Dashboard, Dataset, Invitation, Membership, Role

Counter = Callable[[Session, int], int]


@dataclass(frozen=True)
class LimitSpec:
    key: str
    name: str  # the tile label
    kind: str  # "count" (objects of a kind) or "cap" (clamps a setting)
    unit: str | None = None
    group: str | None = None
    noun: str = ""  # the refusal's "{max} {noun}"
    counter: Counter | None = None


@dataclass(frozen=True)
class FeatureSpec:
    key: str
    label: str  # as the pricing page lists it
    group: str  # "Integrations", "Services" or "Team chat"


def _scalar(db: Session, statement: Any) -> int:
    return int(db.scalar(statement.execution_options(skip_org_scope=True)) or 0)


def count_members(db: Session, organization_id: int) -> int:
    """Active members plus pending invitations that haven't expired (an invitation holds its place from when it is
    sent; accepting it doesn't count again, and an expired one frees it)."""
    members = _scalar(
        db,
        select(func.count())
        .select_from(Membership)
        .where(Membership.organization_id == organization_id, Membership.is_active.is_(True)),
    )
    invited = _scalar(
        db,
        select(func.count())
        .select_from(Invitation)
        .where(
            Invitation.organization_id == organization_id,
            Invitation.status == "pending",
            Invitation.expires_at > clock.now(),
        ),
    )
    return members + invited


def count_roles(db: Session, organization_id: int) -> int:
    """Custom roles, active or not; the two system roles aren't counted (`used: 0` with only them)."""
    return _scalar(
        db,
        select(func.count())
        .select_from(Role)
        .where(Role.organization_id == organization_id, Role.is_system.is_(False)),
    )


def count_databases(db: Session, organization_id: int) -> int:
    return _scalar(
        db, select(func.count()).select_from(Connection).where(Connection.organization_id == organization_id)
    )


def count_datasets(db: Session, organization_id: int) -> int:
    return _scalar(db, select(func.count()).select_from(Dataset).where(Dataset.organization_id == organization_id))


def count_charts(db: Session, organization_id: int) -> int:
    return _scalar(db, select(func.count()).select_from(Chart).where(Chart.organization_id == organization_id))


def count_dashboards(db: Session, organization_id: int) -> int:
    """Dashboards in use or archived; deleted ones (in the 30-day bin) no longer count."""
    return _scalar(
        db,
        select(func.count())
        .select_from(Dashboard)
        .where(Dashboard.organization_id == organization_id, Dashboard.deleted_at.is_(None)),
    )


def count_chat_channels(db: Session, organization_id: int) -> int:
    """Team chat channels (phase 13 4.2): public and private, archived ones included."""
    from app.models import ChatConversation

    return _scalar(
        db,
        select(func.count())
        .select_from(ChatConversation)
        .where(ChatConversation.organization_id == organization_id, ChatConversation.kind == "channel"),
    )


LIMITS: tuple[LimitSpec, ...] = (
    LimitSpec("members", "Members", "count", noun="members", counter=count_members),
    LimitSpec("roles", "Custom roles", "count", noun="custom roles", counter=count_roles),
    LimitSpec("databases", "Sources", "count", noun="sources", counter=count_databases),
    LimitSpec("datasets", "Datasets", "count", noun="datasets", counter=count_datasets),
    LimitSpec("charts", "Charts", "count", noun="charts", counter=count_charts),
    LimitSpec("dashboards", "Boards", "count", noun="boards", counter=count_dashboards),
    LimitSpec(
        "chat_channels", "Chat channels", "count", group="Team chat", noun="chat channels", counter=count_chat_channels
    ),
    LimitSpec("chat_history_days", "Chat history", "cap", unit="days", group="Team chat"),
    LimitSpec("chat_all_mentions_per_day", "@all per day", "cap", unit="per day", group="Team chat"),
    LimitSpec("chat_group_dm_max_members", "Group message size", "cap", unit="people", group="Team chat"),
)
LIMITS_BY_KEY = {spec.key: spec for spec in LIMITS}

PLAN_FEATURES: tuple[FeatureSpec, ...] = (
    FeatureSpec("integration.smtp", "Own email server (SMTP)", "Integrations"),
    FeatureSpec("integration.slack", "Slack", "Integrations"),
    FeatureSpec("integration.whatsapp", "WhatsApp", "Integrations"),
    FeatureSpec("integration.ai", "AI & LLM services", "Integrations"),
    FeatureSpec("service.public_links", "Public board links", "Services"),
    FeatureSpec("service.embedding", "Embedded boards", "Services"),
    FeatureSpec("service.pdf_export", "PDF export", "Services"),
    FeatureSpec("service.scheduled_reports", "Scheduled digests", "Services"),
    FeatureSpec("service.file_uploads", "File uploads", "Services"),
    FeatureSpec("service.imported_datasets", "Imported datasets", "Services"),
    FeatureSpec("service.api_keys", "Personal API keys", "Services"),
    FeatureSpec("chat.email", "Chat email notifications", "Team chat"),
    FeatureSpec("chat.push", "Chat push notifications", "Team chat"),
)
FEATURES_BY_KEY = {spec.key: spec for spec in PLAN_FEATURES}

# Rights that only make sense while a plan feature is on (plan 12 section 4.5, Phase 07 4.3 step 4): with the
# feature off they drop out of everyone's effective rights and show `plan_off` in GET /permissions. Session codes
# as the access catalogue spells them.
#
# Only rights that belong to the feature alone are listed. The other features are parts of rights that cover more
# (Slack, WhatsApp and SMTP are settings under Organization Settings; links and embeds come with Manage Dashboards;
# reports share Manage Alerts & Reports with alerts; uploads share Manage Database Connections; personal keys share
# Connect AI Clients with signed-in apps), so their endpoints check the feature itself (`require_plan_feature`).
PLAN_FEATURE_RIGHTS: dict[str, tuple[str, ...]] = {
    "integration.ai": ("insight_ai.use", "insight_ai.configure"),
    "service.pdf_export": ("dashboards.export.pdf",),
}


def feature_of_right(code: str) -> str | None:
    """The plan feature a right depends on, if any."""
    for key, codes in PLAN_FEATURE_RIGHTS.items():
        if code in codes:
            return key
    return None


# The plans we offer (4.1). Limits not listed are null (no limit); features not listed are on.
PLAN_DEFAULTS: dict[str, dict[str, Any]] = {
    "free_tier": {
        "name": "Free tier", "is_trial": True, "trial_days": 14, "grace_days": 7, "sort_order": 1,
        "limits": {}, "features": {},
    },
    "team": {
        "name": "Team plan", "is_trial": False, "trial_days": None, "grace_days": 7, "sort_order": 2,
        # Placeholders until real numbers are set (plan 12 4.1).
        "limits": {
            "members": 5, "roles": 10, "databases": 10, "datasets": 100, "charts": 500, "dashboards": 100,
            "chat_channels": 50, "chat_all_mentions_per_day": 10, "chat_group_dm_max_members": 8,
        },
        "features": {},
    },
    "enterprise": {
        "name": "Enterprise", "is_trial": False, "trial_days": None, "grace_days": 7, "sort_order": 3,
        "limits": {}, "features": {},
    },
}  # fmt: skip
TRIAL_PLAN = "free_tier"
BILLING_PERIODS = ("monthly", "yearly")
