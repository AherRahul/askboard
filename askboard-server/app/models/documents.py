"""Documents for Insight AI (plan 13 sections 4.9 and 5.8).

- `document_collections`: a named set of files on the Databases page's DOCUMENTS tab.
- `document_files`: one PDF, text or Markdown file, stored under the storage root, with its indexing status.
- `document_chunks`: the file's text cut into overlapping pieces of about 1,200 characters, each with the page it
  came from and a generated `tsvector` (English) that Postgres full-text search ranks (`search_documents`).

Every table belongs to one organization (OrgScoped), so a request only ever sees its own workspace's rows.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import CHAR, BigInteger, Computed, ForeignKey, Identity, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column


class DocumentCollection(OrgScoped, Base):
    __tablename__ = "document_collections"
    __table_args__ = (
        # Names are unique per workspace, ignoring case (plan 5.8).
        Index(
            "uq_document_collections_organization_id_lower_name",
            "organization_id",
            func.lower(text("name")),
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    # Also moved when files are added or removed, for the card's "Updated {date}" (plan 3.10).
    updated_at: Mapped[datetime] = updated_at_column()


class DocumentFile(OrgScoped, Base):
    __tablename__ = "document_files"
    __table_args__ = (
        # The same file twice in one collection is refused (plan 4.9).
        Index("uq_document_files_collection_id_sha256", "collection_id", "sha256", unique=True),
        Index("ix_document_files_organization_id_collection_id", "organization_id", "collection_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    collection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("document_collections.id", ondelete="CASCADE"))
    file_name: Mapped[str] = mapped_column(String(255))
    media_type: Mapped[str] = mapped_column(String(60))  # application/pdf, text/plain, text/markdown
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(CHAR(64))
    page_count: Mapped[int | None] = mapped_column(Integer)
    # queued -> indexing -> ready or failed (plan 4.9).
    status: Mapped[str] = mapped_column(String(10), default="queued", server_default="queued")
    error: Mapped[str | None] = mapped_column(Text)
    storage_path: Mapped[str] = mapped_column(Text)  # relative to the storage root
    uploaded_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    indexed_at: Mapped[datetime | None]


class DocumentChunk(OrgScoped, Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("ix_document_chunks_tsv", "tsv", postgresql_using="gin"),
        Index("ix_document_chunks_organization_id_file_id", "organization_id", "file_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    collection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("document_collections.id", ondelete="CASCADE"))
    file_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("document_files.id", ondelete="CASCADE"))
    page: Mapped[int] = mapped_column(Integer)  # 1-based
    ordinal: Mapped[int] = mapped_column(Integer)  # the chunk's place in the file, 0-based
    text: Mapped[str] = mapped_column(Text)
    tsv: Mapped[Any] = mapped_column(TSVECTOR, Computed("to_tsvector('english', text)", persisted=True))
