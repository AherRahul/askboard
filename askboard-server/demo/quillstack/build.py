"""Build out the Quillstack workspace through the API, signed in as the person who would really do each thing.

Every step finds its rows again by name first, so a step can run again without making duplicates.
Usage, from askboard-server (the api container sees this folder at /code/demo/quillstack):
    docker compose exec -T api python -E demo/quillstack/build.py <step> [<step> ...]

    people       workspace preferences (USD, en-IN, Asia/Kolkata, April year), 9 roles, 19 team members, 2 invites
    sources      the Postgres, MySQL and MongoDB sample databases and four uploaded files
    documents    three short company playbooks in a document collection
    datasets     20 datasets with their metrics, each made by the analyst who owns it
    labels       a readable name for every dataset column
    charts       56 charts across 22 chart types, each made by the person who owns that area (Ask AI adds one more)
    boards       8 boards with tabs, a short note where a team keeps one, filters, what-if parameters and a Story Deck
    rules        access rules: row rules (territory, own deals, own accounts) and column rules (contacts, discounts)
    prove        signs in as people under each rule and checks what they see
    alerts       alerts and digests; sends some now so they have deliveries
    refresh      morning refreshes: imported datasets on a schedule and board refresh schedules
    automations  three automations, with run history (one failed run that a later run fixed)
    sqlwork      the Query library, Run history (runs by many people, a few failing) and verified answers
    python       three Python editor scripts, each run once
    glossary     the Data glossary: table and column descriptions for all seven sources, with the business terms
    all          every step in that order

Before `sources` and later steps, run team_passwords.py once after `people`, so everyone can sign in.
Team chat, board comments, sharing, leavers and the two years of history are written by history.py, and
backdate.py then moves everything made on the build day to its date in the story.
`-E` keeps Python from scanning PYTHONPATH (this script needs only httpx), which avoids a slow bind-mount walk.
"""

from __future__ import annotations

import sys
import time
from itertools import pairwise
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE))
from askboard_api import Api, ApiFailed  # noqa: E402
from company import (  # noqa: E402
    ADMIN,
    INVITES,
    READER,
    READER_PASSWORD,
    ROLES,
    SECOND_ADMIN,
    SLUG,
    TEAM,
    email_of,
)

FILES = Path("/tmp/quillstack/files")
DOCS = HERE / "docs"
_clients: dict[str, Api] = {}


def as_(name: str) -> Api:
    """The person, signed in once per run. Sign-ins are limited per address (shared with other scripts on this
    machine), so a 429 waits and tries again.

    Never Sana: the founder is signed in as Sana in his browser, and a new sign-in would sign him out (one device per
    person). Admin work asked of Sana is done by Neeraj, the second admin (second_admin.py)."""
    if name == ADMIN:
        name = SECOND_ADMIN
    email = email_of(name)
    if email not in _clients:
        for _ in range(12):
            try:
                _clients[email] = Api(SLUG, email)
                break
            except ApiFailed as problem:
                if " 429 " not in str(problem):
                    raise
                time.sleep(10)
        else:
            raise ApiFailed(f"could not sign in as {email}")
    return _clients[email]


def by_name(items: list[dict[str, Any]], name: str, key: str = "name") -> dict[str, Any] | None:
    return next((i for i in items if str(i.get(key, "")).lower() == name.lower()), None)


def listed(api: Api, path: str, **params: Any) -> list[dict[str, Any]]:
    """All of a list route's items: some routes page, so ask page after page until one brings nothing new."""
    out: list[dict[str, Any]] = []
    seen: set[Any] = set()
    for page in range(1, 200):
        reply = api.get(path, params={**params, "page": page, "page_size": 100})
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
        if isinstance(reply, list):
            break
    return out


# --- People ----------------------------------------------------------------------------------------------------------

PREFERENCES = {
    "timezone": "Asia/Kolkata",
    "week_start": 0,  # Monday (0 is Monday, as in Python)
    "fiscal_start": 4,
    "currency": "USD",
    "locale": "en-IN",
    "default_dataset_mode": "direct_query",
}
SETTINGS = [
    {"key": "report_footer_text", "value": "Quillstack - internal and confidential"},
    # Two years of Run history and Audit trail are kept (the nightly clean-up uses these).
    {"key": "query_history_retention_days", "value": "1095"},
    {"key": "audit_log_retention_days", "value": "1095"},
]


def people() -> None:
    admin = as_(ADMIN)
    admin.put("/workspace/preferences", PREFERENCES)
    try:
        admin.put("/workspace/settings", SETTINGS)
    except ApiFailed as problem:
        print("settings not saved:", str(problem)[:300])
    print("preferences set")
    codes: dict[str, int] = {}
    for module in admin.get("/permissions")["modules"]:
        for sub in module["submodules"]:
            for perm in sub["permissions"]:
                codes[perm["code"]] = perm["id"]
    roles = listed(admin, "/roles")
    for name, (description, perms) in ROLES.items():
        ids = sorted(codes[c] for c in perms)
        row = by_name(roles, name)
        if row is None:
            admin.post("/roles", {"name": name, "description": description, "permission_ids": ids, "is_active": True})
            print("role made", name)
        else:
            admin.patch(f"/roles/{row['id']}", {"name": name, "description": description, "permission_ids": ids})
    roles = listed(admin, "/roles")
    members = listed(admin, "/members")
    known = {str(m.get("email", "")).lower() for m in members}
    for name, _title, _team, role, _joined in TEAM:
        email = email_of(name)
        if email in known:
            continue
        try:
            admin.post("/members", {"full_name": name, "email": email, "role_id": by_name(roles, role)["id"]})
            print("member made", name, role)
        except ApiFailed as problem:
            print("member not made", name, str(problem)[:300])
    pending = {str(i.get("email", "")).lower() for i in listed(admin, "/invitations")}
    for email, role, _sent in INVITES:
        if email in pending:
            continue
        admin.post("/invitations", {"email": email, "role_id": by_name(roles, role)["id"]})
        print("invite sent", email, role)


# --- Sources ---------------------------------------------------------------------------------------------------------

BILLING, CRM, PRODUCT = "Quillstack Billing", "Quillstack CRM", "Product usage"
TICKETS, NPS, PLAN, ATTRIBUTION = "Helpdesk tickets", "NPS survey responses", "FY27 plan", "Marketing attribution"
# who connects each source, and how
DATABASES = [
    (
        ADMIN,
        {
            "name": BILLING,
            "db_type": "postgres",
            "host": "host.docker.internal",
            "port": 5434,
            "database_name": "quillstack_billing",
            "username": READER,
            "password": READER_PASSWORD,
            "tls_enabled": False,
        },
    ),
    (
        ADMIN,
        {
            "name": CRM,
            "db_type": "mysql",
            "host": "host.docker.internal",
            "port": 3307,
            "database_name": "quillstack_crm",
            "username": READER,
            "password": READER_PASSWORD,
            "tls_enabled": False,
        },
    ),
    (
        "Neeraj Pawar",
        {
            # A document database: Askboard copies each collection into a table and queries the copy.
            "name": PRODUCT,
            "db_type": "mongodb",
            "host": "host.docker.internal",
            "port": 27018,
            "username": READER,
            "password": READER_PASSWORD,
            "options": {
                "connect_with": "host",
                "auth_source": "quillstack_product",
                "database": "quillstack_product",
                "sync_interval": "1d",
            },
        },
    ),
]
UPLOADS = [
    ("Neeraj Pawar", TICKETS, "csv", "support_tickets.csv"),
    ("Aisha Shaikh", NPS, "json", "nps_responses.json"),
    (ADMIN, PLAN, "excel", "fy27_plan.xlsx"),
    ("Aisha Shaikh", ATTRIBUTION, "sqlite", "marketing_attribution.sqlite"),
]


def sources() -> None:
    admin = as_(ADMIN)
    rows = listed(admin, "/connections")
    for who, form in DATABASES:
        if by_name(rows, form["name"]):
            continue
        api = as_(who)
        tested = api.post("/connections/test", form)
        token = tested.get("test_token") if isinstance(tested, dict) else None
        made = api.post("/connections", {**form, "test_token": token})
        print("source made", form["name"], made.get("id"), made.get("status"))
        if form["db_type"] == "mongodb":
            wait_for_copy(api, made["id"])
    for who, name, db_type, file_name in UPLOADS:
        if by_name(rows, name):
            continue
        with open(FILES / file_name, "rb") as fh:
            made = as_(who).call(
                "POST", "/connections/upload", files={"file": (file_name, fh)}, data={"name": name, "db_type": db_type}
            )
        print("upload made", name, made.get("id"), made.get("status"))
    for row in listed(admin, "/connections"):
        if row.get("status") != "connected":
            admin.post(f"/connections/{row['id']}/test")  # an upload starts untested until it is read once
        print(row["id"], row["name"], row["db_type"], "->", schemas_and_tables(admin, row["id"]))


def wait_for_copy(api: Api, connection_id: int, minutes: int = 20) -> None:
    """A copied source (MongoDB) has no tables until its first copy finishes."""
    for _ in range(minutes * 12):
        sync = api.get(f"/connections/{connection_id}").get("sync") or {}
        if sync.get("status") == "success":
            print("copied", sync.get("table_count"), "tables,", sync.get("row_count"), "rows")
            return
        if sync.get("status") in ("failed", "error"):
            raise ApiFailed(f"the copy failed: {sync}")
        time.sleep(5)
    raise ApiFailed("the copy did not finish in time")


def schemas_and_tables(api: Api, connection_id: int) -> dict[str, list[str]]:
    reply = api.get(f"/connections/{connection_id}/schemas")
    schemas = reply if isinstance(reply, list) else reply.get("schemas") or reply.get("items") or []
    out: dict[str, list[str]] = {}
    for schema in schemas:
        name = schema if isinstance(schema, str) else schema.get("name")
        tables = api.get(f"/connections/{connection_id}/tables", params={"schema": name})
        items = tables if isinstance(tables, list) else tables.get("tables") or tables.get("items") or []
        out[name] = [t if isinstance(t, str) else t.get("name") or t.get("table_name") for t in items]
    return out


# --- Documents -------------------------------------------------------------------------------------------------------

COLLECTION = "Quillstack playbooks"
COLLECTION_NOTE = "How Quillstack defines its revenue numbers, collects money and looks after customers."
PLAYBOOKS = ["revenue-metrics-definitions.md", "dunning-and-collections-policy.md", "customer-health-playbook.md"]


def documents() -> None:
    admin = as_(ADMIN)
    collections = admin.get("/documents/collections")
    collections = collections if isinstance(collections, list) else collections.get("items", [])
    row = by_name(collections, COLLECTION)
    if row is None:
        row = admin.post("/documents/collections", {"name": COLLECTION, "description": COLLECTION_NOTE})
        print("collection made", row.get("id"))
    have = admin.get(f"/documents/collections/{row['id']}/files")
    have = have if isinstance(have, list) else have.get("items") or have.get("files") or []
    names = {f.get("name") or f.get("file_name") for f in have}
    for file_name in PLAYBOOKS:
        if file_name in names:
            continue
        with open(DOCS / file_name, "rb") as fh:
            reply = admin.call(
                "POST", f"/documents/collections/{row['id']}/files", files=[("files", (file_name, fh, "text/markdown"))]
            )
        print("document uploaded", file_name, reply.get("rejected") if isinstance(reply, dict) else reply)


# --- Datasets --------------------------------------------------------------------------------------------------------

