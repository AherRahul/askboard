"""Collections and files: the rules behind the Documents API (plan 13 sections 3.10 to 3.12, 4.9 and 6.11).

Every function takes a session already scoped to the workspace (phase 00's org scoping), so another workspace's
ids are simply not found (404).

Limits (plan 4.9): files up to 25 MB and 500 pages, 200 files per collection, 50 collections per
workspace. The same file twice in a collection (same SHA-256) is refused. Files are stored at
`{storage_root}/org_{org}/documents/{collection}/{file}.{ext}` and indexed on the `documents` queue
(app/documents/indexing.py). Deleting a file or a collection removes its chunks and stored file at once, and
conversations that had chosen it drop it silently.
"""

from __future__ import annotations

import hashlib
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import IO, Any

from pydantic import BaseModel
from sqlalchemy import case, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import audit, clock
from app.core.envelope import REQUIRED, ApiError, not_found, validation_error
from app.documents import text as doctext
from app.models import AiConversation, DocumentChunk, DocumentCollection, DocumentFile, User

MAX_FILE_MB = 25
MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024
MAX_FILES_PER_COLLECTION = 200
MAX_COLLECTIONS = 50
NAME_MAX = 120
SEARCH_DEFAULT = 6
SEARCH_MAX = 12
CHUNK = 1024 * 1024

NAME_TAKEN = "A collection with this name already exists."
TOO_MANY_COLLECTIONS = f"A workspace can have up to {MAX_COLLECTIONS} collections."
NOT_A_DOCUMENT = "{name} isn't a PDF, text or Markdown file."
TOO_LARGE = f"{{name}} is larger than {MAX_FILE_MB} MB."
DUPLICATE = "{name} is already in this collection."
EMPTY_FILE = "{name} is empty."
COLLECTION_FULL = f"A collection holds at most {MAX_FILES_PER_COLLECTION} files."
NO_FILES = "Choose at least one file."


# --- Shapes -------------------------------------------------------------------------------------------------------


class DocumentUserRef(BaseModel):
    id: int
    name: str


class DocumentFileOut(BaseModel):
    id: int
    collection_id: int
    file_name: str
    media_type: str
    size_bytes: int
    page_count: int | None
    status: str
    error: str | None
    uploaded_by: DocumentUserRef | None
    created_at: datetime
    indexed_at: datetime | None


class DocumentCollectionOut(BaseModel):
    id: int
    name: str
    description: str | None
    file_count: int
    size_bytes: int
    pending: int  # queued or indexing
    failed: int
    created_at: datetime
    updated_at: datetime


class DocumentRejectedOut(BaseModel):
    file_name: str
    reason: str
    code: str


class DocumentUploadOut(BaseModel):
    files: list[DocumentFileOut]
    rejected: list[DocumentRejectedOut]


class SearchableFileOut(BaseModel):
    id: int
    file_name: str
    page_count: int | None


class SearchableCollectionOut(BaseModel):
    collection_id: int
    name: str
    files: list[SearchableFileOut]


class DocumentDeletedOut(BaseModel):
    deleted: bool = True


@dataclass
class Passage:
    file_id: int
    file_name: str
    collection_id: int
    page: int
    text: str
    rank: float


# --- Storage ------------------------------------------------------------------------------------------------------


def storage_root() -> Path:
    return Path(get_settings().storage_root)


def collection_dir(organization_id: int, collection_id: int) -> Path:
    return storage_root() / f"org_{organization_id}" / "documents" / str(collection_id)


def storage_key(organization_id: int, collection_id: int, file_id: int, media_type: str) -> str:
    return f"org_{organization_id}/documents/{collection_id}/{file_id}.{doctext.SUFFIX_OF[media_type]}"


def path_of(row: DocumentFile) -> Path:
    return storage_root() / row.storage_path


# --- Reading ------------------------------------------------------------------------------------------------------


