"""Build out the Bluebird Traders workspace through the API, as its demo admin, like a real team would.

Every step finds its rows again by name first, so a step can run again without making duplicates.
Usage, from askboard-server (the api container sees this folder at /code/demo/bluebird):
    docker compose exec -T api python -E demo/bluebird/build.py <step> [<step> ...]

    people        workspace preferences (INR, en-IN, Asia/Kolkata, April year), 9 roles, 16 team members
    connections   the Postgres and MySQL sample databases and four uploaded files
    datasets      19 SQL datasets with their metrics
    labels        a readable name for every dataset column
    charts        48 charts, every chart type at least once
    dashboards    9 boards, one with every chart type
    policies      access rules: row rules (regional managers see their region) and column rules (cost, pay)
    automation    alerts, digests and morning refreshes
    sqlwork       saved queries, verified answers and data notes
    collab        Team chat channels, posted by the people themselves
    lab           a Python editor script and an automation
    all           every step in that order

The files to upload are read from FILES, where generate.py wrote them. `-E` keeps Python from scanning PYTHONPATH
(this script needs only httpx), which avoids a slow bind-mount walk on a busy machine.
"""

from __future__ import annotations

import contextlib
import sys
from pathlib import Path
from typing import Any

from bb_api import Api, ApiFailed

FILES = Path("/tmp/bluebird/files")
READER_PASSWORD = "Sample-Read-2026"  # the sample databases' read-only login (local development only)
api = Api()


def by_name(items: list[dict[str, Any]], name: str, key: str = "name") -> dict[str, Any] | None:
    return next((i for i in items if str(i.get(key, "")).lower() == name.lower()), None)


def listed(path: str, **params: Any) -> list[dict[str, Any]]:
    """All of a list route's items: some routes page (datasets show 10 a page), so ask page after page until
    one brings nothing new."""
    out: list[dict[str, Any]] = []
    seen: set[Any] = set()
    for page in range(1, 200):
        reply = api.get(path, params={**params, "page": page})
        items = (
            reply
            if isinstance(reply, list)
            else next((reply[k] for k in ("items", "results", "rows", "data") if isinstance(reply.get(k), list)), [])
        )
        fresh = [i for i in items if i.get("id", id(i)) not in seen]
        if not fresh:
            break
        seen.update(i.get("id", id(i)) for i in fresh)
        out.extend(fresh)
    return out


# --- People ---------------------------------------------------------------------------------------------------------

PREFERENCES = {
    "timezone": "Asia/Kolkata",
    "week_start": 1,
    "fiscal_start": 4,
    "currency": "INR",
    "locale": "en-IN",
    "default_dataset_mode": "direct_query",
}

# role -> (description, permission codes)
VIEW = ["dashboards.read", "charts.read", "datasets.read", "insight_ai.use", "chat.read", "chat.post"]
ROLES: dict[str, tuple[str, list[str]]] = {
    "Leadership": (
        "Senior leaders: every dashboard and report, read only.",
        [*VIEW, "dashboards.export.pdf", "charts.export.visual", "charts.export.data", "alerts.read"],
    ),
    "Sales Leadership": (
        "National sales: all regions, targets and margins.",
        [
            *VIEW,
            "dashboards.export.pdf",
            "charts.export.visual",
            "charts.export.data",
            "alerts.read",
            "alerts.manage",
            "saved_queries.read",
            "chat.create_channels",
        ],
    ),
    "Regional Sales Manager": (
        "Heads one sales region and sees only that region's customers and orders.",
        [*VIEW, "dashboards.export.pdf", "charts.export.visual", "alerts.read"],
    ),
    "Finance": (
        "Finance and credit control: budgets, receivables and margins.",
        [
            *VIEW,
            "dashboards.manage",
            "dashboards.export.pdf",
            "charts.manage",
            "charts.export.visual",
            "charts.export.data",
            "charts.export.raw",
            "datasets.manage",
            "databases.read",
            "sqllab.execute",
            "saved_queries.read",
            "saved_queries.manage",
            "query_history.read",
            "alerts.read",
            "alerts.manage",
            "chat.create_channels",
        ],
    ),
    "Operations": (
        "Warehouses, deliveries, stock and suppliers.",
        [
            *VIEW,
            "dashboards.manage",
            "dashboards.export.pdf",
            "charts.manage",
            "charts.export.visual",
            "charts.export.data",
            "sqllab.execute",
            "saved_queries.read",
            "query_history.read",
            "alerts.read",
            "alerts.manage",
            "workflows.read",
            "chat.create_channels",
        ],
    ),
    "Customer Support": (
        "Support tickets, reviews and the ordering app.",
        [*VIEW, "charts.export.visual", "alerts.read"],
    ),
    "Marketing": (
        "Campaign spend, leads and the revenue they bring.",
        [
            *VIEW,
            "dashboards.manage",
            "dashboards.export.pdf",
            "charts.manage",
            "charts.export.visual",
            "charts.export.data",
            "alerts.read",
            "alerts.manage",
            "chat.create_channels",
        ],
    ),
    "Data Analyst": (
        "Builds datasets, charts and dashboards for every team.",
        [
            *VIEW,
            "dashboards.manage",
            "dashboards.export.pdf",
            "charts.manage",
            "charts.export.visual",
            "charts.export.data",
            "charts.export.raw",
            "datasets.manage",
            "databases.read",
            "databases.manage",
            "sqllab.execute",
            "saved_queries.read",
            "saved_queries.manage",
            "query_history.read",
            "python_lab.run.execute",
            "python_lab.run.view",
            "python_lab.script.view",
            "python_lab.script.create",
            "python_lab.script.edit",
            "python_lab.environment.view",
            "python_lab.artifact.view",
            "python_lab.artifact.download",
            "python_lab.artifact.save_dataset",
            "workflows.read",
            "workflows.manage",
            "alerts.read",
            "alerts.manage",
            "security_policies.read",
            "chat.create_channels",
        ],
    ),
    "People and HR": ("Headcount, attendance and pay.", [*VIEW, "charts.export.visual", "charts.export.data"]),
}

# full name, title (kept in the role's people list via the name only), role; emails are first.last@bluebird.example
TEAM = [
    ("Dev Raghavan", "Leadership"),
    ("Sanjay Mehta", "Sales Leadership"),
    ("Rohit Malhotra", "Regional Sales Manager"),  # North
    ("Kavya Iyer", "Regional Sales Manager"),  # South
    ("Arindam Bose", "Regional Sales Manager"),  # East
    ("Neha Kulkarni", "Regional Sales Manager"),  # West
    ("Vikram Choudhary", "Regional Sales Manager"),  # Central
    ("Pranjal Baruah", "Regional Sales Manager"),  # North-East
    ("Meera Pillai", "Finance"),
    ("Arjun Desai", "Finance"),
    ("Farah Siddiqui", "Operations"),
    ("Gaurav Sethi", "Operations"),
    ("Lakshmi Narayanan", "Customer Support"),
    ("Ishaan Kapoor", "Marketing"),
    ("Ritika Bansal", "Data Analyst"),
    ("Tanvi Joshi", "People and HR"),
]


def email_of(name: str) -> str:
    return name.lower().replace(" ", ".") + "@bluebird.example"


def people() -> None:
    api.put("/workspace/preferences", PREFERENCES)
    print("preferences set")
    codes: dict[str, int] = {}
    for module in api.get("/permissions")["modules"]:
        for sub in module["submodules"]:
            for perm in sub["permissions"]:
                codes[perm["code"]] = perm["id"]
    roles = listed("/roles")
    for name, (description, perms) in ROLES.items():
        ids = sorted(codes[c] for c in perms)
        row = by_name(roles, name)
        if row is None:
            api.post("/roles", {"name": name, "description": description, "permission_ids": ids, "is_active": True})
            print("role made", name)
        else:
            api.put(f"/roles/{row['id']}/permissions", {"permission_ids": ids})
    roles = listed("/roles")
    members = listed("/members")
    known = {str(m.get("email", "")).lower() for m in members}
    for name, role in TEAM:
        email = email_of(name)
        if email in known:
            continue
        made = api.post("/members", {"full_name": name, "email": email, "role_id": by_name(roles, role)["id"]})
        print("member made", name, role, bool(made))


# --- Connections ----------------------------------------------------------------------------------------------------

DATABASES = [
    {
        "name": "Bluebird Sales",
        "db_type": "postgres",
        "host": "host.docker.internal",
        "port": 5434,
        "database_name": "bluebird_sales",
        "username": "bluebird_reader",
        "password": READER_PASSWORD,
        "tls_enabled": False,
    },
    {
        "name": "Bluebird Operations",
        "db_type": "mysql",
        "host": "host.docker.internal",
        "port": 3307,
        "database_name": "bluebird_ops",
        "username": "bluebird_reader",
        "password": READER_PASSWORD,
        "tls_enabled": False,
    },
    {
        # A document database: Askboard copies each collection into a table and queries the copy.
        "name": "Bluebird Engagement",
        "db_type": "mongodb",
        "host": "host.docker.internal",
        "port": 27018,
        "username": "bluebird_reader",
        "password": READER_PASSWORD,
        "options": {"connect_with": "host", "auth_source": "bluebird_engage", "database": "bluebird_engage"},
    },
]
UPLOADS = [
    ("HR records", "sqlite", "bluebird_hr.sqlite"),
    ("Marketing spend", "csv", "marketing_spend_daily.csv"),
    ("Finance budget vs actual", "excel", "finance_budget_vs_actual.xlsx"),
    ("Product catalogue", "json", "product_catalog.json"),
]


def connections() -> None:
    rows = listed("/connections")
    for form in DATABASES:
        if by_name(rows, form["name"]):
            continue
        tested = api.post("/connections/test", form)
        token = tested.get("test_token") if isinstance(tested, dict) else None
        made = api.post("/connections", {**form, "test_token": token})
        print("source made", form["name"], made.get("id"), made.get("status"))
        if form["db_type"] == "mongodb":
            wait_for_copy(made["id"])
    for name, db_type, file_name in UPLOADS:
        if by_name(rows, name):
            continue
        with open(FILES / file_name, "rb") as fh:
            made = api.call(
                "POST", "/connections/upload", files={"file": (file_name, fh)}, data={"name": name, "db_type": db_type}
            )
        print("upload made", name, made.get("id"), made.get("status"))
    for row in listed("/connections"):
        if row.get("status") != "connected":
            api.post(f"/connections/{row['id']}/test")
        print(row["id"], row["name"], row["db_type"], "->", _schemas_and_tables(row["id"]))


def wait_for_copy(connection_id: int, minutes: int = 15) -> None:
    """A copied connection (MongoDB) has no tables until its first update finishes."""
    import time

    for _ in range(minutes * 12):
        sync = api.get(f"/connections/{connection_id}").get("sync") or {}
        if sync.get("status") == "success":
            print("copied", sync.get("table_count"), "tables,", sync.get("row_count"), "rows")
            return
        if sync.get("status") in ("failed", "error"):
            raise ApiFailed(f"the copy failed: {sync}")
        time.sleep(5)
    raise ApiFailed("the copy did not finish in time")