NEERAJ, AISHA, POOJA, VIVEK, ISHITA = "Neeraj Pawar", "Aisha Shaikh", "Pooja Agrawal", "Vivek Natarajan", "Ishita Sen"
Metric = tuple[str, str, str, str]  # key, label, formula, d3 format
# name -> (source, who made it, when (IST), description, SQL, metrics)
DATASETS: dict[str, tuple[str, str, str, str, str, list[Metric]]] = {
    "MRR by account and month": (
        BILLING,
        ADMIN,
        "2026-09-03 11:20",
        "Each paying account's MRR in each month since January 2025, with its plan, seats, territory, customer "
        "success manager and how many months it has been a customer. ARR is MRR times 12.",
        """SELECT m.month, m.account_id, a.account_name, m.plan, m.seats, m.mrr_usd, m.mrr_usd * 12 AS arr_usd,
       m.auto_reminders_v2, a.segment, a.industry, a.country, a.city, a.territory, a.acquisition_channel,
       a.csm_name, a.csm_email, a.territory_manager_email,
       CAST(DATE_TRUNC('month', a.signup_date) AS DATE) AS signup_month,
       CAST((EXTRACT(YEAR FROM m.month) - EXTRACT(YEAR FROM a.signup_date)) * 12
            + EXTRACT(MONTH FROM m.month) - EXTRACT(MONTH FROM a.signup_date) AS INTEGER) AS months_since_signup
FROM mrr_monthly m
JOIN accounts a ON a.account_id = m.account_id""",
        [
            ("mrr", "MRR", "SUM([mrr_usd])", "$,.0f"),
            ("arr", "ARR", "SUM([arr_usd])", "$,.0f"),
            ("paying_accounts", "Paying accounts", "DISTINCTCOUNT([account_id])", ",.0f"),
            ("arpa", "ARPA", "SUM([mrr_usd]) / NULLIF(DISTINCTCOUNT([account_id]), 0)", "$,.0f"),
            ("seats_total", "Seats", "SUM([seats])", ",.0f"),
        ],
    ),
    "Monthly SaaS summary": (
        BILLING,
        ADMIN,
        "2026-09-07 16:40",
        "One row per month: MRR, ARR, paying accounts and how MRR moved (new, expansion, reactivation, "
        "contraction, churn), with the accounts at the start of the month for churn rates. The numbers behind "
        "the SaaS metrics and Board meeting deck boards.",
        """WITH moves AS (
  SELECT month,
         SUM(CASE WHEN movement_type = 'New' THEN mrr_change ELSE 0 END) AS new_mrr,
         SUM(CASE WHEN movement_type = 'Expansion' THEN mrr_change ELSE 0 END) AS expansion_mrr,
         SUM(CASE WHEN movement_type = 'Reactivation' THEN mrr_change ELSE 0 END) AS reactivation_mrr,
         SUM(CASE WHEN movement_type = 'Contraction' THEN -mrr_change ELSE 0 END) AS contraction_mrr,
         SUM(CASE WHEN movement_type = 'Churn' THEN -mrr_change ELSE 0 END) AS churned_mrr,
         SUM(CASE WHEN movement_type = 'Churn' THEN 1 ELSE 0 END) AS churned_accounts,
         SUM(CASE WHEN movement_type = 'Churn' AND auto_reminders_v2 THEN 1 ELSE 0 END) AS churned_v2_accounts,
         SUM(CASE WHEN movement_type = 'New' THEN 1 ELSE 0 END) AS new_accounts
  FROM mrr_movements
  GROUP BY month
), book AS (
  SELECT month, SUM(mrr_usd) AS total_mrr, COUNT(*) AS account_count,
         SUM(CASE WHEN auto_reminders_v2 THEN 1 ELSE 0 END) AS v2_accounts
  FROM mrr_monthly
  GROUP BY month
)
SELECT b.month, b.total_mrr, b.total_mrr * 12 AS total_arr, b.account_count,
       LAG(b.account_count) OVER (ORDER BY b.month) AS accounts_at_start,
       LAG(b.v2_accounts) OVER (ORDER BY b.month) AS v2_accounts_at_start,
       m.new_mrr, m.expansion_mrr, m.reactivation_mrr, m.contraction_mrr, m.churned_mrr,
       m.new_mrr + m.expansion_mrr + m.reactivation_mrr - m.contraction_mrr - m.churned_mrr AS net_new_mrr_usd,
       m.churned_accounts, m.churned_v2_accounts, m.new_accounts
FROM book b
JOIN moves m ON m.month = b.month""",
        [
            ("mrr", "MRR", "SUM([total_mrr])", "$,.0f"),
            ("arr", "ARR", "SUM([total_arr])", "$,.0f"),
            ("paying_accounts", "Paying accounts", "SUM([account_count])", ",.0f"),
            ("arpa", "ARPA", "SUM([total_mrr]) / NULLIF(SUM([account_count]), 0)", "$,.0f"),
            ("net_new_mrr", "Net new MRR", "SUM([net_new_mrr_usd])", "$,.0f"),
            (
                "logo_churn_rate",
                "Logo churn rate",
                "SUM([churned_accounts]) * 1.0 / NULLIF(SUM([accounts_at_start]), 0)",
                ".2%",
            ),
            (
                "quick_ratio",
                "Quick ratio",
                "(SUM([new_mrr]) + SUM([expansion_mrr]) + SUM([reactivation_mrr])) "
                "/ NULLIF(SUM([contraction_mrr]) + SUM([churned_mrr]), 0)",
                ",.2f",
            ),
            (
                "churn_rate_with_v2",
                "Churn rate, using Auto-reminders 2.0",
                "SUM([churned_v2_accounts]) * 1.0 / NULLIF(SUM([v2_accounts_at_start]), 0)",
                ".2%",
            ),
            (
                "churn_rate_without_v2",
                "Churn rate, not using it",
                "(SUM([churned_accounts]) - SUM([churned_v2_accounts])) * 1.0 "
                "/ NULLIF(SUM([accounts_at_start]) - SUM([v2_accounts_at_start]), 0)",
                ".2%",
            ),
        ],
    ),
    "MRR movements": (
        BILLING,
        ADMIN,
        "2026-09-04 10:05",
        "Every change in an account's MRR against the month before: New, Expansion, Contraction, Churn or "
        "Reactivation, with the reason (seats, plan change, price change, why it cancelled).",
        """SELECT mv.movement_id, mv.month, mv.movement_type, mv.reason, mv.plan, mv.plan_before, mv.plan_after,
       mv.mrr_before, mv.mrr_after, mv.mrr_change, mv.auto_reminders_v2,
       CASE WHEN mv.auto_reminders_v2 THEN 'Using Auto-reminders 2.0' ELSE 'Not using it' END AS reminders_v2_status,
       a.account_name, a.territory, a.country, a.segment, a.csm_email, a.territory_manager_email
FROM mrr_movements mv
JOIN accounts a ON a.account_id = mv.account_id""",
        [
            ("net_new_mrr", "Net new MRR", "SUM([mrr_change])", "$,.0f"),
            ("new_mrr", "New MRR", "SUM(CASE WHEN [movement_type] = 'New' THEN [mrr_change] ELSE 0 END)", "$,.0f"),
            (
                "churned_mrr",
                "Churned MRR",
                "SUM(CASE WHEN [movement_type] = 'Churn' THEN -[mrr_change] ELSE 0 END)",
                "$,.0f",
            ),
            (
                "churned_accounts",
                "Accounts lost",
                "SUM(CASE WHEN [movement_type] = 'Churn' THEN 1 ELSE 0 END)",
                ",.0f",
            ),
            ("new_accounts", "New accounts", "SUM(CASE WHEN [movement_type] = 'New' THEN 1 ELSE 0 END)", ",.0f"),
            ("plan_moves", "Accounts", "COUNT(*)", ",.0f"),
        ],
    ),
    "Revenue retention": (
        BILLING,
        AISHA,
        "2026-09-18 15:10",
        "Net and gross revenue retention over 12 months, for each month of 2026: what the accounts that paid a "
        "year earlier pay now, by the plan they were on then and their territory.",
        """WITH months AS (SELECT DISTINCT month FROM mrr_monthly WHERE month >= DATE '2026-01-01')
SELECT mo.month, p.plan AS plan_a_year_ago, a.territory,
       SUM(p.mrr_usd) AS mrr_a_year_ago,
       SUM(COALESCE(c.mrr_usd, 0)) AS mrr_now,
       SUM(LEAST(COALESCE(c.mrr_usd, 0), p.mrr_usd)) AS mrr_now_capped,
       COUNT(*) AS accounts_a_year_ago,
       COUNT(c.account_id) AS accounts_still_paying
FROM months mo
JOIN mrr_monthly p ON p.month = CAST(mo.month - INTERVAL '12 months' AS DATE)
JOIN accounts a ON a.account_id = p.account_id
LEFT JOIN mrr_monthly c ON c.account_id = p.account_id AND c.month = mo.month
GROUP BY mo.month, p.plan, a.territory""",
        [
            ("nrr", "Net revenue retention", "SUM([mrr_now]) / NULLIF(SUM([mrr_a_year_ago]), 0)", ".1%"),
            ("grr", "Gross revenue retention", "SUM([mrr_now_capped]) / NULLIF(SUM([mrr_a_year_ago]), 0)", ".1%"),
            (
                "logo_retention",
                "Logo retention",
                "SUM([accounts_still_paying]) * 1.0 / NULLIF(SUM([accounts_a_year_ago]), 0)",
                ".1%",
            ),
        ],
    ),
    "Subscriptions": (
        BILLING,
        NEERAJ,
        "2026-09-08 12:30",
        "Every stretch of a plan an account was on: start, end, seats, MRR, and for a cancelled one, why it left.",
        """SELECT s.subscription_id, s.account_id, a.account_name, s.plan, s.seats, s.billing_cycle, s.start_date,
       s.end_date, s.status, s.churn_reason, s.mrr_usd, a.territory, a.country, a.segment, a.industry, a.csm_email,
       a.territory_manager_email, COALESCE(s.end_date, DATE '2026-12-25') - s.start_date AS days_on_plan
FROM subscriptions s
JOIN accounts a ON a.account_id = s.account_id""",
        [
            ("subscriptions", "Subscriptions", "COUNT(*)", ",.0f"),
            ("cancellations", "Cancellations", "SUM(CASE WHEN [status] = 'Cancelled' THEN 1 ELSE 0 END)", ",.0f"),
            ("avg_days_on_plan", "Average days on plan", "AVG([days_on_plan])", ",.0f days"),
        ],
    ),
    "Accounts": (
        BILLING,
        ADMIN,
        "2026-09-03 12:05",
        "Every business that pays or has paid for Quillstack: where it is, who owns it, how it pays, its plan, "
        "its MRR in December 2026 and its latest health score. Contact details are for sales and customer success.",
        """SELECT a.account_id, a.account_name, a.industry, a.segment, a.employees, a.country, a.city, a.latitude,
       a.longitude, a.territory, a.signup_date, a.acquisition_channel, a.account_owner, a.csm_name, a.csm_email,
       a.territory_manager_email, a.contact_name, a.contact_email, a.contact_phone, a.tax_id_masked,
       a.billing_cycle, a.payment_method, a.billing_currency, a.current_plan, a.current_seats, a.status,
       a.auto_reminders_v2_since, cur.mrr_usd AS current_mrr_usd, h.health_score, h.risk_band
FROM accounts a
LEFT JOIN mrr_monthly cur ON cur.account_id = a.account_id AND cur.month = DATE '2026-12-01'
LEFT JOIN account_health h ON h.account_id = a.account_id AND h.month = DATE '2026-12-01'""",
        [
            ("account_count", "Accounts", "COUNT(*)", ",.0f"),
            ("active_accounts", "Paying accounts", "SUM(CASE WHEN [status] = 'Active' THEN 1 ELSE 0 END)", ",.0f"),
            ("current_mrr", "MRR now", "SUM([current_mrr_usd])", "$,.0f"),
        ],
    ),
    "Invoices and collections": (
        BILLING,
        NEERAJ,
        "2026-09-09 11:15",
        "Every invoice Quillstack sent, how it was paid and how long it took. outstanding_usd is what is still "
        "owed; days_overdue counts from the due date to 25 December 2026.",
        """SELECT i.invoice_id, i.invoice_number, i.invoice_date, i.due_date, i.paid_date, i.billing_cycle, i.plan,
       i.amount_usd, i.tax_usd, i.total_usd, i.currency, i.total_local, i.payment_method, i.status, i.days_to_pay,
       CASE WHEN i.paid_date IS NULL THEN i.total_usd ELSE 0 END AS outstanding_usd,
       CASE WHEN i.paid_date IS NULL AND i.due_date < DATE '2026-12-25' THEN DATE '2026-12-25' - i.due_date
       END AS days_overdue,
       a.account_name, a.territory, a.country, a.csm_email, a.territory_manager_email
FROM invoices i
JOIN accounts a ON a.account_id = i.account_id""",
        [
            ("billings", "Billings", "SUM([amount_usd])", "$,.0f"),
            ("collected", "Collected", "SUM(CASE WHEN [status] = 'Paid' THEN [total_usd] ELSE 0 END)", "$,.0f"),
            ("outstanding", "Outstanding", "SUM([outstanding_usd])", "$,.0f"),
            ("avg_days_to_pay", "Days to collect", "AVG([days_to_pay])", ",.1f days"),
            ("invoice_count", "Invoices", "COUNT(*)", ",.0f"),
        ],
    ),
    "Payment attempts": (
        BILLING,
        NEERAJ,
        "2026-09-09 15:40",
        "Every attempt to collect an invoice, with the dunning stage and why a failed one failed. Automatic "
        "charges run at 06:00 IST and retry on days 3, 7 and 14.",
        """SELECT p.payment_id, p.attempted_at, CAST(p.attempted_at AS DATE) AS attempted_on, p.attempt_no, p.method,
       p.status, p.failure_reason, p.dunning_stage, p.amount_usd, i.invoice_number, i.plan, a.account_name,
       a.territory, a.country, a.csm_email
FROM payments p
JOIN invoices i ON i.invoice_id = p.invoice_id
JOIN accounts a ON a.account_id = p.account_id""",
        [
            ("attempts", "Payment attempts", "COUNT(*)", ",.0f"),
            ("failed_attempts", "Failed attempts", "SUM(CASE WHEN [status] = 'Failed' THEN 1 ELSE 0 END)", ",.0f"),
            ("failure_rate", "Failed payment rate", "AVG(CASE WHEN [status] = 'Failed' THEN 1.0 ELSE 0 END)", ".1%"),
            (
                "recovered_usd",
                "Recovered by retries",
                "SUM(CASE WHEN [status] = 'Succeeded' AND [attempt_no] > 1 THEN [amount_usd] ELSE 0 END)",
                "$,.0f",
            ),
        ],
    ),
    "Customer health": (
        BILLING,
        NEERAJ,
        "2026-09-24 14:20",
        "The monthly health score of each paying account from July 2026: usage, payments, support and adoption, "
        "the risk band, the account's MRR and its customer success manager.",
        """SELECT h.month, h.account_id, a.account_name, a.territory, a.segment, m.plan, m.mrr_usd, h.health_score,
       h.usage_score, h.payment_score, h.support_score, h.adoption_score, h.risk_band, a.csm_name, h.csm_email,
       a.account_owner, a.contact_name, a.contact_email, a.contact_phone
FROM account_health h
JOIN accounts a ON a.account_id = h.account_id
JOIN mrr_monthly m ON m.account_id = h.account_id AND m.month = h.month""",
        [
            ("avg_health", "Average health score", "AVG([health_score])", ",.0f"),
            (
                "at_risk_accounts",
                "Accounts at risk",
                "SUM(CASE WHEN [risk_band] = 'At risk' THEN 1 ELSE 0 END)",
                ",.0f",
            ),
            (
                "mrr_at_risk",
                "MRR at risk",
                "SUM(CASE WHEN [risk_band] = 'At risk' THEN [mrr_usd] ELSE 0 END)",
                "$,.0f",
            ),
            ("account_mrr", "MRR", "SUM([mrr_usd])", "$,.0f"),
            ("scored_accounts", "Accounts", "COUNT(*)", ",.0f"),
        ],
    ),
    "Sales pipeline": (
        CRM,
        AISHA,
        "2026-09-11 10:30",
        "Every opportunity since 2025: new business and expansion, stage, ARR, discount, owner and territory. "
        "weighted_arr_usd is ARR times the stage's probability; cycle_days runs from creation to close.",
        """SELECT o.opportunity_id, o.opportunity_name, o.company_name, o.type, o.created_date, o.close_date, o.stage,
       o.probability, o.forecast_category, o.plan, o.seats, o.amount_arr_usd,
       o.amount_arr_usd * o.probability AS weighted_arr_usd, o.discount_pct, o.owner_name, o.owner_email,
       o.territory, o.territory_manager_email, o.lead_source, o.contact_name, o.contact_email, o.contact_phone,
       o.won_reason, o.lost_reason, DATEDIFF(o.close_date, o.created_date) AS cycle_days,
       CASE WHEN o.stage IN ('Closed won', 'Closed lost') THEN 'Closed' ELSE 'Open' END AS deal_status
FROM opportunities o""",
        [
            (
                "open_pipeline",
                "Open pipeline",
                "SUM(CASE WHEN [deal_status] = 'Open' THEN [amount_arr_usd] ELSE 0 END)",
                "$,.0f",
            ),
            (
                "weighted_pipeline",
                "Weighted pipeline",
                "SUM(CASE WHEN [deal_status] = 'Open' THEN [weighted_arr_usd] ELSE 0 END)",
                "$,.0f",
            ),
            ("won_arr", "Won ARR", "SUM(CASE WHEN [stage] = 'Closed won' THEN [amount_arr_usd] ELSE 0 END)", "$,.0f"),
            (
                "win_rate",
                "Win rate",
                "SUM(CASE WHEN [stage] = 'Closed won' THEN 1.0 ELSE 0 END) "
                "/ NULLIF(SUM(CASE WHEN [deal_status] = 'Closed' THEN 1 ELSE 0 END), 0)",
                ".1%",
            ),
            ("deals", "Deals", "COUNT(*)", ",.0f"),
            ("avg_discount", "Average discount", "AVG([discount_pct])", ".1%"),
            ("avg_cycle_days", "Days to close", "AVG([cycle_days])", ",.0f days"),
        ],
    ),
    "Sales activities": (
        CRM,
        AISHA,
        "2026-09-12 12:10",
        "Calls, emails, demos, meetings and LinkedIn messages by sales reps and SDRs, with the deal they were for.",
        """SELECT a.activity_id, a.activity_at, CAST(a.activity_at AS DATE) AS activity_date, a.activity_type,
       a.rep_name, a.rep_email, a.territory, a.territory_manager_email, a.duration_minutes, a.outcome,
       a.opportunity_id, o.stage AS deal_stage, o.company_name, o.owner_email
FROM activities a
LEFT JOIN opportunities o ON o.opportunity_id = a.opportunity_id""",
        [
            ("activities", "Activities", "COUNT(*)", ",.0f"),
            ("demos", "Demos", "SUM(CASE WHEN [activity_type] = 'Demo' THEN 1 ELSE 0 END)", ",.0f"),
            ("talk_minutes", "Minutes", "SUM([duration_minutes])", ",.0f min"),
        ],
    ),
    "Leads": (
        CRM,
        AISHA,
        "2026-09-14 16:05",
        "Every lead since 2025, where it came from and how far it got: marketing-qualified (MQL), "
        "sales-qualified (SQL), an opportunity, a won deal.",
        """SELECT l.lead_id, l.created_at, CAST(l.created_at AS DATE) AS created_on, l.company_name, l.contact_name,
       l.contact_email, l.contact_phone, l.source, l.territory, l.territory_manager_email, l.country, l.segment,
       l.status, l.sdr_name, l.mql_date, l.sql_date, l.converted_date, l.opportunity_id,
       o.stage AS opportunity_stage, o.amount_arr_usd AS opportunity_arr_usd,
       CASE WHEN l.mql_date IS NOT NULL THEN 1 ELSE 0 END AS is_mql,
       CASE WHEN l.sql_date IS NOT NULL THEN 1 ELSE 0 END AS is_sql,
       CASE WHEN o.stage = 'Closed won' THEN 1 ELSE 0 END AS is_won
FROM leads l
LEFT JOIN opportunities o ON o.opportunity_id = l.opportunity_id""",
        [
            ("leads", "Leads", "COUNT(*)", ",.0f"),
            ("mqls", "MQLs", "SUM([is_mql])", ",.0f"),
            ("sqls", "SQLs", "SUM([is_sql])", ",.0f"),
            ("won_deals", "Won deals", "SUM([is_won])", ",.0f"),
            ("mql_to_sql", "MQL to SQL", "SUM([is_sql]) * 1.0 / NULLIF(SUM([is_mql]), 0)", ".1%"),
        ],
    ),
    "Quota attainment": (
        CRM,
        AISHA,
        "2026-09-21 11:40",
        "Each account executive's new-ARR quota for each quarter next to the ARR they won in it.",
        """SELECT q.quarter_start, q.fiscal_quarter, q.rep_name, q.rep_email, q.territory, q.territory_manager_email,
       q.quota_arr_usd, COALESCE(w.won_arr_usd, 0) AS won_arr_usd
FROM quotas q
LEFT JOIN (
  SELECT owner_email, MAKEDATE(YEAR(close_date), 1) + INTERVAL (QUARTER(close_date) - 1) QUARTER AS quarter_start,
         SUM(amount_arr_usd) AS won_arr_usd
  FROM opportunities
  WHERE stage = 'Closed won'
  GROUP BY owner_email, MAKEDATE(YEAR(close_date), 1) + INTERVAL (QUARTER(close_date) - 1) QUARTER
) w ON w.owner_email = q.rep_email AND w.quarter_start = q.quarter_start""",
        [
            ("quota", "Quota", "SUM([quota_arr_usd])", "$,.0f"),
            ("won", "Won ARR", "SUM([won_arr_usd])", "$,.0f"),
            ("attainment", "Attainment", "SUM([won_arr_usd]) / NULLIF(SUM([quota_arr_usd]), 0)", ".0%"),
        ],
    ),
    "Product usage by account": (
        PRODUCT,
        NEERAJ,
        "2026-09-05 17:15",
        "What each paying account did in Quillstack each month: users, logins, invoices, reminders (and whether "
        "it uses Auto-reminders 2.0), payment links and GST e-invoices.",
        """SELECT account_id, account_name, account_plan AS plan, account_territory AS territory,
       account_country AS country, account_csm_email AS csm_email, CAST(month AS DATE) AS month,
       CAST(signup_month AS DATE) AS signup_month, seats, active_users, logins, invoices_created, reminders_sent,
       whatsapp_reminders, payment_links_sent, einvoices_generated,
       CASE WHEN auto_reminders_v2 THEN 1 ELSE 0 END AS uses_reminders_v2
FROM "usage_monthly\"""",
        [
            ("invoices", "Invoices created", "SUM([invoices_created])", ",.0f"),
            ("reminders", "Reminders sent", "SUM([reminders_sent])", ",.0f"),
            ("seat_use", "Seats in use", "SUM([active_users]) * 1.0 / NULLIF(SUM([seats]), 0)", ".0%"),
            ("v2_share", "Accounts using Auto-reminders 2.0", "AVG([uses_reminders_v2])", ".0%"),
            ("accounts", "Accounts", "DISTINCTCOUNT([account_id])", ",.0f"),
        ],
    ),
    "Daily product activity": (
        PRODUCT,
        VIVEK,
        "2026-09-29 13:45",
        "Day by day, for each plan and territory: invoices created, reminders sent, logins, active accounts and "
        "payment sync errors.",
        """SELECT CAST(date AS DATE) AS activity_date, plan, territory, invoices_created, reminders_sent, logins,
       active_accounts, payment_sync_errors
FROM "usage_daily\"""",
        [
            ("invoices", "Invoices created", "SUM([invoices_created])", ",.0f"),
            ("reminders", "Reminders sent", "SUM([reminders_sent])", ",.0f"),
            ("sync_errors", "Payment sync errors", "SUM([payment_sync_errors])", ",.0f"),
        ],
    ),
    "Feature events": (
        PRODUCT,
        VIVEK,
        "2026-10-01 11:25",
        "A sample of feature use in the product: which feature, which account, who (role) and on which device.",
        """SELECT event_id, ts AS event_time, CAST(ts AS DATE) AS event_date, account_id, account_plan AS plan,
       account_territory AS territory, account_country AS country, feature, user_role,
       device_platform AS platform, device_app_version AS app_version
FROM "feature_events\"""",
        [
            ("events", "Events", "COUNT(*)", ",.0f"),
            ("accounts_using", "Accounts using it", "DISTINCTCOUNT([account_id])", ",.0f"),
        ],
    ),
    "Support tickets": (
        TICKETS,
        NEERAJ,
        "2026-09-16 10:50",
        "Every helpdesk ticket since 2025: channel, category, priority, how fast support replied and solved it, "
        "and the CSAT score (1 to 5) when the customer gave one.",
        """SELECT ticket_id, created_at, CAST(created_at AS DATE) AS created_on, account_id, account_name, plan,
       territory, country, channel, category, priority, status, agent_name, first_response_minutes,
       resolution_hours, solved_at, csat_score, CASE WHEN sla_breached THEN 1 ELSE 0 END AS sla_breached,
       CASE WHEN status IN ('Open', 'Pending') THEN 1 ELSE 0 END AS is_open
FROM "Helpdesk_tickets\"""",
        [
            ("tickets", "Tickets", "COUNT(*)", ",.0f"),
            ("open_tickets", "Open tickets", "SUM([is_open])", ",.0f"),
            ("avg_csat", "Average CSAT", "AVG([csat_score])", ",.2f"),
            ("avg_first_response", "Minutes to first reply", "AVG([first_response_minutes])", ",.0f min"),
            ("avg_resolution_hours", "Hours to solve", "AVG([resolution_hours])", ",.1f h"),
            ("sla_breach_rate", "Replies past the SLA", "AVG([sla_breached])", ".1%"),
        ],
    ),
    "NPS responses": (
        NPS,
        AISHA,
        "2026-09-23 15:30",
        "In-app NPS answers (0 to 10) since 2025, with the topic of the comment when there is one.",
        """SELECT response_id, CAST(submitted_at AS TIMESTAMP) AS submitted_at,
       CAST(submitted_at AS DATE) AS submitted_on,
       account_id, plan, segment, territory, country, respondent_role, score, category, topic, comment,
       CASE WHEN category = 'Promoter' THEN 1 ELSE 0 END AS is_promoter,
       CASE WHEN category = 'Detractor' THEN 1 ELSE 0 END AS is_detractor
FROM "NPS_survey_responses\"""",
        [
            ("responses", "Responses", "COUNT(*)", ",.0f"),
            ("nps", "NPS", "(SUM([is_promoter]) - SUM([is_detractor])) * 100.0 / NULLIF(COUNT(*), 0)", ",.0f"),
            ("avg_score", "Average score", "AVG([score])", ",.1f"),
        ],
    ),
    "FY27 budget vs actual": (
        PLAN,
        POOJA,
        "2026-10-06 12:20",
        "The FY27 plan (April 2026 to March 2027): each department's monthly budget by cost head, and the actual "
        "spend for the months closed so far.",
        """SELECT CAST(month AS DATE) AS month, department, cost_head, budget_usd, actual_usd,
       actual_usd - budget_usd AS variance_usd
FROM "FY27_plan_Budget\"""",
        [
            ("budget", "Budget", "SUM([budget_usd])", "$,.0f"),
            ("actual", "Actual", "SUM([actual_usd])", "$,.0f"),
            ("variance", "Over or under budget", "SUM([variance_usd])", "$,.0f"),
        ],
    ),
    "Campaign performance": (
        ATTRIBUTION,
        AISHA,
        "2026-10-08 16:10",
        "Each marketing campaign month by month: spend, impressions and clicks, the leads it touched, how many "
        "became MQLs and SQLs, and the ARR won from them (split across every campaign that touched the lead).",
        """WITH spend AS (
  SELECT campaign_id, CAST(DATE_TRUNC('month', CAST(spend_date AS DATE)) AS DATE) AS month,
         SUM(spend_usd) AS spend_usd, SUM(impressions) AS impressions, SUM(clicks) AS clicks
  FROM "campaign_spend"
  GROUP BY 1, 2
), results AS (
  SELECT campaign_id, CAST(DATE_TRUNC('month', CAST(touched_at AS TIMESTAMP)) AS DATE) AS month,
         COUNT(DISTINCT lead_id) AS leads,
         COUNT(DISTINCT CASE WHEN became_mql = 1 THEN lead_id END) AS mqls,
         COUNT(DISTINCT CASE WHEN became_sql = 1 THEN lead_id END) AS sqls,
         SUM(won_arr_usd) AS won_arr_usd
  FROM "touches"
  GROUP BY 1, 2
)
SELECT c.campaign_id, c.campaign_name, c.channel, c.territory, c.objective, s.month, s.spend_usd, s.impressions,
       s.clicks, COALESCE(r.leads, 0) AS leads, COALESCE(r.mqls, 0) AS mqls, COALESCE(r.sqls, 0) AS sqls,
       COALESCE(r.won_arr_usd, 0) AS won_arr_usd
FROM spend s
JOIN "campaigns" c ON c.campaign_id = s.campaign_id
LEFT JOIN results r ON r.campaign_id = s.campaign_id AND r.month = s.month""",
        [
            ("spend", "Spend", "SUM([spend_usd])", "$,.0f"),
            ("campaign_mqls", "MQLs", "SUM([mqls])", ",.0f"),
            ("cost_per_mql", "Cost per MQL", "SUM([spend_usd]) / NULLIF(SUM([mqls]), 0)", "$,.0f"),
            ("won_arr", "Won ARR", "SUM([won_arr_usd])", "$,.0f"),
            (
                "cac_payback_months",
                "CAC payback",
                "SUM([spend_usd]) / NULLIF(SUM([won_arr_usd]) / 12 * 0.8, 0)",
                ",.1f months",
            ),
        ],
    ),
}


