"""Indexing a document file (plan 13 section 4.9): status `queued` -> `indexing` -> `ready` or `failed`.

The work runs on the Celery `documents` queue (compose's `worker-data`), or in a thread of the process when the
`jobs_runner` setting is "thread" (tests). It reads the stored file's text per page (app/documents/text.py), cuts
each page into overlapping chunks, and stores them; Postgres fills each chunk's `tsvector` itself (a generated
column). A failure keeps the row with `failed` and the reason the file table shows ("Failed: {reason}").
"""

from __future__ import annotations

import threading

from sqlalchemy import delete, insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.config import get_settings
from app.core import clock
from app.core.logging import get_logger
from app.db import new_session, platform_session
from app.documents import service
from app.documents import text as doctext
from app.models import DocumentChunk, DocumentFile

log = get_logger("dataviz.documents")


def dispatch(file_id: int) -> None:
    """Queue one file for indexing."""
    if get_settings().jobs_runner == "thread":
        threading.Thread(target=index_file, args=(file_id,), daemon=True, name=f"document-{file_id}").start()
        return
    from app.worker import celery_app

    celery_app.send_task("dataviz.documents.index_file", args=[file_id], queue="documents")


def pages_of(row: DocumentFile) -> list[str]:
    path = service.path_of(row)
    if row.media_type == doctext.PDF:
        return doctext.pdf_pages(path)
    content = doctext.decode(path.read_bytes())
    if content is None:
        raise doctext.ExtractFailed(doctext.UNREADABLE)
    return doctext.text_pages(content)


def index_file(file_id: int) -> str:
    """Index one file; returns its final status (or "gone" when the file was deleted meanwhile)."""
    with platform_session() as platform:
        found = platform.get(DocumentFile, file_id)
        if found is None or found.status not in ("queued", "indexing"):
            return "gone" if found is None else found.status
        organization_id = found.organization_id
    db = new_session()
    db.info["organization_id"] = organization_id
    try:
        row = db.get(DocumentFile, file_id)
        if row is None:
            return "gone"
        row.status, row.error = "indexing", None
        db.commit()
        try:
            pages = pages_of(row)
            pieces = doctext.chunks(pages)
        except doctext.ExtractFailed as failed:
            row.status, row.error, row.indexed_at = "failed", failed.message, clock.now()
            db.commit()
            return "failed"
        except Exception:
            log.exception("documents.index_failed", file_id=file_id)
            row.status, row.error, row.indexed_at = "failed", doctext.UNREADABLE, clock.now()
            db.commit()
            return "failed"
        try:
            db.execute(delete(DocumentChunk).where(DocumentChunk.file_id == row.id))
            if pieces:
                db.execute(
                    insert(DocumentChunk),
                    [
                        {
                            "organization_id": organization_id,
                            "collection_id": row.collection_id,
                            "file_id": row.id,
                            "page": c.page,
                            "ordinal": c.ordinal,
                            "text": c.text,
                        }
                        for c in pieces
                    ],
                )
            row.page_count = len(pages)
            row.status, row.error, row.indexed_at = "ready", None, clock.now()
            db.commit()
        except (IntegrityError, StaleDataError):  # the file was deleted while it was read
            db.rollback()
            return "gone"
        return "ready"
    finally:
        db.close()