def _schemas_and_tables(connection_id: int) -> dict[str, list[str]]:
    """Each schema of a connection and its table names."""
    reply = api.get(f"/connections/{connection_id}/schemas")
    schemas = reply if isinstance(reply, list) else reply.get("schemas") or reply.get("items") or []
    out: dict[str, list[str]] = {}
    for schema in schemas:
        name = schema if isinstance(schema, str) else schema.get("name")
        tables = api.get(f"/connections/{connection_id}/tables", params={"schema": name})
        items = tables if isinstance(tables, list) else tables.get("tables") or tables.get("items") or []
        out[name] = [t if isinstance(t, str) else t.get("name") or t.get("table_name") for t in items]
    return out


# --- Datasets -------------------------------------------------------------------------------------------------------

SALES, OPS, HR, MKT, FIN, CAT = (
    "Bluebird Sales",
    "Bluebird Operations",
    "HR records",
    "Marketing spend",
    "Finance budget vs actual",
    "Product catalogue",
)

# name -> (connection, description, SQL, metrics [(key, label, formula, format)])
DATASETS: dict[str, tuple[str, str, str, list[tuple[str, str, str, str | None]]]] = {
    "Sales order lines": (
        SALES,
        "Every order line that was not cancelled, with its order, customer, sales rep and "
        "product. line_total is the value after the line discount and before GST.",
        """SELECT ol.*, CAST(EXTRACT(MONTH FROM ol.order_date) AS INTEGER) AS month_number, rg.region_head,
       rg.region_head_email
FROM order_lines ol
JOIN regions rg ON rg.region_name = ol.region_name
WHERE ol.status <> 'Cancelled'""",
        [
            ("net_sales", "Net sales", "SUM([line_total])", "currency"),
            ("gross_margin", "Gross margin", "SUM([line_total]) - SUM([line_cost])", "currency"),
            (
                "margin_pct",
                "Margin %",
                "(SUM([line_total]) - SUM([line_cost])) / NULLIF(SUM([line_total]), 0)",
                "percent",
            ),
            ("orders", "Orders", "DISTINCTCOUNT([order_id])", "number"),
            ("units", "Units", "SUM([quantity])", "number"),
            (
                "avg_order_value",
                "Average order value",
                "SUM([line_total]) / NULLIF(DISTINCTCOUNT([order_id]), 0)",
                "currency",
            ),
        ],
    ),
    "Orders": (
        SALES,
        "One row per sales order with its customer, city on the map, channel and sales rep. "
        "gross_amount is before GST.",
        """SELECT o.order_id, o.order_number, o.order_date, o.order_ts, o.channel, o.status, o.warehouse_code,
       o.gross_amount, o.payment_terms_days, c.customer_id, c.customer_name, c.customer_type, c.city_name,
       c.state, c.region_name, ci.latitude AS city_latitude, ci.longitude AS city_longitude,
       r.rep_name, rg.region_head_email
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN cities ci ON ci.city_id = c.city_id
JOIN sales_reps r ON r.rep_id = o.rep_id
JOIN regions rg ON rg.region_id = c.region_id""",
        [
            ("order_count", "Orders", "COUNT(*)", "number"),
            ("order_value", "Order value", "SUM([gross_amount])", "currency"),
        ],
    ),
    "Receivables": (
        SALES,
        "Invoices for delivered orders and how they were paid. outstanding is what is still owed; "
        "payment_state says whether an invoice was paid on time, paid late, is not due yet or is overdue.",
        """SELECT p.invoice_number, p.invoice_date, p.due_date, p.paid_date, p.invoice_amount, p.tax_amount,
       p.amount_paid, p.invoice_amount - p.amount_paid AS outstanding, p.method, p.days_to_pay,
       CASE WHEN p.paid_date IS NOT NULL AND p.paid_date <= p.due_date THEN 'Paid on time'
            WHEN p.paid_date IS NOT NULL THEN 'Paid late'
            WHEN p.due_date >= DATE '2026-12-25' THEN 'Not due yet'
            ELSE 'Overdue' END AS payment_state,
       CASE WHEN p.paid_date IS NULL AND p.due_date < DATE '2026-12-25'
            THEN DATE '2026-12-25' - p.due_date END AS days_overdue,
       c.customer_name, c.customer_type, c.region_name, c.city_name, rg.region_head_email
FROM payments p
JOIN orders o ON o.order_id = p.order_id
JOIN customers c ON c.customer_id = o.customer_id
JOIN regions rg ON rg.region_id = c.region_id""",
        [
            ("invoiced", "Invoiced", "SUM([invoice_amount])", "currency"),
            ("collected", "Collected", "SUM([amount_paid])", "currency"),
            ("outstanding_total", "Outstanding", "SUM([outstanding])", "currency"),
        ],
    ),
    "Sales targets": (
        SALES,
        "Each sales rep's monthly target next to what they actually sold that month.",
        """SELECT t.target_month, r.rep_name, r.region_name, rg.region_head_email, t.target_amount,
       COALESCE(a.actual_amount, 0) AS actual_amount
FROM sales_targets t
JOIN sales_reps r ON r.rep_id = t.rep_id
JOIN regions rg ON rg.region_id = r.region_id
LEFT JOIN (
  SELECT rep_id, CAST(DATE_TRUNC('month', order_date) AS DATE) AS month, SUM(gross_amount) AS actual_amount
  FROM orders WHERE status <> 'Cancelled' GROUP BY 1, 2
) a ON a.rep_id = t.rep_id AND a.month = t.target_month""",
        [
            ("target", "Target", "SUM([target_amount])", "currency"),
            ("actual", "Actual", "SUM([actual_amount])", "currency"),
            ("attainment", "Attainment", "SUM([actual_amount]) / NULLIF(SUM([target_amount]), 0)", "percent"),
        ],
    ),
    "Customer retention": (
        SALES,
        "Customers who joined from January 2025: the month of their first order, each "
        "later month they ordered in, and how many months after the first that was.",
        """WITH firsts AS (
  SELECT customer_id, CAST(DATE_TRUNC('month', MIN(order_date)) AS DATE) AS cohort_month
  FROM orders WHERE status <> 'Cancelled' GROUP BY customer_id
), active AS (
  SELECT DISTINCT customer_id, CAST(DATE_TRUNC('month', order_date) AS DATE) AS active_month
  FROM orders WHERE status <> 'Cancelled'
)
SELECT f.cohort_month, a.active_month,
       (EXTRACT(YEAR FROM a.active_month) - EXTRACT(YEAR FROM f.cohort_month)) * 12
         + EXTRACT(MONTH FROM a.active_month) - EXTRACT(MONTH FROM f.cohort_month) AS months_since_first,
       a.customer_id, c.customer_type, c.region_name, rg.region_head_email
FROM firsts f
JOIN active a ON a.customer_id = f.customer_id
JOIN customers c ON c.customer_id = f.customer_id
JOIN regions rg ON rg.region_id = c.region_id
WHERE c.signup_date >= DATE '2025-01-01'""",
        [("active_customers", "Active customers", "DISTINCTCOUNT([customer_id])", "number")],
    ),
    "Customers": (
        SALES,
        "Every customer with where they are, their sales rep and what they have bought since January 2025.",
        """SELECT c.customer_id, c.customer_name, c.customer_type, c.city_name, c.state, c.region_name,
       c.latitude, c.longitude, c.signup_date, c.credit_days, c.credit_limit, c.gstin_registered,
       r.rep_name, rg.region_head_email, s.order_count, s.revenue, s.avg_order_value, s.first_order, s.last_order
FROM customers c
JOIN sales_reps r ON r.rep_id = c.rep_id
JOIN regions rg ON rg.region_id = c.region_id
LEFT JOIN (
  SELECT customer_id, COUNT(*) AS order_count, SUM(gross_amount) AS revenue, AVG(gross_amount) AS avg_order_value,
         MIN(order_date) AS first_order, MAX(order_date) AS last_order
  FROM orders WHERE status <> 'Cancelled' GROUP BY customer_id
) s ON s.customer_id = c.customer_id""",
        [
            ("customer_count", "Customers", "COUNT(*)", "number"),
            ("customer_revenue", "Revenue", "SUM([revenue])", "currency"),
        ],
    ),
    "Returns": (
        SALES,
        "Orders sent back: when, why, the refund and whether the goods went back on the shelf.",
        """SELECT rt.return_id, rt.return_date, rt.reason, rt.refund_amount, rt.restocked, o.order_number,
       o.order_date, o.channel, c.customer_name, c.customer_type, c.region_name, rg.region_head_email
FROM returns rt
JOIN orders o ON o.order_id = rt.order_id
JOIN customers c ON c.customer_id = o.customer_id
JOIN regions rg ON rg.region_id = c.region_id""",
        [("refunds", "Refunds", "SUM([refund_amount])", "currency"), ("return_count", "Returns", "COUNT(*)", "number")],
    ),
    "Shipments": (
        OPS,
        "Deliveries from the eight warehouses: route, distance, freight cost, cartons and whether "
        "they arrived on time.",
        """SELECT s.shipment_id, s.order_number, s.warehouse_code, w.warehouse_name, w.latitude AS warehouse_latitude,
       w.longitude AS warehouse_longitude, s.destination_city, s.destination_state, s.region_name,
       s.dest_latitude, s.dest_longitude, s.carrier, s.distance_km, s.cartons, s.freight_cost, s.dispatched_at,
       s.delivered_at, s.sla_days, s.on_time,
       ROUND(TIMESTAMPDIFF(HOUR, s.dispatched_at, s.delivered_at) / 24, 1) AS delivery_days
FROM shipments s
JOIN warehouses w ON w.warehouse_id = s.warehouse_id""",
        [
            ("shipment_count", "Shipments", "COUNT(*)", "number"),
            ("on_time_rate", "On-time rate", "AVG(CASE WHEN [on_time] = 1 THEN 1.0 ELSE 0 END)", "percent"),
            ("freight", "Freight cost", "SUM([freight_cost])", "currency"),
        ],
    ),
    "Warehouse stock": (
        OPS,
        "A daily snapshot of stock at each warehouse by category: units, value, days of cover and stock-outs.",
        """SELECT i.snapshot_date, i.warehouse_code, w.warehouse_name, w.city AS warehouse_city, i.category,
       i.units_on_hand, i.stock_value, i.days_of_cover, i.stockouts
FROM inventory_snapshots i
JOIN warehouses w ON w.warehouse_id = i.warehouse_id""",
        [
            ("stock_value_total", "Stock value", "SUM([stock_value])", "currency"),
            ("stockout_count", "Stock-outs", "SUM([stockouts])", "number"),
        ],
    ),
    "Purchase orders": (
        OPS,
        "What Bluebird ordered from its suppliers, for which warehouse, and how late it came.",
        """SELECT po.po_number, po.order_date, po.expected_date, po.received_date, po.status, po.category, po.po_value,
       po.days_late, s.supplier_name, s.city AS supplier_city, s.rating AS supplier_rating, w.warehouse_name
FROM purchase_orders po
JOIN suppliers s ON s.supplier_id = po.supplier_id
JOIN warehouses w ON w.warehouse_id = po.warehouse_id""",
        [
            ("po_spend", "Purchase value", "SUM([po_value])", "currency"),
            ("avg_days_late", "Average days late", "AVG([days_late])", "number"),
        ],
    ),
    "Employees": (
        HR,
        "Everyone who works or worked at Bluebird since 2025, with department, band and monthly pay.",
        """SELECT employee_id, full_name, gender, department, job_title, location, join_date, exit_date,
       CASE WHEN exit_date IS NULL THEN 'Active' ELSE 'Left' END AS employment_status, band, monthly_ctc,
       performance_rating
FROM employees""",
        [
            ("headcount", "Headcount", "COUNT(*)", "number"),
            ("payroll", "Monthly payroll", "SUM([monthly_ctc])", "currency"),
        ],
    ),
    "Attendance": (
        HR,
        "Working days, days present, leave and overtime for each person and month.",
        """SELECT a.month, a.employee_id, e.full_name, e.department, e.location, a.working_days, a.days_present,
       a.leave_days, a.overtime_hours
FROM monthly_attendance a
JOIN employees e ON e.employee_id = a.employee_id""",
        [
            ("attendance_rate", "Attendance", "SUM([days_present]) * 1.0 / NULLIF(SUM([working_days]), 0)", "percent"),
            ("overtime", "Overtime hours", "SUM([overtime_hours])", "number"),
        ],
    ),
}
# File connections: their table names are only known once uploaded, so these SQL texts use {table:<connection>}
# or {sheet:<connection>:<sheet name>} and are filled in from the connection's table list.
FILE_DATASETS: dict[str, tuple[str, str, str, list[tuple[str, str, str, str | None]]]] = {
    "Marketing spend": (
        MKT,
        "Daily spend, reach, leads and the orders and revenue each marketing channel brought.",
        "SELECT * FROM {table:Marketing spend}",
        [
            ("spend", "Spend", "SUM([spend_inr])", "currency"),
            ("attributed_revenue", "Attributed revenue", "SUM([attributed_revenue_inr])", "currency"),
            ("roas", "Return on ad spend", "SUM([attributed_revenue_inr]) / NULLIF(SUM([spend_inr]), 0)", "number"),
        ],
    ),
    "Budget vs actual": (
        FIN,
        "Each department's monthly budget and actual cost by cost head.",
        """SELECT CAST(b."Month" || '-01' AS DATE) AS month, b."Department" AS department, b."Cost head" AS cost_head,
       b."Budget (INR)" AS budget, a."Actual (INR)" AS actual, a."Actual (INR)" - b."Budget (INR)" AS variance
FROM {table:Finance budget vs actual} b
JOIN {sheet:Finance budget vs actual:Actuals} a
  ON a."Month" = b."Month" AND a."Department" = b."Department" AND a."Cost head" = b."Cost head\"""",
        [
            ("budget_total", "Budget", "SUM([budget])", "currency"),
            ("actual_total", "Actual", "SUM([actual])", "currency"),
            ("variance_total", "Variance", "SUM([variance])", "currency"),
        ],
    ),
    "Profit and loss": (
        FIN,
        "The monthly profit and loss: revenue, cost of goods, gross margin, operating costs and EBITDA.",
        """SELECT CAST("Month" || '-01' AS DATE) AS month, "Revenue (INR)" AS revenue, "COGS (INR)" AS cogs,
       "Gross margin (INR)" AS gross_margin, "Operating expenses (INR)" AS operating_expenses,
       "EBITDA (INR)" AS ebitda
FROM {sheet:Finance budget vs actual:Profit and loss}""",
        [("ebitda_total", "EBITDA", "SUM([ebitda])", "currency")],
    ),
    "Product catalogue": (
        CAT,
        "The product catalogue: pack, MRP, GST rate, shelf life and where each product comes from.",
        "SELECT * FROM {table:Product catalogue}",
        [("product_count", "Products", "COUNT(*)", "number")],
    ),
}