def datasets() -> None:
    conns = {c["name"]: c for c in listed(as_(ADMIN), "/connections")}
    rows = listed(as_(ADMIN), "/datasets")
    for name, (conn, who, _when, description, sql, metrics) in DATASETS.items():
        api = as_(who)
        row = by_name(rows, name)
        if row is None:
            row = api.post(
                "/datasets",
                {
                    "name": name,
                    "description": description,
                    "connection_id": conns[conn]["id"],
                    "source_type": "sql",
                    "sql_text": sql,
                    "query_mode": "direct_query",
                },
            )
            print("dataset made", name, row.get("id"), "by", who)
        else:
            current = api.get(f"/datasets/{row['id']}")
            if (
                " ".join(str(current.get("sql_text")).split()) != " ".join(sql.split())
                or current.get("description") != description
            ):
                api.patch(
                    f"/datasets/{row['id']}", {"sql_text": sql, "description": description, "confirm_breaking": True}
                )
                print("dataset updated", name)
        have = {m.get("metric_name"): m for m in listed(api, f"/datasets/{row['id']}/metrics")}
        for key, label, formula, pattern in metrics:
            if key in have:
                old = have[key]
                if (old.get("format_pattern"), old.get("expression"), old.get("label")) != (pattern, formula, label):
                    api.patch(
                        f"/datasets/{row['id']}/metrics/{old['id']}",
                        {"format_pattern": pattern, "expression": formula, "label": label},
                    )
                continue
            api.post(
                f"/datasets/{row['id']}/metrics",
                {"metric_name": key, "label": label, "expression": formula, "format_pattern": pattern},
            )
        print("metrics ok", name, len(metrics))


# --- Column labels ---------------------------------------------------------------------------------------------------

# Most column names read well with the underscores taken out ("billing_cycle" is "Billing cycle"); these need more.
COLUMN_LABELS = {
    "mrr_usd": "MRR",
    "arr_usd": "ARR",
    "total_mrr": "MRR",
    "total_arr": "ARR",
    "account_count": "Paying accounts",
    "auto_reminders_v2": "Uses Auto-reminders 2.0",
    "uses_reminders_v2": "Uses Auto-reminders 2.0",
    "auto_reminders_v2_since": "Auto-reminders 2.0 since",
    "reminders_v2_status": "Auto-reminders 2.0",
    "csm_name": "Customer success manager",
    "csm_email": "CSM email",
    "territory_manager_email": "Territory manager email",
    "account_owner": "Account owner",
    "amount_arr_usd": "ARR",
    "weighted_arr_usd": "Weighted ARR",
    "discount_pct": "Discount",
    "deal_status": "Open or closed",
    "cycle_days": "Days to close",
    "is_mql": "MQL",
    "is_sql": "SQL",
    "is_won": "Won",
    "mql_date": "Became an MQL",
    "sql_date": "Became an SQL",
    "sdr_name": "SDR",
    "opportunity_arr_usd": "Opportunity ARR",
    "is_open": "Open",
    "csat_score": "CSAT",
    "sla_breached": "Reply past the SLA",
    "first_response_minutes": "Minutes to first reply",
    "resolution_hours": "Hours to solve",
    "is_promoter": "Promoter",
    "is_detractor": "Detractor",
    "won_arr_usd": "Won ARR",
    "quota_arr_usd": "Quota",
    "mqls": "MQLs",
    "sqls": "SQLs",
    "tax_id_masked": "Tax ID (masked)",
    "current_mrr_usd": "MRR now",
    "net_new_mrr_usd": "Net new MRR",
    "v2_accounts_at_start": "Auto-reminders 2.0 accounts at start",
    "churned_v2_accounts": "Accounts lost while using Auto-reminders 2.0",
    "mrr_now_capped": "MRR now, capped at a year ago",
    "plan_a_year_ago": "Plan a year ago",
    "platform": "Device",
    "app_version": "App version",
    "einvoices_generated": "GST e-invoices",
    "payment_sync_errors": "Payment sync errors",
}
WORDS = {
    "id": "ID",
    "mrr": "MRR",
    "arr": "ARR",
    "usd": "(USD)",
    "pct": "%",
    "avg": "Average",
    "csat": "CSAT",
    "nps": "NPS",
    "sla": "SLA",
    "csm": "CSM",
    "fy27": "FY27",
}


def column_label(name: str) -> str:
    if name in COLUMN_LABELS:
        return COLUMN_LABELS[name]
    words = [WORDS.get(word, word) for word in name.split("_")]
    if words and words[-1] == "(USD)" and len(words) > 1:
        words = words[:-1]  # every amount is in dollars; the format says so
    text = " ".join(words)
    return text[:1].upper() + text[1:]


def labels() -> None:
    for dataset in listed(as_(ADMIN), "/datasets"):
        if dataset["name"] not in DATASETS:
            continue
        api = as_(DATASETS[dataset["name"]][1])
        columns = api.get(f"/datasets/{dataset['id']}/columns")
        columns = columns if isinstance(columns, list) else columns.get("items", [])
        changed = 0
        for column in columns:
            label = column_label(column["column_name"])
            if column.get("label") != label:
                api.patch(f"/datasets/{dataset['id']}/columns/{column['id']}", {"label": label})
                changed += 1
        print("labels", dataset["name"], changed)


# --- Charts ----------------------------------------------------------------------------------------------------------


def by(column: str, grain: str) -> dict[str, Any]:
    """The x axis on a date column, rolled up to a grain (day, week, month, quarter, year)."""
    return {"x": column, "timeGrains": {column: grain}}


def m(*keys: str) -> dict[str, Any]:
    """Dataset metrics: each carries its own formula and format."""
    return {"y": list(keys)}


def between(column: str, start: str, end: str) -> dict[str, Any]:
    return {"filters": [{"column": column, "op": "date_range", "value": {"start": start, "end": end}}]}


def since(column: str, preset: str) -> dict[str, Any]:
    return {"filters": [{"column": column, "op": "date_range", "value": {"preset": preset}}]}


def where(column: str, *values: str) -> dict[str, Any]:
    return {"filters": [{"column": column, "op": "in", "value": list(values)}]}


def cfg(*parts: dict[str, Any]) -> dict[str, Any]:
    """Merge config parts; filters, grains and aggregations add up instead of replacing each other."""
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


DEC = between("month", "2026-12-01", "2026-12-31")  # the latest month
USD = {"yFormat": "currency", "currencyCode": "USD", "yDecimals": 0}  # for raw money columns and own formulas
MONEY_KEYS = ("yFormat", "currencyCode", "yDecimals")
SLOT_KEYS = ("x", "series", "y", "size")
TOP = lambda n: {"topN": n}  # noqa: E731
DESC = lambda c: {"sort": {"column": c, "dir": "desc"}}  # noqa: E731
ASC = lambda c: {"sort": {"column": c, "dir": "asc"}}  # noqa: E731
# The what-if formula: a price change and some extra lost accounts, both set by the board's sliders.
WHAT_IF = "* (1 + {{param.price_change}}) * (1 - {{param.extra_churn}})"

