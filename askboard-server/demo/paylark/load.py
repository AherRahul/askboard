"""Load the Paylark Finance data made by generate.py into its stores. Runs in the api container.

  lending/*.parquet   -> PostgreSQL database paylark_lending (the app's Postgres server), read-only login paylark_reader
  payments/*.parquet  -> MySQL database paylark_payments (demo-mysql), read-only login paylark_reader
  app/*.jsonl         -> MongoDB (demo-mongo): done from the host with mongoimport, see load_mongo.sh

Usage: python load.py [DIR] [all|postgres|mysql]   (default /tmp/paylark all)
Each table is dropped and loaded again, in chunks, so a run can be repeated.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import String, create_engine, text
from sqlalchemy.engine import make_url

DIR = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/paylark")
PG_DB = "paylark_lending"
MY_DB = "paylark_payments"
READER = "paylark_reader"
READER_PASSWORD = "Sample-Read-2026"  # sample data for local development only
MYSQL_ROOT = "mysql+pymysql://root:demo-root@host.docker.internal:3307"  # the sample MySQL server, local only

PG_KEYS = {
    "zones": ["zone_id"],
    "cities": ["city"],
    "borrowers": ["borrower_id"],
    "loan_applications": ["application_id"],
    "loans": ["loan_id"],
    "emi_schedule": ["emi_id"],
    "collection_actions": ["action_id"],
    "dpd_snapshots": ["snapshot_month", "zone_name", "product", "dpd_bucket"],
    "vintage_curves": ["vintage_month", "product", "zone_name", "months_on_book"],
    "roll_rates": ["snapshot_month", "product", "zone_name", "from_bucket", "to_bucket"],
}
PG_FOREIGN = [
    ("cities", "zone_name", "zones", "zone_name"),
    ("borrowers", "city", "cities", "city"),
    ("loan_applications", "borrower_id", "borrowers", "borrower_id"),
    ("loans", "application_id", "loan_applications", "application_id"),
    ("loans", "borrower_id", "borrowers", "borrower_id"),
    ("emi_schedule", "loan_id", "loans", "loan_id"),
    ("collection_actions", "loan_id", "loans", "loan_id"),
]
PG_INDEXES = [
    ("loan_applications", "applied_on"),
    ("loan_applications", "product"),
    ("loans", "disbursed_on"),
    ("loans", "zone_name"),
    ("loans", "status"),
    ("emi_schedule", "due_date"),
    ("emi_schedule", "paid_on"),
    ("collection_actions", "action_date"),
    ("borrowers", "zone_name"),
]
PG_COMMENTS = {
    "zones": "The five business zones, the zonal business head and the collections manager of each.",
    "cities": "Cities Paylark lends in, with state, zone and map position.",
    "borrowers": "Everyone who has applied for a Paylark loan. PAN and phone are stored masked only; monthly_income is "
    "what the applicant declared.",
    "loan_applications": "One row per loan application: channel, product, bureau band, the underwriting model, the "
    "decision, the reason and how long it took.",
    "loans": "One row per disbursed loan, with its state on 25 December 2026: principal outstanding, days past due "
    "and bucket.",
    "emi_schedule": "Every EMI of every loan up to March 2027, and how and when it was paid.",
    "collection_actions": "Calls, field visits, notices and payments on loans that fell behind, with the outcome.",
    "dpd_snapshots": "The loan book at each month end (25 December for December 2026), by zone, product and days "
    "past due bucket.",
    "vintage_curves": "For the loans disbursed in each month: how many had ever been more than 30 days past due by "
    "each month on book.",
    "roll_rates": "How loans moved between days past due buckets from one month end to the next.",
}
VIEW = """
CREATE VIEW repayments AS
SELECT e.emi_id AS repayment_id, e.loan_id, l.loan_ref, l.product, l.zone_name, e.installment_no, e.due_date,
       e.paid_on, e.amount_paid, e.payment_mode, e.days_late, e.emi_status
FROM emi_schedule e
JOIN loans l ON l.loan_id = e.loan_id
WHERE e.amount_paid > 0
"""

MY_KEYS = {
    "merchants": ["merchant_id"],
    "upi_transactions": ["txn_id"],
    "settlements": ["settlement_id"],
    "disputes": ["dispute_id"],
}
MY_INDEXES = [
    ("upi_transactions", "txn_date"),
    ("upi_transactions", "merchant_id"),
    ("upi_transactions", "status"),
    ("settlements", "period_end"),
    ("settlements", "merchant_id"),
    ("disputes", "raised_on"),
    ("merchants", "onboarded_on"),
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
        c.execute(text("DROP VIEW IF EXISTS repayments"))
        for table in reversed(list(PG_KEYS)):
            c.execute(text(f"DROP TABLE IF EXISTS {table} CASCADE"))
    for table in PG_KEYS:
        df = pd.read_parquet(DIR / "lending" / f"{table}.parquet")
        # one INSERT carries at most 65,535 values, so the chunk shrinks as the table widens
        df.to_sql(table, engine, index=False, chunksize=60_000 // len(df.columns), method="multi")
        print("postgres", table, len(df))
    with engine.begin() as c:
        for table, cols in PG_KEYS.items():
            c.execute(text(f"ALTER TABLE {table} ADD PRIMARY KEY ({', '.join(cols)})"))
        c.execute(text("ALTER TABLE zones ADD UNIQUE (zone_name)"))
        for table, col, ref, ref_col in PG_FOREIGN:
            c.execute(text(f"ALTER TABLE {table} ADD FOREIGN KEY ({col}) REFERENCES {ref} ({ref_col})"))
        for table, col in PG_INDEXES:
            c.execute(text(f"CREATE INDEX ON {table} ({col})"))
        for table, comment in PG_COMMENTS.items():
            quoted = comment.replace("'", "''")  # COMMENT takes no bind parameters
            c.execute(text(f"COMMENT ON TABLE {table} IS '{quoted}'"))
        c.execute(text(VIEW))
        c.execute(text("COMMENT ON VIEW repayments IS 'Every EMI payment received: when, how much and how.'"))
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
        df = pd.read_parquet(DIR / "payments" / f"{table}.parquet")
        # text columns as VARCHAR sized to the data, so they can be keys and indexes (TEXT can't, unsized)
        sized = {
            col: String(max(16, int(df[col].astype(str).str.len().max() * 1.5)))
            for col in df.columns
            if pd.api.types.is_string_dtype(df[col]) or df[col].dtype == object
        }
        sized = {col: kind for col, kind in sized.items() if not _is_date(df[col])}
        df.to_sql(table, engine, index=False, chunksize=30_000 // len(df.columns), method="multi", dtype=sized)

        print("mysql", table, len(df))
    with engine.begin() as c:
        for table, cols in MY_KEYS.items():
            c.execute(text(f"ALTER TABLE {table} ADD PRIMARY KEY ({', '.join(cols)})"))
        for table, col in MY_INDEXES:
            c.execute(text(f"CREATE INDEX ix_{table}_{col} ON {table} ({col})"))
    engine.dispose()


def _is_date(series: pd.Series) -> bool:
    """An object column of dates (Parquet's date type comes back as Python dates)."""
    sample = series.dropna().head(20)
    return not sample.empty and all(hasattr(v, "isoformat") and not isinstance(v, str) for v in sample)


if __name__ == "__main__":
    which = sys.argv[2] if len(sys.argv) > 2 else "all"
    if which in ("all", "postgres"):
        load_postgres()
    if which in ("all", "mysql"):
        load_mysql()
    print("loaded")