def _table_names(connection_id: int) -> list[str]:
    return [t for tables in _schemas_and_tables(connection_id).values() for t in tables]


def _fill(sql: str, conns: dict[str, dict[str, Any]]) -> str:
    import re

    def table(match: re.Match[str]) -> str:
        parts = match.group(1).split(":")
        names = _table_names(conns[parts[1]]["id"])
        if parts[0] == "coll":
            if parts[2] not in names:
                raise ApiFailed(f"no collection {parts[2]} in {names}")
            return f'"{parts[2]}"'
        if parts[0] == "table":
            return f'"{names[0]}"'
        wanted = parts[2].lower().replace(" ", "_")
        # a sheet's table is the connection's table name, "_" and the sheet's name; {table:...} above is the
        # first sheet, which on workbooks uploaded before that rule has the plain table name instead
        found = next((n for n in names if n.lower().endswith("_" + wanted.lower())), None)
        if found is None:
            raise ApiFailed(f"no sheet {parts[2]} in {names}")
        return f'"{found}"'

    return re.sub(r"\{((?:table|sheet|coll):[^}]+)\}", table, sql)


# How each metric reads in charts: d3-format text, as askboard-react/src/features/charts/format.ts formatPattern
# reads it. "$" stands for the workspace currency, so "$,.0f" is whole rupees here.
FORMAT_PATTERNS = {"currency": "$,.0f", "percent": ".1%", "number": ",.0f"}
METRIC_PATTERNS = {  # the few that need decimals
    "avg_days_late": ",.1f",
    "roas": ",.2f",
    "avg_csat": ",.2f",
    "avg_resolution_hours": ",.1f h",  # a unit after the number: "18.3 h"
    "avg_first_response": ",.0f min",
    "avg_rating": ",.2f",
}


def metric_pattern(key: str, fmt: str | None) -> str | None:
    return METRIC_PATTERNS.get(key) or FORMAT_PATTERNS.get(fmt or "", fmt)


def datasets() -> None:
    conns = {c["name"]: c for c in listed("/connections")}
    rows = listed("/datasets")
    for name, (conn, description, sql, metrics) in every_dataset().items():
        row = by_name(rows, name)
        if row is None:
            text = _fill(sql, conns)
            row = api.post(
                "/datasets",
                {
                    "name": name,
                    "description": description,
                    "connection_id": conns[conn]["id"],
                    "source_type": "sql",
                    "sql_text": text,
                    "query_mode": "direct_query",
                },
            )
            print("dataset made", name, row.get("id"))
        else:
            text = _fill(sql, conns)
            if " ".join(
                str(row.get("sql_text") or api.get(f"/datasets/{row['id']}").get("sql_text")).split()
            ) != " ".join(text.split()):
                api.patch(
                    f"/datasets/{row['id']}", {"sql_text": text, "description": description, "confirm_breaking": True}
                )
                print("dataset SQL updated", name)
        have = {m.get("metric_name"): m for m in listed(f"/datasets/{row['id']}/metrics")}
        for key, label, formula, fmt in metrics:
            pattern = metric_pattern(key, fmt)
            if key in have:
                if have[key].get("format_pattern") != pattern:
                    api.patch(f"/datasets/{row['id']}/metrics/{have[key]['id']}", {"format_pattern": pattern})
                continue
            api.post(
                f"/datasets/{row['id']}/metrics",
                {"metric_name": key, "label": label, "expression": formula, "format_pattern": pattern},
            )
        print("metrics ok", name)


# --- Column labels --------------------------------------------------------------------------------------------------

# Most column names read well with the underscores taken out ("credit_days" is "Credit days"); these need their own.
COLUMN_LABELS = {
    "city_name": "City",
    "cogs": "Cost of goods",
    "customer_name": "Customer",
    "dest_latitude": "Destination latitude",
    "dest_longitude": "Destination longitude",
    "is_private_label": "Own brand",
    "months_since_first": "Months since first order",
    "on_time_pct": "On-time %",
    "on_time_rate": "On-time rate",
    "order_ts": "Order time",
    "product_name": "Product",
    "region_name": "Region",
    "rep_name": "Sales rep",
    "warehouse_code": "Warehouse",
}
WORDS = {
    "id": "ID",
    "gst": "GST",
    "gstin": "GSTIN",
    "mrp": "MRP",
    "sku": "SKU",
    "po": "PO",
    "km": "(km)",
    "pct": "%",
    "avg": "Average",
    "inr": "(₹)",
    "csat": "CSAT",
    "ctc": "CTC",
    "sla": "SLA",
    "ebitda": "EBITDA",
}


def column_label(name: str) -> str:
    if name in COLUMN_LABELS:
        return COLUMN_LABELS[name]
    words = [WORDS.get(word, word) for word in name.split("_")]
    text = " ".join(words)
    return text[:1].upper() + text[1:]


def labels() -> None:
    for dataset in listed("/datasets"):
        if dataset["name"] not in every_dataset():
            continue  # only the build's own datasets
        columns = api.get(f"/datasets/{dataset['id']}/columns")
        columns = columns if isinstance(columns, list) else columns.get("items", [])
        changed = 0
        for column in columns:
            label = column_label(column["column_name"])
            if column.get("label") != label:
                api.patch(f"/datasets/{dataset['id']}/columns/{column['id']}", {"label": label})
                changed += 1
        print("labels", dataset["name"], changed)


# The MongoDB collections, as the copy flattened them (customer.city is customer_city).
ENG = "Bluebird Engagement"
ENGAGE_DATASETS: dict[str, tuple[str, str, str, list[tuple[str, str, str, str | None]]]] = {
    "Support tickets": (
        ENG,
        "Every support ticket since 2025: how it came in, what it was about, how fast it was answered and solved, "
        "and the score the customer gave (1 to 5) when they gave one.",
        """SELECT ticket_no, created_at, CAST(created_at AS DATE) AS created_on, resolved_at, status, priority,
       category, channel, customer_name, customer_type, customer_city AS city_name, customer_region AS region_name,
       order_number, assigned_to, first_response_minutes, resolution_hours, csat,
       CASE WHEN resolution_hours IS NULL THEN NULL
            WHEN resolution_hours <= 24 THEN '1 day' WHEN resolution_hours <= 48 THEN '2 days'
            WHEN resolution_hours <= 72 THEN '3 days' WHEN resolution_hours <= 96 THEN '4 days'
            ELSE '5 days or more' END AS solved_within
FROM {coll:Bluebird Engagement:support_tickets}""",
        [
            ("tickets", "Tickets", "COUNT(*)", "number"),
            ("avg_csat", "Average CSAT", "AVG([csat])", "number"),
            ("avg_resolution_hours", "Hours to resolve", "AVG([resolution_hours])", "number"),
            ("avg_first_response", "Minutes to first reply", "AVG([first_response_minutes])", "number"),
        ],
    ),
    "App sessions": (
        ENG,
        "One row per visit to the ordering app, with how far the customer got: searched, looked at a product, "
        "added to the cart, checked out and placed the order.",
        """SELECT session_id, MIN(ts) AS started_at, CAST(MIN(ts) AS DATE) AS session_date,
       ANY_VALUE(region) AS region_name, ANY_VALUE(city) AS city_name, ANY_VALUE(device_os) AS phone,
       ANY_VALUE(device_app_version) AS app_version,
       MAX(CASE WHEN event = 'app_open' THEN 1 ELSE 0 END) AS opened_app,
       MAX(CASE WHEN event = 'search' THEN 1 ELSE 0 END) AS searched,
       MAX(CASE WHEN event = 'view_product' THEN 1 ELSE 0 END) AS viewed_product,
       MAX(CASE WHEN event = 'add_to_cart' THEN 1 ELSE 0 END) AS added_to_cart,
       MAX(CASE WHEN event = 'checkout' THEN 1 ELSE 0 END) AS checked_out,
       MAX(CASE WHEN event = 'order_placed' THEN 1 ELSE 0 END) AS placed_order
FROM {coll:Bluebird Engagement:app_events}
GROUP BY session_id""",
        [
            ("sessions", "Sessions", "COUNT(*)", "number"),
            ("app_orders", "Orders placed", "SUM([placed_order])", "number"),
            ("conversion", "Sessions that ordered", "SUM([placed_order]) * 1.0 / NULLIF(COUNT(*), 0)", "percent"),
        ],
    ),
    "Product reviews": (
        ENG,
        "Reviews retailers left on products in the ordering app, 1 to 5 stars.",
        """SELECT sku, product_name, brand, category, rating,
       CAST(rating AS VARCHAR) || CASE WHEN rating = 1 THEN ' star' ELSE ' stars' END AS stars,
       created_at, CAST(created_at AS DATE) AS review_date, customer_type, region AS region_name, verified_purchase
FROM {coll:Bluebird Engagement:product_reviews}""",
        [
            ("reviews", "Reviews", "COUNT(*)", "number"),
            ("avg_rating", "Average rating", "AVG([rating])", "number"),
        ],
    ),
}


