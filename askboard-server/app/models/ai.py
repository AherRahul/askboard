"""Insight AI tables (plan 08 section 5).

Every table belongs to one organization (OrgScoped, so queries are filtered to the request's workspace). The
provider keys are sealed with the workspace data key (phase 07). `ai_activity` has no foreign key on its user
columns, so its rows outlive accounts, as the audit log's do. Columns that point at phase 09's MCP connections
become NULL when a connection row is deleted.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    false,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column

# --- Provider keys (5.2) -------------------------------------------------------------------------------------


class AiProvider(OrgScoped, Base):
    """One stored API key per provider. The key is never returned; the API shows its last 4 characters."""

    __tablename__ = "ai_providers"

    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    provider: Mapped[str] = mapped_column(String(20), primary_key=True)  # anthropic, openai, gemini, groq
    api_key_encrypted: Mapped[bytes] = mapped_column(LargeBinary)
    # Which workspace data key sealed it (phase 07 key management); NULL would mean the platform key ring.
    key_version: Mapped[int | None] = mapped_column(SmallInteger)
    key_last4: Mapped[str] = mapped_column(String(4))
    key_fingerprint: Mapped[str] = mapped_column(String(16))  # first 16 hex of SHA-256, to spot the same key
    set_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    set_at: Mapped[datetime] = created_at_column()


# --- Conversations and messages (5.3 to 5.7) -----------------------------------------------------------------


class AiConversation(OrgScoped, Base):
    __tablename__ = "ai_conversations"
    __table_args__ = (
        Index(
            "ix_ai_conversations_list",
            "organization_id",
            "created_by",
            text("last_message_at DESC NULLS LAST"),
            text("id DESC"),
        ),
        Index("ix_ai_conversations_organization_id_is_shared", "organization_id", "is_shared"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    created_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200), default="New conversation", server_default="New conversation")
    title_locked: Mapped[bool] = mapped_column(default=False, server_default=false())  # true after a rename
    # NULL means all databases.
    scope_connection_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("connections.id", ondelete="SET NULL")
    )
    is_shared: Mapped[bool] = mapped_column(default=False, server_default=false())
    shared_at: Mapped[datetime | None]
    # The Knows snapshot (4.4): counts for the popover and the rendered prompt text, read once per conversation.
    knows: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    knows_at: Mapped[datetime] = created_at_column()
    # Tool groups request_tools added for the rest of the conversation (4.6; the plan has no column for them).
    tool_groups: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    # Phase 13: the document files chosen for this chat (plan 13 3.12, 5.8); search_documents reads only these.
    document_ids: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), default=list, server_default=text("'{}'::bigint[]")
    )
    question_count: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    total_tokens: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    last_message_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class AiMessage(OrgScoped, Base):
    __tablename__ = "ai_messages"
    __table_args__ = (
        Index("ix_ai_messages_conversation_id_id", "conversation_id", "id"),
        Index("ix_ai_messages_organization_id_created_at", "organization_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    conversation_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("ai_conversations.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(10))  # user, assistant
    content: Mapped[str] = mapped_column(Text, default="", server_default="")  # the question or the Markdown
    blocks: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    steps: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    # The exact Messages API turns this message added (assistant content including thinking blocks, tool
    # results, mid-conversation notes). Replayed unchanged on every later call: history is append-only (4.2).
    provider_content: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    # streaming, complete, stopped, awaiting_user, out_of_steps, error
    status: Mapped[str] = mapped_column(String(16), default="complete", server_default="complete")
    error_code: Mapped[str | None] = mapped_column(String(40))
    error_message: Mapped[str | None] = mapped_column(Text)
    unfiltered: Mapped[bool] = mapped_column(default=False, server_default=false())
    out_of_steps: Mapped[bool] = mapped_column(default=False, server_default=false())
    provider: Mapped[str | None] = mapped_column(String(30))
    model: Mapped[str | None] = mapped_column(String(100))
    answer_mode: Mapped[str | None] = mapped_column(String(12))  # explore, plan_first
    input_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    output_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cache_write_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    model_calls: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    tool_calls: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    # Per source the answer used, the asker's security context hash (4.12, sharing).
    source_fingerprints: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = created_at_column()
    completed_at: Mapped[datetime | None]


class AiAttachment(OrgScoped, Base):
    __tablename__ = "ai_attachments"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    conversation_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("ai_conversations.id", ondelete="CASCADE"))
    message_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ai_messages.id", ondelete="CASCADE"))
    uploaded_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    file_name: Mapped[str] = mapped_column(String(255))
    media_type: Mapped[str] = mapped_column(String(100))  # sniffed from the content
    size_bytes: Mapped[int] = mapped_column(Integer)
    storage_key: Mapped[str] = mapped_column(Text)
    text_excerpt: Mapped[str | None] = mapped_column(Text)  # the first 12,000 characters sent
    created_at: Mapped[datetime] = created_at_column()


class AiResult(OrgScoped, Base):
    """Rows behind a chart or table block (code `res_`), so a reloaded or shared chat can draw them."""

    __tablename__ = "ai_results"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    message_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ai_messages.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    connection_id: Mapped[int | None] = mapped_column(  # phase 09: the MCP connection
        BigInteger, ForeignKey("mcp_connections.id", ondelete="SET NULL")
    )
    expires_at: Mapped[datetime | None]
    source_type: Mapped[str] = mapped_column(String(12))  # dataset, table, connection, python
    source_id: Mapped[int | None] = mapped_column(BigInteger)
    query_spec: Mapped[dict[str, Any]] = mapped_column(JSONB)  # to re-run it for another reader
    columns: Mapped[list[Any]] = mapped_column(JSONB)
    rows: Mapped[list[Any]] = mapped_column(JSONB)  # at most 1,000
    row_count: Mapped[int] = mapped_column(Integer)
    security_fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at_column()


class AiProposal(OrgScoped, Base):
    __tablename__ = "ai_proposals"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # code `prop_`
    message_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("ai_messages.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(12))  # chart, dataset, dashboard
    spec: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(10), default="open", server_default="open")
    entity_id: Mapped[int | None] = mapped_column(BigInteger)
    approval_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ai_approvals.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


# --- Approvals, changes and activity (5.8 to 5.10) -----------------------------------------------------------


class AiApproval(OrgScoped, Base):
    __tablename__ = "ai_approvals"
    __table_args__ = (
        Index("ix_ai_approvals_organization_id_user_id_status", "organization_id", "user_id", "status"),
        Index("ix_ai_approvals_status_expires_at", "status", "expires_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)  # SHA-256 of the URL token
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    through: Mapped[str] = mapped_column(String(12))  # insight_ai, mcp
    connection_id: Mapped[int | None] = mapped_column(  # phase 09: the MCP connection
        BigInteger, ForeignKey("mcp_connections.id", ondelete="SET NULL")
    )
    conversation_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("ai_conversations.id", ondelete="SET NULL")
    )
    message_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ai_messages.id", ondelete="SET NULL"))
    tool: Mapped[str] = mapped_column(String(60))
    arguments: Mapped[dict[str, Any]] = mapped_column(JSONB)
    title: Mapped[str] = mapped_column(String(300))
    summary: Mapped[str] = mapped_column(Text, default="", server_default="")
    reasons: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    details: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    buttons: Mapped[str] = mapped_column(String(10), default="approve", server_default="approve")  # approve, add
    targets: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    # pending, approved, rejected, expired, cancelled, failed
    status: Mapped[str] = mapped_column(String(10), default="pending", server_default="pending")
    expires_at: Mapped[datetime]
    decided_at: Mapped[datetime | None]
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_message: Mapped[str | None] = mapped_column(Text)
    activity_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = created_at_column()


class AiAction(OrgScoped, Base):
    """One change an AI made, for the AI changes list and undo (4.9)."""

    __tablename__ = "ai_actions"
    __table_args__ = (
        Index(
            "ix_ai_actions_organization_id_user_id_created_at", "organization_id", "user_id", text("created_at DESC")
        ),
        Index("ix_ai_actions_organization_id_created_at", "organization_id", text("created_at DESC")),
        Index("ix_ai_actions_entity", "organization_id", "entity_type", "entity_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger)  # the member the AI acted for
    through: Mapped[str] = mapped_column(String(12))
    connection_id: Mapped[int | None] = mapped_column(  # phase 09: the MCP connection
        BigInteger, ForeignKey("mcp_connections.id", ondelete="SET NULL")
    )
    client_label: Mapped[str | None] = mapped_column(String(200))
    activity_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ai_activity.id", ondelete="SET NULL"))
    approval_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ai_approvals.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(12))  # create, update, publish, schedule, delete, restore, send
    entity_type: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[int] = mapped_column(BigInteger)
    entity_name: Mapped[str] = mapped_column(String(300))
    summary: Mapped[str] = mapped_column(String(400))
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    after_fingerprint: Mapped[str | None] = mapped_column(String(64))
    undoable: Mapped[bool] = mapped_column(default=True, server_default=true())
    undone_at: Mapped[datetime | None]
    undone_by: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = created_at_column()


class AiActivity(OrgScoped, Base):
    """Everything AI did (4.16): tool calls, approvals, undos, connections and settings changes."""

    __tablename__ = "ai_activity"
    __table_args__ = (
        Index("ix_ai_activity_list", "organization_id", text("created_at DESC"), text("id DESC")),
        Index("ix_ai_activity_organization_id_kind", "organization_id", "kind"),
        Index("ix_ai_activity_organization_id_result", "organization_id", "result"),
        Index("ix_ai_activity_organization_id_user_id", "organization_id", "user_id"),
        Index("ix_ai_activity_organization_id_tool", "organization_id", "tool"),
        Index("ix_ai_activity_organization_id_through", "organization_id", "through"),
        # Who uses AI connectors: "Calls, 30 days" per connection (phase 09).
        Index("ix_ai_activity_connection", "organization_id", "connection_id", text("created_at DESC")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))  # tool_call, undo, approval, connection, settings
    result: Mapped[str] = mapped_column(String(16))  # ok, refused, error, needs_approval
    user_id: Mapped[int | None] = mapped_column(BigInteger)  # WHO: the member the AI acted for
    actor_user_id: Mapped[int | None] = mapped_column(BigInteger)  # who approved, undid or changed settings
    through: Mapped[str] = mapped_column(String(12))  # insight_ai, mcp
    connection_id: Mapped[int | None] = mapped_column(  # phase 09: the MCP connection
        BigInteger, ForeignKey("mcp_connections.id", ondelete="SET NULL")
    )
    client_label: Mapped[str | None] = mapped_column(String(200))
    tool: Mapped[str | None] = mapped_column(String(60))
    summary: Mapped[str] = mapped_column(String(400))
    arguments: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # secrets replaced by "•••"
    reason: Mapped[str | None] = mapped_column(Text)
    conversation_id: Mapped[int | None] = mapped_column(BigInteger)
    message_id: Mapped[int | None] = mapped_column(BigInteger)
    approval_id: Mapped[int | None] = mapped_column(BigInteger)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = created_at_column()


# --- Data Context and verified answers (5.11 to 5.13) --------------------------------------------------------


class DataContextTable(OrgScoped, Base):
    __tablename__ = "data_context_tables"
    __table_args__ = (
        Index(
            "uq_data_context_tables_table",
            "organization_id",
            "connection_id",
            text("coalesce(schema_name, '')"),
            "table_name",
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    connection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("connections.id", ondelete="CASCADE"))
    schema_name: Mapped[str | None] = mapped_column(String(200))
    table_name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)  # described when not empty
    columns_read_at: Mapped[datetime | None]  # NULL: "Columns not read yet"
    sampled_rows: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = updated_at_column()
    created_at: Mapped[datetime] = created_at_column()


class DataContextColumn(OrgScoped, Base):
    __tablename__ = "data_context_columns"
    __table_args__ = (Index("uq_data_context_columns_table_id_name", "table_id", "name", unique=True),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    table_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("data_context_tables.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(60))
    nullable: Mapped[bool | None] = mapped_column(Boolean)
    position: Mapped[int] = mapped_column(SmallInteger)
    label: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)  # documented when not empty
    is_pii: Mapped[bool] = mapped_column(default=False, server_default=false())  # never sampled
    sample_values: Mapped[list[Any] | None] = mapped_column(JSONB)  # at most 20
    distinct_values: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime] = updated_at_column()


class VerifiedAnswer(OrgScoped, Base):
    """A question paired with the SQL that answers it (code `va_`); applies to one dataset or one connection."""

    __tablename__ = "verified_answers"
    __table_args__ = (
        CheckConstraint("(dataset_id IS NULL) <> (connection_id IS NULL)", name="one_target"),
        Index("ix_verified_answers_organization_id_is_verified", "organization_id", "is_verified"),
        Index("ix_verified_answers_search_text", "search_text", postgresql_using="gin"),
        Index(
            "ix_verified_answers_question_trgm",
            "question",
            postgresql_using="gin",
            postgresql_ops={"question": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    question: Mapped[str] = mapped_column(String(300))
    sql_text: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    dataset_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("datasets.id", ondelete="CASCADE"))
    connection_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("connections.id", ondelete="CASCADE"))
    is_verified: Mapped[bool] = mapped_column(default=False, server_default=false())
    verified_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    verified_at: Mapped[datetime | None]
    created_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    created_through: Mapped[str] = mapped_column(String(12), default="app", server_default="app")
    search_text: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('english', coalesce(question, '') || ' ' || coalesce(note, '') || ' ' || sql_text)",
            persisted=True,
        ),
    )
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()
