"""The public link and embed pages' data (plan 05 sections 3.36, 6.8 and 6.9; plan 06 sections 3.10, 3.11,
4.3 to 4.6 and 6.4).

A token finds its link (by SHA-256, across workspaces); from then on the database session is scoped to the
link's workspace, so nothing else can be read. What a visitor gets is fixed by the link: the dashboard's
published version, the link's role, its filter mode and, for embeds that limit rows by viewer, the viewer
token's rows. Nothing in a request can widen that.

Unknown, turned off, replaced and deleted links, and links to deleted or archived dashboards, all answer
the same 404 (never say which). Expired links answer 410. A password-protected link answers its name only
until the visitor unlocks it; the unlock is an http-only cookie scoped to the link's API path.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from dataclasses import dataclass
from typing import Any

from fastapi import Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import clock
from app.core.envelope import ApiError
from app.core.passwords import verify_password
from app.core.redis import get_redis
from app.dashboards import service, usage
from app.data import currencies
from app.fx import rates
from app.models import Dashboard, ShareLink, WorkspacePreferences
from app.plans import service as plans
from app.sharing import links as share_links
from app.sharing import origins, policy, tokens, viewer

LINK_GONE = "This link no longer works. Ask the person who shared it for a new one."
LINK_EXPIRED = "This link has expired. Ask the person who shared it for a new one."
PASSWORD_REQUIRED = "Enter the password you were given."  # noqa: S105 (a message, not a password)
PASSWORD_WRONG = "That password isn't right."  # noqa: S105 (a message, not a password)
TOO_MANY_TRIES = "Too many tries. Try again in 15 minutes."

UNLOCK_COOKIE = "dv_unlock"
UNLOCK_SECONDS = 12 * 3600
UNLOCK_TRIES = 5
UNLOCK_WINDOW = 15 * 60
OPEN_DEDUP_SECONDS = 30 * 60


@dataclass
class Visit:
    link: ShareLink
    dashboard: Dashboard
    viewer: viewer.Viewer | None = None


def gone() -> ApiError:
    return ApiError(404, "link_not_found", LINK_GONE)


def find(db: Session, token: str) -> ShareLink | None:
    """The link behind a token, looked up across workspaces; the session is then scoped to its workspace."""
    if not token or len(token) > 128:
        return None
    link = db.scalar(select(ShareLink).where(ShareLink.token_hash == tokens.lookup_hash(token)))
    if link is None:
        return None
    db.info.pop("platform", None)
    db.info["organization_id"] = link.organization_id
    return link


def resolve(db: Session, token: str) -> Visit:
    """A usable link and its dashboard, or 404 link_not_found / 410 link_expired. A locked workspace's links and
    those its plan leaves out (phase 12) show the unavailable page; they stay stored and open again later."""
    link = find(db, token)
    if link is None or not link.is_enabled:
        raise gone()
    if not policy.feature_on(db, share_links.FEATURES[link.kind]) or plans.is_locked(db, link.organization_id):
        raise gone()
    row = db.get(Dashboard, link.dashboard_id)
    if row is None or row.deleted_at is not None or row.is_archived:
        raise gone()
    if link.expires_at is not None and link.expires_at <= clock.now():
        raise ApiError(410, "link_expired", LINK_EXPIRED)
    return Visit(link, row)


# --- Passwords (4.3) ----------------------------------------------------------------------------------------------


def _unlock_signature(link: ShareLink, expires: int) -> str:
    # Bound to the password hash, so changing or removing the password ends every unlock at once.
    message = f"unlock:{link.id}:{expires}:{link.password_hash}"
    digest = hmac.new(get_settings().secret_key.encode(), message.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def unlocked(link: ShareLink, cookie: str | None) -> bool:
    if link.password_hash is None:
        return True
    if not cookie:
        return False
    link_id, _, rest = cookie.partition(".")
    expires_text, _, signature = rest.partition(".")
    if link_id != str(link.id) or not expires_text.isdigit():
        return False
    if int(expires_text) <= int(clock.now().timestamp()):
        return False
    return hmac.compare_digest(signature, _unlock_signature(link, int(expires_text)))


def require_unlocked(visit: Visit, cookie: str | None) -> None:
    if not unlocked(visit.link, cookie):
        raise ApiError(401, "password_required", PASSWORD_REQUIRED)


def unlock(visit: Visit, password: str, ip: str | None, token: str, response: Response) -> None:
    """Check the password; 5 wrong tries per 15 minutes per link and address, then 429."""
    link = visit.link
    if link.password_hash is None:
        return
    r = get_redis()
    key = f"unlock:{link.id}:{ip or '-'}"
    tries = r.get(key)
    if tries is not None and int(tries) >= UNLOCK_TRIES:
        retry = max(int(r.ttl(key)), 1)
        raise ApiError(429, "too_many_attempts", TOO_MANY_TRIES, {"retry_after": retry}, {"Retry-After": str(retry)})
    if not verify_password(link.password_hash, password):
        if int(r.incr(key)) == 1:
            r.expire(key, UNLOCK_WINDOW)
        raise ApiError(401, "password_wrong", PASSWORD_WRONG)
    r.delete(key)
    expires = int(clock.now().timestamp()) + UNLOCK_SECONDS
    response.set_cookie(
        UNLOCK_COOKIE,
        f"{link.id}.{expires}.{_unlock_signature(link, expires)}",
        max_age=UNLOCK_SECONDS,
        path=f"/api/v2/public/dashboards/{token}",
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
    )


# --- Per-viewer rows (4.4) ----------------------------------------------------------------------------------------


def check_viewer(db: Session, visit: Visit, header: str | None) -> None:
    """Embeds that limit rows by viewer open for nobody without a valid token from the customer's server."""
    link = visit.link
    if link.kind != "embed" or not link.viewer_rows_enabled:
        return
    if link.embed_secret_encrypted is None or link.embed_secret_key_version is None:
        raise viewer.invalid()
    secret = tokens.reveal_secret(link.embed_secret_encrypted, link.embed_secret_key_version)
    columns = share_links.limited_columns(db, link)
    visit.viewer = viewer.verify(header, secret, columns, int(clock.now().timestamp()))


