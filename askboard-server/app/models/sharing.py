"""Sharing, embedding, exports and TV screens (plan 06 section 5).

- `shares`: people (or whole roles) given "Can view" / "Can edit" on a dashboard from the People tab.
- `share_links`: public links (`kind = public`) and embeds (`kind = embed`) in one table, as the
  API lists them together. The token is kept twice: its SHA-256 for lookup and encrypted so the card can
  show the address again. Embeds add trusted sites and, optionally, per-viewer rows with their own secret.
- `export_jobs`: PDF and CSV downloads; files live 24 hours.
- `tv_pairing_codes`: the 6-character codes a TV shows at /tv. The only table whose organization is
  unknown at first (the TV is anonymous until someone adds it), so it is not org-scoped.
- `tv_screens` and `tv_screen_dashboards`: a paired TV, its playlist (1 to 20 dashboards) and its role.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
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
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column, updated_at_column

EMPTY_TEXT_ARRAY = text("'{}'::text[]")
JSON_OBJECT = text("'{}'::jsonb")


class Share(OrgScoped, Base):
    """A person or a role given access to one object (a dashboard for now)."""

    __tablename__ = "shares"
    __table_args__ = (
        CheckConstraint("(user_id IS NULL) <> (role_id IS NULL)", name="one_grantee"),
        Index(
            "uq_shares_object_user",
            "object_type",
            "object_id",
            "user_id",
            unique=True,
            postgresql_where=text("user_id IS NOT NULL"),
        ),
        Index(
            "uq_shares_object_role",
            "object_type",
            "object_id",
            "role_id",
            unique=True,
            postgresql_where=text("role_id IS NOT NULL"),
        ),
        Index("ix_shares_organization_id_user_id", "organization_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    object_type: Mapped[str] = mapped_column(String(24), default="dashboard", server_default="dashboard")
    object_id: Mapped[int] = mapped_column(BigInteger)
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    role_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("roles.id", ondelete="CASCADE"))
    level: Mapped[str] = mapped_column(String(8))  # view, edit
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class ShareLink(OrgScoped, Base):
    """A public link or an embed of one dashboard."""

    __tablename__ = "share_links"
    __table_args__ = (Index("ix_share_links_dashboard_id_kind", "dashboard_id", "kind"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    dashboard_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("dashboards.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(8))  # public, embed
    name: Mapped[str | None] = mapped_column(String(80))
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    token_encrypted: Mapped[bytes] = mapped_column(LargeBinary)
    token_key_version: Mapped[int] = mapped_column(Integer)
    role_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("roles.id"))
    filters_mode: Mapped[str] = mapped_column(String(10), default="editable", server_default="editable")
    filter_state: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    password_hash: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None]
    allow_download: Mapped[bool] = mapped_column(default=False, server_default=false())
    count_opens: Mapped[bool] = mapped_column(default=True, server_default=true())
    trusted_origins: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default=EMPTY_TEXT_ARRAY)
    viewer_rows_enabled: Mapped[bool] = mapped_column(default=False, server_default=false())
    viewer_columns: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default=EMPTY_TEXT_ARRAY)
    embed_secret_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    embed_secret_key_version: Mapped[int | None] = mapped_column(Integer)
    secret_rotated_at: Mapped[datetime | None]
    is_enabled: Mapped[bool] = mapped_column(default=True, server_default=true())
    open_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_opened_at: Mapped[datetime | None]
    replaced_at: Mapped[datetime | None]
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class ExportJob(OrgScoped, Base):
    """One PDF or CSV download, from the app or from a public page."""

    __tablename__ = "export_jobs"
    __table_args__ = (
        Index(
            "ix_export_jobs_organization_id_requested_by_created_at", "organization_id", "requested_by", "created_at"
        ),
        Index("ix_export_jobs_expires_at", "expires_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))  # pdf, csv_data, csv_rows
    dashboard_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("dashboards.id", ondelete="CASCADE"))
    chart_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("charts.id", ondelete="CASCADE"))
    requested_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    share_link_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("share_links.id", ondelete="SET NULL"))
    options: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=JSON_OBJECT)
    status: Mapped[str] = mapped_column(String(10), default="queued", server_default="queued")
    # The print page's one-time render token (5 minutes), stored hashed.
    render_token_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    file_path: Mapped[str | None] = mapped_column(Text)
    file_name: Mapped[str | None] = mapped_column(Text)
    row_count: Mapped[int | None] = mapped_column(Integer)
    page_count: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_column()
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    expires_at: Mapped[datetime | None]


class TvPairingCode(Base):
    """A code shown on a TV at /tv. Anonymous until paired, so `organization_id` starts empty."""

    __tablename__ = "tv_pairing_codes"
    __table_args__ = (Index("ix_tv_pairing_codes_code", "code"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    organization_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(6))
    claim_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    expires_at: Mapped[datetime]
    tv_screen_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tv_screens.id", ondelete="SET NULL"))
    # Handed to the TV once, on its next claim, then cleared.
    device_token_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    device_token_key_version: Mapped[int | None] = mapped_column(Integer)
    created_ip: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at_column()
    claimed_at: Mapped[datetime | None]


class TvScreen(OrgScoped, Base):
    __tablename__ = "tv_screens"
    __table_args__ = (Index("ix_tv_screens_organization_id_name", "organization_id", "name"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    # Null while waiting for a TV ("Connect a TV").
    device_token_hash: Mapped[bytes | None] = mapped_column(LargeBinary, unique=True)
    role_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("roles.id"))
    page_seconds: Mapped[int] = mapped_column(SmallInteger, default=30, server_default="30")
    refresh_minutes: Mapped[int] = mapped_column(SmallInteger, default=5, server_default="5")
    is_enabled: Mapped[bool] = mapped_column(default=True, server_default=true())
    # The member who chose the playlist; the TV stops if they leave the workspace.
    configured_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    last_seen_at: Mapped[datetime | None]
    paired_at: Mapped[datetime | None]
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class TvScreenDashboard(OrgScoped, Base):
    __tablename__ = "tv_screen_dashboards"
    __table_args__ = (Index("uq_tv_screen_dashboards_screen_dashboard", "tv_screen_id", "dashboard_id", unique=True),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    tv_screen_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("tv_screens.id", ondelete="CASCADE"))
    dashboard_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("dashboards.id", ondelete="CASCADE"))
    sort_order: Mapped[int] = mapped_column(SmallInteger)