SANA, SUPPORT_CHARTS = ADMIN, NEERAJ
# chart name -> (who made it, type, dataset, description, config)
CHARTS: dict[str, tuple[str, str, str, str, dict[str, Any]]] = {
    # SaaS metrics (Sana)
    "ARR": (SANA, "big_number", "Monthly SaaS summary", "Annual recurring revenue this month against last month.",
            cfg(m("arr"), by("month", "month"))),
    "Paying accounts": (SANA, "big_number", "Monthly SaaS summary", "Businesses paying for Quillstack this month "
                        "against last month.", cfg(m("paying_accounts"), by("month", "month"))),
    "ARPA": (SANA, "big_number", "Monthly SaaS summary", "Average MRR per paying account this month. It stepped "
             "up with the April 2026 price change.", cfg(m("arpa"), by("month", "month"))),
    "ARR, month by month": (SANA, "line", "Monthly SaaS summary", "ARR at the end of each month since January "
                            "2025.", cfg(by("month", "month"), m("arr"), {"areaFill": True, "highlightMinMax": True})),
    "MRR by plan, month by month": (SANA, "stream", "MRR by account and month", "MRR from each plan: Scale and "
                                    "Enterprise keep growing while Starter shrinks.",
                                    cfg(by("month", "month"), {"series": "plan"}, m("mrr"))),
    "How MRR moved in 2026": (SANA, "waterfall", "Monthly SaaS summary", "Net new MRR each month of 2026 (new "
                              "plus expansion and reactivation, less contraction and churn), building to the year's "
                              "total. April carries the price change.",
                              cfg(by("month", "month"), m("net_new_mrr"), between("month", "2026-01-01",
                                                                                   "2026-12-31"))),
    "Logo churn rate, month by month": (SANA, "line", "Monthly SaaS summary", "Accounts lost each month as a "
                                        "share of the accounts at the start of it. The April-May 2026 bump "
                                        "followed the price change.",
                                        cfg(by("month", "month"), m("logo_churn_rate"), {"highlightMinMax": True},
                                            between("month", "2025-02-01", "2026-12-31"))),
    "Churn with and without Auto-reminders 2.0": (SANA, "line", "Monthly SaaS summary", "Monthly logo churn "
                                                  "for accounts using Auto-reminders 2.0 against those that are "
                                                  "not, since it launched in February 2026.",
                                                  cfg(by("month", "month"),
                                                      m("churn_rate_with_v2", "churn_rate_without_v2"),
                                                      between("month", "2026-03-01", "2026-12-31"))),
    "Revenue retention by plan": (SANA, "dot_plot", "Revenue retention", "Net and gross revenue retention over "
                                  "the last 12 months, by the plan accounts were on a year ago.",
                                  cfg({"x": "plan_a_year_ago"}, m("nrr", "grr"), DEC)),
    "Accounts still paying, by signup month": (SANA, "cohort", "MRR by account and month", "Of the accounts "
                                               "that signed up in a month, how many still pay each month after.",
                                               cfg({"x": "signup_month", "series": "months_since_signup",
                                                    "timeGrains": {"signup_month": "month"}}, m("paying_accounts"),
                                                   between("signup_month", "2025-01-01", "2026-12-31"))),
    "Paying accounts by territory and segment": (SANA, "marimekko", "MRR by account and month", "Column width is "
                                                 "each territory's share of paying accounts in December 2026; the "
                                                 "blocks inside are small business, mid-market and enterprise.",
                                                 cfg({"x": "territory", "series": "segment"}, m("paying_accounts"),
                                                     DEC)),
    "ARPA by plan, March against April 2026": (SANA, "slope", "MRR by account and month", "Average MRR per "
                                               "account on each plan the month before and the month after the "
                                               "April 2026 price change.",
                                               cfg(by("month", "month"), {"series": "plan"}, m("arpa"),
                                                   between("month", "2026-03-01", "2026-04-30"))),
    "What-if: ARR in December 2026": (SANA, "big_number", "Monthly SaaS summary", "December 2026 ARR with the "
                                      "price change and the extra accounts lost set by the sliders on the "
                                      "What-if tab.",
                                      cfg({"calculatedFields": [{"name": "arr_what_if",
                                                                 "formula": "SUM([total_arr]) " + WHAT_IF}],
                                           "y": ["arr_what_if"]}, DEC, USD)),
    "What-if: ARR by plan": (SANA, "bar", "MRR by account and month", "December 2026 ARR on each plan now, and "
                             "with the sliders' price change and extra accounts lost.",
                             cfg({"x": "plan", "calculatedFields": [{"name": "arr_what_if",
                                                                      "formula": "SUM([arr_usd]) " + WHAT_IF}],
                                  "y": ["arr", "arr_what_if"], "showDataLabels": True}, DEC, USD)),
    # Board meeting deck (Sana)
    "ARR by territory and plan": (SANA, "bar_3d", "MRR by account and month", "December 2026 ARR in each "
                                  "territory, by plan. South-East Asia opened in June 2025.",
                                  cfg({"x": "territory", "series": "plan"}, m("arr"), DEC)),
    # Sales (Aisha)
    "Open pipeline": (AISHA, "big_number", "Sales pipeline", "ARR on deals that are still open, from the CRM "
                      "every morning at 06:30. Discounts and late-stage deals are on the Deal desk tab.",
                      cfg(m("open_pipeline"))),
    "Weighted pipeline": (AISHA, "big_number", "Sales pipeline", "Open ARR times each deal's stage probability: "
                          "what the open deals are likely to bring in.", cfg(m("weighted_pipeline"))),
    "Win rate, 2026": (AISHA, "big_number", "Sales pipeline", "Deals won out of deals closed this year. March "
                       "closes our financial year, so expect the rush.",
                       cfg(m("win_rate"), between("close_date", "2026-01-01", "2026-12-31"))),
    "Won ARR by month": (AISHA, "bar", "Sales pipeline", "New and expansion ARR won each month. March closes "
                         "the financial year, and deals rush to sign before it ends.",
                         cfg(by("close_date", "month"), {"series": "type", "stackMode": "stacked"}, m("won_arr"),
                             where("stage", "Closed won"))),
    "Open pipeline by stage": (AISHA, "funnel", "Sales pipeline", "Open deals' ARR at each stage, from discovery "
                               "to negotiation.",
                               cfg({"x": "stage"}, m("open_pipeline"), where("deal_status", "Open"))),
    "Won ARR against quota, Oct-Dec 2026": (AISHA, "bullet", "Quota attainment", "Each account executive's won "
                                            "ARR against quota for the third quarter of FY27.",
                                            cfg({"x": "rep_name", "y": ["won", "quota"]},
                                                where("fiscal_quarter", "Q3 FY27"))),
    "Reps: deals, win rate and won ARR": (AISHA, "bubble", "Sales pipeline", "Each bubble is an account "
                                          "executive this year: deals across, win rate up, won ARR as size.",
                                          cfg({"scatterPointColumn": "owner_name", "x": "deals", "y": "win_rate",
                                               "size": "won_arr", "series": "territory"},
                                              between("close_date", "2026-01-01", "2026-12-31"))),
    "Sales activity by day": (AISHA, "calendar_heatmap", "Sales activities", "Calls, emails, demos and meetings "
                              "logged each day in 2026. Weekends and the Diwali week go quiet.",
                              cfg({"x": "activity_date"}, m("activities"),
                                  between("activity_date", "2026-01-01", "2026-12-31"))),
    "Late-stage deals": (AISHA, "table", "Sales pipeline", "Open deals at proposal or negotiation, biggest first, "
                         "with the discount on the table.",
                         cfg({"queryMode": "aggregate", "dimensions": ["opportunity_name", "owner_name", "territory",
                                                                       "stage", "plan"],
                              "y": ["open_pipeline", "avg_discount"]},
                             where("stage", "Proposal", "Negotiation"), DESC("open_pipeline"), TOP(25))),
    "Open pipeline by territory and stage": (AISHA, "pivot", "Sales pipeline", "Territories down the side, deal "
                                             "stages across: open ARR and the number of deals.",
                                             cfg({"pivotRows": ["territory"], "pivotColumns": ["stage"]},
                                                 m("open_pipeline", "deals"), where("deal_status", "Open"))),
    "Why deals are lost": (AISHA, "pie", "Sales pipeline", "The reasons on deals lost in 2026.",
                           cfg({"x": "lost_reason"}, m("deals"), where("stage", "Closed lost"),
                               between("close_date", "2026-01-01", "2026-12-31"))),
    # Customer health (Neeraj) and NPS (Aisha)
    "Accounts at risk": (NEERAJ, "big_number", "Customer health", "Paying accounts with a health score in the "
                         "at-risk band this month, against last month. Scores are worked out on the 1st of each "
                         "month from usage (45%), payments (20%), support (20%) and feature adoption (15%).",
                         cfg(m("at_risk_accounts"), by("month", "month"))),
    "Average health score": (NEERAJ, "big_number", "Customer health", "The average health score (0 to 100) of "
                             "paying accounts this month, against last month. 75 and up is Healthy, under 60 is "
                             "At risk.", cfg(m("avg_health"), by("month", "month"))),
    "MRR at risk": (NEERAJ, "big_number", "Customer health", "Monthly revenue from accounts in the at-risk band "
                    "this month, against last month.", cfg(m("mrr_at_risk"), by("month", "month"))),
    "Risk bands": (NEERAJ, "waffle", "Customer health", "Paying accounts in December 2026 by health band: each "
                   "square is one per cent of them.", cfg({"x": "risk_band"}, m("scored_accounts"), DEC)),
    "Accounts to call this week": (NEERAJ, "table", "Customer health", "At-risk and Watch accounts this month, "
                                   "biggest MRR first. Each CSM sees only their own accounts. What to do with "
                                   "each one is in the Customer health playbook (Documents).",
                                   cfg({"queryMode": "aggregate",
                                        "dimensions": ["account_name", "plan", "risk_band", "csm_name"],
                                        "y": ["avg_health", "account_mrr"]},
                                       DEC, where("risk_band", "At risk", "Watch"), DESC("account_mrr"), TOP(30))),
    "Accounts by CSM and risk band": (NEERAJ, "bar", "Customer health", "Each customer success manager's book in "
                                      "December 2026, by health band.",
                                      cfg({"x": "csm_name", "series": "risk_band", "horizontal": True,
                                           "stackMode": "stacked"}, m("scored_accounts"), DEC)),
    "Why customers cancel": (NEERAJ, "bar", "Subscriptions", "The reason given on every cancellation in 2026, "
                             "by plan.",
                             cfg({"x": "churn_reason", "series": "plan", "horizontal": True,
                                  "stackMode": "stacked"}, m("cancellations"), where("status", "Cancelled"),
                                 between("end_date", "2026-01-01", "2026-12-31"), DESC("cancellations"))),
    "Churned MRR by plan and reason": (NEERAJ, "circle_pack", "MRR movements", "MRR lost to cancellations in "
                                       "2026: plans, and the reasons inside them.",
                                       cfg({"x": "plan", "series": "reason"}, m("churned_mrr"),
                                           where("movement_type", "Churn"),
                                           between("month", "2026-01-01", "2026-12-31"))),
    "NPS, month by month": (AISHA, "line", "NPS responses", "Net promoter score from in-app answers each month. "
                            "It fell after the April 2026 price change and the August outage, then climbed to its "
                            "best as Auto-reminders 2.0 spread.",
                            cfg(by("submitted_on", "month"), m("nps"), {"highlightMinMax": True})),
    # Product (Vivek)
    "Accounts using Auto-reminders 2.0": (VIVEK, "line", "Product usage by account", "The share of paying "
                                          "accounts on each plan that use Auto-reminders 2.0, since it went live on "
                                          "10 February 2026.",
                                          cfg(by("month", "month"), {"series": "plan"}, m("v2_share"),
                                              between("month", "2026-02-01", "2026-12-31"))),
    "Most used features": (VIVEK, "bar", "Feature events", "Feature use in the last 90 days, by plan.",
                           cfg({"x": "feature", "series": "plan", "horizontal": True, "stackMode": "stacked"},
                               m("events"), since("event_date", "last_90_days"), DESC("events"))),
    "Payment sync errors per day": (VIVEK, "control", "Daily product activity", "Payment sync errors each day "
                                    "against their normal range, July to September 2026. The 19 August billing "
                                    "outage stands out.",
                                    cfg(by("activity_date", "day"), m("sync_errors"),
                                        between("activity_date", "2026-07-01", "2026-09-30"))),
    "Seats in use": (VIVEK, "gauge", "Product usage by account", "Seats that were active in December 2026, as a "
                     "share of the seats accounts pay for.", cfg(m("seat_use"), DEC)),
    # Support (Neeraj)
    "Open tickets": (SUPPORT_CHARTS, "big_number", "Support tickets", "Tickets open or waiting on the customer.",
                     cfg(m("open_tickets"))),
    "Average CSAT this month": (SUPPORT_CHARTS, "big_number", "Support tickets", "Average customer score (1 to "
                                "5) on tickets raised this month, against last month.",
                                cfg(m("avg_csat"), by("created_on", "month"))),
    "Replies past the SLA this month": (SUPPORT_CHARTS, "big_number", "Support tickets", "Share of tickets whose "
                                        "first reply came after the target, against last month. Targets: 30 "
                                        "minutes for urgent, 1 hour for high, 4 hours for normal, 8 for low.",
                                        cfg(m("sla_breach_rate"), by("created_on", "month"))),
    "Minutes to first reply this month": (SUPPORT_CHARTS, "big_number", "Support tickets", "Average minutes to "
                                          "the first reply on tickets raised this month, against last month.",
                                          cfg(m("avg_first_response"), by("created_on", "month"))),
    "Tickets per day, July to September 2026": (SUPPORT_CHARTS, "line", "Support tickets", "Tickets raised each "
                                                "day. The 19 August billing outage brought ten times the usual "
                                                "number.",
                                                cfg(by("created_on", "day"), m("tickets"), {"highlightMinMax": True},
                                                    between("created_on", "2026-07-01", "2026-09-30"))),
    "Tickets by category": (SUPPORT_CHARTS, "stream", "Support tickets", "What customers write in about, month "
                            "by month.", cfg(by("created_on", "month"), {"series": "category"}, m("tickets"))),
    "Agents, last 90 days": (SUPPORT_CHARTS, "table", "Support tickets", "Each agent's tickets, CSAT, minutes to "
                             "first reply and replies past the SLA in the last 90 days.",
                             cfg({"queryMode": "aggregate", "dimensions": ["agent_name"],
                                  "y": ["tickets", "avg_csat", "avg_first_response", "sla_breach_rate"]},
                                 since("created_on", "last_90_days"), DESC("tickets"))),
    # Marketing (Ishita)
    "Lead funnel, 2026": (ISHITA, "funnel", "Leads", "Leads this year, and how many became MQLs, SQLs and won "
                          "deals.", cfg(m("leads", "mqls", "sqls", "won_deals"),
                                        between("created_on", "2026-01-01", "2026-12-31"))),
    "Spend and won ARR by channel": (ISHITA, "bar", "Campaign performance", "Marketing spend in 2026 next to "
                                     "the ARR won from the leads each channel touched.",
                                     cfg({"x": "channel"}, m("spend", "won_arr"), DESC("spend"),
                                         between("month", "2026-01-01", "2026-12-31"))),
    "Leads by source, month by month": (ISHITA, "bar", "Leads", "New leads each month by where they came from. "
                                        "Diwali weeks are quiet every year.",
                                        cfg(by("created_on", "month"), {"series": "source", "stackMode": "stacked"},
                                            m("leads"), between("created_on", "2025-01-01", "2026-12-31"))),
    # Finance (Pooja)
    "Billings this month": (POOJA, "big_number", "Invoices and collections", "What Quillstack invoiced this "
                            "month, before tax, against last month.", cfg(m("billings"), by("invoice_date", "month"))),
    "Outstanding": (POOJA, "big_number", "Invoices and collections", "What customers still owe on open and "
                    "overdue invoices.", cfg(m("outstanding"), where("status", "Open", "Overdue"))),
    "Billed and collected": (POOJA, "line", "Invoices and collections", "Invoiced (before tax) and collected "
                             "(with tax) each month.", cfg(by("invoice_date", "month"), m("billings", "collected"))),
    "Failed payment rate, day by day": (POOJA, "line", "Payment attempts", "The share of payment attempts that "
                                        "failed each day, July to September 2026. Charges run at 06:00 IST "
                                        "and retry on days 3, 7 and 14. On 19 and 20 August the payment gateway "
                                        "timed out on card and UPI; those charges were run again by hand two days "
                                        "later.",
                                        cfg(by("attempted_on", "day"), m("failure_rate"), {"highlightMinMax": True},
                                            between("attempted_on", "2026-07-01", "2026-09-30"))),
    # Abhay's own copy for the billing alert: a rolling window, so the alert fires on new bad days only.
    "Failed payment rate, last 30 days": ("Abhay Gokhale", "line", "Payment attempts", "The share of payment "
                                          "attempts that failed each day in the last 30 days. A normal day is "
                                          "5-10%; the failed payments alert watches this chart.",
                                          cfg(by("attempted_on", "day"), m("failure_rate"), {"highlightMinMax": True},
                                              since("attempted_on", "last_30_days"))),
    "FY27 spend against budget": (POOJA, "waterfall", "FY27 budget vs actual", "How spending ran over or under "
                                  "budget each closed month of FY27, and the total so far.",
                                  cfg(by("month", "month"), m("variance"),
                                      between("month", "2026-04-01", "2026-11-30"))),
    "Over or under budget by cost head": (POOJA, "tornado", "FY27 budget vs actual", "Over budget to the right, "
                                          "under to the left, for FY27 so far.",
                                          cfg({"x": "cost_head"}, m("variance"),
                                              between("month", "2026-04-01", "2026-11-30"))),
}  # fmt: skip


# Charts an earlier build made that the ones above replaced: boards() deletes them once no board shows them.
RETIRED_CHARTS = ("NPS, quarter by quarter", "Health score spread by plan", "Cost per MQL by channel")


def charts() -> None:
    sets = {d["name"]: d for d in listed(as_(ADMIN), "/datasets")}
    metric_keys = {name: {key for key, *_ in spec[5]} for name, spec in DATASETS.items()}
    have = listed(as_(ADMIN), "/charts")
    made, failed = 0, []
    for name, (who, chart_type, dataset, description, config) in CHARTS.items():
        api = as_(who)
        values = config.get("y") or []
        # A chart that only shows dataset metrics takes their formats; money keys would turn a count into dollars.
        if values and all(v in metric_keys[dataset] for v in values):
            config = {k: v for k, v in config.items() if k not in MONEY_KEYS}
        saved = by_name(have, name)
        if saved:
            current = api.get(f"/charts/{saved['id']}")
            stored = current.get("config") or {}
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
            print("chart made", chart_type, "|", name, "| rows", rows, "| by", who)
            made += 1
        except ApiFailed as problem:
            failed.append(f"{name}: {str(problem)[:400]}")
    print("made", made, "of", len(CHARTS))
    for line in failed:
        print("FAILED", line)


# --- Boards ----------------------------------------------------------------------------------------------------------

# A tile: (tab key or None for the first tab, kind, what it shows, x, y, w, h). A chart tile names the chart, a
# text tile carries its markdown and a header tile its (title, subtitle).
Tile = tuple[str | None, str, Any, int, int, int, int]
C, T, H = "chart", "text", "header"
MRR_BOOK, PIPE = "MRR by account and month", "Sales pipeline"


def tiles(tab: str | None, *rows: tuple[str, Any, int, int, int, int]) -> list[Tile]:
    return [(tab, kind, ref, x, y, w, h) for kind, ref, x, y, w, h in rows]