def every_dataset() -> dict[str, tuple[str, str, str, list[tuple[str, str, str, str | None]]]]:
    return {**DATASETS, **FILE_DATASETS, **MORE_DATASETS, **ENGAGE_DATASETS}


# --- Charts ---------------------------------------------------------------------------------------------------------

# Summary datasets some chart types need: maps and scorecards read one row per place or lane, not every order.
MORE_DATASETS: dict[str, tuple[str, str, str, list[tuple[str, str, str, str | None]]]] = {
    "Sales by city": (
        SALES,
        "Net order value, orders and customers for each city Bluebird sells in, with its place on the map.",
        """SELECT ci.city_name, ci.state, ci.region_name, ci.latitude, ci.longitude, rg.region_head_email,
       COUNT(*) AS orders, SUM(o.gross_amount) AS revenue, COUNT(DISTINCT o.customer_id) AS customers
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN cities ci ON ci.city_id = c.city_id
JOIN regions rg ON rg.region_id = ci.region_id
WHERE o.status <> 'Cancelled'
GROUP BY ci.city_name, ci.state, ci.region_name, ci.latitude, ci.longitude, rg.region_head_email""",
        [("city_revenue", "Revenue", "SUM([revenue])", "currency")],
    ),
    "Categories bought together": (
        SALES,
        "Each pair of product categories, with how many orders had both, by region and month.",
        """WITH baskets AS (
  SELECT DISTINCT order_id, category, region_name, CAST(DATE_TRUNC('month', order_date) AS DATE) AS order_month
  FROM order_lines
  WHERE status <> 'Cancelled'
)
SELECT a.category, b.category AS bought_with, a.region_name, rg.region_head_email, a.order_month,
       COUNT(*) AS orders
FROM baskets a
JOIN baskets b ON b.order_id = a.order_id AND a.category < b.category
JOIN regions rg ON rg.region_name = a.region_name
GROUP BY a.category, b.category, a.region_name, rg.region_head_email, a.order_month""",
        [("orders_together", "Orders with both", "SUM([orders])", "number")],
    ),
    "Delivery lanes": (
        OPS,
        "Each warehouse-to-city lane: how many deliveries went along it, freight and how many arrived on time.",
        """SELECT s.warehouse_code, w.warehouse_name, w.latitude AS from_latitude, w.longitude AS from_longitude,
       s.destination_city, s.region_name, s.dest_latitude AS to_latitude, s.dest_longitude AS to_longitude,
       COUNT(*) AS shipments, SUM(s.freight_cost) AS freight_cost, AVG(s.on_time) AS on_time_rate
FROM shipments s
JOIN warehouses w ON w.warehouse_id = s.warehouse_id
GROUP BY s.warehouse_code, w.warehouse_name, w.latitude, w.longitude, s.destination_city, s.region_name,
         s.dest_latitude, s.dest_longitude""",
        [("lane_shipments", "Shipments", "SUM([shipments])", "number")],
    ),
    "Warehouse scorecard": (
        OPS,
        "Each warehouse, month by month: deliveries, on-time rate, distance, freight per "
        "delivery and days on the road.",
        """SELECT s.warehouse_code, CAST(DATE_FORMAT(s.dispatched_at, '%Y-%m-01') AS DATE) AS month,
       COUNT(*) AS shipments, ROUND(AVG(s.on_time) * 100, 1) AS on_time_pct,
       ROUND(AVG(s.distance_km), 0) AS avg_distance_km, ROUND(AVG(s.freight_cost), 0) AS avg_freight,
       ROUND(AVG(TIMESTAMPDIFF(HOUR, s.dispatched_at, s.delivered_at)) / 24, 2) AS avg_delivery_days
FROM shipments s
WHERE s.delivered_at IS NOT NULL
GROUP BY s.warehouse_code, CAST(DATE_FORMAT(s.dispatched_at, '%Y-%m-01') AS DATE)""",
        [],
    ),
}

YTD = {"column": "order_date", "op": "date_range", "value": {"preset": "year_to_date"}}


def by(column: str, grain: str) -> dict[str, Any]:
    return {"x": column, "timeGrains": {column: grain}}


def sums(*columns: str) -> dict[str, Any]:
    return {"y": list(columns), "metricAggregations": dict.fromkeys(columns, "sum")}


def avgs(*columns: str) -> dict[str, Any]:
    return {"y": list(columns), "metricAggregations": dict.fromkeys(columns, "avg")}


def m(*keys: str) -> dict[str, Any]:
    """Dataset metrics: each carries its own formula."""
    return {"y": list(keys)}


def since(column: str, preset: str) -> dict[str, Any]:
    return {"filters": [{"column": column, "op": "date_range", "value": {"preset": preset}}]}


def between(column: str, start: str, end: str) -> dict[str, Any]:
    return {"filters": [{"column": column, "op": "date_range", "value": {"start": start, "end": end}}]}


