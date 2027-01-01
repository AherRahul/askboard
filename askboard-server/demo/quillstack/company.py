"""Who works at Quillstack and what each role may do in Askboard. Shared by build.py, team_passwords.py and
backdate.py, so the people, their roles and the dates they joined live in one place.

Dates are Asia/Kolkata wall-clock times ("2025-01-14 10:15"); backdate.py turns them into UTC.
"""

from __future__ import annotations

SLUG = "quillstack"
ORG_ID = 43
DOMAIN = "quillstack.example"
ADMIN = "Sana Qureshi"  # the owner: the founder signs in as Sana, so scripts never do
SECOND_ADMIN = "Neeraj Pawar"  # admin-level work in the scripts is done as Neeraj (see second_admin.py)
STARTED = "2025-01-13"  # the day Sana connected the first source
PASSWORD = "Sample-Pass-2026"  # sample data for local development only
READER = "quillstack_reader"
READER_PASSWORD = "Sample-Read-2026"  # sample data for local development only


def email_of(name: str) -> str:
    return name.lower().replace("'", "").replace(" ", ".") + "@" + DOMAIN


# --- Roles: name -> (what the role is for, its rights) ---------------------------------------------------------------
VIEW = ["dashboards.read", "charts.read", "datasets.read", "insight_ai.use", "chat.read", "chat.post"]
BUILD = [
    "dashboards.manage",
    "charts.manage",
    "charts.export.visual",
    "charts.export.data",
    "dashboards.export.pdf",
]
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
]
ROLES: dict[str, tuple[str, list[str]]] = {
    "Leadership": (
        "Founders and function heads: every board and the board pack, read only, with PDF exports.",
        [*VIEW, "dashboards.export.pdf", "charts.export.visual", "charts.export.data", "alerts.read"],
    ),
    "Sales Manager": (
        "Runs one sales territory: its pipeline, forecast, quotas and team activity. Row rules keep each manager "
        "to their own territory.",
        [
            *VIEW,
            "dashboards.export.pdf",
            "charts.export.visual",
            "charts.export.data",
            "saved_queries.read",
            "alerts.read",
            "alerts.manage",
            "chat.create_channels",
        ],
    ),
    "Account Executive": (
        "Works their own deals: sees only their own opportunities, activities and quota. Deal discounts are hidden.",
        [*VIEW, "charts.export.visual", "alerts.read"],
    ),
    "Customer Success Manager": (
        "Looks after a book of accounts: health, usage, renewals and tickets for their own accounts only.",
        [*VIEW, "dashboards.export.pdf", "charts.export.visual", "charts.export.data", "alerts.read", "alerts.manage"],
    ),
    "Support": (
        "The support desk: ticket volumes, reply and solve times, CSAT and the support TV.",
        [*VIEW, "charts.export.visual", "charts.export.data", "alerts.read", "alerts.manage", "chat.create_channels"],
    ),
    "Product": (
        "Product managers: usage, feature adoption and retention. Builds their own charts and boards, queries the "
        "product data and runs analysis in the Python editor.",
        [*VIEW, *BUILD, "datasets.manage", *SQL, *PYTHON, "alerts.read", "alerts.manage", "chat.create_channels"],
    ),
    "Finance": (
        "Revenue, billing and collections: MRR, invoices, payment failures and the FY27 plan. Builds finance "
        "boards and datasets and uses the SQL editor.",
        [
            *VIEW,
            *BUILD,
            "charts.export.raw",
            "datasets.manage",
            *SQL,
            "alerts.read",
            "alerts.manage",
            "workflows.read",
            "chat.create_channels",
        ],
    ),
    "Marketing": (
        "Campaigns, leads and the funnel from MQL to won; NPS. Builds marketing charts and boards.",
        [*VIEW, *BUILD, "saved_queries.read", "alerts.read", "alerts.manage", "chat.create_channels"],
    ),
    "RevOps & Data Engineering": (
        "The data team: connects sources and builds datasets, charts, boards, automations and the Data glossary "
        "for everyone. Reads access rules but cannot change them.",
        [
            *VIEW,
            *BUILD,
            "charts.export.raw",
            "datasets.manage",
            "databases.manage",
            *SQL,
            *PYTHON,
            "python_lab.run.view_all",
            "python_lab.artifact.save_dataset",
            "workflows.read",
            "workflows.manage",
            "alerts.read",
            "alerts.manage",
            "security_policies.read",
            "members.read",
            "roles.read",
            "audit_logs.read",
            "chat.create_channels",
        ],
    ),
}