def viewer_rows(visit: Visit) -> dict[str, list[Any]] | None:
    return dict(visit.viewer.rows) if visit.viewer else None


def frame_policy(link: ShareLink | None) -> str:
    """The frame-ancestors directive for the page that shows this link."""
    if link is None or link.kind != "embed":
        return origins.frame_ancestors([])
    return origins.frame_ancestors(list(link.trusted_origins or []))


def frame_policy_for_token(db: Session, token: str) -> str:
    return frame_policy(find(db, token))


# --- Filter values (4.3) ------------------------------------------------------------------------------------------


def fixed_values(visit: Visit) -> dict[str, Any]:
    """Filter values the visitor can't change: a locked link's values, then the viewer token's `filters`."""
    out: dict[str, Any] = dict(visit.link.filter_state or {}) if visit.link.filters_mode == "locked" else {}
    if visit.viewer is not None:
        out.update(visit.viewer.filters)
    return out


def effective_values(visit: Visit, sent: dict[str, Any]) -> dict[str, Any]:
    """The filter values a data call runs with. The server ignores what a visitor sends for locked links and
    for public links whose filters are fixed. An embed with fixed filters keeps the values its host page put
    in the address (`?f=`): a convenience, not a boundary; the viewer token's `filters` claim is the boundary."""
    link = visit.link
    if link.filters_mode == "locked" or (link.filters_mode == "fixed" and link.kind == "public"):
        base: dict[str, Any] = {}
    else:
        base = dict(sent)
    base.update(fixed_values(visit))
    return base


# --- Open counts (4.5) --------------------------------------------------------------------------------------------


def count_open(db: Session, visit: Visit, visitor_id: str, tab_key: str | None = None) -> bool:
    """One open per visitor per 30 minutes; the visitor id is a random id the page keeps for the link.

    Phase 13 (plan 13 4.13) adds the per-day rows behind the count: the dashboard's public opens, the page's
    views (`tab_key`) and the link's own day, all without the visitor's identity (`app/dashboards/usage.py`)."""
    link = visit.link
    visitor = visitor_id.strip()
    if not link.count_opens or not visitor or len(visitor) > 64:
        return False
    counted = False
    if get_redis().set(f"opens:{link.id}:{visitor}", "1", nx=True, ex=OPEN_DEDUP_SECONDS):
        db.execute(
            update(ShareLink)
            .where(ShareLink.id == link.id)
            .values(open_count=ShareLink.open_count + 1, last_opened_at=clock.now())
        )
        db.commit()
        counted = True
    return usage.count_public_open(db, link, visit.dashboard, visitor, tab_key) or counted


# --- The definition reply ------------------------------------------------------------------------------------------


def formats(db: Session) -> tuple[str, str]:
    row = db.execute(select(WorkspacePreferences.locale, WorkspacePreferences.currency)).first()
    return (row[0], row[1]) if row else ("en-US", "USD")


def _link_info(visit: Visit) -> dict[str, Any]:
    link = visit.link
    return {
        "kind": link.kind,
        "share": {"id": link.id, "allow_download": link.allow_download, "expires_at": link.expires_at},
        "count_opens": link.count_opens,
        "filters_mode": link.filters_mode,
        "fixed_values": fixed_values(visit),
        "embed": (
            {
                "viewer_rows": link.viewer_rows_enabled,
                "filters_fixed": link.filters_mode != "editable",
                "trusted_origins": list(link.trusted_origins or []),
            }
            if link.kind == "embed"
            else None
        ),
    }


def locked_out(db: Session, visit: Visit) -> dict[str, Any]:
    """A protected link before it is unlocked: its name and nothing else."""
    locale, currency = formats(db)
    return {
        "requires_password": True,
        **_link_info(visit),
        "fixed_values": {},
        "locale": locale,
        "currency": currency,
        "dashboard": {"name": visit.dashboard.name, "description": None, "version": 0, "tabs": [], "settings": {}},
        "tiles": [],
        "filters": [],
    }


def public_out(db: Session, visit: Visit) -> dict[str, Any]:
    document, version = service.public_document(db, visit.dashboard)
    specs = service.tile_specs(db, document)
    locale, currency = formats(db)
    settings = document.get("settings") if isinstance(document.get("settings"), dict) else {}
    board_default = (settings or {}).get("currency")
    return {
        "requires_password": False,
        **_link_info(visit),
        "locale": locale,
        "currency": currency,
        # The currency switcher: its choices (empty when the workspace has no rates) and where it starts.
        "currencies": rates.switch_choices(db, visit.dashboard.organization_id),
        "default_currency": board_default if currencies.known(board_default) else currency,
        "dashboard": service.view_info(document, version),
        "tiles": [service.tile_out(s) for s in specs],
        "filters": service.filters_out(document, specs, service.Columns(db)),
    }
