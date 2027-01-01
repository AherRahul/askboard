"""Thread & Teak's people and roles in Askboard: who works there, what each role may do, and when each person
joined the workspace. build.py reads this to make the roles and members; backdate.py reads the dates.

All names, emails and the company are made up. Everyone signs in with the sample password (local development only).
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

SLUG = "thread-teak"
DOMAIN = "threadteak.example"
PASSWORD = "Sample-Pass-2026"  # sample data for local development only
READER_PASSWORD = "Sample-Read-2026"  # the sample databases' read-only login, sample data for local development only

# Workspace preferences: rupees, Indian number grouping, India time, a financial year from April.
PREFERENCES = {
    "timezone": "Asia/Kolkata",
    "week_start": 1,
    "fiscal_start": 4,
    "currency": "INR",
    "locale": "en-IN",
    "default_dataset_mode": "direct_query",
}
# Keep Run history and the Audit trail for three years (defaults: 90 and 365 days), so the 2025-2026 history stays
# when the nightly clean-up runs.
RETENTION = [
    {"key": "query_history_retention_days", "value": "1095"},
    {"key": "audit_log_retention_days", "value": "1095"},
]


def email_of(name: str) -> str:
    """first.last@threadteak.example"""
    return name.lower().replace(" ", ".") + "@" + DOMAIN


# --- Roles ------------------------------------------------------------------------------------------------------------

VIEW = ["dashboards.read", "charts.read", "datasets.read", "insight_ai.use", "chat.read", "chat.post"]
BUILD = ["charts.manage", "dashboards.manage", "charts.export.visual", "charts.export.data"]
SQL = ["databases.read", "sqllab.execute", "saved_queries.read", "saved_queries.manage", "query_history.read"]
PY = [
    "python_lab.run.execute",
    "python_lab.run.view",
    "python_lab.script.view",
    "python_lab.script.create",
    "python_lab.script.edit",
    "python_lab.environment.view",
    "python_lab.artifact.view",
    "python_lab.artifact.download",
    "python_lab.artifact.save_dataset",
]
ALERTS = ["alerts.read", "alerts.manage"]

# role -> (description, permission codes). The admin role is Askboard's own and is not listed here.
ROLES: dict[str, tuple[str, list[str]]] = {
    "Leadership": (
        "Founders and department heads: every board, PDF exports, alerts and digests, and who is on the team. "
        "Customer phone numbers and emails stay hidden.",
        [*VIEW, "dashboards.export.pdf", "charts.export.visual", "charts.export.data", *ALERTS, "members.read",
         "chat.create_channels", "chat.mention_all", "saved_queries.read"],
    ),
    "Finance": (
        "Finance and FP&A: payments, refunds, margins and the finance board. Builds its own datasets and runs SQL. "
        "Sees customer contacts to settle refunds and chargebacks.",
        [*VIEW, *BUILD, "dashboards.export.pdf", "charts.export.raw", "datasets.manage", *SQL, *ALERTS,
         "chat.create_channels"],
    ),
    "Growth & Marketing": (
        "Growth, performance marketing and CRM: spend, installs, coupons, influencers and sale events. "
        "No product cost or margin, no customer phone numbers or emails.",
        [*VIEW, *BUILD, *SQL, *ALERTS, "chat.create_channels"],
    ),
    "Category Manager": (
        "Category heads: sales, stock, returns and reviews for the categories they run, and only those. "
        "Margins yes, customer contacts no.",
        [*VIEW, "charts.manage", "charts.export.data", "alerts.read", "saved_queries.read"],
    ),
    "Supply Chain": (
        "Supply chain team: warehouses, couriers, delivery promises, RTO, stock and stock value across the "
        "network, with customer contacts for delivery escalations.",
        [*VIEW, *BUILD, *SQL, *ALERTS, "workflows.read", "chat.create_channels"],
    ),
    "Warehouse Manager": (
        "Fulfilment centre managers: orders, shipments, returns and stock of their own warehouse only. "
        "No product cost or margin, no customer contacts.",
        [*VIEW, "charts.export.data", "alerts.read"],
    ),
    "Customer Experience": (
        "Customer care: tickets, CSAT, returns and refunds. The only business team that sees customer phone "
        "numbers and emails, to call customers back. No product cost or margin.",
        [*VIEW, "charts.manage", "dashboards.manage", "charts.export.data", "charts.export.raw", *SQL, *ALERTS],
    ),
    "Product & App": (
        "Product managers for the Android, iOS and web apps: sessions, the funnel, releases and reviews. "
        "No product cost or margin, no customer contacts.",
        [*VIEW, *BUILD, *SQL, *ALERTS, "python_lab.script.view", "python_lab.run.execute", "python_lab.run.view",
         "python_lab.environment.view"],
    ),
    "Data Analyst": (
        "The analytics team: builds datasets, charts and boards for everyone, writes SQL and Python, keeps the "
        "data glossary's verified answers.",
        [*VIEW, *BUILD, "charts.export.raw", "dashboards.export.pdf", "datasets.manage", *SQL, *PY, *ALERTS,
         "workflows.read", "chat.create_channels", "security_policies.read"],
    ),
    "Data Engineer": (
        "Data engineering: connects sources, keeps the copies fresh, writes the data glossary and runs the "
        "automations.",
        [*VIEW, *BUILD, "charts.export.raw", "datasets.manage", "databases.manage", *SQL, *PY,
         "python_lab.run.view_all", "python_lab.environment.create", "python_lab.environment.edit", *ALERTS,
         "workflows.read", "workflows.manage", "chat.create_channels", "security_policies.read"],
    ),
}  # fmt: skip

# --- Access rules ----------------------------------------------------------------------------------------------------

# Who sees which rows and columns. Each rule is made once per dataset it covers, on the date given.
# Note: someone covered by any rule on a source's datasets can't query that source directly in the SQL editor, so
# Growth, Customer Experience and Product run their SQL on the uploads and the app analytics copy instead.
CONTACTS = ["customer_email", "customer_phone"]
CATEGORY_ROW = "LOWER(category_head_email) = LOWER(${user.email})"
WAREHOUSE_ROW = "LOWER(warehouse_manager_email) = LOWER(${user.email})"

# name -> (kind rls|cls, roles, {dataset: condition or hidden columns}, description, made on)
ACCESS_RULES: dict[str, tuple[str, list[str], dict[str, str | list[str]], str, str]] = {
    "Category heads see their own categories": (
        "rls", ["Category Manager"],
        dict.fromkeys(["Order lines", "Returns", "Stock by warehouse", "Category monthly scorecard",
                       "Product reviews"], CATEGORY_ROW),
        "Each category head sees the rows of the categories they run (Ira: Women's fashion and Kids, Kunal: "
        "Men's fashion and Footwear, Divya: Home & living and Beauty).",
        "2025-05-30 15:30",
    ),
    "Warehouse managers see their own warehouse": (
        "rls", ["Warehouse Manager"],
        dict.fromkeys(["Order lines", "Orders", "Shipments", "Returns", "Stock by warehouse", "Delivery lanes"],
                      WAREHOUSE_ROW),
        "Each fulfilment centre manager sees only the orders, shipments, returns and stock of their own warehouse.",
        "2025-03-07 15:45",
    ),
    "Customer contacts: hidden outside care, finance and supply chain": (
        "cls", ["Leadership", "Growth & Marketing", "Category Manager", "Warehouse Manager", "Product & App"],
        {"Orders": CONTACTS, "Customers": CONTACTS},
        "Customer phone numbers and emails are for calling customers back (care), settling refunds (finance) and "
        "delivery escalations (supply chain). Everyone else sees the orders without them.",
        "2025-03-07 16:05",
    ),
    "Product cost and margin: hidden from teams that don't price": (
        "cls", ["Growth & Marketing", "Customer Experience", "Product & App", "Warehouse Manager"],
        {"Order lines": ["line_cost", "gross_margin"], "Products": ["unit_cost"],
         "Category monthly scorecard": ["gross_margin"]},
        "Buying cost and margin stay with finance, category heads, supply chain and the data team.",
        "2025-04-11 16:20",
    ),
}  # fmt: skip

# --- People -----------------------------------------------------------------------------------------------------------

# name -> (job title, team, roles, joined the workspace, state). Thread & Teak has used Askboard since 3 February 2025:
# the data team first, leadership and finance in February, supply chain in March, growth in April, care in May, the
# category heads in June, product in August; the agency analyst, the returns lead and the third category head in
# early 2026. State is None, ("signin_off", when) or ("removed", when). Askboard has no job title field, so titles
# live here and in the README.
ADMIN = "Meera Iyer"  # the owner admin: the founder's own browser account, never signed in by a script
SECOND_ADMIN = "Prakash Iyengar"  # holds the admin role too (second_admin.py); scripts sign in as him
PEOPLE: dict[str, tuple[str, str, list[str], str, tuple[str, str] | None]] = {
    "Meera Iyer": ("Head of Data & Analytics", "Data", ["admin"], "2025-02-03 10:05", None),
    "Prakash Iyengar": ("Data Engineer", "Data", ["Data Engineer", "admin"], "2025-02-04 11:15", None),
    "Zoya Mirza": ("Senior Data Analyst", "Data", ["Data Analyst"], "2025-02-10 10:40", None),
    "Harish Kamath": ("Co-founder & CEO", "Leadership", ["Leadership"], "2025-02-17 09:30", None),
    "Lavanya Subramaniam": ("Chief Financial Officer", "Finance", ["Leadership", "Finance"], "2025-02-17 09:45",
                            None),
    "Neeraj Goyal": ("Finance Manager, FP&A", "Finance", ["Finance"], "2025-02-24 10:20", None),
    "Manoj Yadav": ("Head of Supply Chain", "Supply Chain", ["Supply Chain"], "2025-03-03 10:45", None),
    "Sunil Patil": ("Warehouse Manager, Bhiwandi FC", "Supply Chain", ["Warehouse Manager"], "2025-03-10 09:40", None),
    "Varun Saxena": ("Data Analyst, Growth", "Data", ["Data Analyst"], "2025-04-07 09:50", None),
    "Tanya Fernandes": ("VP, Growth & Marketing", "Growth & Marketing", ["Leadership", "Growth & Marketing"],
                        "2025-04-14 10:00", None),
    "Siddharth Rao": ("Performance Marketing Manager", "Growth & Marketing", ["Growth & Marketing"],
                      "2025-04-15 10:30", None),
    "Rekha Venkatesh": ("Head of Customer Experience", "Customer Experience", ["Customer Experience"],
                        "2025-05-05 10:00", None),
    "Ira Bhattacharya": ("Category Head, Women's Fashion & Kids", "Category", ["Category Manager"],
                         "2025-06-02 11:00", None),
    "Kunal Ahuja": ("Category Head, Men's Fashion & Footwear", "Category", ["Category Manager"], "2025-06-02 11:20",
                    None),
    "Partha Dutta": ("Warehouse Manager, Kolkata FC", "Supply Chain", ["Warehouse Manager"], "2025-06-16 10:05", None),
    "Aniket Deshpande": ("Product Manager, Shopping App", "Product", ["Product & App"], "2025-08-04 11:30", None),
    "Shreya Banerjee": ("Category Analyst", "Data", ["Data Analyst"], "2025-09-15 12:30",
                        ("removed", "2026-06-26 17:30")),
    "Gautam Rawat": ("Marketing Analyst (agency contract)", "Growth & Marketing", ["Growth & Marketing"],
                     "2026-01-12 12:00", ("signin_off", "2026-07-31 18:10")),
    "Imran Shaikh": ("Team Lead, Returns & Refunds", "Customer Experience", ["Customer Experience"],
                     "2026-02-09 10:15", None),
    "Divya Nair": ("Category Head, Home & Living and Beauty", "Category", ["Category Manager"], "2026-03-02 10:10",
                   None),
}  # fmt: skip

# Invitations still waiting: email -> (role, sent on, why)
INVITES = {
    "nandini.rao@" + DOMAIN: ("Category Manager", "2026-12-18 15:20", "Joins in January as Category Head, Beauty"),
    "farhan.ali@" + DOMAIN: ("Warehouse Manager", "2026-12-22 11:05", "Warehouse Manager, Hyderabad FC"),
}


def when(stamp: str) -> datetime:
    """A date in these files, India time: "YYYY-MM-DD HH:MM", or "MM-DD HH:MM" for 2026."""
    full = stamp if len(stamp) > 11 else f"2026-{stamp}"
    return datetime.strptime(full, "%Y-%m-%d %H:%M").replace(tzinfo=IST)


# Short handles the chat script uses for each person.
WHO = {name.split()[0].lower(): name for name in PEOPLE}
