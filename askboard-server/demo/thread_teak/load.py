"""Load Thread & Teak's shop data made by generate.py into PostgreSQL. Runs in the api container.

  shop/*.parquet -> database threadteak_shop on the app's own Postgres server (dataviz-postgres, port 5434 from
                    the host), with a read-only login threadteak_reader
  app/*.jsonl    -> MongoDB (demo-mongo): done from the host with mongoimport, see load_mongo.sh
  files/*        -> uploaded through the API by build.py (the connections step)

The tables are dropped and loaded again each run, in chunks, so a re-run gives the same database.
Usage: python load.py [DIR]   (default /tmp/thread_teak)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

DIR = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/thread_teak")
DATABASE = "threadteak_shop"
READER = "threadteak_reader"
READER_PASSWORD = "Sample-Read-2026"  # sample data for local development only

# table -> primary key, in the order they load (parents before children)
KEYS = {
    "warehouses": "warehouse_id",
    "categories": "category_id",
    "brands": "brand_id",
    "products": "product_id",
    "customers": "customer_id",
    "coupons": "coupon_id",
    "orders": "order_id",
    "order_items": "order_item_id",
    "payments": "payment_id",
    "shipments": "shipment_id",
    "returns": "return_id",
    "coupon_redemptions": "redemption_id",
    "inventory_snapshots": "snapshot_id",
}
FOREIGN = [
    ("products", "brand_id", "brands", "brand_id"),
    ("products", "category_id", "categories", "category_id"),
    ("orders", "customer_id", "customers", "customer_id"),
    ("orders", "warehouse_id", "warehouses", "warehouse_id"),
    ("order_items", "order_id", "orders", "order_id"),
    ("order_items", "product_id", "products", "product_id"),
    ("payments", "order_id", "orders", "order_id"),
    ("shipments", "order_id", "orders", "order_id"),
    ("shipments", "warehouse_id", "warehouses", "warehouse_id"),
    ("returns", "order_id", "orders", "order_id"),
    ("returns", "order_item_id", "order_items", "order_item_id"),
    ("returns", "product_id", "products", "product_id"),
    ("coupon_redemptions", "coupon_id", "coupons", "coupon_id"),
    ("coupon_redemptions", "order_id", "orders", "order_id"),
    ("inventory_snapshots", "warehouse_id", "warehouses", "warehouse_id"),
    ("inventory_snapshots", "category_id", "categories", "category_id"),
]
INDEXES = [
    ("orders", "order_date"),
    ("orders", "status"),
    ("orders", "payment_method"),
    ("order_items", "product_id"),
    ("shipments", "dispatched_at"),
    ("returns", "requested_at"),
    ("payments", "method"),
    ("customers", "signup_date"),
    ("inventory_snapshots", "snapshot_date"),
]
COMMENTS = {
    "warehouses": "The five fulfilment centres (FCs) that pick, pack and ship orders, and who runs each one.",
    "categories": "Subcategories in six groups, with the category head who owns each group.",
    "brands": "Thread & Teak's own labels and the partner brands sold on the app.",
    "products": "One row per SKU: brand, category, MRP, usual discount and what one unit costs us.",
    "customers": "People who signed up on the app or the website, with their city and loyalty tier.",
    "coupons": "Coupon codes: first order, sale, card, referral, push and creator codes.",
    "orders": "One row per order. items_total is the selling price of the items (GMV); net_amount is what the "
    "customer paid after the coupon and with shipping. Status: Processing, Shipped, Delivered, Returned, RTO "
    "(came back undelivered) or Cancelled.",
    "order_items": "Order lines: the price paid per unit, the discount off MRP and the cost of goods.",
    "payments": "How each order was paid: UPI, card, wallet, pay later, net banking or cash on delivery.",
    "shipments": "One parcel per shipped order: courier, promised date, delivery and RTO.",
    "returns": "Items customers sent back after delivery, why, and the refund or exchange.",
    "coupon_redemptions": "Each order that used a coupon and the discount it gave.",
    "inventory_snapshots": "Stock at each warehouse and subcategory every Monday.",
}
VIEW = """
CREATE VIEW order_lines AS
SELECT oi.order_item_id, o.order_id, o.order_number, o.order_date, o.order_ts, o.platform, o.status,
       o.payment_method, o.sale_event, o.is_first_order, o.coupon_code, o.ship_city, o.ship_state, o.ship_region,
       w.warehouse_code, w.warehouse_name, w.manager_email AS warehouse_manager_email,
       c.customer_id, c.lifetime_tier, p.product_id, p.sku, p.product_name, p.brand_name, p.is_own_label,
       cat.category_group, cat.category_name, cat.category_head, cat.category_head_email,
       oi.quantity, oi.mrp, oi.unit_price, oi.discount_pct, oi.line_amount, oi.line_cost,
       oi.line_amount - oi.line_cost AS gross_margin, oi.is_returned
