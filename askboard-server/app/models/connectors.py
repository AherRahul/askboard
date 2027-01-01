"""App connectors (plan 13 sections 4.10 to 4.12 and 5.9).

- `connection_syncs`: one row per copy of an app connection's data (Google Sheets, Google Forms, Excel, TallyPrime,
  tally.so): what started it, how it ended, the tables and rows it wrote, or the error. Kept 90 days.
- `connector_agent_keys`: the key the TallyPrime program sends its uploads with, stored as a SHA-256 hash. Getting
  the program again makes a new key and revokes the old one.
- `oauth_grants`: a person's Google or Microsoft sign-in ("Your own account"), with the refresh token encrypted like
  connection secrets. Only that person may use it for more files, and it stops being used when they leave.

The sync columns on `connections` itself (interval, next and last sync, counts) are in app/models/connections.py.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import CHAR, BigInteger, ForeignKey, Identity, Index, LargeBinary, SmallInteger, String, Text, text
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScoped, created_at_column


class ConnectionSync(OrgScoped, Base):
    __tablename__ = "connection_syncs"
    __table_args__ = (
        # The sync history of one connection, newest first (Postgres reads the index backwards).
        Index("ix_connection_syncs_connection_id_started_at", "connection_id", "started_at"),
        Index("ix_connection_syncs_organization_id", "organization_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    connection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("connections.id", ondelete="CASCADE"))
    trigger: Mapped[str] = mapped_column(String(10))  # initial, schedule, manual, agent
    status: Mapped[str] = mapped_column(String(10))  # running, success, failed
    started_at: Mapped[datetime] = created_at_column()
    finished_at: Mapped[datetime | None]
    tables: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    rows_total: Mapped[int | None] = mapped_column(BigInteger)
    error: Mapped[str | None] = mapped_column(Text)


class ConnectorAgentKey(OrgScoped, Base):
    __tablename__ = "connector_agent_keys"
    __table_args__ = (Index("ix_connector_agent_keys_connection_id", "connection_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    connection_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("connections.id", ondelete="CASCADE"))
    key_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    revoked_at: Mapped[datetime | None]
    last_seen_at: Mapped[datetime | None]
    last_ip: Mapped[str | None] = mapped_column(INET)


class OAuthGrant(OrgScoped, Base):
    __tablename__ = "oauth_grants"
    __table_args__ = (Index("ix_oauth_grants_organization_id_user_id", "organization_id", "user_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(12))  # google, microsoft
    account_email: Mapped[str] = mapped_column(String(254))
    refresh_token_ct: Mapped[bytes] = mapped_column(LargeBinary)
    key_version: Mapped[int] = mapped_column(SmallInteger)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default=text("'{}'"))
    created_at: Mapped[datetime] = created_at_column()
    revoked_at: Mapped[datetime | None]
