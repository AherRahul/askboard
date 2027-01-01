"""Request dependencies (plan 6.4): database session, host, signed-in session, CSRF, permissions.

Two kinds of endpoint:
- pre-session (sign-up, sign-in, refresh, links): `require_origin` + `platform_db`;
- signed-in: `current_auth` (any host) or `workspace_auth` (a workspace host). Both check the CSRF
  header on POST, PUT, PATCH and DELETE, and scope the database session to the organization.

Phase 12: on a workspace host, a locked workspace answers 403 `workspace_locked` everywhere but the allow-list of
plan 12 section 4.6 (`lock_allows`), and a right the plan takes away answers 403 `plan_feature`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import audit, clock
from app.core.context import bind_log
from app.core.envelope import ApiError, forbidden
from app.core.hosts import HostInfo, origin_allowed, parse_host
from app.core.security import read_access_token, same
from app.db import new_session
from app.governance import access, catalogue
from app.models import Organization, User, UserSession
from app.plans import registry as plan_registry
from app.plans import service as plans
from app.services import sessions
from app.services.accounts import MembershipInfo, access_for, membership_in

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_FAILED = "Your session needs refreshing. Reload the page."
NOT_SIGNED_IN = "Sign in to continue."


def get_db() -> Iterator[Session]:
    db = new_session()
    try:
        yield db
    finally:
        db.close()


def platform_db(db: Session = Depends(get_db)) -> Session:
    """For pre-session endpoints, which look across organizations on purpose."""
    db.info["platform"] = True
    return db


def host_info(request: Request) -> HostInfo:
    return parse_host(request.headers.get("host", ""), get_settings())


def require_origin(request: Request) -> None:
    """Pre-session endpoints have no CSRF token yet, so they must come from one of our pages."""
    if not origin_allowed(request.headers.get("origin"), get_settings()):
        raise ApiError(403, "csrf_failed", CSRF_FAILED)


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def device_of(request: Request) -> str | None:
    return request.cookies.get(get_settings().device_cookie)


def workspace_by_slug(db: Session, slug: str | None) -> Organization | None:
    if not slug:
        return None
    return db.scalar(select(Organization).where(Organization.slug == slug))


@dataclass
class Auth:
    session: UserSession
    user: User
    membership: MembershipInfo | None
    permissions: list[str]
    access: access.Access = access.NONE

    @property
    def organization(self) -> Organization | None:
        return self.membership.organization if self.membership else None

    @property
    def org_id(self) -> int:
        """The current organization; only call on workspace endpoints."""
        assert self.membership is not None
        return self.membership.organization.id

    def can(self, permission: str) -> bool:
        """Takes a session code or a catalogue key."""
        return catalogue.code_for(permission) in self.permissions


API_PREFIX = "/api/v2"
# What a locked workspace still answers (plan 12 4.6): sign-in and session calls, the plan card, the preferences
# the locked screen formats dates with, and the public endpoints (which never reach here).
LOCK_ALLOWED_PREFIXES = ("/auth/", "/public/")
LOCK_ALLOWED_READS = frozenset({"/workspace/plan", "/workspace/preferences"})


def lock_allows(request: Request) -> bool:
    path = request.url.path
    if path.startswith(API_PREFIX):
        path = path[len(API_PREFIX) :]
    if path.startswith(LOCK_ALLOWED_PREFIXES):
        return True
    return request.method == "GET" and path in LOCK_ALLOWED_READS


def current_auth(request: Request, db: Session = Depends(get_db), host: HostInfo = Depends(host_info)) -> Auth:
    settings = get_settings()
    token = request.cookies.get(settings.access_cookie)
    session_id = read_access_token(token, settings.secret_key, int(clock.now().timestamp())) if token else None
    if session_id is None:
        raise ApiError(401, "not_authenticated", NOT_SIGNED_IN)
    row = db.get(UserSession, session_id)
    if row is None or row.host != host.hostname:
        raise ApiError(401, "not_authenticated", NOT_SIGNED_IN)
    if not sessions.is_live(row):
        if row.revoke_reason == "signed_in_elsewhere":
            raise ApiError(401, "session_revoked", sessions.SIGNED_IN_ELSEWHERE)
        raise ApiError(401, "not_authenticated", NOT_SIGNED_IN)
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise ApiError(401, "not_authenticated", NOT_SIGNED_IN)

    info: MembershipInfo | None = None
    if row.organization_id is not None:
        info = membership_in(db, user.id, row.organization_id)
        if info is None:
            raise ApiError(401, "not_authenticated", NOT_SIGNED_IN)
    if host.is_workspace and (info is None or info.organization.slug != host.slug):
        raise ApiError(401, "not_authenticated", NOT_SIGNED_IN)
    if info is not None and info.organization.is_suspended:
        raise ApiError(403, "workspace_suspended", "This workspace is suspended. Contact your admin.")
    # Phase 12: a locked workspace (its trial or paid period over, grace too) answers only the allow-list. Checked
    # after the suspension, which wins.
    locked_out = info is not None and host.is_workspace and not lock_allows(request)
    if info is not None and locked_out and plans.is_locked(db, info.organization.id):
        raise plans.locked_error(db, info.organization.id)

    if request.method in UNSAFE_METHODS:
        header = request.headers.get("x-csrf-token", "")
        if not header or not same(header, sessions.csrf_for(row)):
            raise ApiError(403, "csrf_failed", CSRF_FAILED)

    if info is not None:
        db.info["organization_id"] = info.organization.id
    bind_log(user_id=user.id, organization_id=info.organization.id if info else None)
    audit.set_actor(user.id, user.email, f"{user.first_name} {user.last_name}".strip())
    found = access_for(db, info)
    auth = Auth(session=row, user=user, membership=info, permissions=sorted(found.codes), access=found)
    db.info["auth"] = auth  # role scopes limit lists and opens (app/governance/reach.py)
    return auth


def workspace_auth(auth: Auth = Depends(current_auth), host: HostInfo = Depends(host_info)) -> Auth:
    """Workspace endpoints answer only on a workspace host."""
    if not host.is_workspace or auth.membership is None:
        raise ApiError(404, "workspace_not_found", "We couldn't find a workspace at this address.")
    return auth


def feature_disabled(feature: str) -> ApiError:
    return ApiError(403, "feature_disabled", f"An admin has switched {feature} off for this workspace.")


def check_permission(auth: Auth, permission: str) -> None:
    """403 `feature_disabled` when the right's part is switched off (owners and admins included, 4.14),
    otherwise 403 `forbidden` when the person lacks it."""
    code = catalogue.code_for(permission)
    if auth.can(code):
        return
    if code in auth.access.plan_off:  # phase 12: the plan doesn't include the feature this right belongs to
        feature = plan_registry.feature_of_right(code)
        if feature is not None:
            raise plans.feature_error(feature)
    found = catalogue.by_code(code)
    if found is not None and found.submodule in auth.access.off:
        raise feature_disabled(access.feature_name(code) or code)
    raise forbidden()


def require(permission: str) -> Callable[..., Auth]:
    """Dependency: the signed-in person must hold this right (a session code or a catalogue key). The right is
    noted on the session so role scopes are checked through it (app/governance/reach.py)."""

    def check(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> Auth:
        check_permission(auth, permission)
        db.info["reach_right"] = permission
        return auth

    return check


def require_any(*permissions: str) -> Callable[[Auth], Auth]:
    """Dependency: any one of these rights will do (audit logs: audit read or roles read)."""

    def check(auth: Auth = Depends(workspace_auth)) -> Auth:
        if any(auth.can(p) for p in permissions):
            return auth
        check_permission(auth, permissions[0])
        return auth

    return check
