"""Reply and request shapes. Field names follow the API contract in plan section 6.

Request bodies use loose optional fields on purpose: the endpoints check them and answer with the plan's
own messages ("This field is required.", "Enter a valid email address."...) instead of pydantic's.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, PlainSerializer


def _iso_z(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


# ISO 8601 in UTC with microseconds, always ending in Z (plan 4.13).
UtcDatetime = Annotated[datetime, PlainSerializer(_iso_z, return_type=str, when_used="json")]


class Model(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Shared objects ---------------------------------------------------------------------------


class UserOut(Model):
    id: int
    salutation: str
    first_name: str
    last_name: str
    email: str
    mobile_number: str | None
    is_active: bool
    is_email_verified: bool
    email_verified_at: UtcDatetime | None
    is_otp_verified: bool
    otp_verified_at: UtcDatetime | None
    mfa_enabled_at: UtcDatetime | None
    created_at: UtcDatetime
    updated_at: UtcDatetime


class OrganizationOut(Model):
    id: int
    name: str
    slug: str
    status: str
    is_active: bool
    is_suspended: bool
    suspended_at: UtcDatetime | None
    suspended_by: int | None
    suspension_reason: str | None
    created_at: UtcDatetime
    updated_at: UtcDatetime


class OrganizationChoice(Model):
    id: int
    name: str
    slug: str
    status: str
    roles: list[str]
    is_current: bool


class RoleRef(Model):
    id: int
    name: str


class ProfileOut(Model):
    theme: str


class SessionOut(Model):
    session_id: str
    idle_expires_at: UtcDatetime
    absolute_expires_at: UtcDatetime


class MeOut(Model):
    user: UserOut
    profile: ProfileOut
    organization: OrganizationOut | None
    roles: list[RoleRef]
    permissions: list[str]
    # Phase 07 (4.12): remind the person to confirm their email, when the workspace asks for that.
    requires_email_verification: bool = False


# --- Auth -------------------------------------------------------------------------------------


class RefreshOut(Model):
    csrf_token: str
    session: SessionOut
    me: MeOut


class LoginOut(Model):
    user: UserOut
    organization: OrganizationOut | None
    organizations: list[OrganizationChoice]
    requires_organization_selection: bool
    requires_email_verification: bool
    permissions: list[str]
    roles: list[RoleRef]
    profile: ProfileOut
    csrf_token: str
    session: SessionOut


class SignupStatusOut(Model):
    open: bool
    message: str | None
    support_email: str | None
    support_url: str | None


class WorkspaceAddressOut(Model):
    slug: str
    url: str
    available: bool


class SignupOrganizationIn(BaseModel):
    name: str | None = None


class SignupUserIn(BaseModel):
    email: str | None = None
    password: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    mobile_number: str | None = None


class SignupIn(BaseModel):
    organization: SignupOrganizationIn = SignupOrganizationIn()
    user: SignupUserIn = SignupUserIn()


class SignupOut(Model):
    organization: OrganizationOut
    user: UserOut
    email_verification_required: bool
    mobile_verification_required: bool
    verification_token: str
    code_expires_at: UtcDatetime
    resend_available_at: UtcDatetime


class VerifyIn(BaseModel):
    verification_token: str | None = None
    channel: str | None = "email"
    code: str | None = None


class VerifyOut(Model):
    is_email_verified: bool
    is_otp_verified: bool
    done: bool


class ResendIn(BaseModel):
    verification_token: str | None = None
    channel: str | None = "email"


class CodeTimesOut(Model):
    code_expires_at: UtcDatetime
    resend_available_at: UtcDatetime


class LoginIn(BaseModel):
    email: str | None = None
    password: str | None = None
    remember: bool = False
    organization_slug: str | None = None


class HandoffIn(BaseModel):
    next: str | None = "/app"
    organization_id: int | None = None


class UrlOut(Model):
    url: str


class CodeIn(BaseModel):
    code: str | None = None


class TokenIn(BaseModel):
    token: str | None = None


class WorkspaceInfoOut(Model):
    name: str
    slug: str
    url: str
    moved: bool


class EmailIn(BaseModel):
    email: str | None = None
    organization_slug: str | None = None


class ResetPasswordIn(BaseModel):
    token: str | None = None
    password: str | None = None


class Empty(Model):
    pass


# --- Me ---------------------------------------------------------------------------------------


class MePatchIn(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    mobile_number: str | None = None


class PasswordChangeIn(BaseModel):
    current_password: str | None = None
    new_password: str | None = None


# --- Public and workspace ---------------------------------------------------------------------


class MaintenanceOut(Model):
    enabled: bool
    message: str | None
    until: UtcDatetime | None


class PublicStatusOut(Model):
    maintenance: MaintenanceOut


class AnnouncementOut(Model):
    id: int
    level: str
    message: str
    link_url: str | None
    starts_at: UtcDatetime
    ends_at: UtcDatetime | None


class PreferencesOut(Model):
    timezone: str
    week_start: int
    fiscal_start: int
    currency: str
    locale: str
    default_dataset_mode: str
    brand_logo_url: str


class PreferencesIn(BaseModel):
    timezone: Any = None
    week_start: Any = None
    fiscal_start: Any = None
    currency: Any = None
    locale: Any = None
    default_dataset_mode: Any = None


class CurrencyOption(Model):
    code: str
    symbol: str
    name: str
    label: str
    minor_units: int = 2


class LocaleOption(Model):
    code: str
    name: str


class NumberedOption(Model):
    value: int
    label: str


class PreferenceOptionsOut(Model):
    timezones: list[str]
    currencies: list[CurrencyOption]
    locales: list[LocaleOption]
    fiscal_months: list[NumberedOption]
    week_days: list[NumberedOption]


class SettingOut(Model):
    key: str
    value: str | None
    is_secret: bool
    is_set: bool
    is_default: bool = False  # phase 07: no stored value, the default is shown


class SettingIn(BaseModel):
    key: str
    value: str | None = None


class StatsCounts(Model):
    dashboards: int
    charts: int
    datasets: int
    members: int
    roles: int
    databases: int
    saved_queries: int


class ActivityDay(Model):
    date: str
    count: int
    success: int
    failed: int


class StatsOut(Model):
    stats: StatsCounts
    activity: list[ActivityDay]
    success_rate: int | float
    average_response_time_ms: int


class PlanRef(Model):
    key: str
    name: str


class PlanLimit(Model):
    key: str
    name: str
    used: int | None
    max: int | None
    kind: str
    unit: str | None
    group: str | None


class PlanSupport(Model):
    email: str | None
    url: str | None


class PlanOut(Model):
    plan: PlanRef
    status: str
    trialing: bool
    free_tier: bool
    trial_ends_at: UtcDatetime | None
    current_period_end: UtcDatetime | None
    grace_ends_at: UtcDatetime | None
    locked: bool
    locked_at: UtcDatetime | None
    cancel_scheduled: bool
    pending_plan_name: str | None
    support: PlanSupport
    limits: list[PlanLimit]
    features: dict[str, bool]
    # Additional fields (plan 12 6.1).
    grace_days: int = 7
    pending_effective_at: UtcDatetime | None = None
    members_included: int | None = None
    extra_members: int = 0
    billing_period: str | None = None


class MemberOut(UserOut):
    roles: list[RoleRef]
    joined_at: UtcDatetime
    last_seen_at: UtcDatetime | None


class ChatUnreadOut(Model):
    conversations: list[dict[str, Any]]
    badge: int
    mentions: int