# Board name -> who made it, its theme and description, tabs, tiles, filters (key, label, kind, dataset, column)
# and any other settings (what-if parameters, a cover, Story Deck slides).
BOARDS: dict[str, dict[str, Any]] = {
    "SaaS metrics": {
        "owner": ADMIN,
        "theme": "ledger-blue",
        "description": "ARR, accounts, ARPA, retention and churn, month by month, with a what-if tab for pricing.",
        "tabs": [("whatif", "What-if")],
        "tiles": [
            *tiles(
                None,
                (C, "ARR", 0, 0, 4, 4),
                (C, "Paying accounts", 4, 0, 4, 4),
                (C, "ARPA", 8, 0, 4, 4),
                (C, "ARR, month by month", 0, 4, 8, 9),
                (C, "Revenue retention by plan", 8, 4, 4, 9),
                (C, "MRR by plan, month by month", 0, 13, 6, 9),
                (C, "How MRR moved in 2026", 6, 13, 6, 9),
                (C, "Logo churn rate, month by month", 0, 22, 6, 8),
                (C, "Churn with and without Auto-reminders 2.0", 6, 22, 6, 8),
                (C, "Accounts still paying, by signup month", 0, 30, 12, 11),
                (C, "Paying accounts by territory and segment", 0, 41, 12, 9),
            ),
            *tiles(
                "whatif",
                (T, "**Try a price change.** Move the sliders above: the charts on this tab follow them.", 0, 0, 12, 2),
                (C, "What-if: ARR in December 2026", 0, 2, 4, 9),
                (C, "What-if: ARR by plan", 4, 2, 8, 9),
                (C, "ARPA by plan, March against April 2026", 0, 11, 12, 9),
            ),
        ],
        "filters": [
            ("terr", "Territory", "multi_value", MRR_BOOK, "territory"),
            ("plan", "Plan", "multi_value", MRR_BOOK, "plan"),
        ],
        "settings": {
            "parameters": [
                {
                    "key": "price_change",
                    "label": "Price change",
                    "control": "slider",
                    "type": "number",
                    "default": 0.05,
                    "min": -0.1,
                    "max": 0.25,
                    "step": 0.01,
                },
                {
                    "key": "extra_churn",
                    "label": "Extra accounts lost",
                    "control": "slider",
                    "type": "number",
                    "default": 0.02,
                    "min": 0,
                    "max": 0.15,
                    "step": 0.005,
                },
            ]
        },
    },
    "Sales pipeline and forecast": {
        "owner": AISHA,
        "theme": "skyline",
        "description": "Open pipeline, wins by month, quota attainment and the deal desk. Account executives see "
        "their own deals and sales managers their own territory.",
        "tabs": [("activity", "Activity"), ("deals", "Deal desk")],
        "tiles": [
            *tiles(
                None,
                (C, "Open pipeline", 0, 0, 4, 4),
                (C, "Weighted pipeline", 4, 0, 4, 4),
                (C, "Win rate, 2026", 8, 0, 4, 4),
                (C, "Won ARR by month", 0, 4, 8, 9),
                (C, "Open pipeline by stage", 8, 4, 4, 9),
                (C, "Won ARR against quota, Oct-Dec 2026", 0, 13, 6, 10),
                (C, "Reps: deals, win rate and won ARR", 6, 13, 6, 10),
            ),
            *tiles(
                "activity",
                (C, "Sales activity by day", 0, 0, 12, 8),
                (C, "Leads by source, month by month", 0, 8, 12, 9),
            ),
            *tiles(
                "deals",
                (C, "Late-stage deals", 0, 0, 12, 11),
                (C, "Open pipeline by territory and stage", 0, 11, 7, 9),
                (C, "Why deals are lost", 7, 11, 5, 9),
            ),
        ],
        "filters": [
            ("terr", "Territory", "multi_value", PIPE, "territory"),
            ("plan", "Plan", "multi_value", PIPE, "plan"),
        ],
    },
    "Customer health": {
        "owner": NEERAJ,
        "theme": "sage-garden",
        "description": "Health scores, accounts at risk, why customers cancel and what they tell us in NPS.",
        "tiles": tiles(
            None,
            (C, "Accounts at risk", 0, 0, 4, 4),
            (C, "Average health score", 4, 0, 4, 4),
            (C, "MRR at risk", 8, 0, 4, 4),
            (C, "Risk bands", 0, 4, 4, 9),
            (C, "Accounts by CSM and risk band", 4, 4, 8, 9),
            (C, "Accounts to call this week", 0, 13, 6, 9),
            (C, "NPS, month by month", 6, 13, 6, 9),
            (C, "Why customers cancel", 0, 22, 7, 10),
            (C, "Churned MRR by plan and reason", 7, 22, 5, 10),
            (C, "Churn with and without Auto-reminders 2.0", 0, 32, 12, 8),
        ),
        "filters": [
            ("terr", "Territory", "multi_value", "Customer health", "territory"),
            ("plan", "Plan", "multi_value", "Customer health", "plan"),
        ],
    },
    "Product usage and adoption": {
        "owner": VIVEK,
        "theme": "nordic-frost",
        "description": "How accounts use Quillstack: seats, features, Auto-reminders 2.0 and payment sync health.",
        "tiles": tiles(
            None,
            (
                T,
                "Usage comes from the product database's nightly copy, so today shows up tomorrow morning.",
                0,
                0,
                12,
                2,
            ),
            (C, "Seats in use", 0, 2, 4, 9),
            (C, "Accounts using Auto-reminders 2.0", 4, 2, 8, 9),
            (C, "Most used features", 0, 11, 7, 10),
            (C, "Churn with and without Auto-reminders 2.0", 7, 11, 5, 10),
            (C, "Payment sync errors per day", 0, 21, 12, 8),
        ),
        "filters": [
            ("plan", "Plan", "multi_value", "Product usage by account", "plan"),
            ("terr", "Territory", "multi_value", "Product usage by account", "territory"),
        ],
    },
    "Support desk": {
        "owner": NEERAJ,
        "theme": "o2f-operations",
        "description": "Open tickets, CSAT, daily volume and the team's numbers. Runs on the support TV in Pune.",
        "tiles": tiles(
            None,
            (C, "Open tickets", 0, 0, 3, 4),
            (C, "Average CSAT this month", 3, 0, 3, 4),
            (C, "Minutes to first reply this month", 6, 0, 3, 4),
            (C, "Replies past the SLA this month", 9, 0, 3, 4),
            (C, "Tickets per day, July to September 2026", 0, 4, 12, 8),
            (C, "Tickets by category", 0, 12, 7, 9),
            (C, "Agents, last 90 days", 7, 12, 5, 9),
        ),
        "filters": [
            ("prio", "Priority", "multi_value", "Support tickets", "priority"),
            ("chan", "Channel", "multi_value", "Support tickets", "channel"),
        ],
    },
    "Marketing funnel": {
        "owner": ISHITA,
        "theme": "lavender-studio",
        "description": "Leads, MQLs and SQLs, spend and won ARR by channel, and the ARR marketing brings in.",
        "tiles": tiles(
            None,
            (C, "Lead funnel, 2026", 0, 0, 4, 10),
            (C, "Spend and won ARR by channel", 4, 0, 8, 10),
            (C, "Leads by source, month by month", 0, 10, 12, 9),
            (
                T,
                "Won ARR is split evenly across every campaign that touched the lead before the deal was won.",
                0,
                19,
                12,
                2,
            ),
            (C, "Won ARR by month", 0, 21, 12, 8),
        ),
        "filters": [
            ("chan", "Channel", "multi_value", "Campaign performance", "channel"),
            ("terr", "Territory", "multi_value", "Leads", "territory"),
        ],
    },
    "Finance and billing": {
        "owner": POOJA,
        "theme": "mono-report",
        "description": "Billings, collections, what is owed, failed payments and the FY27 plan against actuals.",
        "tabs": [("fy27", "FY27 plan")],
        "tiles": [
            *tiles(
                None,
                (C, "Billings this month", 0, 0, 4, 4),
                (C, "Outstanding", 4, 0, 4, 4),
                (C, "ARR", 8, 0, 4, 4),
                (C, "Billed and collected", 0, 4, 12, 9),
                (C, "Failed payment rate, day by day", 0, 13, 7, 9),
                (C, "Failed payment rate, last 30 days", 7, 13, 5, 9),
            ),
            *tiles(
                "fy27",
                (T, "From the *FY27 plan* workbook. Actuals are filled in when a month closes.", 0, 0, 12, 2),
                (C, "FY27 spend against budget", 0, 2, 12, 9),
                (C, "Over or under budget by cost head", 0, 11, 12, 9),
            ),
        ],
        "filters": [
            ("terr", "Territory", "multi_value", "Invoices and collections", "territory"),
            ("dept", "Department", "multi_value", "FY27 budget vs actual", "department"),
        ],
    },
    "Board meeting deck": {
        "owner": ADMIN,
        "theme": "copper-briefing",
        "description": "The December 2026 board meeting: growth, retention, sales and customers, as a Story Deck.",
        "tabs": [("retention", "Retention"), ("sales", "Sales"), ("customers", "Customers")],
        "tiles": [
            *tiles(
                None,
                (H, ("Where Quillstack ended 2026", "ARR, accounts and ARPA, December 2026"), 0, 0, 12, 2),
                (C, "ARR", 0, 2, 4, 4),
                (C, "Paying accounts", 4, 2, 4, 4),
                (C, "ARPA", 8, 2, 4, 4),
                (C, "ARR, month by month", 0, 6, 7, 9),
                (C, "ARR by territory and plan", 7, 6, 5, 9),
            ),
            *tiles(
                "retention",
                (C, "Revenue retention by plan", 0, 0, 5, 9),
                (C, "Churn with and without Auto-reminders 2.0", 5, 0, 7, 9),
                (C, "How MRR moved in 2026", 0, 9, 12, 9),
            ),
            *tiles(
                "sales",
                (C, "Won ARR by month", 0, 0, 12, 9),
                (C, "Open pipeline", 0, 9, 4, 8),
                (C, "Lead funnel, 2026", 4, 9, 8, 8),
            ),
            *tiles(
                "customers",
                (C, "Tickets per day, July to September 2026", 0, 0, 12, 8),
                (C, "NPS, month by month", 0, 8, 12, 8),
            ),
        ],
        "filters": [("terr", "Territory", "multi_value", MRR_BOOK, "territory")],
        "settings": {
            "cover": {"enabled": True, "subtitle": "Board meeting, 18 December 2026", "show_agenda": True},
            "story": {
                "slides": [
                    {
                        "id": "growth",
                        "title": "ARR up 39% in 2026",
                        "tab": None,
                        "narrative": "ARR went from $6.93M in December 2025 to $9.67M in December 2026, and paying "
                        "accounts from 2,778 to 3,146. Scale and Enterprise did most of the work: Scale accounts "
                        "keep adding seats. Starter keeps shrinking, and we are fine with that.",
                    },
                    {
                        "id": "price",
                        "title": "The April price change paid off",
                        "tab": "retention",
                        "narrative": "ARPA moved from $217 in March to $233 in April. Churn went up for two months "
                        "(3.7% and 3.4% of accounts, mostly Starter, mostly 'price too high') and was back to "
                        "normal by June. Net revenue retention on Scale is 113%.",
                    },
                    {
                        "id": "reminders",
                        "title": "Auto-reminders 2.0 keeps customers",
                        "tab": "retention",
                        "narrative": "Since the February launch, accounts using Auto-reminders 2.0 cancel at about "
                        "half the rate of the rest, month after month. Just over half of paying accounts use it "
                        "now. Getting the rest onto it is the CS goal for Q4.",
                    },
                    {
                        "id": "sea",
                        "title": "South-East Asia passed $1M ARR",
                        "tab": None,
                        "filters": {"terr": ["SEA"]},
                        "narrative": "We opened Singapore in June 2025. Eighteen months later SEA has 302 paying "
                        "accounts and $1.06M ARR across six countries.",
                    },
                    {
                        "id": "sales",
                        "title": "Sales: the March rush, and Q4 so far",
                        "tab": "sales",
                        "narrative": "March 2026 brought $336k of new ARR from 100 deals, about twice a normal "
                        "month, as customers signed before the financial year closed. Open pipeline is $1.72M "
                        "across 335 deals; Diwali slowed November's top of the funnel as usual.",
                    },
                    {
                        "id": "outage",
                        "title": "The 19 August billing outage",
                        "tab": "customers",
                        "narrative": "Our payment gateway timed out for two days. Card and UPI charges failed, about "
                        "a thousand tickets came in, and CSAT for August fell to 3.0. NPS has since recovered to "
                        "its best level (24 in November). The post-mortem actions are done.",
                    },
                ]
            },
        },
    },
}


def boards() -> None:
    chart_ids = {c["name"]: c["id"] for c in listed(as_(ADMIN), "/charts")}
    sets = {d["name"]: d["id"] for d in listed(as_(ADMIN), "/datasets")}
    have = listed(as_(ADMIN), "/dashboards")
    for name, spec in BOARDS.items():
        api = as_(spec["owner"])
        row = by_name(have, name)
        if row is None:
            row = api.post(
                "/dashboards", {"name": name, "description": spec["description"], "settings": {"theme": spec["theme"]}}
            )
            print("board made", name, row.get("id"), "by", spec["owner"])
        doc = api.get(f"/dashboards/{row['id']}/document")
        items = []
        for i, (tab, kind, ref, x, y, w, h) in enumerate(spec["tiles"]):
            item: dict[str, Any] = {"item_key": f"t{i:02d}", "tab": tab, "kind": kind, "x": x, "y": y, "w": w, "h": h}
            if kind == C:
                item["chart_id"], item["config"] = chart_ids[ref], {}
            elif kind == T:  # a short note: no border, so it reads as a caption rather than a data card
                item["config"] = {"markdown": ref, "border": False}
            else:
                item["config"] = {"title": ref[0], "subtitle": ref[1], "size": "large"}
            items.append(item)
        filters = [
            {"key": key, "name": label, "kind": kind, "dataset_id": sets[dataset], "column": column, "targets": []}
            for key, label, kind, dataset, column in spec.get("filters", [])
        ]
        settings = {**(doc.get("settings") or {}), "theme": spec["theme"], **spec.get("settings", {})}
        settings.pop("lifecycle", None)
        body = {
            "base_version": doc["dashboard"]["version"],
            "name": name,
            "description": spec["description"],
            "settings": settings,
            "tabs": [{"key": key, "name": label} for key, label in spec.get("tabs", [])],
            "layout_items": items,
            "filters": filters,
            "publish": True,
        }
        try:
            api.put(f"/dashboards/{row['id']}/document", body)
            data = api.post(f"/dashboards/{row['id']}/data", {"force_refresh": True})
            out = data.get("tiles", []) if isinstance(data, dict) else []
            bad = [f"{t.get('key')}: {(t.get('error') or {}).get('message')}" for t in out if t.get("status") != "ok"]
            print("board saved", name, "| tiles", len(out), "| not ok", bad)
        except ApiFailed as problem:
            print("FAILED", name, str(problem)[:600])
    for name in RETIRED_CHARTS:
        old = by_name(listed(as_(ADMIN), "/charts"), name)
        if old:
            as_(ADMIN).delete(f"/charts/{old['id']}")
            print("chart deleted", name)


# --- Access rules ----------------------------------------------------------------------------------------------------

OWN_DEALS = "LOWER(owner_email) = LOWER(${user.email})"
OWN_REP = "LOWER(rep_email) = LOWER(${user.email})"
OWN_TERRITORY = "LOWER(territory_manager_email) = LOWER(${user.email})"
OWN_BOOK = "LOWER(csm_email) = LOWER(${user.email})"
# (rule name, description, dataset, roles, condition)
ROW_RULES = [
    ("Sales pipeline: own deals", "Account executives see the deals they own.", PIPE, ["Account Executive"],
     OWN_DEALS),
    ("Sales activities: own activities", "Account executives and SDRs see the calls, emails and demos they logged.",
     "Sales activities", ["Account Executive"], OWN_REP),
    ("Quota attainment: own quota", "Account executives see their own quota and attainment.", "Quota attainment",
     ["Account Executive"], OWN_REP),
    *[
        (f"{name}: own territory", "Sales managers see the territory they run.", name, ["Sales Manager"],
         OWN_TERRITORY)
        for name in (PIPE, "Sales activities", "Quota attainment", "Leads")
    ],
    *[
        (f"{name}: own book", "Customer success managers see the accounts in their own book.", name,
         ["Customer Success Manager"], OWN_BOOK)
        for name in (
            "Customer health", "Accounts", MRR_BOOK, "MRR movements", "Subscriptions", "Invoices and collections",
            "Payment attempts", "Product usage by account",
        )
    ],
]  # fmt: skip
NO_CONTACTS = ["Leadership", "Support", "Product", "Marketing"]
# (rule name, description, dataset, roles, hidden columns)
COLUMN_RULES = [
    *[
        (f"{name}: no customer contact details", "Customer email addresses and phone numbers stay with sales, "
         "customer success, finance and the data team.", name, NO_CONTACTS, ["contact_email", "contact_phone"])
        for name in ("Accounts", "Customer health", PIPE, "Leads")
    ],
    ("Sales pipeline: no discounts for account executives", "Discounts are agreed by sales managers on the deal "
     "desk, so account executives don't see what other deals got.", PIPE, ["Account Executive"], ["discount_pct"]),
]  # fmt: skip


def rules() -> None:
    api = as_(ADMIN)
    sets = {d["name"]: d["id"] for d in listed(api, "/datasets")}
    roles = {r["name"]: r["id"] for r in listed(api, "/roles")}
    existing = listed(api, "/security-policies")

    def save(body: dict[str, Any]) -> None:
        row = by_name(existing, body["name"])
        if row is None:
            api.post("/security-policies", body)
            print("access rule made", body["name"])
        else:
            api.patch(f"/security-policies/{row['id']}", body)
            print("access rule kept", body["name"])

    for name, description, dataset, role_names, condition in ROW_RULES:
        api.post("/security-policies/validate", {"dataset_id": sets[dataset], "condition": condition})
        save(
            {
                "name": name,
                "description": description,
                "policy_type": "rls",
                "dataset_id": sets[dataset],
                "status": "active",
                "applies_to_everyone": False,
                "targets": [{"type": "role", "id": roles[r]} for r in role_names],
                "condition": condition,
                "hidden_columns": [],
            }
        )
    for name, description, dataset, role_names, hidden in COLUMN_RULES:
        save(
            {
                "name": name,
                "description": description,
                "policy_type": "cls",
                "dataset_id": sets[dataset],
                "status": "active",
                "applies_to_everyone": False,
                "targets": [{"type": "role", "id": roles[r]} for r in role_names],
                "condition": None,
                "hidden_columns": hidden,
            }
        )


def _distinct(api: Api, dataset_id: int, column: str) -> tuple[set[Any], list[str]]:
    """The values of one column in a dataset's preview, and the columns the person can see."""
    preview = api.get(f"/datasets/{dataset_id}/preview")
    columns = [c.get("name") for c in preview.get("columns") or []]
    at = columns.index(column) if column in columns else None
    return {row[at] for row in preview.get("rows") or [] if at is not None}, columns


def prove() -> None:
    """Signs in as people under each rule and prints what they see next to what Sana (the admin) sees."""
    sets = {d["name"]: d["id"] for d in listed(as_(ADMIN), "/datasets")}
    checks = [
        ("Kunal Saxena", PIPE, "owner_email"),
        ("Kunal Saxena", "Quota attainment", "rep_email"),
        ("Priyanka Hegde", PIPE, "owner_email"),
        ("Rohan Deshmukh", PIPE, "territory"),
        ("Farhan Merchant", "Leads", "territory"),
        ("Tanuja Rao", "Customer health", "csm_email"),
        ("Mohit Chhabra", "Accounts", "csm_email"),
        ("Jaya Menon", "Accounts", "csm_email"),
    ]
    for who, dataset, column in checks:
        mine, columns = _distinct(as_(who), sets[dataset], column)
        everyone, all_columns = _distinct(as_(ADMIN), sets[dataset], column)
        hidden = sorted(set(all_columns) - set(columns))
        print(f"{who} | {dataset} | {column}: {sorted(map(str, mine))[:4]} (admin sees {len(everyone)} values)")
        print(f"    hidden from {who.split()[0]}: {hidden}")
    # The same board for the admin and an account executive: the open pipeline tile differs.
    board = by_name(listed(as_(ADMIN), "/dashboards"), "Sales pipeline and forecast")
    for who in (ADMIN, "Kunal Saxena", "Rohan Deshmukh"):
        data = as_(who).post(f"/dashboards/{board['id']}/data", {"tile_keys": ["t00"]})
        tile = (data.get("tiles") or [{}])[0]
        rows = (tile.get("data") or {}).get("rows") if isinstance(tile.get("data"), dict) else tile.get("rows")
        print(f"Open pipeline as {who}: {rows}")


# --- Team chat channels (made here so alerts can post to them; the chat step fills them) ----------------------------

# name -> (who made it, topic, private, members). #general already exists and everyone is in it.
LEADERS = ["Aditya Rangan", "Nandita Bhave", "Harshvardhan Kale"]
SALES_TEAM = [
    "Rohan Deshmukh",
    "Shalini Venkatesh",
    "Farhan Merchant",
    "Kunal Saxena",
    "Priyanka Hegde",
    "Varun Thakkar",
]
CHANNELS: dict[str, tuple[str, str, bool, list[str]]] = {
    "revops-data": (NEERAJ, "Sources, datasets, boards and access rules. Ask here before building a new dataset.",
                    False, [ADMIN, NEERAJ, AISHA, POOJA, "Abhay Gokhale", VIVEK]),
    "sales": ("Rohan Deshmukh", "Pipeline, forecast and deal desk for all four territories.", False,
              [*SALES_TEAM, "Harshvardhan Kale", AISHA, ADMIN]),
    "customer-success": (ADMIN, "Renewals, health scores and accounts at risk.", False,
                         ["Tanuja Rao", "Mohit Chhabra", "Jaya Menon", NEERAJ, VIVEK, ADMIN]),
    "support": ("Jaya Menon", "The support desk: queues, CSAT and anything customers are shouting about.", False,
                ["Jaya Menon", "Karthik Subramanian", "Tanuja Rao", "Mohit Chhabra", NEERAJ, VIVEK,
                 "Abhay Gokhale"]),
    "finance-billing": (POOJA, "Billing runs, collections, failed payments and month-end close.", False,
                        [POOJA, "Abhay Gokhale", "Nandita Bhave", ADMIN, NEERAJ, "Jaya Menon"]),
    "product-growth": (VIVEK, "Feature adoption, Auto-reminders 2.0 and the growth experiments.", False,
                       [VIVEK, ISHITA, "Aditya Rangan", NEERAJ, AISHA, "Tanuja Rao"]),
    "leadership": (ADMIN, "Founders and function heads. Board prep, pricing, hiring.", True,
                   [*LEADERS, ADMIN]),
    "churn-taskforce": (ADMIN, "Q4 project: get every Growth and Scale account onto Auto-reminders 2.0 and cut "
                        "churn below 1.5% a month.", False,
                        [ADMIN, "Tanuja Rao", "Mohit Chhabra", VIVEK, NEERAJ, AISHA, "Jaya Menon",
                         "Abhay Gokhale"]),
}  # fmt: skip


def user_ids() -> dict[str, int]:
    """Askboard user id of each person, by name."""
    by_email = {m["email"].lower(): m["id"] for m in listed(as_(ADMIN), "/members")}
    return {name: by_email[email_of(name)] for name in (ADMIN, *(n for n, *_ in TEAM)) if email_of(name) in by_email}


def ensure_channels() -> dict[str, int]:
    """Every channel above, made by its owner with its members. Returns name -> conversation id."""
    ids = user_ids()
    found = {c["name"]: c["id"] for c in as_(ADMIN).get("/chat/channels") or []}
    out: dict[str, int] = {}
    for name, (owner, topic, private, members) in CHANNELS.items():
        api = as_(owner)
        if private:  # a private channel is listed only to its members
            mine = api.get("/chat/conversations") or []
            row = next((c for c in mine if c.get("name") == name), None)
            channel_id = row["id"] if row else None
        else:
            channel_id = found.get(name)
        if channel_id is None:
            member_ids = [ids[p] for p in members if p in ids and p != owner]
            made = api.post(
                "/chat/channels", {"name": name, "topic": topic, "is_private": private, "member_ids": member_ids}
            )
            channel_id = made["id"]
            print("channel made", name, channel_id, "by", owner)
        out[name] = channel_id
    general = next((c for c in as_(ADMIN).get("/chat/channels") or [] if c["name"] == "general"), None)
    if general:
        out["general"] = general["id"]
    return out


