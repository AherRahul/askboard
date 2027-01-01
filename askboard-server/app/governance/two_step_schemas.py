"""Request and reply shapes for two-step sign-in, the two-step policy and the signed-in devices list
(plan 07 sections 6.3, 6.9 and 6.10). Field names follow the plan's replies."""

from __future__ import annotations

from pydantic import BaseModel

from app.schemas import LoginOut, Model, UtcDatetime

# --- The signed-in person's two-step sign-in -----------------------------------------------------------------


class RequiredByOut(Model):
    """A workspace of the person's that requires two-step sign-in."""

    slug: str
    name: str


class TwoStepOut(Model):
    """GET /me/two-step (from phase 00: enabled, enabled_at, recovery_codes_left, required_by)."""

    enabled: bool
    enabled_at: UtcDatetime | None
    recovery_codes_left: int
    required_by: list[RequiredByOut]
    # Also: whether this sign-in passed a code (or set two-step up), and whether it used a recovery code
    # (the "You used a recovery code" banner), and when wrong codes have locked code entry.
    this_session_passed: bool = False
    used_recovery_code: bool = False
    locked_until: UtcDatetime | None = None


class TwoStepSetupOut(Model):
    """POST /me/two-step/setup: the new secret, shown once, waiting 10 minutes for its first code."""

    secret: str  # base32 in groups of 4, as shown under the QR code
    otpauth_uri: str
    expires_at: UtcDatetime
    account: str
    issuer: str


class TwoStepCodeIn(BaseModel):
    code: str | None = None


class TwoStepEnabledOut(Model):
    enabled: bool
    recovery_codes: list[str]


class RecoveryCodesOut(Model):
    recovery_codes: list[str]


class TwoStepDisabledOut(Model):
    enabled: bool


# --- At sign-in (public; the challenge token stands in for the session) --------------------------------------


class ChallengeIn(BaseModel):
    challenge_token: str | None = None


class ChallengeVerifyIn(BaseModel):
    challenge_token: str | None = None
    code: str | None = None
    recovery_code: str | None = None


class ChallengeEnableIn(BaseModel):
    challenge_token: str | None = None
    code: str | None = None


class ForcedSetupOut(TwoStepSetupOut):
    """POST /auth/two-step/setup: the setup secret, and the workspace that asks for it."""

    workspace_name: str | None
    reason: str  # 'required' or 'reset'


class TwoStepLoginOut(LoginOut):
    """The phase 00 sign-in reply, plus what two-step adds: the codes left after a recovery code was used,
    or the new recovery codes after a forced setup (shown once)."""

    recovery_codes_left: int | None = None
    recovery_codes: list[str] | None = None


# --- The workspace's policy ----------------------------------------------------------------------------------


class TwoStepPolicyOut(Model):
    """GET /workspace/two-step-policy."""

    required: bool
    members: int
    members_with_two_step: int
    you_have_two_step: bool
    this_session_passed: bool


class TwoStepPolicyIn(BaseModel):
    required: bool | None = None


# --- Signed-in devices ---------------------------------------------------------------------------------------


class SignedInDeviceOut(Model):
    """One sign-in (a session family: the root-host session and the workspace sessions it handed off to)."""

    id: str
    device: str
    ip: str | None
    last_seen_at: UtcDatetime
    signed_in_at: UtcDatetime
    current: bool
    workspaces: list[str]
