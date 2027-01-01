"""Month-by-month facts from Quillstack's sample databases, for the words people write in Team chat.

Every number a person quotes in history.py's chat (ARR, churn, wins, tickets, failed payments, adoption) comes from
here, so the chat agrees with the boards. Runs the queries through Askboard's SQL editor as Neeraj Pawar (the second
admin; never as Sana, see company.py) without saving them to Run history, and writes /tmp/quillstack/facts.json:

    docker compose exec -T api python -E demo/quillstack/facts.py
"""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE))
from askboard_api import Api, ApiFailed  # noqa: E402
from company import SECOND_ADMIN, SLUG, email_of  # noqa: E402

OUT = Path("/tmp/quillstack/facts.json")
SINCE = "2024-12-01"  # December 2024 too, so January 2025 has a month to compare with

# name -> (source, schema, SQL). Each query returns one row per month (or per month and something).
QUERIES: dict[str, tuple[str, str, str]] = {
    "book": (
        "Quillstack Billing",
        "public",
        f"""
WITH b AS (SELECT month, SUM(mrr_usd) AS mrr, COUNT(*) AS accounts,
                  SUM(CASE WHEN auto_reminders_v2 THEN 1 ELSE 0 END) AS v2 FROM mrr_monthly GROUP BY month),
     m AS (SELECT month, SUM(CASE WHEN movement_type = 'Churn' THEN 1 ELSE 0 END) AS churned,
                  SUM(CASE WHEN movement_type = 'New' THEN 1 ELSE 0 END) AS new_accounts,
                  SUM(mrr_change) AS net_new_mrr FROM mrr_movements GROUP BY month)
SELECT CAST(b.month AS DATE) AS month, ROUND(CAST(b.mrr * 12 AS numeric)) AS arr, b.accounts, b.v2,
       COALESCE(m.churned, 0) AS churned, COALESCE(m.new_accounts, 0) AS new_accounts,
       ROUND(CAST(COALESCE(m.net_new_mrr, 0) AS numeric)) AS net_new_mrr,
       ROUND(CAST(COALESCE(m.churned, 0) * 100.0 / NULLIF(LAG(b.accounts) OVER (ORDER BY b.month), 0) AS numeric), 2)
         AS churn_pct,
       ROUND(CAST(b.mrr / b.accounts AS numeric), 1) AS arpa
FROM b LEFT JOIN m ON m.month = b.month WHERE b.month >= DATE '{SINCE}' ORDER BY 1""",
    ),
    "churned": (
        "Quillstack Billing",
        "public",
        f"""
SELECT * FROM (
  SELECT CAST(mv.month AS DATE) AS month, a.account_name, a.territory, a.csm_name, mv.plan, mv.reason,
         ROUND(CAST(mv.mrr_before AS numeric)) AS mrr,
         ROW_NUMBER() OVER (PARTITION BY mv.month ORDER BY mv.mrr_before DESC) AS n
  FROM mrr_movements mv JOIN accounts a ON a.account_id = mv.account_id
  WHERE mv.movement_type = 'Churn' AND mv.month >= DATE '{SINCE}') t WHERE n <= 4 ORDER BY month, n""",
    ),
    "expanded": (
        "Quillstack Billing",
        "public",
        f"""
SELECT * FROM (
  SELECT CAST(mv.month AS DATE) AS month, a.account_name, a.territory, a.csm_name, mv.plan,
         ROUND(CAST(mv.mrr_change AS numeric)) AS mrr_change,
         ROW_NUMBER() OVER (PARTITION BY mv.month ORDER BY mv.mrr_change DESC) AS n
  FROM mrr_movements mv JOIN accounts a ON a.account_id = mv.account_id
  WHERE mv.movement_type = 'Expansion' AND mv.month >= DATE '{SINCE}') t WHERE n <= 3 ORDER BY month, n""",
    ),
    "payments": (
        "Quillstack Billing",
        "public",
        f"""
SELECT CAST(DATE_TRUNC('month', attempted_at) AS DATE) AS month, COUNT(*) AS attempts,
       ROUND(CAST(AVG(CASE WHEN status = 'Failed' THEN 1.0 ELSE 0 END) * 100 AS numeric), 1) AS fail_pct
FROM payments WHERE attempted_at >= DATE '{SINCE}' GROUP BY 1 ORDER BY 1""",
    ),
    "bad_days": (
        "Quillstack Billing",
        "public",
        f"""
SELECT CAST(attempted_at AS DATE) AS day, COUNT(*) AS attempts,
       SUM(CASE WHEN status = 'Failed' THEN 1 ELSE 0 END) AS failed,
       ROUND(CAST(AVG(CASE WHEN status = 'Failed' THEN 1.0 ELSE 0 END) * 100 AS numeric), 1) AS fail_pct
FROM payments WHERE attempted_at >= DATE '{SINCE}' GROUP BY 1
HAVING AVG(CASE WHEN status = 'Failed' THEN 1.0 ELSE 0 END) > 0.12 AND COUNT(*) >= 20 ORDER BY 1""",
    ),
    "billing": (
        "Quillstack Billing",
        "public",
        f"""
SELECT CAST(DATE_TRUNC('month', invoice_date) AS DATE) AS month, ROUND(CAST(SUM(amount_usd) AS numeric)) AS billed,
       COUNT(*) AS invoices,
       SUM(CASE WHEN status = 'Overdue' THEN 1 ELSE 0 END) AS overdue_now
FROM invoices WHERE invoice_date >= DATE '{SINCE}' GROUP BY 1 ORDER BY 1""",
    ),
    "collected": (
        "Quillstack Billing",
        "public",
        f"""
SELECT CAST(DATE_TRUNC('month', paid_date) AS DATE) AS month, ROUND(CAST(SUM(total_usd) AS numeric)) AS collected
FROM invoices WHERE paid_date >= DATE '{SINCE}' GROUP BY 1 ORDER BY 1""",
    ),
    "won": (
        "Quillstack CRM",
        "quillstack_crm",
        f"""
SELECT DATE_FORMAT(close_date, '%Y-%m-01') AS month, territory, ROUND(SUM(amount_arr_usd)) AS won_arr,
       COUNT(*) AS deals
FROM opportunities WHERE stage = 'Closed won' AND close_date >= '{SINCE}' GROUP BY 1, 2 ORDER BY 1, 2""",
    ),
    "big_wins": (
        "Quillstack CRM",
        "quillstack_crm",
        f"""
SELECT month, company_name, owner_name, territory, plan, arr FROM (
  SELECT DATE_FORMAT(close_date, '%Y-%m-01') AS month, company_name, owner_name, territory, plan,
         ROUND(amount_arr_usd) AS arr,
         ROW_NUMBER() OVER (PARTITION BY DATE_FORMAT(close_date, '%Y-%m') ORDER BY amount_arr_usd DESC) AS n
  FROM opportunities WHERE stage = 'Closed won' AND close_date >= '{SINCE}') t WHERE n <= 3 ORDER BY month, n""",
    ),
    "leads": (
        "Quillstack CRM",
        "quillstack_crm",
        f"""
SELECT DATE_FORMAT(created_at, '%Y-%m-01') AS month, COUNT(*) AS leads, SUM(mql_date IS NOT NULL) AS mqls,
       SUM(sql_date IS NOT NULL) AS sqls
FROM leads WHERE created_at >= '{SINCE}' GROUP BY 1 ORDER BY 1""",
    ),
    "lost": (
        "Quillstack CRM",
        "quillstack_crm",
        f"""
SELECT DATE_FORMAT(close_date, '%Y-%m-01') AS month, lost_reason, COUNT(*) AS deals
FROM opportunities WHERE stage = 'Closed lost' AND close_date >= '{SINCE}' GROUP BY 1, 2 ORDER BY 1, 3 DESC""",
    ),
    "tickets": (
        "Helpdesk tickets",
        "Helpdesk_tickets",
        f"""
SELECT strftime(created_at, '%Y-%m-01') AS month, COUNT(*) AS tickets, ROUND(AVG(csat_score), 2) AS csat,
       ROUND(AVG(first_response_minutes)) AS first_reply_min, ROUND(AVG(CAST(sla_breached AS INTEGER)) * 100, 1)
         AS sla_breach_pct
FROM "Helpdesk_tickets" WHERE created_at >= TIMESTAMP '{SINCE}' GROUP BY 1 ORDER BY 1""",
    ),
    "ticket_topics": (
        "Helpdesk tickets",
        "Helpdesk_tickets",
        f"""
SELECT strftime(created_at, '%Y-%m-01') AS month, category, COUNT(*) AS tickets
FROM "Helpdesk_tickets" WHERE created_at >= TIMESTAMP '{SINCE}' GROUP BY 1, 2 ORDER BY 1, 3 DESC""",
    ),
    "nps": (
        "NPS survey responses",
        "NPS_survey_responses",
        f"""
SELECT strftime(CAST(submitted_at AS TIMESTAMP), '%Y-%m-01') AS month, COUNT(*) AS answers,
       ROUND(100.0 * (AVG(CASE WHEN score >= 9 THEN 1 ELSE 0 END) - AVG(CASE WHEN score <= 6 THEN 1 ELSE 0 END)), 1)
         AS nps
FROM "NPS_survey_responses" WHERE CAST(submitted_at AS TIMESTAMP) >= TIMESTAMP '{SINCE}' GROUP BY 1 ORDER BY 1""",
    ),
    "usage": (
        "Product usage",
        "Product_usage",
        f"""
SELECT strftime(CAST(month AS TIMESTAMP), '%Y-%m-01') AS month, COUNT(*) AS accounts,
       SUM(CASE WHEN auto_reminders_v2 THEN 1 ELSE 0 END) AS v2_accounts, SUM(invoices_created) AS invoices,
       SUM(whatsapp_reminders) AS whatsapp, SUM(einvoices_generated) AS einvoices
FROM "usage_monthly" WHERE month >= TIMESTAMP '{SINCE}' GROUP BY 1 ORDER BY 1""",
    ),
}


