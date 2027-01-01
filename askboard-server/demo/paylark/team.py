"""Paylark Finance's people, roles and rights: who works where, what each role may do, and when each person joined.

Shared by build.py (which makes them through the API), usage.py (the leavers) and backdate.py (which sets each
person's join date to the time below). Times are India time, "YYYY-MM-DD HH:MM".
"""

from __future__ import annotations

SLUG = "paylark-finance"
DOMAIN = "paylark.example"
ADMIN = "Kabir Malhotra"
PASSWORD = "Sample-Pass-2026"  # sample data for local development only
READER_PASSWORD = "Sample-Read-2026"  # the sample databases' read-only login, sample data for local development only


def email_of(name: str) -> str:
    return name.lower().replace(" ", ".") + "@" + DOMAIN


# What everyone signed in can do: open boards, charts and datasets, ask Ask AI and use Team chat.
VIEW = ["dashboards.read", "charts.read", "datasets.read", "insight_ai.use", "chat.read", "chat.post"]
BUILD = ["dashboards.manage", "dashboards.export.pdf", "charts.manage", "charts.export.visual", "charts.export.data"]
SQL = ["databases.read", "sqllab.execute", "saved_queries.read", "saved_queries.manage", "query_history.read"]
PYTHON = [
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

# role -> (what the role is for, permission codes)
ROLES: dict[str, tuple[str, list[str]]] = {
    "Leadership": (
        "The CEO, CFO and CRO: every board, read only, with PDF and data exports. No personal data.",
        [*VIEW, "dashboards.export.pdf", "charts.export.visual", "charts.export.data", "alerts.read",
         "chat.create_channels"],
    ),
    "Risk Analytics": (
        "Builds the risk datasets, charts and boards; SQL and Python on every source. Personal data stays hidden "
        "on boards.",
        [*VIEW, *BUILD, "charts.export.raw", "datasets.manage", *SQL, *PYTHON, "workflows.read", "alerts.read",
         "alerts.manage", "security_policies.bypass", "chat.create_channels"],
    ),
    "Credit Underwriting": (
        "Credit policy and the underwriting funnel. Sees borrower phone, masked PAN and income.",
        [*VIEW, *BUILD, *SQL, "alerts.read", "alerts.manage"],
    ),
    "Collections Manager": (
        "Runs collections in their zones: sees only their zones' loans, with borrower phone numbers.",
        [*VIEW, "dashboards.export.pdf", "charts.export.visual", "charts.export.data", "alerts.read",
         "alerts.manage", "chat.create_channels"],
    ),
    "Zonal Business Head": (
        "Heads one business zone and sees only that zone's loans. No personal data.",
        [*VIEW, "dashboards.export.pdf", "charts.export.visual", "alerts.read"],
    ),
    "Payments Operations": (
        "Paylark Pay: payments, merchants, settlements and the bank scorecard.",
        [*VIEW, *BUILD, *SQL, "alerts.read", "alerts.manage", "workflows.read", "chat.create_channels"],
    ),
    "Fraud & Disputes": (
        "Fraud rules, disputes and chargebacks across lending and Paylark Pay.",
        [*VIEW, *BUILD, "charts.export.raw", *SQL, "alerts.read", "alerts.manage", "workflows.read",
         "chat.create_channels"],
    ),
    "Compliance": (
        "Reads the Audit trail, access rules, roles and Run history; boards read only. No personal data.",
        [*VIEW, "dashboards.export.pdf", "audit_logs.read", "security_policies.read", "members.read", "roles.read",
         "query_history.read", "key_management.read", "alerts.read"],
    ),
    "Finance Controller": (
        "Profit and loss, budgets and targets: builds the finance datasets and boards. No personal data.",
        [*VIEW, *BUILD, "datasets.manage", *SQL, "alerts.read", "alerts.manage"],
    ),
    "Data Engineering": (
        "Connects sources, keeps datasets and the Data glossary up to date, and runs the automations.",
        [*VIEW, *BUILD, "charts.export.raw", "datasets.manage", "databases.manage", *SQL, *PYTHON,
         "python_lab.environment.create", "python_lab.environment.edit", "workflows.read", "workflows.manage",
         "alerts.read", "alerts.manage", "security_policies.read", "security_policies.bypass",
         "chat.create_channels"],
    ),
}  # fmt: skip

# name, job title, team, role, joined (India time), what happens to them later
TEAM: list[tuple[str, str, str, str, str, str | None]] = [
    ("Kabir Malhotra", "Chief Data Officer", "Data and analytics", "admin", "2025-04-01 10:02", None),
    ("Omkar Deshpande", "Senior Data Engineer", "Data and analytics", "Data Engineering", "2025-04-01 11:40", None),
    ("Varun Bhatia", "Head of Risk Analytics", "Risk", "Risk Analytics", "2025-04-03 12:15", None),
    ("Zoya Sheikh", "Senior Risk Analyst", "Risk", "Risk Analytics", "2025-04-21 10:20", None),
    ("Rhea Dsouza", "Risk Analyst", "Risk", "Risk Analytics", "2025-05-05 10:24", "left"),
    ("Prakash Hegde", "Head of Credit Underwriting", "Credit", "Credit Underwriting", "2025-05-12 11:05", None),
    ("Ishita Chawla", "Credit Policy Manager", "Credit", "Credit Underwriting", "2025-05-12 11:08", None),
    ("Nikhil Fernandes", "Head of Payments Operations", "Paylark Pay", "Payments Operations", "2025-06-02 10:30",
     None),
    ("Tejas Patil", "Payments Operations Analyst", "Paylark Pay", "Payments Operations", "2025-06-02 10:33",
     "switched off"),
    ("Ayesha Khan", "Fraud and Disputes Lead", "Risk", "Fraud & Disputes", "2025-07-01 09:50", None),
    ("Debjani Ghosh", "Collections Manager, East", "Collections", "Collections Manager", "2025-08-04 10:10", None),
    ("Manoj Pandey", "Collections Manager, North and Central", "Collections", "Collections Manager",
     "2025-08-04 10:12", None),
    ("Sreeja Nair", "Collections Manager, South and West", "Collections", "Collections Manager", "2025-08-05 10:14",
     None),
    ("Amrita Saxena", "Zonal Business Head, North", "Business", "Zonal Business Head", "2025-09-01 15:20", None),
    ("Karthik Subramanian", "Zonal Business Head, South", "Business", "Zonal Business Head", "2025-09-01 15:22",
     None),
    ("Deepa Venkatesh", "Financial Controller", "Finance", "Finance Controller", "2026-01-19 11:00", None),
    ("Lalitha Srinivasan", "Compliance Manager", "Compliance", "Compliance", "2026-02-09 10:45", None),
    ("Mohit Khanna", "Chief Financial Officer", "Leadership", "Leadership", "2025-11-17 09:40", None),
    ("Nandita Sen", "Chief Risk Officer", "Leadership", "Leadership", "2025-11-17 09:42", None),
    ("Raghav Menon", "Chief Executive Officer", "Leadership", "Leadership", "2025-12-01 18:05", None),
]  # fmt: skip

# Zone heads invited to Askboard in December who haven't accepted yet: name, title, role, invited (India time)
INVITES = [
    ("Abhijit Das", "Zonal Business Head, East", "Zonal Business Head", "2026-12-15 11:20"),
    ("Sunil Rathore", "Zonal Business Head, West", "Zonal Business Head", "2026-12-16 16:05"),
]
LEFT_ON = "2026-06-26 17:30"  # Rhea Dsouza leaves for a master's course; removed that evening
SWITCHED_OFF_ON = "2026-07-31 18:10"  # Tejas Patil starts three months' leave; their sign-in is switched off
COVERS = {  # what each zone-ruled person sees (from the zones table in paylark_lending)
    "Debjani Ghosh": "East",
    "Manoj Pandey": "North and Central",
    "Sreeja Nair": "South and West",
    "Amrita Saxena": "North",
    "Karthik Subramanian": "South",
}


# Each business zone's head and collections manager, as in the zones table generate.py writes. Alok Tiwari
# (Central) isn't on Askboard yet; Abhijit Das and Sunil Rathore are invited.
ZONE_PEOPLE = {
    "North": ("Amrita Saxena", "Manoj Pandey"),
    "South": ("Karthik Subramanian", "Sreeja Nair"),
    "East": ("Abhijit Das", "Debjani Ghosh"),
    "West": ("Sunil Rathore", "Sreeja Nair"),
    "Central": ("Alok Tiwari", "Manoj Pandey"),
}


def person(name: str) -> tuple[str, str, str, str, str, str | None]:

    return next(p for p in TEAM if p[0] == name)