# --- Alerts and digests ----------------------------------------------------------------------------------------------

ABHAY, JAYA, ROHAN, TANUJA = "Abhay Gokhale", "Jaya Menon", "Rohan Deshmukh", "Tanuja Rao"
# name -> who made it, and the rest of the alert. A chart_name / board_name / channel_name is looked up.
ALERTS: dict[str, dict[str, Any]] = {
    "Failed payments above 12% on a day": {
        "owner": ABHAY,
        "type": "alert",
        "description": "Tells billing when more than 12% of a day's payment attempts fail in the last 30 days "
        "(a normal day is 5-10%; the 19 August outage reached 65%).",
        "chart_name": "Failed payment rate, last 30 days",
        "condition": "failure_rate > 0.12",
        "channel": "email",
        "people": [ABHAY, POOJA, "Nandita Bhave"],
        "format": "image",
        "schedule_cron": "0 7 * * *",
    },
    "Open tickets above 60": {
        "owner": JAYA,
        "type": "alert",
        "description": "Posts in #support when the queue of open and pending tickets passes 60.",
        "chart_name": "Open tickets",
        "condition": "open_tickets > 60",
        "channel": "chat",
        "channel_name": "support",
        "format": "none",  # Team chat gets a summary, not an attachment
        "schedule_cron": "0 9,13,17 * * 1-6",
    },
    "Logo churn above 2.5% in a month": {
        "owner": ADMIN,
        "type": "alert",
        "description": "Warns leadership when the latest month's logo churn passes 2.5%, as it did after the April "
        "price change.",
        "chart_name": "Logo churn rate, month by month",
        "condition": "last(logo_churn_rate) > 0.025",
        "channel": "email",
        "people": [*LEADERS, ADMIN],
        "format": "image",
        "schedule_cron": "0 9 2 * *",
    },
    "India West open pipeline below $400k": {
        "owner": ROHAN,
        "type": "alert",
        "description": "Monday check that India West has enough open pipeline to make the quarter.",
        "chart_name": "Open pipeline",
        "condition": "open_pipeline < 400000",
        "channel": "email",
        "people": [ROHAN, "Kunal Saxena"],
        "format": "image",
        "schedule_cron": "30 8 * * 1",
    },
    "More than 15 of my accounts at risk": {
        "owner": TANUJA,
        "type": "alert",
        "description": "Tanuja's own book: a nudge when more than 15 accounts fall into the at-risk band.",
        "chart_name": "Accounts at risk",
        "condition": "last(at_risk_accounts) > 15",
        "channel": "email",
        "people": [TANUJA],
        "format": "image",
        "schedule_cron": "0 9 * * 1",
    },
    "Monday SaaS metrics": {
        "owner": ADMIN,
        "type": "report",
        "description": "The SaaS metrics board as a PDF for leadership, every Monday before the 10:00 review.",
        "board_name": "SaaS metrics",
        "channel": "email",
        "people": [*LEADERS, ADMIN],
        "format": "pdf",
        "schedule_cron": "30 8 * * 1",
    },
    "Weekly pipeline review": {
        "owner": AISHA,
        "type": "report",
        "description": "The pipeline board as a PDF for the Monday sales call.",
        "board_name": "Sales pipeline and forecast",
        "channel": "email",
        "people": ["Harshvardhan Kale", ROHAN, "Shalini Venkatesh", "Farhan Merchant"],
        "format": "pdf",
        "schedule_cron": "0 9 * * 1",
    },
    "Daily collections list": {
        "owner": POOJA,
        "type": "report",
        "description": "Billings, collections, what is overdue and failed payments as a PDF for Finance, every working "
        "morning at 10:00 (see the dunning and collections policy).",
        "board_name": "Finance and billing",
        "channel": "email",
        "people": [POOJA, ABHAY, "Nandita Bhave"],
        "format": "pdf",
        "schedule_cron": "0 10 * * 1-5",
    },
    "Support numbers for the morning huddle": {
        "owner": JAYA,
        "type": "report",
        "description": "Tickets by category, summed up in #support before the 10:00 huddle.",
        "chart_name": "Tickets by category",
        "channel": "chat",
        "channel_name": "support",
        "format": "none",
        "schedule_cron": "45 9 * * 1-6",
    },
}
SEND_NOW = [
    "Failed payments above 12% on a day",
    "Open tickets above 60",
    "Logo churn above 2.5% in a month",
    "India West open pipeline below $400k",
    "Monday SaaS metrics",
    "Support numbers for the morning huddle",
]
# Abhay's first two tries watched the July-September outage chart (8%, then 25%); the third watches the last 30 days.
RENAMED_ALERTS = {
    "Failed payments above 8% on a day": "Failed payments above 12% on a day",
    "Failed payments above 25% on a day": "Failed payments above 12% on a day",
    "Finance morning pack": "Daily collections list",
}


def alerts() -> None:
    charts_by_name = {c["name"]: c["id"] for c in listed(as_(ADMIN), "/charts")}
    boards_by_name = {b["name"]: b["id"] for b in listed(as_(ADMIN), "/dashboards")}
    channels = ensure_channels()
    existing = listed(as_(ADMIN), "/alerts")
    # An alert an earlier build named differently keeps its history under the new name.
    for old, new in RENAMED_ALERTS.items():
        row = by_name(existing, old)
        if row and not by_name(existing, new):
            as_(ALERTS[new]["owner"]).patch(f"/alerts/{row['id']}", {"name": new})
            row["name"], row["last_run_at"] = new, None  # checked again under the new condition
            print("alert renamed", old, "->", new)
    for name, spec in ALERTS.items():
        api = as_(spec["owner"])
        body: dict[str, Any] = {
            "name": name,
            "type": spec["type"],
            "description": spec["description"],
            "condition": {"expression": spec["condition"], "mode": "text", "rows": []} if "condition" in spec else {},
            "channel": spec["channel"],
            "recipients": [str(channels[spec["channel_name"]])]
            if spec["channel"] == "chat"
            else [email_of(p) for p in spec["people"]],
            "format": spec["format"],
            "schedule_cron": spec["schedule_cron"],
            "timezone": "Asia/Kolkata",
            "active": True,
        }
        if "chart_name" in spec:
            body["chart_id"] = charts_by_name[spec["chart_name"]]
        else:
            body["dashboard_id"] = boards_by_name[spec["board_name"]]
        row = by_name(existing, name)
        if row is None:
            row = api.post("/alerts", body)
            print("alert made", name, "by", spec["owner"])
        else:
            api.patch(f"/alerts/{row['id']}", body)
            print("alert kept", name)
        if name in SEND_NOW and not row.get("last_run_at"):
            started = api.post(f"/alerts/{row['id']}/send-now", {})
            print("    sent now, delivery", started.get("delivery_id"))


# --- Morning refreshes -----------------------------------------------------------------------------------------------

# The busiest datasets are copied into Askboard every morning, so boards open fast all day.
IMPORTED = {MRR_BOOK: ADMIN, PIPE: AISHA, "Invoices and collections": NEERAJ}
BOARD_REFRESH = {
    "SaaS metrics": "0 7 * * 1-5",
    "Sales pipeline and forecast": "45 6 * * 1-5",
    "Finance and billing": "0 7 * * 1-5",
    "Support desk": "0 8 * * 1-6",
}


def refresh() -> None:
    sets = {d["name"]: d for d in listed(as_(ADMIN), "/datasets")}
    for name, who in IMPORTED.items():
        api = as_(who)
        row = api.get(f"/datasets/{sets[name]['id']}")
        if row.get("query_mode") != "import":
            api.patch(
                f"/datasets/{row['id']}",
                {
                    "query_mode": "import",
                    "refresh_schedule": "daily",
                    "schedule": {"type": "daily", "time": "06:30", "timezone": "Asia/Kolkata"},
                },
            )
            # Switching to import starts the first copy on its own.
            print("dataset imported, refreshes daily at 06:30:", name)
        else:
            print("dataset already imported:", name)
    boards_by_name = {b["name"]: b for b in listed(as_(ADMIN), "/dashboards")}
    for name, cron in BOARD_REFRESH.items():
        owner = BOARDS[name]["owner"]
        as_(owner).put(
            f"/dashboards/{boards_by_name[name]['id']}/refresh-schedule",
            {"enabled": True, "cron": cron, "timezone": "Asia/Kolkata"},
        )
        print("board refresh schedule", name, cron)


# --- Automations -----------------------------------------------------------------------------------------------------

FAILED_PAYMENTS_SQL = """SELECT p.attempted_at, a.account_name, a.territory, a.csm_name, i.invoice_number, p.method,
       p.attempt_no, p.failure_reason, p.dunning_stage, p.amount_usd
FROM {table} p
JOIN invoices i ON i.invoice_id = p.invoice_id
JOIN accounts a ON a.account_id = p.account_id
WHERE p.status = 'Failed' AND p.attempted_at >= CURRENT_DATE - INTERVAL '7 days'"""
HEALTH_SQL = """SELECT h.account_id, a.account_name, a.territory, a.csm_name, a.csm_email, m.plan, m.mrr_usd,
       h.health_score, h.usage_score, h.payment_score, h.support_score, h.adoption_score, h.risk_band
FROM account_health h
JOIN accounts a ON a.account_id = h.account_id
JOIN mrr_monthly m ON m.account_id = h.account_id AND m.month = h.month
WHERE h.month = (SELECT MAX(month) FROM account_health)"""
HEALTH_PYTHON = '''import pandas as pd


def transform(input_df: pd.DataFrame) -> pd.DataFrame:
    """Accounts in the Watch or At risk band paying $100 a month or more, with the part of the health score
    the CSM should talk about first (the weakest of the four)."""
    df = input_df.copy()
    parts = ["usage_score", "payment_score", "support_score", "adoption_score"]
    df["weakest_part"] = df[parts].idxmin(axis=1).str.replace("_score", "", regex=False)
    watch = df[df["risk_band"].isin(["At risk", "Watch"]) & (df["mrr_usd"] >= 100)]
    return watch.sort_values(["risk_band", "mrr_usd"], ascending=[True, False])
'''
PIPELINE_SQL = """\
SELECT territory, stage, opportunity_id, amount_arr_usd, amount_arr_usd * probability AS weighted_arr_usd
FROM opportunities
WHERE stage NOT IN ('Closed won', 'Closed lost')"""


def _node(node_id: str, kind: str, x: int, catalog: dict[str, Any], **config: Any) -> dict[str, Any]:
    step = catalog[kind]
    return {
        "id": node_id,
        "type": kind,
        "name": config.pop("label", None) or step.get("name") or kind,
        "position": {"x": x, "y": 0},
        "config": {**(step.get("defaults") or {}), **config},
    }


def _chain(*ids: str) -> list[dict[str, str]]:
    return [{"id": f"e{i}", "source": a, "target": b} for i, (a, b) in enumerate(pairwise(ids))]


def _wait_for_run(api: Api, workflow_id: int, run_id: int, minutes: int = 5) -> dict[str, Any]:
    deadline = time.time() + minutes * 60
    while time.time() < deadline:
        run = api.get(f"/workflows/{workflow_id}/runs/{run_id}")
        if run.get("status") not in ("queued", "running", "pending"):
            return run
        time.sleep(4)
    return {"status": "still running"}


def automations() -> None:
    conns = {c["name"]: c["id"] for c in listed(as_(ADMIN), "/connections")}
    cat = as_(NEERAJ).get("/workflows/catalog")
    steps = cat if isinstance(cat, list) else cat.get("steps") or cat.get("items")
    catalog = {s.get("type") or s.get("key"): s for s in steps}
    billing, crm = conns[BILLING], conns[CRM]

    def payments_flow(table: str) -> list[dict[str, Any]]:
        return [
            _node("read", "database", 0, catalog, label="Failed payments, last 7 days", connection_id=billing,
                  schema="public", sql=FAILED_PAYMENTS_SQL.format(table=table), read_mode="full"),
            _node("order", "sort", 320, catalog, label="Biggest first",
                  keys=[{"column": "amount_usd", "direction": "desc"}]),
            _node("mail", "email", 640, catalog, label="Mail collections",
                  recipients=", ".join(email_of(p) for p in (ABHAY, POOJA)), trigger="success",
                  subject="Failed payments, last 7 days: {{status}}", attachment="csv"),
        ]  # fmt: skip

    flows = {
        "Failed payments to collections, every morning": (
            NEERAJ,
            "Lists every failed card, UPI and NACH charge of the last 7 days, biggest first, and mails it to "
            "billing and collections as a CSV.",
            payments_flow("payment_attempts"),  # the first version named the wrong table; fixed below
            _chain("read", "order", "mail"),
            "15 7 * * 1-6",
        ),
        "Accounts at risk for CSMs, every morning": (
            NEERAJ,
            "Reads this month's health scores, keeps Watch and At risk accounts paying $100 or more, adds the "
            "weakest part of the score in a Python step, and mails the list to the CSMs.",
            [
                _node(
                    "read",
                    "database",
                    0,
                    catalog,
                    label="This month's health scores",
                    connection_id=billing,
                    schema="public",
                    sql=HEALTH_SQL,
                    read_mode="full",
                ),
                _node(
                    "py",
                    "python",
                    320,
                    catalog,
                    label="Pick the accounts and the weakest part",
                    script=HEALTH_PYTHON,
                    timeout_seconds=120,
                ),
                _node(
                    "mail",
                    "email",
                    640,
                    catalog,
                    label="Mail the CSMs",
                    recipients=", ".join(email_of(p) for p in (TANUJA, "Mohit Chhabra", ADMIN)),
                    trigger="success",
                    subject="Accounts to call today: {{status}}",
                    attachment="csv",
                ),
            ],
            _chain("read", "py", "mail"),
            "45 6 * * 1-5",
        ),
        "Weekly pipeline snapshot": (
            AISHA,
            "Adds up open pipeline and weighted pipeline by territory and stage and mails it to the sales "
            "managers before the Monday call.",
            [
                _node(
                    "read",
                    "database",
                    0,
                    catalog,
                    label="Open deals",
                    connection_id=crm,
                    schema="quillstack_crm",
                    sql=PIPELINE_SQL,
                    read_mode="full",
                ),
                _node(
                    "rollup",
                    "aggregate",
                    320,
                    catalog,
                    label="By territory and stage",
                    group_by=["territory", "stage"],
                    metrics=[
                        {"fn": "count", "column": "opportunity_id", "as": "deals"},
                        {"fn": "sum", "column": "amount_arr_usd", "as": "open_arr_usd"},
                        {"fn": "sum", "column": "weighted_arr_usd", "as": "weighted_arr_usd"},
                    ],
                ),
                _node(
                    "order",
                    "sort",
                    640,
                    catalog,
                    label="Territory, then stage",
                    keys=[{"column": "territory", "direction": "asc"}, {"column": "stage", "direction": "asc"}],
                ),
                _node(
                    "mail",
                    "email",
                    960,
                    catalog,
                    label="Mail sales managers",
                    recipients=", ".join(
                        email_of(p) for p in ("Harshvardhan Kale", ROHAN, "Shalini Venkatesh", "Farhan Merchant")
                    ),
                    trigger="success",
                    subject="Pipeline snapshot: {{status}}",
                    attachment="csv",
                ),
            ],
            _chain("read", "rollup", "order", "mail"),
            "0 8 * * 1",
        ),
    }
    have = listed(as_(NEERAJ), "/workflows")
    for name, (owner, description, nodes, edges, cron) in flows.items():
        api = as_(owner)
        row = by_name(have, name)
        if row is not None:
            print("automation already made", name)
            continue
        row = api.post(
            "/workflows",
            {
                "name": name,
                "description": description,
                "nodes": nodes,
                "edges": edges,
                "max_retries": 0,
                "settings": {"default_node_retries": 0},
                "timezone": "Asia/Kolkata",
            },
        )
        api.post(f"/workflows/{row['id']}/publish", {})
        api.put(f"/workflows/{row['id']}/schedule", {"enabled": True, "schedule": cron, "timezone": "Asia/Kolkata"})
        started = api.post(f"/workflows/{row['id']}/run", {"dry_run": False})
        run = _wait_for_run(api, row["id"], started["run_id"])
        print("automation made", name, "| first run:", run.get("status"), (run.get("error") or "")[:160])
        if "payment_attempts" in str(nodes):
            # The table is `payments`; fix the step, publish again and run it again.
            current = api.get(f"/workflows/{row['id']}")
            fixed = payments_flow("payments")
            api.put(f"/workflows/{row['id']}", {"version": current["version"], "nodes": fixed, "edges": edges})
            api.post(f"/workflows/{row['id']}/publish", {})
            started = api.post(f"/workflows/{row['id']}/run", {"dry_run": False})
            run = _wait_for_run(api, row["id"], started["run_id"])
            print("    fixed the table name; second run:", run.get("status"), (run.get("error") or "")[:160])


# --- SQL editor: the Query library, Run history and verified answers -------------------------------------------------