def run(api: Api, conns: dict[str, int], source: str, schema: str, sql: str) -> list[dict[str, Any]]:
    reply = api.post(
        "/sql/run",
        {"connection_id": conns[source], "sql": sql, "schema": schema, "inline": True, "record_history": False,
         "fetch_size": 1000},
    )  # fmt: skip
    return list(reply.get("rows", []))


def main() -> None:
    for _ in range(12):
        try:
            api = Api(SLUG, email_of(SECOND_ADMIN))
            break
        except ApiFailed as problem:
            if " 429 " not in str(problem):
                raise
            time.sleep(10)
    reply = api.get("/connections", params={"page_size": 100})
    conns = {c["name"]: c["id"] for c in (reply if isinstance(reply, list) else reply.get("items", []))}
    months: dict[str, dict[str, Any]] = defaultdict(dict)
    lists: dict[str, list[dict[str, Any]]] = {}
    for name, (source, schema, sql) in QUERIES.items():
        rows = run(api, conns, source, schema, sql)
        print(name, len(rows), "rows")
        if name in ("book", "payments", "billing", "collected", "tickets", "nps", "usage"):
            for row in rows:
                months[str(row.pop("month"))[:7]].update(
                    {f"{name}_{k}" if k in ("accounts",) else k: v for k, v in row.items()}
                )
        else:
            lists[name] = rows
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"months": months, **lists}, default=str, indent=1))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