FROM order_items oi
JOIN orders o ON o.order_id = oi.order_id
JOIN customers c ON c.customer_id = o.customer_id
JOIN products p ON p.product_id = oi.product_id
JOIN categories cat ON cat.category_id = p.category_id
JOIN warehouses w ON w.warehouse_id = o.warehouse_id
"""


def main() -> None:
    admin_url = make_url(os.environ["DV_DATABASE_URL"])
    server = create_engine(admin_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server.connect() as c:
        if not c.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": DATABASE}):
            c.execute(text(f"CREATE DATABASE {DATABASE}"))
        if not c.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :n"), {"n": READER}):
            c.execute(text(f"CREATE ROLE {READER} LOGIN PASSWORD '{READER_PASSWORD}'"))
        # only this database for the reader: no other database on the shared server
        c.execute(text(f"REVOKE CONNECT ON DATABASE {DATABASE} FROM PUBLIC"))
    server.dispose()
    engine = create_engine(admin_url.set(database=DATABASE))
    with engine.begin() as c:
        c.execute(text("DROP VIEW IF EXISTS order_lines"))
        for table in reversed(list(KEYS)):
            c.execute(text(f"DROP TABLE IF EXISTS {table} CASCADE"))
    for table in KEYS:
        df = pd.read_parquet(DIR / "shop" / f"{table}.parquet")
        # Postgres takes at most 65,535 values in one statement, so wide tables go in smaller chunks
        rows = min(4000, 60_000 // len(df.columns))
        df.to_sql(table, engine, index=False, chunksize=rows, method="multi")
        print("postgres", table, len(df), flush=True)
        del df
    with engine.begin() as c:
        for table, key in KEYS.items():
            c.execute(text(f"ALTER TABLE {table} ADD PRIMARY KEY ({key})"))
        for table, col, ref, ref_col in FOREIGN:
            c.execute(text(f"ALTER TABLE {table} ADD FOREIGN KEY ({col}) REFERENCES {ref} ({ref_col})"))
        for table, col in INDEXES:
            c.execute(text(f"CREATE INDEX ON {table} ({col})"))
        c.execute(text("ALTER TABLE orders ADD UNIQUE (order_number)"))
        for table, comment in COMMENTS.items():
            quoted = comment.replace("'", "''")  # COMMENT takes no bind parameters
            c.execute(text(f"COMMENT ON TABLE {table} IS '{quoted}'"))
        c.execute(text(VIEW))
        view_note = "Order lines with their order, product, category and warehouse."
        c.execute(text(f"COMMENT ON VIEW order_lines IS '{view_note}'"))
        c.execute(text(f"GRANT CONNECT ON DATABASE {DATABASE} TO {READER}"))
        c.execute(text(f"GRANT USAGE ON SCHEMA public TO {READER}"))
        c.execute(text(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {READER}"))
        c.execute(text("ANALYZE"))
    engine.dispose()
    print("loaded")


if __name__ == "__main__":
    main()