def get_collection(db: Session, collection_id: int) -> DocumentCollection:
    row = db.get(DocumentCollection, collection_id) if collection_id > 0 else None
    # db.get skips the org scope when the row is already in the session, so check it again.
    if row is None or row.organization_id != db.info.get("organization_id"):
        raise not_found()
    return row


def get_file(db: Session, file_id: int) -> DocumentFile:
    row = db.get(DocumentFile, file_id) if file_id > 0 else None
    if row is None or row.organization_id != db.info.get("organization_id"):
        raise not_found()
    return row


def _names(db: Session, user_ids: set[int]) -> dict[int, str]:
    if not user_ids:
        return {}
    rows = db.execute(select(User.id, User.first_name, User.last_name, User.email).where(User.id.in_(user_ids)))
    return {r.id: f"{r.first_name} {r.last_name}".strip() or r.email for r in rows}


def file_out(row: DocumentFile, names: dict[int, str]) -> DocumentFileOut:
    by = row.uploaded_by
    return DocumentFileOut(
        id=row.id,
        collection_id=row.collection_id,
        file_name=row.file_name,
        media_type=row.media_type,
        size_bytes=row.size_bytes,
        page_count=row.page_count,
        status=row.status,
        error=row.error,
        uploaded_by=DocumentUserRef(id=by, name=names.get(by, "Someone")) if by is not None else None,
        created_at=row.created_at,
        indexed_at=row.indexed_at,
    )


def collections(db: Session) -> list[DocumentCollectionOut]:
    """The DOCUMENTS tab's cards, newest change first, with their counts (plan 3.10)."""
    stats = {
        r.collection_id: r
        for r in db.execute(
            select(
                DocumentFile.collection_id,
                func.count().label("files"),
                func.coalesce(func.sum(DocumentFile.size_bytes), 0).label("size"),
                func.sum(case((DocumentFile.status.in_(("queued", "indexing")), 1), else_=0)).label("pending"),
                func.sum(case((DocumentFile.status == "failed", 1), else_=0)).label("failed"),
            ).group_by(DocumentFile.collection_id)
        )
    }
    rows = db.scalars(select(DocumentCollection).order_by(DocumentCollection.updated_at.desc(), DocumentCollection.id))
    out: list[DocumentCollectionOut] = []
    for row in rows:
        found = stats.get(row.id)
        out.append(
            DocumentCollectionOut(
                id=row.id,
                name=row.name,
                description=row.description,
                file_count=int(found.files) if found else 0,
                size_bytes=int(found.size) if found else 0,
                pending=int(found.pending or 0) if found else 0,
                failed=int(found.failed or 0) if found else 0,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
        )
    return out


def collection_out(db: Session, row: DocumentCollection) -> DocumentCollectionOut:
    return next(c for c in collections(db) if c.id == row.id)


def files_of(db: Session, collection: DocumentCollection) -> list[DocumentFileOut]:
    rows = list(
        db.scalars(
            select(DocumentFile)
            .where(DocumentFile.collection_id == collection.id)
            .order_by(DocumentFile.created_at.desc(), DocumentFile.id.desc())
        )
    )
    names = _names(db, {r.uploaded_by for r in rows if r.uploaded_by is not None})
    return [file_out(r, names) for r in rows]


def searchable(db: Session) -> list[SearchableCollectionOut]:
    """What Insight AI's Documents select lists (plan 3.12, 6.11): collections with their ready files."""
    rows = db.execute(
        select(DocumentCollection.id, DocumentCollection.name, DocumentFile.id, DocumentFile.file_name,
               DocumentFile.page_count)
        .join(DocumentFile, DocumentFile.collection_id == DocumentCollection.id)
        .where(DocumentFile.status == "ready")
        .order_by(func.lower(DocumentCollection.name), DocumentCollection.id, func.lower(DocumentFile.file_name),
                  DocumentFile.id)
    )  # fmt: skip
    out: dict[int, SearchableCollectionOut] = {}
    for collection_id, name, file_id, file_name, pages in rows:
        entry = out.setdefault(collection_id, SearchableCollectionOut(collection_id=collection_id, name=name, files=[]))
        entry.files.append(SearchableFileOut(id=file_id, file_name=file_name, page_count=pages))
    return list(out.values())


def ready_ids(db: Session, file_ids: list[int]) -> list[int]:
    """The ids among these that are this workspace's files and are ready, in the order given."""
    if not file_ids:
        return []
    found = set(
        db.scalars(select(DocumentFile.id).where(DocumentFile.id.in_(file_ids), DocumentFile.status == "ready"))
    )
    return [i for i in file_ids if i in found]


def existing_ids(db: Session, file_ids: list[int]) -> set[int]:
    if not file_ids:
        return set()
    return set(db.scalars(select(DocumentFile.id).where(DocumentFile.id.in_(file_ids))))


# --- Collections --------------------------------------------------------------------------------------------------


def _clean_name(value: Any) -> str:
    name = " ".join(value.split()) if isinstance(value, str) else ""
    if not name:
        raise validation_error({"name": REQUIRED})
    if len(name) > NAME_MAX:
        raise validation_error({"name": f"Use at most {NAME_MAX} characters."})
    return name


def _clean_description(value: Any) -> str | None:
    text_value = value.strip() if isinstance(value, str) else ""
    if len(text_value) > 2000:
        raise validation_error({"description": "Use at most 2,000 characters."})
    return text_value or None


def _name_taken(db: Session, name: str, exclude_id: int | None = None) -> bool:
    query = select(DocumentCollection.id).where(func.lower(DocumentCollection.name) == name.lower())
    if exclude_id is not None:
        query = query.where(DocumentCollection.id != exclude_id)
    return db.scalar(query) is not None


def _commit_unique(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}}) from exc


