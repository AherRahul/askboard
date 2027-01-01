"""Load the Bluebird Traders data made by generate.py into its stores. Runs in the api container.

  sales/*.parquet  -> PostgreSQL database bluebird_sales (dataviz-postgres), read-only login bluebird_reader
  ops/*.parquet    -> MySQL database bluebird_ops (demo-mysql), read-only login bluebird_reader
  engage/*.jsonl   -> MongoDB (demo-mongo): done from the host with mongoimport, see load_mongo.sh

Usage: python load.py [DIR]   (default /tmp/bluebird)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import String, create_engine, text
from sqlalchemy.engine import make_url

DIR = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/bluebird")
READER = "bluebird_reader"
READER_PASSWORD = "Sample-Read-2026"  # sample data for local development only

PG_KEYS = {
    "regions": ["region_id"],
    "cities": ["city_id"],
    "sales_reps": ["rep_id"],
    "customers": ["customer_id"],
    "products": ["product_id"],
    "orders": ["order_id"],
    "order_items": ["order_item_id"],
    "payments": ["payment_id"],
    "returns": ["return_id"],
    "sales_targets": ["target_id"],
}
PG_FOREIGN = [
    ("cities", "region_id", "regions", "region_id"),
    ("sales_reps", "region_id", "regions", "region_id"),
    ("customers", "city_id", "cities", "city_id"),
    ("customers", "region_id", "regions", "region_id"),
    ("customers", "rep_id", "sales_reps", "rep_id"),
    ("orders", "customer_id", "customers", "customer_id"),
    ("orders", "rep_id", "sales_reps", "rep_id"),
    ("order_items", "order_id", "orders", "order_id"),
    ("order_items", "product_id", "products", "product_id"),
    ("payments", "order_id", "orders", "order_id"),
    ("returns", "order_id", "orders", "order_id"),
    ("sales_targets", "rep_id", "sales_reps", "rep_id"),
]
PG_INDEXES = [
    ("orders", "order_date"),
    ("orders", "status"),
    ("orders", "channel"),
    ("payments", "invoice_date"),
    ("order_items", "product_id"),
    ("customers", "region_id"),
    ("returns", "return_date"),
]
PG_COMMENTS = {
    "regions": "The six sales regions and who heads each one.",
    "cities": "Cities Bluebird delivers to, with their state, region, map position and serving warehouse.",
    "sales_reps": "Field sales people; one manager per region.",
    "customers": "Retailers and businesses that buy from Bluebird: kirana stores, supermarkets, pharmacies, HoReCa, "
    "online sellers and sub-distributors.",
    "products": "The catalogue: one row per SKU with MRP, trade price (unit_price), cost and GST rate.",
    "orders": "One row per sales order. gross_amount is before GST. Status: Processing, Shipped, Delivered, "
    "Returned or Cancelled.",
    "order_items": "Order lines. line_total is after the line discount and before GST; line_cost is the cost of goods.",
    "payments": "One invoice per delivered order and how it was paid. paid_date is empty while it is unpaid.",
    "returns": "Orders sent back, why, and the refund.",
    "sales_targets": "Monthly sales target per sales rep, in rupees.",
}
VIEW = """
CREATE VIEW order_lines AS
SELECT oi.order_item_id, o.order_id, o.order_number, o.order_date, o.order_ts, o.channel, o.status,
       o.warehouse_code, c.customer_id, c.customer_name, c.customer_type, c.city_name, c.state, c.region_name,
       r.rep_id, r.rep_name, p.product_id, p.sku, p.product_name, p.brand, p.category, p.is_private_label,
       oi.quantity, oi.unit_price, oi.discount_pct, oi.line_total, oi.line_cost,
       oi.line_total - oi.line_cost AS gross_margin
FROM order_items oi
JOIN orders o ON o.order_id = oi.order_id
JOIN customers c ON c.customer_id = o.customer_id
JOIN sales_reps r ON r.rep_id = o.rep_id
JOIN products p ON p.product_id = oi.product_id
"""

MY_KEYS = {
    "warehouses": ["warehouse_id"],
    "suppliers": ["supplier_id"],
    "purchase_orders": ["po_id"],
    "po_lines": ["po_line_id"],
    "shipments": ["shipment_id"],
    "inventory_snapshots": ["snapshot_date", "warehouse_id", "category"],
    "stock_levels": ["warehouse_id", "sku"],
}
MY_INDEXES = [
    ("purchase_orders", "order_date"),
    ("purchase_orders", "supplier_id"),
    ("po_lines", "po_id"),
    ("shipments", "dispatched_at"),
    ("shipments", "order_id"),
    ("inventory_snapshots", "warehouse_code"),
]


def load_postgres() -> None:
    admin_url = make_url(os.environ["DV_DATABASE_URL"])
    server = create_engine(admin_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server.connect() as c:
        if not c.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": "bluebird_sales"}):
            c.execute(text("CREATE DATABASE bluebird_sales"))
        if not c.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :n"), {"n": READER}):
            c.execute(text(f"CREATE ROLE {READER} LOGIN PASSWORD '{READER_PASSWORD}'"))
    server.dispose()
    engine = create_engine(admin_url.set(database="bluebird_sales"))
    with engine.begin() as c:
        c.execute(text("DROP VIEW IF EXISTS order_lines"))
        for table in reversed(list(PG_KEYS)):
            c.execute(text(f"DROP TABLE IF EXISTS {table} CASCADE"))
    for table in PG_KEYS:
        df = pd.read_parquet(DIR / "sales" / f"{table}.parquet")
        df.to_sql(table, engine, index=False, chunksize=5000, method="multi")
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
        c.execute(text(VIEW))
        c.execute(
            text("COMMENT ON VIEW order_lines IS 'Order lines with their order, customer, sales rep and product.'")
        )
        c.execute(text(f"GRANT CONNECT ON DATABASE bluebird_sales TO {READER}"))
        c.execute(text(f"GRANT USAGE ON SCHEMA public TO {READER}"))
        c.execute(text(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {READER}"))
        c.execute(text("ANALYZE"))
    engine.dispose()


def load_mysql() -> None:
    root = create_engine("mysql+pymysql://root:demo-root@host.docker.internal:3307/mysql", isolation_level="AUTOCOMMIT")
    with root.connect() as c:
        c.execute(text("CREATE DATABASE IF NOT EXISTS bluebird_ops CHARACTER SET utf8mb4"))
        c.execute(text(f"CREATE USER IF NOT EXISTS '{READER}'@'%' IDENTIFIED BY '{READER_PASSWORD}'"))
        c.execute(text(f"GRANT SELECT, SHOW VIEW ON bluebird_ops.* TO '{READER}'@'%'"))
    root.dispose()
    engine = create_engine("mysql+pymysql://root:demo-root@host.docker.internal:3307/bluebird_ops")
    with engine.begin() as c:
        for table in MY_KEYS:
            c.execute(text(f"DROP TABLE IF EXISTS {table}"))
    for table in MY_KEYS:
        df = pd.read_parquet(DIR / "ops" / f"{table}.parquet")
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