PG, MY = (BILLING, "public"), (CRM, "quillstack_crm")
USAGE, TIX = (PRODUCT, "Product_usage"), (TICKETS, "Helpdesk_tickets")
FY27, ATTR = (PLAN, "FY27_plan"), (ATTRIBUTION, "Marketing_attribution")
# name -> (who saved it, (source, schema), SQL)
SAVED_QUERIES: dict[str, tuple[str, tuple[str, str], str]] = {
    "ARR by plan at each month end": (ADMIN, PG, """\
SELECT month, plan, COUNT(*) AS accounts, ROUND(SUM(mrr_usd) * 12) AS arr_usd
FROM mrr_monthly
WHERE month >= DATE '2026-01-01'
GROUP BY month, plan
ORDER BY month, plan"""),
    "Accounts that cancelled after the April price change": (ADMIN, PG, """\
SELECT a.account_name, a.territory, mv.plan, mv.month, mv.reason, mv.mrr_before
FROM mrr_movements mv
JOIN accounts a ON a.account_id = mv.account_id
WHERE mv.movement_type = 'Churn' AND mv.month IN (DATE '2026-04-01', DATE '2026-05-01')
ORDER BY mv.mrr_before DESC"""),
    "Failed payments by method, August 2026": (NEERAJ, PG, """SELECT CAST(attempted_at AS DATE) AS day, method,
       COUNT(*) FILTER (WHERE status = 'Failed') AS failed, COUNT(*) AS attempts
FROM payments
WHERE attempted_at >= DATE '2026-08-10' AND attempted_at < DATE '2026-08-31'
GROUP BY 1, 2
ORDER BY 1, 2"""),
    "Product usage copy: accounts per month": (NEERAJ, USAGE, """\
SELECT CAST(month AS DATE) AS month, COUNT(*) AS accounts, SUM(invoices_created) AS invoices
FROM "usage_monthly"
GROUP BY 1
ORDER BY 1"""),
    "Tickets on the outage days": (NEERAJ, TIX, """\
SELECT CAST(created_at AS DATE) AS day, category, COUNT(*) AS tickets, ROUND(AVG(csat_score), 2) AS csat
FROM "Helpdesk_tickets"
WHERE created_at >= TIMESTAMP '2026-08-17' AND created_at < TIMESTAMP '2026-08-24'
GROUP BY 1, 2
ORDER BY 1, tickets DESC"""),
    "Win rate by territory and quarter": (AISHA, MY, """\
SELECT territory, CONCAT(YEAR(close_date), '-Q', QUARTER(close_date)) AS quarter,
       SUM(stage = 'Closed won') AS won, COUNT(*) AS closed, ROUND(SUM(stage = 'Closed won') / COUNT(*), 3) AS win_rate
FROM opportunities
WHERE stage IN ('Closed won', 'Closed lost')
GROUP BY territory, quarter
ORDER BY quarter, territory"""),
    "Leads per week around Diwali": (AISHA, MY, """\
SELECT YEARWEEK(created_at, 1) AS year_week, MIN(DATE(created_at)) AS week_from, COUNT(*) AS leads
FROM leads
WHERE created_at BETWEEN '2026-10-01' AND '2026-11-30'
GROUP BY YEARWEEK(created_at, 1)
ORDER BY year_week"""),
    "Campaign spend by channel, 2026": (AISHA, ATTR, """\
SELECT c.channel, ROUND(SUM(s.spend_usd)) AS spend_usd, SUM(s.clicks) AS clicks
FROM "campaign_spend" s
JOIN "campaigns" c ON c.campaign_id = s.campaign_id
WHERE CAST(s.spend_date AS DATE) >= DATE '2026-01-01'
GROUP BY 1
ORDER BY 2 DESC"""),
    "Open and overdue invoices by territory": (POOJA, PG, """\
SELECT a.territory, i.status, COUNT(*) AS invoices, ROUND(SUM(i.total_usd)::numeric, 2) AS total_usd
FROM invoices i
JOIN accounts a ON a.account_id = i.account_id
WHERE i.status IN ('Open', 'Overdue')
GROUP BY 1, 2
ORDER BY 1, 2"""),
    "FY27 spend against budget by department": (POOJA, FY27, """\
SELECT department, SUM(budget_usd) AS budget_usd, SUM(actual_usd) AS actual_usd,
       SUM(actual_usd) - SUM(budget_usd) AS variance_usd
FROM "FY27_plan_Budget"
WHERE actual_usd IS NOT NULL
GROUP BY 1
ORDER BY variance_usd DESC"""),
    "Invoices unpaid 30 days after the due date": (ABHAY, PG, """\
SELECT i.invoice_number, a.account_name, a.territory, i.plan, i.due_date,
       DATE '2026-12-25' - i.due_date AS days_overdue, i.total_usd, i.status
FROM invoices i
JOIN accounts a ON a.account_id = i.account_id
WHERE i.paid_date IS NULL AND i.due_date < DATE '2026-11-25'
ORDER BY days_overdue DESC"""),
    "Charges recovered by retries, by month": (ABHAY, PG, """SELECT DATE_TRUNC('month', attempted_at)::date AS month,
       COUNT(*) FILTER (WHERE status = 'Succeeded' AND attempt_no > 1) AS recovered,
       ROUND((SUM(amount_usd) FILTER (WHERE status = 'Succeeded' AND attempt_no > 1))::numeric) AS recovered_usd
FROM payments
GROUP BY 1
ORDER BY 1"""),
    "Auto-reminders 2.0 adoption by plan": (VIVEK, USAGE, """SELECT CAST(month AS DATE) AS month, account_plan AS plan,
       ROUND(AVG(CASE WHEN auto_reminders_v2 THEN 1 ELSE 0 END), 3) AS share_on_v2
FROM "usage_monthly"
WHERE month >= TIMESTAMP '2026-02-01'
GROUP BY 1, 2
ORDER BY 1, 2"""),
    "Feature use, last 30 days": (VIVEK, USAGE, """\
SELECT feature, COUNT(*) AS events, COUNT(DISTINCT account_id) AS accounts
FROM "feature_events"
WHERE ts >= TIMESTAMP '2026-11-25'
GROUP BY 1
ORDER BY events DESC"""),
}  # fmt: skip
# Quick questions typed straight into the SQL editor: (who, (source, schema), SQL). The last few fail, as real
# typing does: a table that isn't there, a misspelt column, a Postgres function on MySQL, a typo in LIMIT.
AD_HOC: list[tuple[str, tuple[str, str], str]] = [
    (ADMIN, PG, "SELECT COUNT(*) AS paying FROM accounts WHERE status = 'Active'"),
    (ADMIN, PG, "SELECT plan_name, base_price_usd, base_price_from_apr_2026_usd, seat_price_usd, "
                "seat_price_from_apr_2026_usd FROM plans"),
    (ADMIN, PG, "SELECT territory, COUNT(*) AS accounts FROM accounts WHERE status = 'Active' "
                "GROUP BY 1 ORDER BY 2 DESC"),
    (ADMIN, PG, "SELECT reason, COUNT(*) FROM mrr_movements WHERE movement_type = 'Churn' "
                "AND month >= DATE '2026-04-01' GROUP BY 1 ORDER BY 2 DESC"),
    (ADMIN, USAGE, "SELECT COUNT(*) FROM \"usage_monthly\""),
    (NEERAJ, PG, "SELECT MAX(month) FROM account_health"),
    (NEERAJ, PG, "SELECT risk_band, COUNT(*) FROM account_health WHERE month = DATE '2026-12-01' GROUP BY 1"),
    (NEERAJ, USAGE, "SELECT * FROM \"feature_events\" LIMIT 50"),
    (NEERAJ, USAGE, "SELECT CAST(date AS DATE) AS day, SUM(payment_sync_errors) AS errors FROM \"usage_daily\" "
                    "WHERE date >= TIMESTAMP '2026-08-15' AND date < TIMESTAMP '2026-08-25' GROUP BY 1 ORDER BY 1"),
    (NEERAJ, TIX, "SELECT status, COUNT(*) FROM \"Helpdesk_tickets\" GROUP BY 1"),
    (NEERAJ, MY, "SELECT COUNT(*) FROM opportunities"),
    (NEERAJ, PG, "SELECT csm_name, COUNT(*) FROM accounts WHERE status = 'Active' GROUP BY 1 ORDER BY 2 DESC"),
    (AISHA, MY, "SELECT stage, COUNT(*), SUM(amount_arr_usd) FROM opportunities GROUP BY stage"),
    (AISHA, MY, "SELECT owner_name, COUNT(*) AS won, SUM(amount_arr_usd) AS arr FROM opportunities "
                "WHERE stage = 'Closed won' AND close_date >= '2026-10-01' GROUP BY owner_name ORDER BY arr DESC"),
    (AISHA, MY, "SELECT lost_reason, COUNT(*) FROM opportunities WHERE stage = 'Closed lost' "
                "AND close_date >= '2026-01-01' GROUP BY lost_reason ORDER BY 2 DESC"),
    (AISHA, MY, "SELECT source, COUNT(*) AS leads, SUM(mql_date IS NOT NULL) AS mqls FROM leads "
                "WHERE created_at >= '2026-01-01' GROUP BY source ORDER BY leads DESC"),
    (AISHA, PG, "SELECT COUNT(*) FROM mrr_movements WHERE movement_type = 'Expansion' AND month = DATE '2026-04-01'"),
    (AISHA, ATTR, "SELECT objective, COUNT(*) FROM \"campaigns\" GROUP BY 1"),
    (POOJA, PG, "SELECT DATE_TRUNC('month', invoice_date)::date AS month, ROUND(SUM(amount_usd)) AS billed "
                "FROM invoices WHERE invoice_date >= DATE '2026-04-01' GROUP BY 1 ORDER BY 1"),
    (POOJA, PG, "SELECT payment_method, ROUND(AVG(days_to_pay)::numeric, 1) AS days FROM invoices "
                "WHERE paid_date IS NOT NULL GROUP BY 1 ORDER BY 2"),
    (POOJA, FY27, "SELECT * FROM \"FY27_plan_Headcount\""),
    (POOJA, PG, "SELECT billing_currency, COUNT(*) FROM accounts GROUP BY 1"),
    (ABHAY, PG, "SELECT failure_reason, COUNT(*) FROM payments WHERE status = 'Failed' "
                "AND attempted_at >= DATE '2026-11-01' GROUP BY 1 ORDER BY 2 DESC"),
    (ABHAY, PG, "SELECT dunning_stage, COUNT(*) FROM payments WHERE attempted_at >= DATE '2026-12-01' GROUP BY 1"),
    (ABHAY, PG, "SELECT COUNT(*) FROM invoices WHERE status = 'Written off' AND invoice_date >= DATE '2026-01-01'"),
    (VIVEK, USAGE, "SELECT account_plan, ROUND(AVG(whatsapp_reminders), 1) FROM \"usage_monthly\" "
                   "WHERE month = TIMESTAMP '2026-12-01' GROUP BY 1"),
    (VIVEK, USAGE, "SELECT device_platform, COUNT(*) FROM \"feature_events\" GROUP BY 1"),
    (VIVEK, TIX, "SELECT category, COUNT(*) FROM \"Helpdesk_tickets\" WHERE created_at >= TIMESTAMP '2026-02-10' "
                 "AND category LIKE '%eminder%' GROUP BY 1"),
    (VIVEK, USAGE, "SELECT CAST(month AS DATE) AS month, SUM(reminders_sent) FROM \"usage_monthly\" "
                   "GROUP BY 1 ORDER BY 1"),
    # the ones that fail
    (NEERAJ, PG, "SELECT * FROM payment_attempts LIMIT 20"),
    (ADMIN, PG, "SELECT accout_name, current_plan FROM accounts LIMIT 5"),
    (AISHA, MY, "SELECT territory, SUM(amount) FROM opportunities GROUP BY territory"),
    (AISHA, MY, "SELECT DATE_TRUNC('month', created_at) AS month, COUNT(*) FROM leads GROUP BY 1"),
    (POOJA, FY27, "SELECT department, SUM(budget) FROM \"FY27_plan_Budget\" GROUP BY 1"),
    (VIVEK, USAGE, "SELECT plan, COUNT(*) FROM \"usage_monthly\" GROUP BY plan"),
    (ABHAY, PG, "SELECT invoice_number, total_usd FROM invoices WHERE status = 'Overdue' "
                "ORDER BY due_date DESC LIMT 20"),
]  # fmt: skip
# How often each saved query was run, and by whom besides its owner.
SAVED_RUNS = {
    "ARR by plan at each month end": [ADMIN, ADMIN, ADMIN, ADMIN, AISHA, POOJA],
    "Accounts that cancelled after the April price change": [ADMIN, ADMIN, AISHA],
    "Failed payments by method, August 2026": [NEERAJ, NEERAJ, ABHAY, ABHAY, ADMIN],
    "Product usage copy: accounts per month": [NEERAJ, NEERAJ, NEERAJ],
    "Tickets on the outage days": [NEERAJ, NEERAJ, VIVEK],
    "Win rate by territory and quarter": [AISHA, AISHA, AISHA, AISHA, ADMIN],
    "Leads per week around Diwali": [AISHA, AISHA],
    "Campaign spend by channel, 2026": [AISHA, AISHA, AISHA],
    "Open and overdue invoices by territory": [POOJA, POOJA, POOJA, ABHAY, ABHAY],
    "FY27 spend against budget by department": [POOJA, POOJA, POOJA, POOJA],
    "Invoices unpaid 30 days after the due date": [ABHAY, ABHAY, ABHAY, ABHAY, POOJA],
    "Charges recovered by retries, by month": [ABHAY, ABHAY, NEERAJ],
    "Auto-reminders 2.0 adoption by plan": [VIVEK, VIVEK, VIVEK, VIVEK, ADMIN],
    "Feature use, last 30 days": [VIVEK, VIVEK, VIVEK],
}
VERIFIED = [
    ("What was ARR at the end of November 2026?", AISHA, "Monthly SaaS summary",
     "SELECT total_arr FROM dataset WHERE month = DATE '2026-11-01'",
     "ARR is the month's MRR times 12, from paying accounts only."),
    ("How many paying accounts use Auto-reminders 2.0?", VIVEK, "Product usage by account",
     "SELECT SUM(uses_reminders_v2) AS accounts_on_v2, COUNT(*) AS paying_accounts FROM dataset "
     "WHERE month = DATE '2026-12-01'",
     "Counts December 2026; an account uses it once any reminder went out through Auto-reminders 2.0."),
    ("What is our win rate this year?", AISHA, "Sales pipeline",
     "SELECT SUM(CASE WHEN stage = 'Closed won' THEN 1 ELSE 0 END) * 1.0 / COUNT(*) AS win_rate FROM dataset "
     "WHERE deal_status = 'Closed' AND close_date >= DATE '2026-01-01'",
     "Won deals over all closed deals (won and lost) closed in 2026; open deals are left out."),
    ("How much do customers owe us that is overdue?", POOJA, "Invoices and collections",
     "SELECT SUM(outstanding_usd) AS overdue_usd, COUNT(*) AS invoices FROM dataset WHERE status = 'Overdue'",
     "Overdue means unpaid and past the due date as of 25 December 2026; written-off invoices are left out."),
    ("What was net revenue retention on Scale over the last 12 months?", AISHA, "Revenue retention",
     "SELECT SUM(mrr_now) / SUM(mrr_a_year_ago) AS nrr FROM dataset WHERE month = DATE '2026-12-01' "
     "AND plan_a_year_ago = 'Scale'",
     "Accounts on Scale in December 2025 and what they pay in December 2026, whatever plan they are on now."),
]  # fmt: skip


def _run_sql(api: Api, conns: dict[str, int], where: tuple[str, str], sql: str) -> str:
    """One run in the SQL editor, kept in Run history. Returns ok or the error."""
    source, schema = where
    try:
        api.post(
            "/sql/run",
            {
                "connection_id": conns[source],
                "sql": sql,
                "schema": schema,
                "inline": True,
                "record_history": True,
                "fetch_size": 500,
            },
        )
        return "ok"
    except ApiFailed as problem:
        return "failed: " + str(problem).split('"message":"')[-1][:90]


def sqlwork() -> None:
    conns = {c["name"]: c["id"] for c in listed(as_(ADMIN), "/connections")}
    # Run history only grows, so the runs happen once: Sana's misspelt column marks that they did.
    already = len(as_(ADMIN).get("/query-history", params={"search": "accout_name"}) or [])
    for name, (owner, where, sql) in SAVED_QUERIES.items():
        api = as_(owner)
        if by_name(listed(api, "/saved-queries"), name) is None:
            api.post(
                "/saved-queries",
                {"name": name, "connection_id": conns[where[0]], "schema_name": where[1], "sql_text": sql},
            )
            print("saved query made", name, "by", owner)
    if already:
        print("Run history already has", already, "runs; not running again")
    else:
        results: dict[str, int] = {}
        # Interleave saved-query runs and quick questions, so each person's history reads like a working day.
        runs = [
            (who, SAVED_QUERIES[name][1], SAVED_QUERIES[name][2])
            for name, people in SAVED_RUNS.items()
            for who in people
        ]
        mixed = [item for pair in zip(runs, AD_HOC + [None] * len(runs), strict=False) for item in pair if item]
        mixed += AD_HOC[len(runs) :]
        for who, where, sql in mixed:
            outcome = _run_sql(as_(who), conns, where, sql)
            results[outcome[:6]] = results.get(outcome[:6], 0) + 1
            if outcome != "ok":
                print("  ", who, "->", outcome)
        print("SQL runs:", results)
    sets = {d["name"]: d["id"] for d in listed(as_(ADMIN), "/datasets")}
    answers = listed(as_(ADMIN), "/verified-answers")
    for question, who, dataset, sql, note in VERIFIED:
        if by_name(answers, question, key="question") is not None:
            continue
        api = as_(who)
        sql = sql.replace("FROM dataset", f'FROM "{dataset}"')
        api.post("/verified-answers/run", {"sql": sql, "dataset_id": sets[dataset]})
        made = api.post(
            "/verified-answers",
            {"question": question, "sql": sql, "note": note, "dataset_id": sets[dataset], "is_verified": False},
        )
        as_(ADMIN).post(f"/verified-answers/{made['id']}/verify")  # Sana checks the number and verifies it
        print("verified answer", question, "by", who)


# --- Python editor ---------------------------------------------------------------------------------------------------

