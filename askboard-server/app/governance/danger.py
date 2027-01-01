"""Danger zone, where a workspace is suspended or deleted (plan 07 sections 3.21, 4.16, 5.15 and 6.11).

Who may: a member whose membership has `can_suspend_organization` or `can_delete_organization`. These aren't
catalogue rights; the platform sets them (`python -m app.cli grant-danger-rights`). Everyone else gets 403
`danger_not_allowed` and sees both buttons disabled.

Both need the workspace's exact name (case-sensitive) and a reason. Suspending signs everyone out and blocks
the workspace until support reactivates it (`python -m app.cli reactivate-workspace`); nothing is changed. Deleting
marks it `deleting`, signs everyone out, keeps a platform record (`organization_deletions`) and leaves the rest to
a Celery task that deletes the organization row (every workspace table cascades from it) and its stored files
(the `org_{id}`, `ai/{id}` and `workflows/{id}` folders).
The slug stays reserved for 30 days.
"""

from __future__ import annotations

import logging
import shutil
from datetime import timedelta
from typing import TYPE_CHECKING

from sqlalchemy import delete, exists, select, update
from sqlalchemy.orm import Session

from app.core import audit, clock
from app.core.envelope import ApiError, validation_error
from app.db import platform_session
from app.governance.schemas import DangerIn, DangerRightsOut
from app.models import Organization, OrganizationDeletion, UserSession

if TYPE_CHECKING:
    from app.api.deps import Auth

log = logging.getLogger(__name__)

NOT_ALLOWED = "You aren't allowed to do this. Contact Askboard support."
MISMATCH = "Type the workspace name exactly as shown."
REASON_LENGTH = "Give a reason of 10 to 500 characters."
SLUG_HOLD = timedelta(days=30)


def rights(auth: Auth) -> DangerRightsOut:
    membership = auth.membership.membership if auth.membership else None
    return DangerRightsOut(
        can_suspend=bool(membership and membership.can_suspend_organization),
        can_delete=bool(membership and membership.can_delete_organization),
    )


def _checked(auth: Auth, body: DangerIn, allowed: bool) -> tuple[Organization, str]:
    if not allowed:
        raise ApiError(403, "danger_not_allowed", NOT_ALLOWED)
    organization = auth.organization
    assert organization is not None
    reason = (body.reason or "").strip()
    if not 10 <= len(reason) <= 500:
        raise validation_error({"reason": REASON_LENGTH})
    if (body.confirm_name or "") != organization.name:
        raise ApiError(400, "confirmation_mismatch", MISMATCH, {"fields": {"confirm_name": MISMATCH}})
    return organization, reason


def _sign_everyone_out(db: Session, organization_id: int, reason: str) -> None:
    db.execute(
        update(UserSession)
        .where(UserSession.organization_id == organization_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=clock.now(), revoke_reason=reason)
    )


def suspend(db: Session, auth: Auth, body: DangerIn) -> None:
    organization, reason = _checked(auth, body, rights(auth).can_suspend)
    organization.status = "suspended"
    organization.is_suspended = True
    organization.suspended_at = clock.now()
    organization.suspended_by = auth.user.id
    organization.suspension_reason = reason
    _sign_everyone_out(db, organization.id, "workspace_suspended")
    audit.write(db, organization_id=organization.id, action="suspend", entity_type="organization",
                entity_id=organization.id, after={"reason": reason})  # fmt: skip


def request_delete(db: Session, auth: Auth, body: DangerIn) -> OrganizationDeletion:
    organization, reason = _checked(auth, body, rights(auth).can_delete)
    organization.status = "deleting"
    _sign_everyone_out(db, organization.id, "workspace_deleted")
    audit.write(db, organization_id=organization.id, action="delete", entity_type="organization",
                entity_id=organization.id, after={"reason": reason})  # fmt: skip
    record = OrganizationDeletion(
        organization_id=organization.id,
        organization_name=organization.name,
        slug=organization.slug,
        requested_by=auth.user.id,
        requested_by_email=auth.user.email,
        reason=reason,
    )
    db.add(record)
    db.flush()
    return record


def run_delete(deletion_id: int) -> str:
    """The Celery side: delete the organization row (its tables cascade) and its stored files."""
    with platform_session() as db:
        record = db.get(OrganizationDeletion, deletion_id)
        if record is None or record.status not in ("pending", "failed"):
            return "skipped"
        record.status = "running"
        db.commit()
        try:
            db.execute(delete(Organization).where(Organization.id == record.organization_id))
            record.status = "done"
            record.error = None
            record.completed_at = clock.now()
            db.commit()
        except Exception as exc:  # the record says what went wrong; support can run it again
            db.rollback()
            record = db.get(OrganizationDeletion, deletion_id)
            assert record is not None
            record.status = "failed"
            record.error = str(exc)[:2000]
            db.commit()
            log.exception("workspace delete failed", extra={"organization_id": record.organization_id})
            return "failed"
    _remove_files(record.organization_id)
    return "done"


def _remove_files(organization_id: int) -> None:
    """Every folder the workspace keeps files in: connection files, datasets, exports and Python Lab under
    `org_{id}/`, Insight AI attachments under `ai/{id}/` and workflow upload files under `workflows/{id}/`."""
    from app.connections.files import storage_root

    root = storage_root()
    for folder in (root / f"org_{organization_id}", root / "ai" / str(organization_id),
                   root / "workflows" / str(organization_id)):  # fmt: skip
        shutil.rmtree(folder, ignore_errors=True)


def slug_on_hold(db: Session, slug: str) -> bool:
    """A deleted workspace's slug can't be taken for 30 days."""
    since = clock.now() - SLUG_HOLD
    return bool(
        db.scalar(select(exists().where(OrganizationDeletion.slug == slug, OrganizationDeletion.requested_at >= since)))
    )


def reactivate(db: Session, slug: str) -> Organization:
    """The CLI's `reactivate-workspace`: undo a suspension (support only)."""
    organization = db.scalar(select(Organization).where(Organization.slug == slug))
    if organization is None:
        raise LookupError(f"No workspace with the slug {slug!r}.")
    if organization.status == "deleting":
        raise LookupError("That workspace is being deleted.")
    organization.status = "active"
    organization.is_suspended = False
    organization.suspended_at = None
    organization.suspended_by = None
    organization.suspension_reason = None
    audit.write(db, organization_id=organization.id, action="reactivate", entity_type="organization",
                entity_id=organization.id, actor={"actor_type": "system"})  # fmt: skip
    return organization


def dispatch(deletion_id: int) -> None:
    from app.worker import celery_app

    celery_app.send_task("dataviz.governance.delete_workspace", args=[deletion_id])