def create_collection(
    db: Session, organization_id: int, user_id: int, name: Any, description: Any
) -> DocumentCollection:
    clean = _clean_name(name)
    about = _clean_description(description)
    if _name_taken(db, clean):
        raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}})
    count = int(db.scalar(select(func.count()).select_from(DocumentCollection)) or 0)
    if count >= MAX_COLLECTIONS:
        raise ApiError(409, "too_many_collections", TOO_MANY_COLLECTIONS)
    row = DocumentCollection(organization_id=organization_id, name=clean, description=about, created_by=user_id)
    db.add(row)
    db.flush()
    audit.write(
        db,
        organization_id=organization_id,
        action="create",
        entity_type="document_collection",
        entity_id=row.id,
        after={"name": clean, "description": about},
    )
    _commit_unique(db)
    return row


def update_collection(db: Session, row: DocumentCollection, body: dict[str, Any]) -> DocumentCollection:
    before = {"name": row.name, "description": row.description}
    if "name" in body:
        clean = _clean_name(body["name"])
        if clean.lower() != row.name.lower() and _name_taken(db, clean, row.id):
            raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}})
        row.name = clean
    if "description" in body:
        row.description = _clean_description(body["description"])
    after = {"name": row.name, "description": row.description}
    if after != before:
        audit.write(
            db,
            organization_id=row.organization_id,
            action="update",
            entity_type="document_collection",
            entity_id=row.id,
            before=before,
            after=after,
        )
    _commit_unique(db)
    return row


def _drop_from_conversations(db: Session, file_ids: list[int]) -> None:
    """Conversations that had chosen these files drop them silently (plan 4.9)."""
    if not file_ids:
        return
    db.execute(
        update(AiConversation)
        .where(AiConversation.document_ids.overlap(file_ids))
        .values(
            document_ids=text("ARRAY(SELECT x FROM unnest(document_ids) AS x WHERE NOT (x = ANY(:gone)))").bindparams(
                gone=file_ids
            )
        )
        .execution_options(synchronize_session=False)
    )


