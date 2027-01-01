"""Documents for Insight AI: the API (plan 13 sections 6.11 and 4.9).

Permissions (plan 4.9): listing and opening files need Read Databases (`databases.read`); creating, adding files,
renaming and deleting need Manage Databases (`databases.manage`); uploading also needs the plan's
`service.file_uploads` (phase 12). `GET /documents/searchable` is for Insight AI's Documents select: it needs
Insight AI use, and lists nothing for a member without Read Databases. Another workspace's ids are 404.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require
from app.core.envelope import ERROR_RESPONSES, Envelope, not_found, ok
from app.documents import service
from app.documents.service import (
    DocumentCollectionOut,
    DocumentDeletedOut,
    DocumentFileOut,
    DocumentUploadOut,
    Incoming,
    SearchableCollectionOut,
)
from app.plans.service import require_plan_feature

router = APIRouter(tags=["documents"], responses=ERROR_RESPONSES)

READ = "databases.read"
MANAGE = "databases.manage"
AI_USE = "insight_ai.use"


class DocumentCollectionIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = None
    description: str | None = None


class DocumentCollectionPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = None
    description: str | None = None


# --- Collections -----------------------------------------------------------------------------------------------


@router.get("/documents/collections", name="document_collections", response_model=Envelope[list[DocumentCollectionOut]])
def document_collections(_: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.collections(db))


@router.post(
    "/documents/collections",
    name="document_collections_create",
    response_model=Envelope[DocumentCollectionOut],
    status_code=201,
)
def document_collections_create(
    body: DocumentCollectionIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = service.create_collection(db, auth.org_id, auth.user.id, body.name, body.description)
    return ok(service.collection_out(db, row), status_code=201)


@router.patch(
    "/documents/collections/{collection_id}",
    name="document_collections_update",
    response_model=Envelope[DocumentCollectionOut],
)
def document_collections_update(
    collection_id: int,
    body: DocumentCollectionPatch,
    _: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = service.get_collection(db, collection_id)
    row = service.update_collection(db, row, body.model_dump(exclude_unset=True))
    return ok(service.collection_out(db, row))


@router.delete(
    "/documents/collections/{collection_id}",
    name="document_collections_delete",
    response_model=Envelope[DocumentDeletedOut],
)
def document_collections_delete(
    collection_id: int, _: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    service.delete_collection(db, service.get_collection(db, collection_id))
    return ok({"deleted": True})


# --- Files -------------------------------------------------------------------------------------------------------


@router.get(
    "/documents/collections/{collection_id}/files",
    name="document_files_list",
    response_model=Envelope[list[DocumentFileOut]],
)
def document_files_list(
    collection_id: int, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.files_of(db, service.get_collection(db, collection_id)))


@router.post(
    "/documents/collections/{collection_id}/files",
    name="document_files_upload",
    response_model=Envelope[DocumentUploadOut],
    status_code=201,
    dependencies=[Depends(require_plan_feature("service.file_uploads"))],
)
def document_files_upload(
    collection_id: int,
    files: list[UploadFile] = File(...),
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    collection = service.get_collection(db, collection_id)
    incoming = [Incoming(f.file, f.filename or "", f.size) for f in files]
    result = service.upload(db, collection, auth.user.id, incoming)
    names = {auth.user.id: f"{auth.user.first_name} {auth.user.last_name}".strip() or auth.user.email}
    body: dict[str, Any] = {
        "files": [service.file_out(r, names) for r in result.files],
        "rejected": result.rejected,
    }
    return ok(DocumentUploadOut(**body), status_code=201)


@router.delete("/documents/files/{file_id}", name="document_files_delete", response_model=Envelope[DocumentDeletedOut])
def document_files_delete(
    file_id: int, _: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    service.delete_file(db, service.get_file(db, file_id))
    return ok({"deleted": True})


@router.get("/documents/files/{file_id}/content", name="document_files_content", response_class=FileResponse)
def document_files_content(
    file_id: int, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> FileResponse:
    """The original file, shown in the browser (a source's "file, p. 3" opens it at `#page=3`)."""
    row = service.get_file(db, file_id)
    path = service.path_of(row)
    if not path.is_file():
        raise not_found()
    return FileResponse(
        path,
        # Markdown is shown as plain text: browsers download text/markdown instead of showing it.
        media_type=row.media_type if row.media_type == "application/pdf" else "text/plain; charset=utf-8",
        filename=row.file_name,
        content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


# --- Insight AI ----------------------------------------------------------------------------------------------------


@router.get(
    "/documents/searchable",
    name="documents_searchable",
    response_model=Envelope[list[SearchableCollectionOut]],
)
def documents_searchable(auth: Auth = Depends(require(AI_USE)), db: Session = Depends(get_db)) -> JSONResponse:
    if not auth.can(READ):
        return ok([])
    return ok(service.searchable(db))