CHURN_SQL = """SELECT a.account_id, a.current_plan AS plan, a.billing_cycle, a.payment_method, a.territory,
       a.current_seats AS seats,
       CASE WHEN a.auto_reminders_v2_since IS NOT NULL THEN 1 ELSE 0 END AS uses_v2,
       CASE WHEN a.status = 'Churned' THEN 1 ELSE 0 END AS cancelled,
       COALESCE(f.failed_payments, 0) AS failed_payments,
       (DATE '2026-12-25' - a.signup_date) / 30 AS months_as_customer
FROM accounts a
LEFT JOIN (SELECT account_id, COUNT(*) AS failed_payments FROM payments WHERE status = 'Failed' GROUP BY 1) f
  ON f.account_id = a.account_id
WHERE a.signup_date < DATE '2026-06-01'"""
CHURN_CODE = """import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split

# What makes an account more or less likely to cancel? A plain logistic regression on what billing knows.
df = accounts.copy()
features = pd.get_dummies(
    df[["plan", "billing_cycle", "payment_method", "territory", "seats", "uses_v2", "failed_payments",
        "months_as_customer"]],
    columns=["plan", "billing_cycle", "payment_method", "territory"],
    drop_first=True,
    dtype=float,
)
x_train, x_test, y_train, y_test = train_test_split(
    features, df["cancelled"], test_size=0.25, random_state=7, stratify=df["cancelled"]
)
model = LogisticRegression(max_iter=5000).fit(x_train, y_train)
auc = roc_auc_score(y_test, model.predict_proba(x_test)[:, 1])
print(f"{len(df):,} accounts, {df['cancelled'].mean():.1%} cancelled. AUC on held-out accounts: {auc:.2f}")

weights = pd.DataFrame({"factor": features.columns, "weight": model.coef_[0].round(3)}).sort_values("weight")
lab.output("What raises (positive) or lowers (negative) the chance of cancelling", weights)
lab.output(
    "Share cancelled, by plan and Auto-reminders 2.0",
    df.pivot_table(index="plan", columns="uses_v2", values="cancelled", aggfunc="mean").round(3),
)
"""
ADOPTION_SQL = """SELECT account_id, account_plan AS plan, CAST(month AS DATE) AS month, seats, active_users, logins,
       reminders_sent, payment_links_sent, auto_reminders_v2
FROM "usage_monthly"
WHERE month >= TIMESTAMP '2025-10-01'"""
ADOPTION_CODE = """import pandas as pd
from scipy import stats

# Do accounts use Quillstack more once they switch on Auto-reminders 2.0? Compare each adopter's three months
# before its first Auto-reminders 2.0 month with the three months after.
df = usage.copy()
df["month"] = pd.to_datetime(df["month"])
df["logins_per_seat"] = df["logins"] / df["seats"].clip(lower=1)
first = df[df["auto_reminders_v2"]].groupby("account_id")["month"].min().rename("first_v2")
df = df.join(first, on="account_id", how="inner")
df["offset"] = (df["month"].dt.year - df["first_v2"].dt.year) * 12 + df["month"].dt.month - df["first_v2"].dt.month
measures = ["logins_per_seat", "payment_links_sent"]
before = df[df["offset"].between(-3, -1)].groupby(["account_id", "plan"])[measures].mean()
after = df[df["offset"].between(1, 3)].groupby(["account_id", "plan"])[measures].mean()
both = before.join(after, lsuffix="_before", rsuffix="_after", how="inner").reset_index()
test = stats.ttest_rel(both["logins_per_seat_after"], both["logins_per_seat_before"])
print(f"{len(both):,} adopters with three months either side. Logins per seat: p = {test.pvalue:.4f}")
summary = both.groupby("plan")[[c for c in both.columns if c.endswith(("_before", "_after"))]].mean().round(2)
summary["accounts"] = both.groupby("plan").size()
lab.output("Before and after Auto-reminders 2.0, by plan", summary)
"""
COLLECTIONS_SQL = """SELECT DATE_TRUNC('month', paid_date)::date AS month, SUM(total_usd) AS collected_usd
FROM invoices
WHERE paid_date IS NOT NULL AND paid_date < DATE '2026-12-01'
GROUP BY 1
ORDER BY 1"""
COLLECTIONS_CODE = """import matplotlib.pyplot as plt
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

# Cash collected each month to November 2026, and a Holt (trend) forecast for December to February.
series = collections.assign(month=pd.to_datetime(collections["month"])).set_index("month")["collected_usd"]
series.index.freq = "MS"
fit = ExponentialSmoothing(series, trend="add", initialization_method="estimated").fit()
forecast = fit.forecast(3).round(0)
print("Forecast:", ", ".join(f"{d:%b %Y} ${v:,.0f}" for d, v in forecast.items()))

fig, ax = plt.subplots(figsize=(9, 4))
ax.plot(series.index, series.values / 1000, label="Collected")
ax.plot(forecast.index, forecast.values / 1000, "--", label="Forecast")
ax.set_ylabel("$ thousand")
ax.legend()
ax.set_title("Cash collected per month")
lab.output("Collected and forecast", fig)
lab.output("Forecast, next three months", forecast.rename("collected_usd").to_frame())
"""
# name -> (who wrote it, description, input alias, (source, schema), SQL, code)
SCRIPTS = {
    "What makes an account cancel": (AISHA, "Logistic regression on billing data: which plans, payment methods "
                                     "and habits go with cancelling, and how much Auto-reminders 2.0 helps.",
                                     "accounts", PG, CHURN_SQL, CHURN_CODE),
    "Auto-reminders 2.0: before and after": (VIVEK, "Each adopter's logins per seat and payment links in the three "
                                             "months before and after switching it on, with a paired t-test.",
                                             "usage", USAGE, ADOPTION_SQL, ADOPTION_CODE),
    "Collections forecast": (NEERAJ, "Cash collected per month and a Holt forecast for the next three months, for "
                             "the finance team's cash plan.", "collections", PG, COLLECTIONS_SQL, COLLECTIONS_CODE),
}  # fmt: skip


def python() -> None:
    conns = {c["name"]: c["id"] for c in listed(as_(ADMIN), "/connections")}
    for name, (who, description, alias, (source, schema), sql, code) in SCRIPTS.items():
        api = as_(who)
        envs = api.get("/python-lab/environments")
        envs = envs if isinstance(envs, list) else envs.get("items", [])
        env_id = envs[0]["id"] if envs else None
        inputs = [
            {"alias": alias, "type": "sql", "connection_id": conns[source], "schema": schema, "sql": sql,
             "row_limit": 100000}
        ]  # fmt: skip
        script = by_name(listed(api, "/python-lab/scripts"), name)
        if script is None:
            script = api.post(
                "/python-lab/scripts",
                {"name": name, "description": description, "code": code, "environment_id": env_id, "inputs": inputs},
            )
            print("script saved", name, "by", who)
        jobs = api.get("/python-lab/jobs", params={"script_id": script["id"]})
        jobs = jobs if isinstance(jobs, list) else jobs.get("items", [])
        if any(j.get("status") == "succeeded" and j.get("script_id") == script["id"] for j in jobs):
            print("already ran", name)
            continue
        job = api.post(
            "/python-lab/run",
            {"code": code, "environment_id": env_id, "inputs": inputs, "script_id": script["id"], "script_name": name},
        )
        deadline = time.time() + 300
        state: dict[str, Any] = {}
        while time.time() < deadline:
            state = api.get(f"/python-lab/jobs/{job['job_id']}")
            if state.get("status") in ("succeeded", "failed", "cancelled"):
                break
            time.sleep(4)
        print("ran", name, "->", state.get("status"), str(state.get("error") or "")[:300])
        if state.get("status") != "succeeded":
            logs = api.get(f"/python-lab/jobs/{job['job_id']}/logs")
            print("    logs:", str(logs)[-800:])


# --- Data glossary ---------------------------------------------------------------------------------------------------

Col = tuple[str, str, str]  # name, label, description
# source -> (who writes it, schema, {table: (description, [columns])})
GLOSSARY: dict[str, tuple[str, str, dict[str, tuple[str, list[Col]]]]] = {
    BILLING: (NEERAJ, "public", {
        "accounts": (
            "Every business that pays or has paid for Quillstack (an account). Territory is India North, India "
            "South, India West or SEA (South-East Asia, opened June 2025). Status is Active or Churned. Each "
            "account has a customer success manager (CSM); Starter accounts share the scaled CS pool.",
            [("territory", "Territory", "India North, India South, India West or SEA."),
             ("csm_email", "CSM email", "The customer success manager who owns the account; drives the CSM "
              "access rule."),
             ("auto_reminders_v2_since", "Auto-reminders 2.0 since", "First day the account sent a reminder through "
              "Auto-reminders 2.0 (launched 10 February 2026). Empty when it never has."),
             ("tax_id_masked", "Tax ID", "GSTIN or the local tax number, masked: only the last characters show."),
             ("payment_method", "Payment method", "Card, UPI AutoPay, NACH mandate (Indian bank debit) or bank "
              "transfer.")],
        ),
        "mrr_monthly": (
            "One row per paying account per month. MRR (monthly recurring revenue) is what the account pays per "
            "month for its plan and seats, before tax; annual plans count one twelfth. ARR = MRR x 12. ARPA "
            "(average revenue per account) = MRR / paying accounts. Prices went up on 1 April 2026; annual plans "
            "move at renewal.",
            [("mrr_usd", "MRR", "Monthly recurring revenue in US dollars, before tax."),
             ("auto_reminders_v2", "Uses Auto-reminders 2.0", "True from the month the account started using it.")],
        ),
        "mrr_movements": (
            "How each account's MRR changed against the month before. New: first paying month. Expansion: more "
            "seats, a bigger plan or a price rise. Contraction: fewer seats or a smaller plan. Churn: the account "
            "cancelled (logo churn = accounts lost / accounts at the start of the month). Reactivation: came back "
            "after cancelling. Net new MRR adds them all up; quick ratio = (new + expansion + reactivation) / "
            "(contraction + churn).",
            [("movement_type", "Movement", "New, Expansion, Contraction, Churn or Reactivation."),
             ("reason", "Reason", "Seats added, plan upgrade, price change, or the reason given on cancelling.")],
        ),
        "invoices": (
            "One invoice per billing period. Indian invoices carry 18% GST; SEA invoices carry the local tax. "
            "Amounts are in US dollars; total_local is the invoice in the customer's own currency.",
            [("amount_usd", "Amount", "Before tax."),
             ("total_usd", "Total", "With tax."),
             ("days_to_pay", "Days to pay", "From invoice date to paid date; empty while unpaid."),
             ("status", "Status", "Paid, Open (not yet due), Overdue (past due, unpaid) or Written off.")],
        ),
        "payments": (
            "Every attempt to collect an invoice. Automatic charges (card, UPI AutoPay, NACH) run at 06:00 IST and "
            "retry on days 3, 7 and 14 (dunning). On 19 and 20 August 2026 the payment gateway timed out; card and "
            "UPI charges failed and were re-run by hand two days later.",
            [("attempt_no", "Attempt", "1 for the first try, then 2, 3, 4 for the retries."),
             ("dunning_stage", "Dunning stage", "Where the invoice is in the reminder and retry sequence."),
             ("failure_reason", "Failure reason", "Why the bank or gateway declined the charge.")],
        ),
        "account_health": (
            "Monthly health score (0 to 100) of each paying account from July 2026: usage 45%, payments 20%, "
            "support 20% and adoption 15%. Risk band: Healthy (75+), Watch (60 to 74), At risk (below 60).",
            [("health_score", "Health score", "0 to 100; the weighted mix of the four parts."),
             ("risk_band", "Risk band", "Healthy, Watch or At risk.")],
        ),
        "plans": (
            "The four plans: Starter, Growth, Scale and Enterprise, with list prices before and after the April "
            "2026 price change.",
            [("base_price_usd", "Base price", "Monthly platform fee before April 2026."),
             ("seat_price_usd", "Seat price", "Monthly price per user seat before April 2026.")],
        ),
    }),
    CRM: (AISHA, "quillstack_crm", {
        "opportunities": (
            "Every sales deal since January 2025: new business and expansion. Stages: Discovery, Demo, Proposal, "
            "Negotiation, then Closed won or Closed lost. ARR is the yearly value of the deal. Win rate = won / "
            "(won + lost). The financial year starts in April, so March closes the year and Q3 FY27 is October "
            "to December 2026.",
            [("amount_arr_usd", "ARR", "Yearly value of the deal in US dollars."),
             ("probability", "Probability", "The stage's chance of closing, used for weighted pipeline."),
             ("discount_pct", "Discount", "Agreed on the deal desk; hidden from account executives."),
             ("owner_email", "Owner email", "The account executive (AE) who owns the deal; drives the own-deals "
              "rule.")],
        ),
        "leads": (
            "Every inbound and outbound lead. MQL (marketing-qualified lead) passed marketing's score; SQL "
            "(sales-qualified lead) was accepted by an SDR (sales development rep) after a call. Lead volume drops "
            "in the Diwali weeks every year.",
            [("mql_date", "Became an MQL", "Date marketing qualified it."),
             ("sql_date", "Became an SQL", "Date an SDR accepted it."),
             ("source", "Source", "Website trial, Google search, CA partner referral, LinkedIn Ads, and so on.")],
        ),
        "activities": (
            "Calls, emails, demos, meetings and LinkedIn messages logged by AEs and SDRs.",
            [("rep_email", "Rep email", "Who logged it; drives the own-activities rule.")],
        ),
        "quotas": (
            "Each account executive's new-ARR quota per fiscal quarter (Q1 FY27 = April to June 2026).",
            [("quota_arr_usd", "Quota", "New ARR the AE should win in the quarter.")],
        ),
    }),
    PRODUCT: (NEERAJ, "Product_usage", {
        "usage_monthly": (
            "Nightly copy of the product database: one row per paying account per month with users, logins, "
            "invoices created, reminders sent (email, SMS and WhatsApp), payment links and GST e-invoices "
            "(e-invoices registered with the Indian tax portal).",
            [("auto_reminders_v2", "Uses Auto-reminders 2.0", "True once the account sends reminders through it."),
             ("einvoices_generated", "GST e-invoices", "E-invoices with an IRN from the government portal.")],
        ),
        "feature_events": (
            "A sample of clicks in the product: which feature, which account and on which device.",
            [("feature", "Feature", "Create invoice, Payment link, Auto-reminders 2.0, GST e-invoice, and so on.")],
        ),
    }),
    TICKETS: (AISHA, "Helpdesk_tickets", {
        "Helpdesk_tickets": (
            "Every support ticket since 2025, exported from the helpdesk each night. CSAT is the customer's 1 to 5 "
            "score after a ticket is solved. SLA (first reply): 30 minutes urgent, 1 hour high, 4 hours normal, 8 "
            "hours low.",
            [("csat_score", "CSAT", "1 (unhappy) to 5 (very happy); empty when the customer didn't answer."),
             ("sla_breached", "Reply past the SLA", "True when the first reply came after the target.")],
        ),
    }),
    NPS: (AISHA, "NPS_survey_responses", {
        "NPS_survey_responses": (
            "Answers to the in-app survey 'How likely are you to recommend Quillstack?' (0 to 10), one row per "
            "answer. Promoters score 9-10, passives 7-8, detractors 0-6. NPS (net promoter score) = % promoters "
            "minus % detractors, so it runs from -100 to 100. Scores dipped after the August 2026 billing outage.",
            [("score", "Score", "0 to 10, the customer's answer."),
             ("category", "Category", "Promoter, Passive or Detractor, from the score."),
             ("respondent_role", "Who answered", "Owner, Finance head, Accountant or Sales staff at the customer."),
             ("topic", "Topic", "What the comment is about; empty when there is no comment."),
             ("comment", "Comment", "The customer's own words; about a third leave none.")],
        ),
    }),
    PLAN: (NEERAJ, "FY27_plan", {
        "FY27_plan_Budget": (
            "Finance's FY27 budget (April 2026 to March 2027), one row per month, department and cost head. "
            "Actuals fill in when a month closes, so later months have a budget and no actual yet.",
            [("budget_usd", "Budget", "Planned spend for the month in US dollars."),
             ("actual_usd", "Actual", "What was spent; empty until the month is closed."),
             ("cost_head", "Cost head", "Salaries, Software and cloud, Travel, Marketing programs, Office and "
              "facilities, or Training.")],
        ),
        "FY27_plan_Headcount": (
            "Planned and actual people per department and fiscal quarter (Q1 FY27 = April to June 2026).",
            [("planned_headcount", "Planned", "People the plan allows at the end of the quarter."),
             ("actual_headcount", "Actual", "People on the payroll; empty for quarters still to come."),
             ("open_roles", "Open roles", "Planned minus actual.")],
        ),
        "FY27_plan_Sales_quota": (
            "The new and expansion ARR targets per territory and fiscal quarter; Q4 (January to March) carries the "
            "year-end push.",
            [("new_arr_quota_usd", "New ARR quota", "ARR to win from new customers in the quarter."),
             ("expansion_arr_quota_usd", "Expansion ARR quota", "ARR to add from existing customers."),
             ("ramped_reps", "Ramped reps", "Account executives past their first three months.")],
        ),
    }),
    ATTRIBUTION: (AISHA, "Marketing_attribution", {
        "campaigns": (
            "Every marketing campaign: always-on channels per territory and the dated pushes (the March "
            "year-end rush, Diwali offers, the SEA launch, the Auto-reminders 2.0 launch).",
            [("channel", "Channel", "Google search, LinkedIn Ads, Webinars, Events, Referral program, and so on."),
             ("objective", "Objective", "Trials, Pipeline, Referrals, Partner deals or Upsell."),
             ("budget_usd", "Budget", "Planned spend for dated campaigns; 0 for always-on ones.")],
        ),
        "campaign_spend": (
            "Spend, impressions and clicks per campaign per day. CAC (cost to win a customer) = spend / customers "
            "won; CAC payback = CAC / the new customer's monthly gross margin.",
            [("spend_usd", "Spend", "US dollars spent that day.")],
        ),
        "touches": (
            "Each time a lead met a campaign before it was won or lost: first, middle and last touch. Won ARR is "
            "split equally across a lead's touches, so adding it up by campaign never counts a deal twice.",
            [("touch_type", "Touch", "First touch, Middle touch or Last touch."),
             ("won_arr_usd", "Won ARR share", "This touch's equal share of the ARR the lead was won for.")],
        ),
    }),
}  # fmt: skip


def glossary() -> None:
    """Each source's tables described by the person who knows them; tables already described are left alone."""
    conns = {c["name"]: c["id"] for c in listed(as_(ADMIN), "/connections")}
    for source, (who, schema, tables) in GLOSSARY.items():
        api = as_(who)
        cid = conns[source]
        listing = api.get(f"/connections/{cid}/context/tables", params={"schema": schema})
        done = {t["table"] for t in (listing or {}).get("tables", []) if t.get("described")}
        for table, (description, columns) in tables.items():
            if table in done:
                continue
            api.post(f"/connections/{cid}/context/tables/{table}/sync", params={"schema": schema})
            api.put(
                f"/connections/{cid}/context/tables/{table}",
                {
                    "schema": schema,
                    "description": description,
                    "columns": [{"name": n, "label": label, "description": d} for n, label, d in columns],
                },
            )
            print("glossary", source, table, "by", who)


STEPS = [
    "people", "sources", "documents", "datasets", "labels", "charts", "boards", "rules", "prove", "alerts", "refresh",
    "automations", "sqlwork", "python", "glossary",
]  # fmt: skip

if __name__ == "__main__":
    wanted = sys.argv[1:] or ["all"]
    for step in STEPS:
        if step in wanted or "all" in wanted:
            print(f"== {step}")
            globals()[step]()