def delete_collection(db: Session, row: DocumentCollection) -> None:
    organization_id, collection_id = row.organization_id, row.id
    file_ids = list(db.scalars(select(DocumentFile.id).where(DocumentFile.collection_id == collection_id)))
    _drop_from_conversations(db, file_ids)
    audit.write(
        db,
        organization_id=organization_id,
        action="delete",
        entity_type="document_collection",
        entity_id=collection_id,
        before={"name": row.name, "files": len(file_ids)},
    )
    db.delete(row)
    db.commit()
    shutil.rmtree(collection_dir(organization_id, collection_id), ignore_errors=True)


# --- Files --------------------------------------------------------------------------------------------------------


@dataclass
class Incoming:
    """One file of an upload, as the API received it."""

    stream: IO[bytes]
    file_name: str
    declared_size: int | None = None


@dataclass
class _Received:
    path: Path
    name: str
    media_type: str
    size: int
    sha256: str


@dataclass
class UploadResult:
    files: list[DocumentFile] = field(default_factory=list)
    rejected: list[DocumentRejectedOut] = field(default_factory=list)


class _Rejected(Exception):
    def __init__(self, code: str, reason: str) -> None:
        super().__init__(reason)
        self.code = code
        self.reason = reason


# What a refusal answers with when every file of an upload was refused (plan 6.11).
REJECTION_STATUS = {
    "unsupported_file_type": 415,
    "file_too_large": 413,
    "duplicate_file": 409,
    "collection_full": 409,
    "file_empty": 400,
}


def _receive(incoming: Incoming) -> _Received:
    name = Path((incoming.file_name or "").replace("\\", "/")).name.strip()[:255] or "file"
    media_type = doctext.media_type_for(name)
    if media_type is None:
        raise _Rejected("unsupported_file_type", NOT_A_DOCUMENT.format(name=name))
    if incoming.declared_size is not None and incoming.declared_size > MAX_FILE_BYTES:
        raise _Rejected("file_too_large", TOO_LARGE.format(name=name))
    digest = hashlib.sha256()
    size = 0
    handle = tempfile.NamedTemporaryFile(prefix="document-", suffix=Path(name).suffix.lower(), delete=False)  # noqa: SIM115
    path = Path(handle.name)
    try:
        with handle:
            while piece := incoming.stream.read(CHUNK):
                size += len(piece)
                if size > MAX_FILE_BYTES:
                    raise _Rejected("file_too_large", TOO_LARGE.format(name=name))
                digest.update(piece)
                handle.write(piece)
        if size == 0:
            raise _Rejected("file_empty", EMPTY_FILE.format(name=name))
        if not doctext.sniff(path, media_type):
            raise _Rejected("unsupported_file_type", NOT_A_DOCUMENT.format(name=name))
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return _Received(path, name, media_type, size, digest.hexdigest())