def cfg(*parts: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for part in parts:
        for key, value in part.items():
            if key in ("metricAggregations", "timeGrains") and key in out:
                out[key] = {**out[key], **value}
            elif key == "filters" and key in out:
                out[key] = [*out[key], *value]
            else:
                out[key] = value
    return out


# For charts on raw money columns. A chart whose values are all dataset metrics drops this (see charts()), so
# a count next to an amount is not shown in rupees.
INR = {"yFormat": "currency", "currencyCode": "INR", "yDecimals": 0}
MONEY_KEYS = ("yFormat", "currencyCode", "yDecimals")
# The field slots: a chart that stops setting one (a SERIES dropped) loses it; the server rebuilds the rest.
SLOT_KEYS = ("x", "series", "y", "size")
TOP = lambda n: {"topN": n}  # noqa: E731
DESC = lambda c: {"sort": {"column": c, "dir": "desc"}}  # noqa: E731
ASC = lambda c: {"sort": {"column": c, "dir": "asc"}}  # noqa: E731

# chart name -> (type, dataset, description, config)
CHARTS: dict[str, tuple[str, str, str, dict[str, Any]]] = {
    # Sales
    "Net sales": (
        "big_number",
        "Sales order lines",
        "Net sales this month against last month.",
        cfg(m("net_sales"), by("order_date", "month"), INR),
    ),
    "Gross margin %": (
        "big_number",
        "Sales order lines",
        "Gross margin as a share of net sales, this month.",
        cfg(m("margin_pct"), by("order_date", "month")),
    ),
    "Orders this month": (
        "big_number",
        "Sales order lines",
        "Orders placed this month against last month.",
        cfg(m("orders"), by("order_date", "month")),
    ),
    "Average order value": (
        "big_number",
        "Sales order lines",
        "Net sales per order, this month.",
        cfg(m("avg_order_value"), by("order_date", "month"), INR),
    ),
    "Net sales by month and region": (
        "line",
        "Sales order lines",
        "Two years of monthly net sales, one line per region. Diwali lifts October and November.",
        cfg(by("order_date", "month"), m("net_sales"), {"series": "region_name"}, INR),
    ),
    "Top 10 products": (
        "bar",
        "Sales order lines",
        "The ten products with the highest net sales this year.",
        cfg({"x": "product_name", "horizontal": True}, m("net_sales"), TOP(10), {"filters": [YTD]}, INR),
    ),
    "Net sales by category": (
        "pie",
        "Sales order lines",
        "Each category's share of net sales this year.",
        cfg({"x": "category"}, m("net_sales"), {"filters": [YTD]}, INR),
    ),
    "Orders by channel": (
        "pie_3d",
        "Orders",
        "How orders reach Bluebird this year: field sales, the ordering app, phone, WhatsApp and marketplaces.",
        cfg({"x": "channel"}, m("order_count"), since("order_date", "year_to_date")),
    ),
    "Category sales over time": (
        "stream",
        "Sales order lines",
        "Net sales by category, month by month: beverages swell in summer, snacks at Diwali.",
        cfg(by("order_date", "month"), m("net_sales"), {"series": "category"}, INR),
    ),
    "Brand ranking by month": (
        "bump",
        "Sales order lines",
        "Where each brand ranked on net sales each month this year.",
        cfg(by("order_date", "month"), m("net_sales"), {"series": "brand"}, {"filters": [YTD]}),
    ),
    "Category growth, 2025 to 2026": (
        "slope",
        "Sales order lines",
        "Net sales by category in January to November, 2025 against 2026.",
        cfg(
            by("order_date", "year"),
            m("net_sales"),
            {"series": "category"},
            {"filters": [{"column": "month_number", "op": "<=", "value": 11}]},
            INR,
        ),
    ),
    "Region and category mix": (
        "marimekko",
        "Sales order lines",
        "Column width is each region's share of net sales; the blocks inside are its categories.",
        cfg({"x": "region_name", "series": "category"}, m("net_sales"), {"filters": [YTD]}),
    ),
    "Sales by category and brand": (
        "circle_pack",
        "Sales order lines",
        "Categories, and the brands inside them, sized by net sales this year.",
        cfg({"x": "category", "series": "brand"}, m("net_sales"), {"filters": [YTD]}, INR),
    ),
    "Net sales by region and quarter (3D)": (
        "bar_3d",
        "Sales order lines",
        "Net sales for each region in each quarter of 2026.",
        cfg(
            {"x": "region_name", "series": "order_date", "timeGrains": {"order_date": "quarter"}},
            m("net_sales"),
            {"filters": [YTD]},
            INR,
        ),
    ),
    "Net sales by region and quarter": (
        "pivot",
        "Sales order lines",
        "Regions down the side, quarters across.",
        cfg(
            {"pivotRows": ["region_name"], "pivotColumns": ["order_date"], "timeGrains": {"order_date": "quarter"}},
            m("net_sales", "orders"),
            INR,
        ),
    ),
    "Region, category and year": (
        "pivot_3d",
        "Sales order lines",
        "Net sales by region and category, for each year.",
        cfg(
            {
                "pivotRows": ["region_name", "category"],
                "pivotColumns": ["order_date"],
                "timeGrains": {"order_date": "year"},
            },
            m("net_sales"),
            INR,
        ),
    ),
    "Sales by city": (
        "geo_bubble",
        "Sales by city",
        "Every city Bluebird sells in, sized by net order value.",
        cfg({"x": "latitude", "series": "longitude", "y": ["revenue"], "geoBubbleLabelColumn": "city_name"}),
    ),
    "Where our customers are": (
        "geo_density",
        "Customers",
        "Where Bluebird's 2,600 customers are, weighted by what they buy.",
        cfg({"x": "latitude", "series": "longitude", "y": ["revenue"]}),
    ),
    "Customer mix": (
        "waffle",
        "Customers",
        "Customers by type: each square is one per cent of them.",
        cfg({"x": "customer_type"}, m("customer_count")),
    ),
    "Customer revenue and orders": (
        "scatter",
        "Customers",
        "Each dot is a customer: how often they order against how much they spend.",
        cfg(
            {
                "scatterPointColumn": "customer_name",
                "x": "order_count",
                "y": "revenue",
                "series": "customer_type",
                "metricAggregations": {"order_count": "sum", "revenue": "sum"},
            }
        ),
    ),
    "Products: sales, margin and units": (
        "bubble",
        "Sales order lines",
        "Each bubble is a product: net sales across, margin up, units sold as size.",
        cfg(
            {
                "scatterPointColumn": "product_name",
                "x": "net_sales",
                "y": "margin_pct",
                "size": "units",
                "series": "category",
            },
            {"filters": [YTD]},
        ),
    ),
    "Top customers": (
        "table",
        "Customers",
        "The 25 customers with the most revenue since January 2025.",
        cfg(
            {
                "queryMode": "aggregate",
                "dimensions": ["customer_name", "customer_type", "rep_name"],
                "y": ["customer_revenue"],
            },
            DESC("customer_revenue"),
            TOP(25),
        ),
    ),
    "Sales against target by region": (
        "bullet",
        "Sales targets",
        "This year's sales against target for each region.",
        cfg({"x": "region_name", "y": ["actual", "target"]}, since("target_month", "year_to_date")),
    ),
    "Reps: target and actual": (
        "dot_plot",
        "Sales targets",
        "Each sales rep's target and actual sales this year.",
        cfg({"x": "rep_name"}, m("target", "actual"), since("target_month", "year_to_date"), INR),
    ),
    "Daily orders": (
        "calendar_heatmap",
        "Orders",
        "Orders placed each day; Sundays are quiet.",
        cfg({"x": "order_date"}, m("order_count")),
    ),
    "Customer retention by first month": (
        "cohort",
        "Customer retention",
        "Of the customers who first ordered in a month, the share still ordering each month after.",
        cfg(
            {"x": "cohort_month", "series": "months_since_first", "timeGrains": {"cohort_month": "month"}},
            m("active_customers"),
        ),
    ),
    "Order value by customer type": (
        "ridgeline",
        "Customers",
        "How big each customer's average order is, by type of customer.",
        cfg({"x": "customer_type", "y": ["avg_order_value"]}),
    ),
    # Operations
    "On-time delivery": (
        "gauge",
        "Shipments",
        "Deliveries in the last 30 days that arrived within their promised days.",
        cfg(m("on_time_rate"), since("dispatched_at", "last_30_days")),
    ),
    "On-time rate, day by day": (
        "control",
        "Shipments",
        "The daily on-time rate against its normal range; the July and August floods in the east stand out.",
        cfg(by("dispatched_at", "day"), m("on_time_rate"), between("dispatched_at", "2026-05-01", "2026-10-31")),
    ),
    "Categories bought together": (
        "chord",
        "Categories bought together",
        "How often two categories end up in the same order this year: staples go with everything.",
        cfg({"x": "category", "series": "bought_with"}, m("orders_together"), since("order_month", "year_to_date")),
    ),
    "Shipments by warehouse": (
        "bar",
        "Shipments",
        "Deliveries from each warehouse this year, by the region they went to: Central has no warehouse of its "
        "own and is served from Ahmedabad, Mumbai and Hyderabad.",
        cfg(
            {"x": "warehouse_code", "series": "region_name", "horizontal": True, "stackMode": "stacked"},
            m("shipment_count"),
            since("dispatched_at", "year_to_date"),
            DESC("shipment_count"),
        ),
    ),
    "Delivery lanes": (
        "geo_flow",
        "Delivery lanes",
        "Warehouse-to-city lanes, thicker where more deliveries go.",
        cfg(
            {
                "x": "from_latitude",
                "series": "from_longitude",
                "geoFlowToLatColumn": "to_latitude",
                "geoFlowToLonColumn": "to_longitude",
                "y": ["shipments"],
            }
        ),
    ),
    "Distance and freight cost": (
        "hexbin",
        "Shipments",
        "Deliveries in the last 90 days by distance and freight cost.",
        cfg({"x": "distance_km", "y": "freight_cost"}, since("dispatched_at", "last_90_days")),
    ),
    "Warehouse scorecard": (
        "parallel",
        "Warehouse scorecard",
        "Each line is one warehouse in one month, across five measures.",
        cfg(
            {
                "x": "month",
                "y": ["shipments", "on_time_pct", "avg_distance_km", "avg_freight", "avg_delivery_days"],
                "series": "warehouse_code",
            }
        ),
    ),
    "Stock value by warehouse": (
        "bar",
        "Warehouse stock",
        "Stock on hand at each warehouse, by category, on the latest day.",
        cfg(
            {"x": "warehouse_name", "series": "category"},
            m("stock_value_total"),
            since("snapshot_date", "yesterday"),
            INR,
        ),
    ),
    "Slowest suppliers": (
        "bar",
        "Purchase orders",
        "Average days late on purchase orders this year, slowest first.",
        cfg({"x": "supplier_name"}, m("avg_days_late"), TOP(10), since("order_date", "year_to_date")),
    ),
    # Finance
    "Overspend against budget, month by month": (
        "waterfall",
        "Budget vs actual",
        "How spending ran over or under budget each month of this fiscal year, and the total.",
        cfg(by("month", "month"), m("variance_total"), between("month", "2026-04-01", "2027-03-31"), INR),
    ),
    "Budget and actual by department": (
        "dot_plot",
        "Budget vs actual",
        "This fiscal year's budget and actual cost for each department.",
        cfg({"x": "department"}, m("budget_total", "actual_total"), between("month", "2026-04-01", "2027-03-31"), INR),
    ),
    "Variance by cost head": (
        "tornado",
        "Budget vs actual",
        "Over budget to the right, under to the left, this fiscal year.",
        cfg({"x": "cost_head"}, m("variance_total"), between("month", "2026-04-01", "2027-03-31"), INR),
    ),
    "Outstanding receivables": (
        "big_number",
        "Receivables",
        "What customers still owe on invoices.",
        cfg(m("outstanding_total"), INR),
    ),
    "Overdue receivables": (
        "big_number",
        "Receivables",
        "What customers owe on invoices past their due date.",
        cfg(m("outstanding_total"), {"filters": [{"column": "payment_state", "op": "in", "value": ["Overdue"]}]}),
    ),
    "Receivables by payment state": (
        "bar",
        "Receivables",
        "Invoiced value by whether it was paid on time, late, is not due yet or is overdue.",
        cfg({"x": "payment_state"}, m("invoiced"), INR),
    ),
    "EBITDA by month": (
        "line",
        "Profit and loss",
        "Monthly EBITDA from the finance workbook.",
        cfg(by("month", "month"), m("ebitda_total"), INR),
    ),
    # Marketing
    "Marketing funnel": (
        "funnel",
        "Marketing spend",
        "From people who saw an ad to orders, this year.",
        cfg(sums("impressions", "clicks", "leads", "attributed_orders"), since("date", "year_to_date")),
    ),
    "Spend by channel": (
        "bar",
        "Marketing spend",
        "Marketing spend by channel this year.",
        cfg({"x": "channel", "horizontal": True}, m("spend"), since("date", "year_to_date"), DESC("spend"), INR),
    ),
    "Return on ad spend by channel": (
        "bar",
        "Marketing spend",
        "Attributed revenue for each rupee spent, by digital channel.",
        cfg(
            {"x": "channel"},
            m("roas"),
            {"filters": [{"column": "channel", "op": "in", "value": ["Google Ads", "Meta Ads", "WhatsApp campaigns"]}]},
        ),
    ),
    # People
    "Headcount by department": (
        "bar",
        "Employees",
        "People working at Bluebird now, by department and gender.",
        cfg(
            {"x": "department", "series": "gender", "horizontal": True},
            m("headcount"),
            {"filters": [{"column": "employment_status", "op": "=", "value": "Active"}]},
        ),
    ),
    "Pay by department": (
        "beeswarm",
        "Employees",
        "Each dot is one person's monthly pay, by department.",
        cfg(
            {"x": "department", "y": ["monthly_ctc"]},
            {"filters": [{"column": "employment_status", "op": "=", "value": "Active"}]},
            INR,
        ),
    ),
    "Attendance by month": (
        "line",
        "Attendance",
        "Share of working days people were present across Bluebird.",
        cfg(by("month", "month"), m("attendance_rate")),
    ),
    "Attendance by department": (
        "dot_plot",
        "Attendance",
        "Share of working days people were present this year, by department.",
        cfg({"x": "department"}, m("attendance_rate"), since("month", "year_to_date")),
    ),
    # Catalogue
    "Where our products come from": (
        "geo",
        "Product catalogue",
        "Products in the catalogue by country of origin.",
        cfg({"x": "country_of_origin"}, m("product_count")),
    ),
}


def charts() -> None:
    sets = {d["name"]: d for d in listed("/datasets")}
    every = every_dataset()
    metric_keys = {name: {key for key, *_ in spec[3]} for name, spec in every.items()}
    have = listed("/charts")
    made, failed = 0, []
    for name, (chart_type, dataset, description, config) in CHARTS.items():
        values = config.get("y") or []
        if config.get("yFormat") == "currency" and values and all(v in metric_keys[dataset] for v in values):
            config = {k: v for k, v in config.items() if k not in MONEY_KEYS}
        saved = by_name(have, name)
        if saved:
            current = api.get(f"/charts/{saved['id']}")
            stored = current.get("config") or {}
            # The editor's own keys stay; money keys and field slots this file no longer sets go.
            owned = (*MONEY_KEYS, *SLOT_KEYS)
            wanted = {k: v for k, v in {**stored, **config}.items() if k not in owned or k in config}
            changes: dict[str, Any] = {}
            if wanted != stored:
                changes["config"] = wanted
            if current.get("description") != description:
                changes["description"] = description
            if changes:
                api.put(f"/charts/{saved['id']}", changes)
                print("chart updated", name, sorted(changes))
            continue
        body = {
            "name": name,
            "description": description,
            "chart_type": chart_type,
            "dataset_id": sets[dataset]["id"],
            "config": config,
        }
        try:
            check = api.post(
                "/charts/validate", {"chart_type": chart_type, "dataset_id": sets[dataset]["id"], "config": config}
            )
            issues = check.get("issues") if isinstance(check, dict) else None
            if issues:
                failed.append(f"{name}: {issues}")
                continue
            row = api.post("/charts", body)
            data = api.post(f"/charts/{row['id']}/data", {})
            rows = len(data.get("rows", [])) if isinstance(data, dict) else "?"
            print("chart made", chart_type, "|", name, "| rows", rows)
            made += 1
        except ApiFailed as problem:
            failed.append(f"{name}: {str(problem)[:400]}")
    print("made", made)
    for line in failed:
        print("FAILED", line)


OPEN = {"filters": [{"column": "status", "op": "in", "value": ["Open", "In progress"]}]}
CHARTS.update(
    {
        "Open support tickets": ("big_number", "Support tickets", "Tickets still open or being worked on.",
                                 cfg(m("tickets"), OPEN)),
        "Average customer satisfaction": ("big_number", "Support tickets", "The average score customers gave "
                                          "(1 to 5) on solved tickets.", cfg(m("avg_csat"))),
        "Hours to resolve": ("big_number", "Support tickets", "How long a ticket takes to solve, on average.",
                             cfg(m("avg_resolution_hours"))),
        "App sessions that ordered": ("big_number", "App sessions", "The share of app visits that ended in an "
                                      "order.", cfg(m("conversion"))),
        "Support tickets by month and category": ("stream", "Support tickets", "What customers write in about, "
                                                  "month by month.",
                                                  cfg(by("created_on", "month"), {"series": "category"},
                                                      m("tickets"))),
        "Ordering app funnel": ("funnel", "App sessions", "How far app visits get, from opening the app to "
                                "placing an order.",
                                cfg(sums("opened_app", "searched", "viewed_product", "added_to_cart",
                                         "checked_out", "placed_order"))),
        "Satisfaction by time to solve": ("bar", "Support tickets", "Average customer score (1 to 5) by how "
                                          "long the ticket took to solve: the longer the wait, the lower "
                                          "the score.",
                                          cfg({"x": "solved_within", "showDataLabels": True}, m("avg_csat"),
                                              ASC("solved_within"),
                                              {"filters": [{"column": "solved_within", "op": "is_not_null"}]})),
        "Hours to resolve by priority": ("bar", "Support tickets", "Average hours to solve a ticket, by "
                                         "priority.",
                                         cfg({"x": "priority", "showDataLabels": True}, m("avg_resolution_hours"),
                                             ASC("avg_resolution_hours"))),
        "Crispo's rating, month by month": ("line", "Product reviews", "Average star rating of Crispo snacks: "
                                            "the May 2026 recall pulls it down until July.",
                                            cfg(by("review_date", "month"), m("avg_rating"),
                                                {"yMin": 1, "yMax": 5, "highlightMinMax": True},
                                                {"filters": [{"column": "brand", "op": "in",
                                                              "value": ["Crispo"]}]})),
        "App sessions by phone": ("pie", "App sessions", "Which phones retailers order from.",
                                  cfg({"x": "phone"}, m("sessions"))),
        "Reviews by star rating": ("bar", "Product reviews", "How many reviews gave each number of stars.",
                                   cfg({"x": "stars", "showDataLabels": True}, m("reviews"), ASC("stars"))),
        "App visits, month by month": ("line", "App sessions", "Visits to the ordering app each full month since "
                                       "its March 2025 launch, with the festive rush each October and November.",
                                       cfg(by("session_date", "month"), {"areaFill": True}, m("sessions"),
                                           between("session_date", "2025-03-01", "2026-11-30"))),
    }
)  # fmt: skip

# Charts an earlier build made that the ones above replaced: charts() deletes them.
RETIRED_CHARTS = (
    "Warehouse to region",
    "Satisfaction by ticket type",
    "Product quality tickets, spring 2026",
    "Product ratings by category",
)


# --- Dashboards -----------------------------------------------------------------------------------------------------

# name -> (theme, description, tiles [(chart name, x, y, w, h)], filters [(name, kind, dataset, column)])
K = "chart"
DASHBOARDS: dict[str, tuple[str, str, list[tuple[str, int, int, int, int]], list[tuple[str, str, str, str]]]] = {
    "Sales overview": (
        "sunlit-sand",
        "How Bluebird is selling: this month against last, two years by region, the "
        "categories and products that lead, and where the money comes from.",
        [
            ("Net sales", 0, 0, 3, 4),
            ("Gross margin %", 3, 0, 3, 4),
            ("Orders this month", 6, 0, 3, 4),
            ("Average order value", 9, 0, 3, 4),
            ("Net sales by month and region", 0, 4, 8, 9),
            ("Net sales by category", 8, 4, 4, 9),
            ("Top 10 products", 0, 13, 6, 9),
            ("Sales by city", 6, 13, 6, 9),
            ("Net sales by region and quarter", 0, 22, 12, 8),
        ],
        [
            ("Region", "multi_value", "Sales order lines", "region_name"),
            ("Category", "multi_value", "Sales order lines", "category"),
            ("Channel", "multi_value", "Sales order lines", "channel"),
        ],
    ),
    "Regional performance": (
        "ledger-blue",
        "Each region against its targets, how the mix differs between regions, and which brands are climbing.",
        [
            ("Sales against target by region", 0, 0, 6, 8),
            ("Region and category mix", 6, 0, 6, 8),
            ("Reps: target and actual", 0, 8, 12, 11),
            ("Brand ranking by month", 0, 19, 12, 9),
            ("Category growth, 2025 to 2026", 0, 28, 6, 9),
            ("Net sales by region and quarter (3D)", 6, 28, 6, 9),
        ],
        [("Region", "multi_value", "Sales order lines", "region_name")],
    ),
    "Customers and retention": (
        "sage-garden",
        "Who buys from Bluebird, how much, how often, and whether new customers keep ordering.",
        [
            ("Customer mix", 0, 0, 4, 8),
            ("Customer revenue and orders", 4, 0, 8, 8),
            ("Customer retention by first month", 0, 8, 12, 11),
            ("Daily orders", 0, 19, 12, 7),
            ("Order value by customer type", 0, 26, 6, 9),
            ("Where our customers are", 6, 26, 6, 9),
            ("Top customers", 0, 35, 12, 10),
        ],
        [
            ("Region", "multi_value", "Customers", "region_name"),
            ("Customer type", "multi_value", "Customers", "customer_type"),
        ],
    ),
    "Operations and delivery": (
        "o2f-operations",
        "Deliveries from the eight warehouses: on time or not, the lanes, freight, stock and late suppliers.",
        [
            ("On-time delivery", 0, 0, 4, 8),
            ("On-time rate, day by day", 4, 0, 8, 8),
            ("Delivery lanes", 0, 8, 6, 10),
            ("Shipments by warehouse", 6, 8, 6, 10),
            ("Distance and freight cost", 0, 18, 6, 9),
            ("Warehouse scorecard", 6, 18, 6, 9),
            ("Stock value by warehouse", 0, 27, 6, 8),
            ("Slowest suppliers", 6, 27, 6, 8),
        ],
        [
            ("Warehouse", "multi_value", "Shipments", "warehouse_code"),
            ("Region", "multi_value", "Shipments", "region_name"),
        ],
    ),
    "Finance": (
        "mono-report",
        "What customers owe, how spending runs against budget, and monthly EBITDA.",
        [
            ("Outstanding receivables", 0, 0, 4, 4),
            ("Overdue receivables", 0, 4, 4, 4),
            ("Receivables by payment state", 4, 0, 8, 8),
            ("Overspend against budget, month by month", 0, 8, 6, 9),
            ("Variance by cost head", 6, 8, 6, 9),
            ("Budget and actual by department", 0, 17, 6, 9),
            ("EBITDA by month", 6, 17, 6, 9),
        ],
        [("Department", "multi_value", "Budget vs actual", "department")],
    ),
    "Marketing": (
        "lavender-studio",
        "Spend, reach and the orders and revenue each channel brings.",
        [
            ("Marketing funnel", 0, 0, 6, 9),
            ("Spend by channel", 6, 0, 6, 9),
            ("Return on ad spend by channel", 0, 9, 6, 8),
            ("Orders by channel", 6, 9, 6, 8),
        ],
        [
            ("Channel", "multi_value", "Marketing spend", "channel"),
            ("Campaign", "multi_value", "Marketing spend", "campaign"),
        ],
    ),
    "People": (
        "rose-editorial",
        "Headcount, pay and attendance across Bluebird.",
        [
            ("Headcount by department", 0, 0, 6, 9),
            ("Pay by department", 6, 0, 6, 9),
            ("Attendance by month", 0, 9, 8, 8),
            ("Attendance by department", 8, 9, 4, 8),
        ],
        [("Department", "multi_value", "Employees", "department")],
    ),
}
# One tile of each chart type, two to a row, so every drawing can be checked on one page.
GALLERY = [
    "Net sales",
    "Net sales by month and region",
    "Category growth, 2025 to 2026",
    "Brand ranking by month",
    "Category sales over time",
    "On-time rate, day by day",
    "Daily orders",
    "Customer retention by first month",
    "Order value by customer type",
    "Pay by department",
    "Customer revenue and orders",
    "Products: sales, margin and units",
    "Distance and freight cost",
    "Warehouse scorecard",
    "Marketing funnel",
    "Categories bought together",
    "On-time delivery",
    "Sales against target by region",
    "Where our products come from",
    "Sales by city",
    "Where our customers are",
    "Delivery lanes",
    "Net sales by category",
    "Orders by channel",
    "Overspend against budget, month by month",
    "Customer mix",
    "Sales by category and brand",
    "Region and category mix",
    "Top 10 products",
    "Net sales by region and quarter (3D)",
    "Reps: target and actual",
    "Variance by cost head",
    "Top customers",
    "Net sales by region and quarter",
    "Region, category and year",
]
DASHBOARDS["Customer support and the app"] = (
    "skyline",
    "What customers write in about, how fast support answers, how happy they are, and how retailers use the "
    "ordering app.",
    [
        ("Open support tickets", 0, 0, 3, 4),
        ("Average customer satisfaction", 3, 0, 3, 4),
        ("Hours to resolve", 6, 0, 3, 4),
        ("App sessions that ordered", 9, 0, 3, 4),
        ("Support tickets by month and category", 0, 4, 8, 9),
        ("Ordering app funnel", 8, 4, 4, 9),
        ("Satisfaction by time to solve", 0, 13, 6, 8),
        ("Hours to resolve by priority", 6, 13, 6, 8),
        ("Crispo's rating, month by month", 0, 21, 6, 8),
        ("Reviews by star rating", 6, 21, 6, 8),
        ("App visits, month by month", 0, 29, 8, 8),
        ("App sessions by phone", 8, 29, 4, 8),
    ],
    [("Region", "multi_value", "Support tickets", "region_name")],
)
DASHBOARDS["Every chart type"] = (
    "",
    "One chart of each of the 35 types, on Bluebird's own data.",
    [(name, (i % 2) * 6, (i // 2) * 9, 6, 9) for i, name in enumerate(GALLERY)],
    [],
)


def dashboards() -> None:
    charts_by_name = {c["name"]: c for c in listed("/charts")}
    sets = {d["name"]: d for d in listed("/datasets")}
    have = listed("/dashboards")
    for name, (theme, description, tiles, filters) in DASHBOARDS.items():
        row = by_name(have, name)
        if row is None:
            row = api.post(
                "/dashboards", {"name": name, "description": description, "settings": {"theme": theme} if theme else {}}
            )
            print("board made", name, row.get("id"))
        doc = api.get(f"/dashboards/{row['id']}/document")
        items = [
            {
                "item_key": f"t{i:02d}",
                "kind": K,
                "chart_id": charts_by_name[chart]["id"],
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "config": {},
            }
            for i, (chart, x, y, w, h) in enumerate(tiles)
        ]
        keys = [i["item_key"] for i in items]
        dash_filters = [
            {
                "key": f"f{i}",
                "name": label,
                "kind": kind,
                "dataset_id": sets[dataset]["id"],
                "column": column,
                "targets": keys,
            }
            for i, (label, kind, dataset, column) in enumerate(filters)
        ]
        settings = {**(doc.get("settings") or {}), **({"theme": theme} if theme else {})}
        settings.pop("lifecycle", None)
        body = {
            "base_version": doc["dashboard"]["version"],
            "name": name,
            "description": description,
            "settings": settings,
            "tabs": [],
            "layout_items": items,
            "filters": dash_filters,
            "publish": True,
        }
        try:
            api.put(f"/dashboards/{row['id']}/document", body)
            data = api.post(f"/dashboards/{row['id']}/data", {"values": {}, "cross_filters": [], "force_refresh": True})
            tiles_out = data.get("tiles", []) if isinstance(data, dict) else []
            bad = [
                f"{t.get('key')}: {(t.get('error') or {}).get('message')}" for t in tiles_out if t.get("status") != "ok"
            ]
            print("board saved", name, "| tiles", len(tiles_out), "| not ok", bad)
        except ApiFailed as problem:
            print("FAILED", name, str(problem)[:600])
    # The boards no longer show the replaced charts, so they can go.
    for name in RETIRED_CHARTS:
        if name in charts_by_name:
            api.delete(f"/charts/{charts_by_name[name]['id']}")
            print("chart deleted", name)


# --- Row and column rules -------------------------------------------------------------------------------------------

REGIONAL = [
    "Sales order lines",
    "Orders",
    "Receivables",
    "Sales targets",
    "Customer retention",
    "Customers",
    "Returns",
    "Sales by city",
    "Categories bought together",
]
OWN_REGION = "LOWER(region_head_email) = LOWER(${user.email})"
NOT_PAY = ["Sales Leadership", "Regional Sales Manager", "Operations", "Customer Support", "Marketing", "Data Analyst"]


def _role_ids(*names: str) -> list[dict[str, Any]]:
    roles = listed("/roles")
    return [{"type": "role", "id": by_name(roles, n)["id"]} for n in names]


def _save_policy(existing: list[dict[str, Any]], body: dict[str, Any]) -> None:
    row = by_name(existing, body["name"])
    if row is None:
        api.post("/security-policies", body)
        print("access rule made", body["name"])
    else:
        api.patch(f"/security-policies/{row['id']}", body)
        print("access rule kept", body["name"])


def policies() -> None:
    sets = listed("/datasets")
    existing = listed("/security-policies")
    regional = _role_ids("Regional Sales Manager")
    for name in REGIONAL:
        dataset = by_name(sets, name)
        api.post("/security-policies/validate", {"dataset_id": dataset["id"], "condition": OWN_REGION})
        _save_policy(
            existing,
            {
                "name": f"{name}: own region only",
                "description": "Regional sales managers see the rows of the region they head and nothing else.",
                "policy_type": "rls",
                "dataset_id": dataset["id"],
                "status": "active",
                "applies_to_everyone": False,
                "targets": regional,
                "condition": OWN_REGION,
                "hidden_columns": [],
            },
        )
    lines = by_name(sets, "Sales order lines")
    _save_policy(
        existing,
        {
            "name": "Sales order lines: no cost or margin",
            "description": "Support and marketing work with prices and volumes; what we pay for stock stays with "
            "sales, finance and leadership.",
            "policy_type": "cls",
            "dataset_id": lines["id"],
            "status": "active",
            "applies_to_everyone": False,
            "targets": _role_ids("Customer Support", "Marketing"),
            "condition": None,
            "hidden_columns": ["line_cost", "gross_margin"],
        },
    )
    staff = by_name(sets, "Employees")
    _save_policy(
        existing,
        {
            "name": "Employees: pay stays with HR and finance",
            "description": "Monthly pay is visible to People and HR, Finance and Leadership only.",
            "policy_type": "cls",
            "dataset_id": staff["id"],
            "status": "active",
            "applies_to_everyone": False,
            "targets": _role_ids(*NOT_PAY),
            "condition": None,
            "hidden_columns": ["monthly_ctc"],
        },
    )


# --- Alerts, reports and refresh schedules --------------------------------------------------------------------------


def _charts() -> list[dict[str, Any]]:
    return listed("/charts")


def automation() -> None:
    charts = _charts()
    boards = listed("/dashboards")
    sets = listed("/datasets")
    existing = listed("/alerts")
    finance = [email_of("Meera Pillai"), email_of("Arjun Desai")]
    ops = [email_of("Farah Siddiqui"), email_of("Gaurav Sethi")]
    sales = [email_of("Sanjay Mehta"), email_of("Dev Raghavan")]
    regional = [email_of(n) for n, r in TEAM if r == "Regional Sales Manager"]
    jobs = [
        {
            "name": "On-time delivery below 85%",
            "type": "alert",
            "description": "Tells operations when deliveries in the last 30 days slip under the 85% promise.",
            "chart_id": by_name(charts, "On-time delivery")["id"],
            "condition": {"expression": "on_time_rate < 0.85", "mode": "text", "rows": []},
            "channel": "email",
            "recipients": ops,
            "format": "image",
            "schedule_cron": "0 8 * * *",
        },
        {
            "name": "Money owed to us above 3 crore",
            "type": "alert",
            "description": "Warns credit control when what customers still owe, due or not, passes 3 crore.",
            "chart_id": by_name(charts, "Outstanding receivables")["id"],
            "condition": {"expression": "outstanding_total > 30000000", "mode": "text", "rows": []},
            "channel": "email",
            "recipients": finance,
            "format": "csv",
            "schedule_cron": "0 9 * * 1-5",
        },
        {
            "name": "Weekly sales report",
            "type": "report",
            "description": "The Sales overview dashboard as a PDF, every Monday before the sales call.",
            "dashboard_id": by_name(boards, "Sales overview")["id"],
            "condition": {},
            "channel": "email",
            "recipients": sales + regional,
            "format": "pdf",
            "schedule_cron": "30 8 * * 1",
        },
        {
            "name": "Month-end finance pack",
            "type": "report",
            "description": "Budget against actual and the profit and loss, on the first working morning of the month.",
            "dashboard_id": by_name(boards, "Finance")["id"],
            "condition": {},
            "channel": "email",
            "recipients": [*finance, email_of("Dev Raghavan")],
            "format": "pdf",
            "schedule_cron": "0 9 1 * *",
        },
        {
            "name": "Daily overdue invoices list",
            "type": "report",
            "description": "Every overdue invoice with customer and days overdue, as a CSV for the collections team.",
            "dataset_id": by_name(sets, "Receivables")["id"],
            "condition": {},
            "channel": "email",
            "recipients": finance,
            "format": "csv",
            "schedule_cron": "0 10 * * 1-6",
        },
    ]
    for job in jobs:
        body = {"timezone": "Asia/Kolkata", "active": True, **job}
        row = by_name(existing, job["name"])
        if row is None:
            api.post("/alerts", body)
            print("alert made", job["name"])
        else:
            api.patch(f"/alerts/{row['id']}", body)
            print("alert kept", job["name"])
    # Morning refreshes, so the first person in sees today's numbers.
    for name, cron in (
        ("Sales overview", "0 7 * * *"),
        ("Operations and delivery", "0 6 * * *"),
        ("Finance", "0 7 * * 1-5"),
    ):
        board = by_name(boards, name)
        api.put(
            f"/dashboards/{board['id']}/refresh-schedule", {"enabled": True, "cron": cron, "timezone": "Asia/Kolkata"}
        )
        print("refresh schedule", name, cron)


# --- SQL work: saved queries, verified answers, the data glossary ---------------------------------------------------

SAVED_QUERIES = [
    (
        "Top 20 customers this year",
        "Bluebird Sales",
        "public",
        """SELECT c.customer_name, c.customer_type, c.city_name,
       COUNT(*) AS orders, SUM(o.net_amount) AS net_sales
FROM orders o JOIN customers c ON c.customer_id = o.customer_id
WHERE o.status <> 'Cancelled' AND o.order_date >= DATE '2026-01-01'
GROUP BY 1, 2, 3
ORDER BY net_sales DESC
LIMIT 20""",
    ),
    (
        "Overdue invoices by region",
        "Bluebird Sales",
        "public",
        """SELECT c.region_name, COUNT(*) AS invoices,
       SUM(p.invoice_amount - p.amount_paid) AS outstanding
FROM payments p
JOIN orders o ON o.order_id = p.order_id
JOIN customers c ON c.customer_id = o.customer_id
WHERE p.paid_date IS NULL AND p.due_date < DATE '2026-12-25'
GROUP BY 1
ORDER BY outstanding DESC""",
    ),
    (
        "Sales rep scorecard, last month",
        "Bluebird Sales",
        "public",
        """SELECT r.rep_name, r.region_name, t.target_amount,
       SUM(o.net_amount) AS actual, SUM(o.net_amount) / NULLIF(t.target_amount, 0) AS attainment
FROM sales_reps r
JOIN sales_targets t ON t.rep_id = r.rep_id AND t.target_month = DATE '2026-11-01'
LEFT JOIN orders o ON o.rep_id = r.rep_id AND o.status <> 'Cancelled'
  AND o.order_date >= DATE '2026-11-01' AND o.order_date < DATE '2026-12-01'
GROUP BY 1, 2, 3
ORDER BY attainment DESC""",
    ),
    (
        "Late deliveries by carrier",
        "Bluebird Operations",
        None,
        """SELECT carrier, COUNT(*) AS shipments,
       SUM(CASE WHEN on_time = 0 THEN 1 ELSE 0 END) AS late,
       ROUND(100 * AVG(CASE WHEN on_time = 1 THEN 1 ELSE 0 END), 1) AS on_time_pct
FROM shipments
WHERE dispatched_at >= '2026-10-01'
GROUP BY carrier
ORDER BY on_time_pct""",
    ),
    (
        "Stock below reorder point",
        "Bluebird Operations",
        None,
        """SELECT w.warehouse_name, s.sku, s.product_name,
       s.on_hand, s.reorder_point, s.last_counted
FROM stock_levels s JOIN warehouses w ON w.warehouse_id = s.warehouse_id
WHERE s.on_hand < s.reorder_point
ORDER BY w.warehouse_name, s.on_hand""",
    ),
]

VERIFIED = [
    (
        "What were net sales last month?",
        "Sales order lines",
        """SELECT SUM(line_total) AS net_sales
FROM dataset
WHERE order_date >= DATE '2026-11-01' AND order_date < DATE '2026-12-01'""",
        "Net sales are line values after discount and before GST, cancelled orders left out.",
    ),
    (
        "Which region sold the most this year?",
        "Sales order lines",
        """SELECT region_name, SUM(line_total) AS net_sales
FROM dataset
WHERE order_date >= DATE '2026-01-01'
GROUP BY region_name
ORDER BY net_sales DESC""",
        "Uses order date, not invoice date.",
    ),
    (
        "How much do customers owe us that is overdue?",
        "Receivables",
        """SELECT SUM(outstanding) AS overdue
FROM dataset
WHERE payment_state = 'Overdue'""",
        "Overdue means unpaid and past the due date as of 25 December 2026.",
    ),
]

GLOSSARY = (
    "Bluebird Traders is an FMCG distributor. GST is the goods and services tax, charged on top of net "
    "value. MRP is the printed maximum retail price; trade price is what a retailer pays us. Kirana stores "
    "are neighbourhood grocers; HoReCa means hotels, restaurants and cafes. The financial year starts in "
    "April."
)
CONTEXT = {
    "Bluebird Sales": {
        "orders": (
            "One row per order placed with Bluebird. net_amount and gross_amount are both the order value after "
            "line discounts and before GST; GST is charged on the invoice (payments.tax_amount). Cancelled orders "
            "stay in the table with status Cancelled.",
            [
                ("net_amount", "Net amount", "Order value after line discounts, before GST, in rupees."),
                ("gross_amount", "Gross amount", "The same value as net amount; GST is on the invoice, not the order."),
                ("channel", "Channel", "Field sales (a rep visits), Ordering app, Phone or Distributor portal."),
            ],
        ),
        "customers": (
            "Retailers and businesses that buy from Bluebird. customer_type is Kirana, Supermarket, "
            "HoReCa, Pharmacy or Wholesaler.",
            [
                ("customer_type", "Customer type", "Kirana, Supermarket, HoReCa, Pharmacy or Wholesaler."),
                ("credit_days", "Credit days", "Days a customer has to pay an invoice."),
            ],
        ),
        "payments": (
            "One invoice per delivered order and how it was paid.",
            [
                ("due_date", "Due date", "Invoice date plus the customer's credit days."),
                ("days_to_pay", "Days to pay", "Days from invoice to payment; empty while unpaid."),
            ],
        ),
        "products": (
            "The catalogue: every SKU Bluebird distributes.",
            [
                ("mrp", "MRP", "Maximum retail price printed on the pack."),
                ("unit_price", "Trade price", "What a retailer pays Bluebird for one unit, before GST."),
                ("unit_cost", "Unit cost", "What Bluebird pays the brand for one unit."),
            ],
        ),
    },
    "Bluebird Operations": {
        "shipments": (
            "One row per delivery from a warehouse to a customer.",
            [
                ("on_time", "On time", "1 when the delivery arrived by the promised date."),
                ("carrier", "Carrier", "Own fleet or a contracted carrier."),
            ],
        ),
    },
}


def sqlwork() -> None:
    conns = {c["name"]: c for c in listed("/connections")}
    saved = listed("/saved-queries")
    for name, conn, schema, sql in SAVED_QUERIES:
        if by_name(saved, name) is None:
            api.post(
                "/saved-queries",
                {"name": name, "connection_id": conns[conn]["id"], "schema_name": schema, "sql_text": sql},
            )
            print("saved query made", name)
    sets = listed("/datasets")
    answers = listed("/verified-answers")
    for question, dataset, sql, note in VERIFIED:
        if by_name(answers, question, key="question") is not None:
            continue
        ds = by_name(sets, dataset)
        sql = sql.replace("FROM dataset", f'FROM "{dataset}"')
        api.post("/verified-answers/run", {"sql": sql, "dataset_id": ds["id"]})
        made = api.post(
            "/verified-answers",
            {"question": question, "sql": sql, "note": note, "dataset_id": ds["id"], "is_verified": False},
        )
        api.post(f"/verified-answers/{made['id']}/verify")
        print("verified answer", question)
    for conn, tables in CONTEXT.items():
        cid = conns[conn]["id"]
        schema = "public" if conn == "Bluebird Sales" else None
        for table, (description, columns) in tables.items():
            api.post(f"/connections/{cid}/context/tables/{table}/sync", params={"schema": schema} if schema else None)
            api.put(
                f"/connections/{cid}/context/tables/{table}",
                {
                    "schema": schema,
                    "description": f"{description} {GLOSSARY}" if table in ("orders", "shipments") else description,
                    "columns": [{"name": n, "label": lab, "description": d} for n, lab, d in columns],
                },
            )
            print("context", conn, table)


# --- Team chat --------------------------------------------------------------------------------------------------------

CHANNELS = {
    "sales": (
        "Daily selling, targets and the Monday call.",
        [
            (
                "Sanjay Mehta",
                "Morning all. Diwali week numbers are on the Sales overview board, North and West are ahead "
                "of target. East, can we talk about the flood weeks on Monday?",
            ),
            (
                "Arindam Bose",
                "Yes. July and August deliveries in Assam and Bengal slipped badly, the orders came back in "
                "September. I will bring the lane list.",
            ),
            (
                "Kavya Iyer",
                "South is 4% under for December so far. HoReCa in Bengaluru is slow after the new year rush "
                "last time too, I expect it to catch up.",
            ),
            (
                "Ritika Bansal",
                "Added a slope chart for category growth 2025 to 2026, it is on the Every chart type board "
                "for now. Personal care moved the most.",
            ),
        ],
    ),
    "operations": (
        "Warehouses, carriers and delivery promises.",
        [
            (
                "Farah Siddiqui",
                "On-time delivery for the last 30 days is on the Operations board. Swift Freight is the "
                "weak lane again.",
            ),
            (
                "Gaurav Sethi",
                "Konkan Carriers asked for a rate review. I put their lane costs in a saved query, Late "
                "deliveries by carrier.",
            ),
            ("Farah Siddiqui", "Thanks. Let us keep the alert at 85% and look again after January."),
        ],
    ),
    "finance": (
        "Collections, budget and month end.",
        [
            (
                "Meera Pillai",
                "Overdue receivables report goes out every morning at 10 now. Please chase anything above "
                "60 days first.",
            ),
            ("Arjun Desai", "Budget vs actual for November is in. Marketing is under budget, freight is over."),
        ],
    ),
}


def collab() -> None:
    members = listed("/members")
    ids = {str(m.get("email", "")).lower(): m.get("user_id") or m.get("id") for m in members}
    convos = api.get("/chat/conversations")
    convos = convos if isinstance(convos, list) else convos.get("items", convos.get("conversations", []))
    clients: dict[str, Api] = {}
    for name, (topic, messages) in CHANNELS.items():
        row = by_name(convos, name)
        if row is not None:
            print("channel kept", name)
            continue
        posters = sorted({email_of(p) for p, _ in messages})
        made = api.post(
            "/chat/channels",
            {"name": name, "topic": topic, "is_private": False, "member_ids": [ids[e] for e in posters if e in ids]},
        )
        cid = made["id"]
        for person, text in messages:
            email = email_of(person)
            if email not in clients:
                clients[email] = Api(email, PASSWORD_SAMPLE)
                with contextlib.suppress(ApiFailed):  # already a member
                    clients[email].post(f"/chat/channels/{cid}/join")
            clients[email].post(f"/chat/conversations/{cid}/messages", {"text": text})
        print("channel made", name, len(messages), "messages")


PASSWORD_SAMPLE = "Sample-Pass-2026"  # sample data for local development only


# --- The Python editor and an automation -----------------------------------------------------------------------------

LAB_CODE = """import pandas as pd

# Which customers have stopped ordering? A customer is "at risk" when their gap since the last order is more than
# twice their usual gap between orders.
orders["order_date"] = pd.to_datetime(orders["order_date"])
orders = orders.sort_values(["customer_name", "order_date"])
orders["gap"] = orders.groupby("customer_name")["order_date"].diff().dt.days
usual = orders.groupby("customer_name").agg(last_order=("order_date", "max"), usual_gap=("gap", "median"),
                                            orders=("order_date", "count"), net_sales=("net_amount", "sum"),
                                            region=("region_name", "first"))
usual["days_since"] = (pd.Timestamp("2026-12-25") - usual["last_order"]).dt.days
at_risk = usual[(usual["orders"] >= 5) & (usual["days_since"] > 2 * usual["usual_gap"])]
at_risk = at_risk.sort_values("net_sales", ascending=False).reset_index()
print(f"{len(at_risk)} of {len(usual)} customers look at risk")
print(at_risk.groupby("region")["net_sales"].sum().sort_values(ascending=False))
at_risk.head(25)
"""
LAB_SQL = """SELECT c.customer_name, c.region_name, o.order_date, o.net_amount
FROM orders o JOIN customers c ON c.customer_id = o.customer_id
WHERE o.status <> 'Cancelled'"""


def _wf_node(node_id: str, step_type: str, x: int, y: int, catalog: dict[str, Any], **config: Any) -> dict[str, Any]:
    step = catalog[step_type]
    return {
        "id": node_id,
        "type": step_type,
        "name": step.get("name") or step_type,
        "position": {"x": x, "y": y},
        "config": {**(step.get("defaults") or {}), **config},
    }


def lab() -> None:
    conns = {c["name"]: c for c in listed("/connections")}
    sales_id = conns["Bluebird Sales"]["id"]
    scripts = listed("/python-lab/scripts")
    if by_name(scripts, "Customers at risk of leaving") is None:
        envs = api.get("/python-lab/environments")
        envs = envs if isinstance(envs, list) else envs.get("items", [])
        env_id = envs[0]["id"] if envs else None
        inputs = [
            {
                "alias": "orders",
                "type": "sql",
                "connection_id": sales_id,
                "schema": "public",
                "sql": LAB_SQL,
                "row_limit": 100000,
            }
        ]
        api.post(
            "/python-lab/scripts",
            {
                "name": "Customers at risk of leaving",
                "description": "Finds regular customers whose last order is far later than their usual gap.",
                "code": LAB_CODE,
                "environment_id": env_id,
                "inputs": inputs,
            },
        )
        print("lab script made")
    flows = listed("/workflows")
    name = "Overdue invoices by region, every morning"
    if by_name(flows, name) is None:
        cat = api.get("/workflows/catalog")
        steps = cat if isinstance(cat, list) else cat.get("steps") or cat.get("items")
        catalog = {s.get("type") or s.get("key"): s for s in steps}
        sql = """SELECT c.region_name, p.invoice_number, p.due_date, p.invoice_amount - p.amount_paid AS outstanding
FROM payments p
JOIN orders o ON o.order_id = p.order_id
JOIN customers c ON c.customer_id = o.customer_id
WHERE p.paid_date IS NULL AND p.due_date < CURRENT_DATE"""
        nodes = [
            _wf_node(
                "read", "database", 0, 0, catalog, connection_id=sales_id, schema="public", sql=sql, read_mode="full"
            ),
            _wf_node(
                "rollup",
                "aggregate",
                320,
                0,
                catalog,
                group_by=["region_name"],
                metrics=[
                    {"fn": "count", "column": "invoice_number", "as": "invoices"},
                    {"fn": "sum", "column": "outstanding", "as": "outstanding"},
                ],
            ),
            _wf_node("order", "sort", 640, 0, catalog, keys=[{"column": "outstanding", "direction": "desc"}]),
            _wf_node(
                "store",
                "store_database",
                960,
                0,
                catalog,
                target="dataset",
                dataset_id=None,
                table="overdue_by_region",
                write_mode="replace",
            ),
            _wf_node(
                "mail",
                "email",
                960,
                200,
                catalog,
                recipients=[email_of("Meera Pillai"), email_of("Arjun Desai")],
                trigger="success",
                subject="Overdue invoices by region: {{status}}",
                attachment="csv",
            ),
        ]
        edges = [
            {"id": "e1", "source": "read", "target": "rollup"},
            {"id": "e2", "source": "rollup", "target": "order"},
            {"id": "e3", "source": "order", "target": "store"},
            {"id": "e4", "source": "order", "target": "mail"},
        ]
        body = {
            "name": name,
            "description": "Adds up unpaid, overdue invoices by region, keeps the table as a "
            "dataset and mails it to credit control.",
            "nodes": nodes,
            "edges": edges,
        }
        made = api.post("/workflows", body)
        print("automation made", made.get("id") if isinstance(made, dict) else made)


if __name__ == "__main__":
    steps = sys.argv[1:] or ["all"]
    for step in (
        "people",
        "connections",
        "datasets",
        "labels",
        "charts",
        "dashboards",
        "policies",
        "automation",
        "sqlwork",
        "collab",
        "lab",
    ):
        if step in steps or "all" in steps:
            globals()[step]()
