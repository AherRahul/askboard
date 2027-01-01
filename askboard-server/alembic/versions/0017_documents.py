"""Documents for Insight AI (plan 13 part B, sections 4.9 and 5.8): document collections, their files and the
files' text chunks with a generated English tsvector (GIN-indexed) for full-text search, plus the files a chat has
chosen (`ai_conversations.document_ids`).

Revision ID: 0017_documents
Revises: 0015_plans
Create Date: 2026-12-25
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0017_documents"
down_revision = "0015_plans"
branch_labels = ("documents",)
depends_on = None


def _org_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["organization_id"],
        ["organizations.id"],
        name=op.f(f"fk_{table}_organization_id_organizations"),
        ondelete="CASCADE",
    )


def upgrade() -> None:
    op.create_table(
        "document_collections",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_document_collections_created_by_users"), ondelete="SET NULL"
        ),
        _org_fk("document_collections"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_collections")),
    )
    op.create_index(
        "uq_document_collections_organization_id_lower_name",
        "document_collections",
        ["organization_id", sa.text("lower(name)")],
        unique=True,
    )

    op.create_table(
        "document_files",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("collection_id", sa.BigInteger(), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("media_type", sa.String(length=60), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.CHAR(length=64), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=10), server_default="queued", nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("uploaded_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["collection_id"],
            ["document_collections.id"],
            name=op.f("fk_document_files_collection_id_document_collections"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"], ["users.id"], name=op.f("fk_document_files_uploaded_by_users"), ondelete="SET NULL"
        ),
        _org_fk("document_files"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_files")),
    )
    op.create_index(
        "uq_document_files_collection_id_sha256", "document_files", ["collection_id", "sha256"], unique=True
    )
    op.create_index(
        "ix_document_files_organization_id_collection_id",
        "document_files",
        ["organization_id", "collection_id"],
        unique=False,
    )

    op.create_table(
        "document_chunks",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("collection_id", sa.BigInteger(), nullable=False),
        sa.Column("file_id", sa.BigInteger(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "tsv",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('english', text)", persisted=True),
            nullable=False,
        ),
        sa.Column("organization_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["collection_id"],
            ["document_collections.id"],
            name=op.f("fk_document_chunks_collection_id_document_collections"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["document_files.id"],
            name=op.f("fk_document_chunks_file_id_document_files"),
            ondelete="CASCADE",
        ),
        _org_fk("document_chunks"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_chunks")),
    )
    op.create_index("ix_document_chunks_tsv", "document_chunks", ["tsv"], unique=False, postgresql_using="gin")
    op.create_index(
        "ix_document_chunks_organization_id_file_id", "document_chunks", ["organization_id", "file_id"], unique=False
    )

    op.add_column(
        "ai_conversations",
        sa.Column(
            "document_ids",
            postgresql.ARRAY(sa.BigInteger()),
            server_default=sa.text("'{}'::bigint[]"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("ai_conversations", "document_ids")
    op.drop_index("ix_document_chunks_organization_id_file_id", table_name="document_chunks")
    op.drop_index("ix_document_chunks_tsv", table_name="document_chunks", postgresql_using="gin")
    op.drop_table("document_chunks")
    op.drop_index("ix_document_files_organization_id_collection_id", table_name="document_files")
    op.drop_index("uq_document_files_collection_id_sha256", table_name="document_files")
    op.drop_table("document_files")
    op.drop_index("uq_document_collections_organization_id_lower_name", table_name="document_collections")
    op.drop_table("document_collections")
