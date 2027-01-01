"""Team chat background work (plan 13 sections 4.3, 4.7 and 7.1 tasks 2, 9 and 11).

- `dataviz.chat.email` (queue `alerts`, compose's `worker-auto`): the email for an unseen mention or message, run
  `email_delay_minutes` after the notification was made (`app/chat/notify.py`).
- `dataviz.chat.rekey` (default queue): re-seal older messages after Rotate key (`app/chat/keys.py`).
- `dataviz.chat.nightly` (beat, default queue): retention ("Older messages are deleted for good.") and resuming a key
  rotation a stopped worker left unfinished.

Tests run with `jobs_runner = "thread"`: work without a delay runs in a thread; delayed work is skipped (the tests
call the function themselves after moving the clock).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import clock
from app.db import new_session, platform_session
from app.models import ChatKey, ChatMessage

log = logging.getLogger("dataviz.chat")

QUEUES = {"dataviz.chat.email": "alerts"}


def dispatch(task: str, args: list[Any], countdown: int = 0) -> None:
    """Hand work to Celery (a thread in tests, which skip delayed work)."""
    if get_settings().jobs_runner == "thread":
        if countdown:
            return
        targets: dict[str, Callable[..., None]] = {"dataviz.chat.rekey": _rekey, "dataviz.chat.email": _email}
        target = targets[task]
        threading.Thread(target=target, args=tuple(args), daemon=True, name=task).start()
        return
    from app.worker import celery_app

    celery_app.send_task(task, args=args, queue=QUEUES.get(task), countdown=countdown or None)


def _rekey(organization_id: int) -> None:
    from app.chat.keys import rekey

    rekey(organization_id)


def _email(organization_id: int, notification_id: int) -> None:
    from app.chat.notify import send_email

    send_email(organization_id, notification_id)


# --- Retention (4.3) --------------------------------------------------------------------------------------------------


def retention_for(db: Session, organization_id: int) -> int:
    """The effective "Keep messages for" in days (0 = for ever), the plan's history cap applied."""
    from app.chat import settings

    return int(settings.config(db, organization_id)["retention_days"])


def apply_retention(db: Session, organization_id: int) -> int:
    """Delete this workspace's messages older than its retention, for good (their mentions and notifications go with
    them: the notification rows cascade). Returns how many."""
    days = retention_for(db, organization_id)
    if days <= 0:
        return 0
    cutoff = clock.now() - timedelta(days=days)
    result = db.execute(
        delete(ChatMessage)
        .where(ChatMessage.organization_id == organization_id, ChatMessage.created_at < cutoff)
        .execution_options(synchronize_session=False, skip_org_scope=True)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


def nightly() -> dict[str, int]:
    """Every workspace that has chat: retention, then any unfinished key rotation."""
    from app.chat import keys

    with platform_session() as db:
        organizations = [int(o) for o in db.scalars(select(ChatKey.organization_id).group_by(ChatKey.organization_id))]
    deleted = 0
    for organization_id in organizations:
        db = new_session()
        db.info["organization_id"] = organization_id
        try:
            deleted += apply_retention(db, organization_id)
            db.commit()
        except Exception:
            db.rollback()
            log.exception("chat.retention_failed", extra={"organization_id": organization_id})
        finally:
            db.close()
    resumed = 0
    for organization_id in keys.unfinished():
        keys.rekey(organization_id)
        resumed += 1
    return {"workspaces": len(organizations), "deleted": deleted, "rotations_resumed": resumed}


def message_count(db: Session, organization_id: int) -> int:
    return int(db.scalar(select(func.count()).where(ChatMessage.organization_id == organization_id)) or 0)