def upload(db: Session, collection: DocumentCollection, user_id: int, incoming: list[Incoming]) -> UploadResult:
    """Store the files that pass the checks and queue them for indexing; the others come back in `rejected`. When
    every file was refused, the first refusal is raised as the error (413, 415, 409 or 400)."""
    if not incoming:
        raise validation_error({"files": NO_FILES})
    result = UploadResult()
    known = set(db.scalars(select(DocumentFile.sha256).where(DocumentFile.collection_id == collection.id)))
    count = len(known)
    received: list[_Received] = []
    try:
        for item in incoming:
            try:
                got = _receive(item)
            except _Rejected as refused:
                result.rejected.append(
                    DocumentRejectedOut(file_name=Path(item.file_name or "file").name, reason=refused.reason,
                                        code=refused.code)
                )  # fmt: skip
                continue
            if got.sha256 in known:
                got.path.unlink(missing_ok=True)
                result.rejected.append(
                    DocumentRejectedOut(
                        file_name=got.name, reason=DUPLICATE.format(name=got.name), code="duplicate_file"
                    )
                )
                continue
            if count >= MAX_FILES_PER_COLLECTION:
                got.path.unlink(missing_ok=True)
                result.rejected.append(
                    DocumentRejectedOut(file_name=got.name, reason=COLLECTION_FULL, code="collection_full")
                )
                continue
            known.add(got.sha256)
            count += 1
            received.append(got)

        if not received:
            first = result.rejected[0]
            raise ApiError(
                REJECTION_STATUS.get(first.code, 400),
                first.code,
                first.reason,
                {"rejected": [r.model_dump() for r in result.rejected]},
            )

        target = collection_dir(collection.organization_id, collection.id)
        target.mkdir(parents=True, exist_ok=True)
        for got in received:
            row = DocumentFile(
                organization_id=collection.organization_id,
                collection_id=collection.id,
                file_name=got.name,
                media_type=got.media_type,
                size_bytes=got.size,
                sha256=got.sha256,
                status="queued",
                storage_path="",
                uploaded_by=user_id,
            )
            db.add(row)
            db.flush()
            row.storage_path = storage_key(collection.organization_id, collection.id, row.id, got.media_type)
            shutil.move(str(got.path), str(storage_root() / row.storage_path))
            result.files.append(row)
            audit.write(
                db,
                organization_id=collection.organization_id,
                action="upload",
                entity_type="document_file",
                entity_id=row.id,
                after={"collection_id": collection.id, "file_name": got.name, "size_bytes": got.size},
            )
        collection.updated_at = clock.now()
        try:
            db.commit()
        except Exception:
            db.rollback()
            for row in result.files:
                (storage_root() / row.storage_path).unlink(missing_ok=True)
            raise
    finally:
        for got in received:
            got.path.unlink(missing_ok=True)

    from app.documents import indexing

    for row in result.files:
        indexing.dispatch(row.id)
    return result


def delete_file(db: Session, row: DocumentFile) -> None:
    organization_id, collection_id, file_id = row.organization_id, row.collection_id, row.id
    path = path_of(row)
    _drop_from_conversations(db, [file_id])
    audit.write(
        db,
        organization_id=organization_id,
        action="delete",
        entity_type="document_file",
        entity_id=file_id,
        before={"collection_id": collection_id, "file_name": row.file_name},
    )
    collection = db.get(DocumentCollection, collection_id)
    if collection is not None:
        collection.updated_at = clock.now()
    db.delete(row)
    db.commit()
    path.unlink(missing_ok=True)


# --- Search (the search_documents tool, plan 4.9) ------------------------------------------------------------------


def _words(query: str) -> list[str]:
    return [w for w in "".join(c if c.isalnum() else " " for c in query).split() if len(w) > 1]


def search(db: Session, file_ids: list[int], query: str, limit: int = SEARCH_DEFAULT) -> list[Passage]:
    """The best passages for `query` among these ready files: `websearch_to_tsquery` over their chunks, ranked with
    `ts_rank_cd`. When every word together finds nothing, any of them will do (a second, looser pass)."""
    limit = max(1, min(limit, SEARCH_MAX))
    if not file_ids or not query.strip():
        return []
    passes = [query]
    words = _words(query)
    if len(words) > 1:
        passes.append(" or ".join(words))
    for text_query in passes:
        tsquery = func.websearch_to_tsquery("english", text_query)
        rank = func.ts_rank_cd(DocumentChunk.tsv, tsquery)
        rows = db.execute(
            select(DocumentChunk.file_id, DocumentFile.file_name, DocumentChunk.collection_id, DocumentChunk.page,
                   DocumentChunk.text, rank.label("rank"))
            .join(DocumentFile, DocumentFile.id == DocumentChunk.file_id)
            .where(DocumentChunk.file_id.in_(file_ids), DocumentFile.status == "ready",
                   DocumentChunk.tsv.op("@@")(tsquery))
            .order_by(rank.desc(), DocumentChunk.file_id, DocumentChunk.ordinal)
            .limit(limit)
        ).all()  # fmt: skip
        if rows:
            return [Passage(r[0], r[1], r[2], int(r[3]), str(r[4]), float(r[5] or 0)) for r in rows]
    return []
