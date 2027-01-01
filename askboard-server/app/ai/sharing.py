"""Shared conversations (plan 08 section 4.12): a reader of a shared chat sees only the data their own rights
allow.

`is_shared` makes a conversation readable by every active member who holds `insight_ai.use`; only its creator can
ask, rename, change scope or delete. Each answer stores, per source it used, the creator's security fingerprint
(`ai_messages.source_fingerprints`, keyed "{source_type}:{source_id}"). For another reader we compute their
fingerprint per source (agent B's `app.ai.results.fingerprint_for`); when any differs, the answer's text and data
blocks are replaced with HIDDEN_TEXT, and charts and tables are re-run under the reader's rules from their stored
query specs (`app.ai.results.reader_view`). Approval links are personal and never shown to a reader.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy.orm import Session

from app.ai.codes import signer_for
from app.core.logging import get_logger
from app.models import AiMessage

if TYPE_CHECKING:
    from app.api.deps import Auth

log = get_logger("dataviz.ai.sharing")

HIDDEN_TEXT = "This answer used data you can't see the same way."
HIDDEN_CHART = "This chart used data you can't see."
DATA_BLOCKS = frozenset({"chart", "table"})
PERSONAL_KEYS = ("token", "approval_url")


def _fingerprint(db: Session, auth: Auth, source_type: str, source_id: int | None) -> str | None:
    try:
        from app.ai.results import fingerprint_for
    except ImportError:  # agent B's module not there yet: treat every source as different
        return None
    return fingerprint_for(db, auth, source_type, source_id)


def same_view(db: Session, auth: Auth, message: AiMessage) -> bool:
    """Whether the reader's fingerprint matches the asker's for every source the answer used."""
    for key, stored in (message.source_fingerprints or {}).items():
        source_type, _, raw_id = str(key).partition(":")
        source_id = int(raw_id) if raw_id.isdigit() else None
        if _fingerprint(db, auth, source_type, source_id) != stored:
            return False
    return True


def _rerun(db: Session, auth: Auth, block: dict[str, Any]) -> dict[str, Any]:
    """A chart or table block with the reader's rows, or a refused block when they can't see its source."""
    result_id = signer_for(auth.org_id).try_decode("result", block.get("result"))
    view: dict[str, Any] | None = None
    if result_id is not None:
        try:
            from app.ai.results import reader_view

            view = reader_view(db, auth, result_id)
        except ImportError:
            view = None
    if view is None:
        return {"type": "refused", "tool": "render_chart", "reason": HIDDEN_CHART}
    return {
        **block,
        "columns": view.get("columns", []),
        "rows": view.get("rows", []),
        "row_count": view.get("row_count"),
    }


def _without_personal(block: dict[str, Any]) -> dict[str, Any]:
    if block.get("type") == "approval":
        return {k: v for k, v in block.items() if k not in PERSONAL_KEYS}
    return block


def reader_parts(
    db: Session, auth: Auth, message: AiMessage, steps: list[dict[str, Any]]
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    """(content, blocks, steps) of an assistant message as a reader who isn't the asker sees it."""
    blocks = [_without_personal(b) for b in (message.blocks or []) if isinstance(b, dict)]
    if same_view(db, auth, message):
        return message.content, blocks, steps
    shown = [_rerun(db, auth, b) if b.get("type") in DATA_BLOCKS else b for b in blocks]
    hidden_steps = [{k: v for k, v in s.items() if k != "row_count"} for s in steps]
    return HIDDEN_TEXT, shown, hidden_steps