# --- People ----------------------------------------------------------------------------------------------------------
# name, job title, team, role, joined (IST). Sana started the workspace on 2025-01-13 and added the team as it grew
# through 2025; Abhay and Priyanka joined in 2026.
TEAM: list[tuple[str, str, str, str, str]] = [
    ("Neeraj Pawar", "Analytics Engineer", "RevOps & data", "RevOps & Data Engineering", "2025-01-14 10:15"),
    ("Aisha Shaikh", "Revenue Data Analyst", "RevOps & data", "RevOps & Data Engineering", "2025-01-20 10:22"),
    ("Aditya Rangan", "Co-founder and CEO", "Leadership", "Leadership", "2025-02-03 11:05"),
    ("Nandita Bhave", "Chief Financial Officer", "Leadership", "Leadership", "2025-01-27 11:09"),
    ("Harshvardhan Kale", "VP Sales", "Leadership", "Leadership", "2025-03-03 09:52"),
    ("Pooja Agrawal", "Finance Controller", "Finance", "Finance", "2025-02-10 14:31"),
    ("Abhay Gokhale", "Billing and Collections Analyst", "Finance", "Finance", "2026-01-12 10:04"),
    ("Rohan Deshmukh", "Sales Manager, India West", "Sales", "Sales Manager", "2025-03-05 10:30"),
    ("Shalini Venkatesh", "Sales Manager, India South", "Sales", "Sales Manager", "2025-03-05 10:36"),
    ("Farhan Merchant", "Sales Manager, South-East Asia", "Sales", "Sales Manager", "2025-06-02 08:47"),
    ("Kunal Saxena", "Account Executive, India West", "Sales", "Account Executive", "2025-03-10 11:02"),
    ("Priyanka Hegde", "Account Executive, India South", "Sales", "Account Executive", "2026-02-09 11:06"),
    ("Varun Thakkar", "Sales Development Rep, India West", "Sales", "Account Executive", "2025-03-10 11:10"),
    ("Tanuja Rao", "Senior Customer Success Manager", "Customer success", "Customer Success Manager",
     "2025-04-07 10:12"),
    ("Mohit Chhabra", "Customer Success Manager, North", "Customer success", "Customer Success Manager",
     "2025-06-02 10:16"),
    ("Jaya Menon", "Support Lead", "Support", "Support", "2025-04-21 09:31"),
    ("Karthik Subramanian", "Support Specialist", "Support", "Support", "2025-04-21 09:35"),
    ("Vivek Natarajan", "Product Manager, Reminders", "Product", "Product", "2025-07-14 12:02"),
    ("Ishita Sen", "Head of Growth Marketing", "Marketing", "Marketing", "2025-09-01 10:41"),
]  # fmt: skip
ADMIN_JOINED = "2025-01-13 09:40"
ADMIN_TITLE = "Head of Revenue Operations and Analytics"

# Sign-in switched off (on a six-month sabbatical) and a leaver who was removed.
DEACTIVATED = {"Karthik Subramanian": "2026-06-30 17:20"}
REMOVED = {"Varun Thakkar": "2026-06-15 10:05"}
# Sent and not yet accepted: (email, role, sent at).
INVITES = [
    ("meghna.pillai@" + DOMAIN, "Account Executive", "2026-12-22 15:10"),
    ("arnav.chopra@" + DOMAIN, "RevOps & Data Engineering", "2026-12-23 11:45"),
]


def role_of(name: str) -> str:
    if name == ADMIN:
        return "admin"
    return next(r for n, _, _, r, _ in TEAM if n == name)


def title_of(name: str) -> str:
    if name == ADMIN:
        return ADMIN_TITLE
    return next(t for n, t, _, _, _ in TEAM if n == name)


EVERYONE = [ADMIN, *(n for n, *_ in TEAM)]
