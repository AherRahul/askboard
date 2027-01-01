"""Load the Quillstack data made by generate.py into its two SQL databases. Runs in the api container.

  billing/*.parquet  -> PostgreSQL database quillstack_billing (the app's server), read-only login quillstack_reader
  crm/*.parquet      -> MySQL database quillstack_crm (demo-mysql), read-only login quillstack_reader
  product/*.jsonl    -> MongoDB (demo-mongo): done from the host with mongoimport, see load_mongo.sh

Each table is dropped and loaded again, so a re-run gives the same databases. Only Quillstack's own databases and
its reader login are touched.

Usage: python load.py [DIR] [all|postgres|mysql]   (default /tmp/quillstack all)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import String, create_engine, text
from sqlalchemy.engine import make_url

DIR = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/quillstack")
PG_DB = "quillstack_billing"
MY_DB = "quillstack_crm"
READER = "quillstack_reader"
READER_PASSWORD = "Sample-Read-2026"  # sample data for local development only
MYSQL_ROOT = "mysql+pymysql://root:demo-root@host.docker.internal:3307"  # the sample MySQL server, local only

PG_KEYS = {
    "plans": ["plan_name"],
    "customer_success_managers": ["csm_email"],
    "accounts": ["account_id"],
    "subscriptions": ["subscription_id"],
    "mrr_monthly": ["account_id", "month"],
    "mrr_movements": ["movement_id"],
    "invoices": ["invoice_id"],
    "payments": ["payment_id"],
    "account_health": ["account_id", "month"],
}
PG_FOREIGN = [
    ("accounts", "csm_email", "customer_success_managers", "csm_email"),
    ("subscriptions", "account_id", "accounts", "account_id"),
    ("subscriptions", "plan", "plans", "plan_name"),
    ("mrr_monthly", "account_id", "accounts", "account_id"),
    ("mrr_movements", "account_id", "accounts", "account_id"),
    ("invoices", "account_id", "accounts", "account_id"),
    ("payments", "invoice_id", "invoices", "invoice_id"),
    ("payments", "account_id", "accounts", "account_id"),
    ("account_health", "account_id", "accounts", "account_id"),
]
PG_INDEXES = [
    ("mrr_monthly", "month"),
    ("mrr_movements", "month"),
    ("invoices", "invoice_date"),
    ("invoices", "status"),
    ("payments", "attempted_at"),
    ("payments", "status"),
    ("accounts", "territory"),
    ("accounts", "csm_email"),
    ("account_health", "month"),
]
PG_COMMENTS = {
    "plans": "Quillstack's four plans and their list prices in US dollars a month: a base price plus a price per "
    "seat. Prices rose on 1 April 2026.",
    "customer_success_managers": "Customer success managers and the territory and plans they look after. Starter "
    "accounts sit with the Scaled CS pool.",
    "accounts": "Every business that has paid for Quillstack, now or before, with its territory, owner, customer "
    "success manager, billing set-up and current plan. status is Active or Churned.",
    "subscriptions": "One row per stretch of a plan: a new row starts when an account changes plan or comes back. "
    "status is Active, Changed plan or Cancelled; churn_reason says why a cancelled one left.",
    "mrr_monthly": "Monthly recurring revenue (USD) for each paying account and month, with its plan and seats.",
    "mrr_movements": "How each account's MRR moved against the month before: New, Expansion, Contraction, Churn or "
    "Reactivation, and why.",
    "invoices": "Invoices Quillstack sent its customers, before and after tax, in USD and the billing currency.",
    "payments": "Every attempt to collect an invoice: automatic charges (card, UPI AutoPay, NACH) are retried on days "
    "3, 7 and 14 (the dunning stages); bank transfers are one row when the money arrives.",
    "account_health": "The monthly health score RevOps gives each paying account (July to December 2026): usage, "
    "payments, support and adoption of Auto-reminders 2.0, and a risk band.",
}

MY_KEYS = {
    "territories": ["territory_id"],
    "sales_reps": ["rep_id"],
    "leads": ["lead_id"],
    "opportunities": ["opportunity_id"],
    "activities": ["activity_id"],
    "quotas": ["quota_id"],
}
MY_INDEXES = [
    ("leads", "created_at"),
    ("leads", "territory"),
    ("opportunities", "close_date"),
    ("opportunities", "owner_email"),
    ("opportunities", "territory"),
    ("activities", "activity_at"),
    ("activities", "opportunity_id"),
]


def load_postgres() -> None:
    admin_url = make_url(os.environ["DV_DATABASE_URL"])
    server = create_engine(admin_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server.connect() as c:
        if not c.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": PG_DB}):
            c.execute(text(f"CREATE DATABASE {PG_DB}"))
        if not c.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :n"), {"n": READER}):
            c.execute(text(f"CREATE ROLE {READER} LOGIN PASSWORD '{READER_PASSWORD}'"))
    server.dispose()
    engine = create_engine(admin_url.set(database=PG_DB))
    with engine.begin() as c:
        for table in reversed(list(PG_KEYS)):
            c.execute(text(f"DROP TABLE IF EXISTS {table} CASCADE"))
    for table in PG_KEYS:
        df = pd.read_parquet(DIR / "billing" / f"{table}.parquet")
        # a multi-row insert carries at most 65,535 parameters
        df.to_sql(table, engine, index=False, chunksize=60000 // len(df.columns), method="multi")
        print("postgres", table, len(df))
    with engine.begin() as c:
        for table, cols in PG_KEYS.items():
            c.execute(text(f"ALTER TABLE {table} ADD PRIMARY KEY ({', '.join(cols)})"))
        for table, col, ref, ref_col in PG_FOREIGN:
            c.execute(text(f"ALTER TABLE {table} ADD FOREIGN KEY ({col}) REFERENCES {ref} ({ref_col})"))
        for table, col in PG_INDEXES:
            c.execute(text(f"CREATE INDEX ON {table} ({col})"))
        for table, comment in PG_COMMENTS.items():
            quoted = comment.replace("'", "''")  # COMMENT takes no bind parameters
            c.execute(text(f"COMMENT ON TABLE {table} IS '{quoted}'"))
        c.execute(text(f"GRANT CONNECT ON DATABASE {PG_DB} TO {READER}"))
        c.execute(text(f"GRANT USAGE ON SCHEMA public TO {READER}"))
        c.execute(text(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {READER}"))
        c.execute(text("ANALYZE"))
    engine.dispose()


def load_mysql() -> None:
    root = create_engine(f"{MYSQL_ROOT}/mysql", isolation_level="AUTOCOMMIT")
    with root.connect() as c:
        c.execute(text(f"CREATE DATABASE IF NOT EXISTS {MY_DB} CHARACTER SET utf8mb4"))
        c.execute(text(f"CREATE USER IF NOT EXISTS '{READER}'@'%' IDENTIFIED BY '{READER_PASSWORD}'"))
        c.execute(text(f"GRANT SELECT, SHOW VIEW ON {MY_DB}.* TO '{READER}'@'%'"))
    root.dispose()
    engine = create_engine(f"{MYSQL_ROOT}/{MY_DB}")
    with engine.begin() as c:
        for table in MY_KEYS:
            c.execute(text(f"DROP TABLE IF EXISTS {table}"))
    for table in MY_KEYS:
        df = pd.read_parquet(DIR / "crm" / f"{table}.parquet")
        # text columns as VARCHAR sized to the data, so they can be keys and indexes (TEXT can't, unsized)
        sized = {
            col: String(max(16, int(df[col].astype(str).str.len().max() * 1.5)))
            for col in df.columns
            if pd.api.types.is_string_dtype(df[col])
        }
        df.to_sql(table, engine, index=False, chunksize=2000, method="multi", dtype=sized)
        print("mysql", table, len(df))
    with engine.begin() as c:
        for table, cols in MY_KEYS.items():
            c.execute(text(f"ALTER TABLE {table} ADD PRIMARY KEY ({', '.join(cols)})"))
        for table, col in MY_INDEXES:
            c.execute(text(f"CREATE INDEX ix_{table}_{col} ON {table} ({col})"))
    engine.dispose()


if __name__ == "__main__":
    which = sys.argv[2] if len(sys.argv) > 2 else "all"
    if which in ("all", "postgres"):
        load_postgres()
    if which in ("all", "mysql"):
        load_mysql()
    print("loaded")
