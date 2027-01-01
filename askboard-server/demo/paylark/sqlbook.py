"""Everything Paylark's people typed into the SQL editor from April 2025 to December 2026 (sample data for local
development only).

history.py `sql` replays these over the whole period, each by the people who would ask it, on their working days.
Dates in the SQL are written as of 24 December 2026; a run on an earlier day moves them back by the same number of
months (first-of-month dates) or days, so a question from June 2025 asks about June 2025. Each run's row count and
error come from running the statement once against the real source (history.py does that first); durations are
drawn per statement from its weight: 1 is a small table, 3 a join or a month of payments, 8 a scan of every payment.
"""

from __future__ import annotations

from queries import AD_HOC, MY, PARTF, PG, PLANF, RULESF, SAVED_QUERIES

# Who reaches for the SQL editor, and how often (relative).
RUNNERS: dict[str, float] = {
    "Omkar Deshpande": 18, "Zoya Sheikh": 16, "Varun Bhatia": 14, "Kabir Malhotra": 10, "Nikhil Fernandes": 9,
    "Rhea Dsouza": 9, "Ayesha Khan": 8, "Tejas Patil": 6, "Ishita Chawla": 5, "Deepa Venkatesh": 5,
    "Prakash Hegde": 3,
}  # fmt: skip

RISK = ["Varun Bhatia", "Zoya Sheikh", "Rhea Dsouza", "Kabir Malhotra", "Omkar Deshpande"]
CREDIT = ["Prakash Hegde", "Ishita Chawla", "Rhea Dsouza", "Varun Bhatia"]
PAY = ["Nikhil Fernandes", "Tejas Patil", "Omkar Deshpande", "Kabir Malhotra"]
FRAUD = ["Ayesha Khan", "Nikhil Fernandes", "Omkar Deshpande"]
FIN = ["Deepa Venkatesh", "Kabir Malhotra", "Omkar Deshpande"]
DATA = ["Omkar Deshpande", "Kabir Malhotra"]

# (people who run it, (source, schema), weight 1/3/8, SQL)
Statement = tuple[list[str], tuple[str, str], int, str]
EVERYDAY: list[Statement] = [
    # --- lending, Postgres ---------------------------------------------------------------------------------------
    (RISK, PG, 1, "SELECT COUNT(*) AS active_loans FROM loans WHERE status = 'Active'"),
    (RISK, PG, 1, "SELECT dpd_bucket, COUNT(*) AS loans, ROUND(SUM(principal_outstanding)) AS book_inr\nFROM loans\n"
                  "WHERE status = 'Active'\nGROUP BY dpd_bucket\nORDER BY dpd_bucket"),
    (RISK, PG, 1, "SELECT zone_name, ROUND(SUM(principal_outstanding)) AS book_inr\nFROM loans\n"
                  "WHERE status = 'Active'\n"
                  "GROUP BY zone_name\nORDER BY book_inr DESC"),
    (RISK, PG, 1, "SELECT product, COUNT(*) AS loans, ROUND(SUM(amount)) AS disbursed_inr\nFROM loans\n"
                  "WHERE disbursed_on >= DATE '2026-12-01'\nGROUP BY product\nORDER BY disbursed_inr DESC"),
    (RISK, PG, 1, "SELECT snapshot_month, dpd_bucket, SUM(loans) AS loans\nFROM dpd_snapshots\n"
                  "WHERE snapshot_month >= DATE '2026-06-01'\nGROUP BY 1, 2\nORDER BY 1, 2"),
    (RISK, PG, 1, "SELECT from_bucket, to_bucket, SUM(loans) AS loans\nFROM roll_rates\n"
                  "WHERE snapshot_month = DATE '2026-11-01'\nGROUP BY 1, 2\nORDER BY 1, 2"),
    (RISK, PG, 1, "SELECT vintage_month, months_on_book, ROUND((SUM(amount_30_plus) / NULLIF(SUM(amount_disbursed), 0))"
                  "::numeric, 4) AS ever_30\nFROM vintage_curves\nWHERE product = 'Personal loan' AND vintage_month >= "
                  "DATE '2026-01-01'\nGROUP BY 1, 2\nORDER BY 1, 2"),
    (RISK, PG, 3, "SELECT l.zone_name, ROUND((SUM(LEAST(e.amount_paid, e.emi_amount)) / NULLIF(SUM(e.emi_amount), 0))"
                  "::numeric, 4) AS efficiency\nFROM emi_schedule e\nJOIN loans l ON l.loan_id = e.loan_id\n"
                  "WHERE e.due_date >= DATE '2026-11-01' AND e.due_date < DATE '2026-12-01'\nGROUP BY l.zone_name\n"
                  "ORDER BY efficiency"),
    (RISK, PG, 3, "SELECT payment_mode, COUNT(*) AS emis, ROUND(AVG(days_late)::numeric, 1) AS avg_days_late\n"
                  "FROM emi_schedule\nWHERE paid_on >= DATE '2026-12-01'\nGROUP BY payment_mode\nORDER BY emis DESC"),
    (RISK, PG, 1, "SELECT agent_team, COUNT(*) AS actions, SUM(CASE WHEN promise_kept THEN 1 ELSE 0 END) AS kept\n"
                  "FROM collection_actions\nWHERE action_date >= DATE '2026-12-01'\nGROUP BY agent_team\n"
                  "ORDER BY actions DESC"),
    (RISK, PG, 1, "SELECT outcome, COUNT(*) FROM collection_actions WHERE action_date >= DATE '2026-12-01' "
                  "GROUP BY 1 ORDER BY 2 DESC"),
    (RISK, PG, 1, "SELECT city, COUNT(*) AS loans_90_plus\nFROM loans\nWHERE current_dpd > 90 AND status = 'Active'\n"
                  "GROUP BY city\nORDER BY loans_90_plus DESC\nLIMIT 20"),
    (RISK, PG, 1, "SELECT loan_ref, product, zone_name, city, current_dpd, principal_outstanding\nFROM loans\n"
                  "WHERE status = 'Active' AND current_dpd BETWEEN 31 AND 60\nORDER BY principal_outstanding DESC\n"
                  "LIMIT 100"),
    (RISK, PG, 1, "SELECT product, ROUND(SUM(written_off_amount)) AS written_off_inr\nFROM loans\n"
                  "WHERE closed_on >= DATE '2026-04-01'\nGROUP BY product"),
    (RISK, PG, 1, "SELECT risk_grade, COUNT(*) AS loans, ROUND(AVG(interest_rate)::numeric, 2) AS avg_rate\n"
                  "FROM loans\nWHERE disbursed_on >= DATE '2026-10-01'\nGROUP BY risk_grade\nORDER BY risk_grade"),
    (RISK, PG, 1, "SELECT zone_name, ROUND(AVG(current_dpd), 1) AS avg_dpd\nFROM loans\n"
                  "WHERE status = 'Active' AND product = 'BNPL'\nGROUP BY zone_name\nORDER BY avg_dpd DESC"),
    (CREDIT, PG, 1, "SELECT decision, COUNT(*) AS applications\nFROM loan_applications\n"
                    "WHERE applied_on >= DATE '2026-12-01'\nGROUP BY decision\nORDER BY applications DESC"),
    (CREDIT, PG, 1, "SELECT channel, COUNT(*) AS applications FROM loan_applications "
                    "WHERE applied_on >= DATE '2026-11-01' GROUP BY channel ORDER BY 2 DESC"),
    (CREDIT, PG, 1, "SELECT ROUND(AVG(turnaround_hours)::numeric, 1) AS hours FROM loan_applications "
                    "WHERE applied_on >= DATE '2026-12-01'"),
    (CREDIT, PG, 1, "SELECT bureau_band, COUNT(*) FILTER (WHERE decision = 'Approved') AS approved, COUNT(*) AS "
                    "applications\nFROM loan_applications\nWHERE applied_on >= DATE '2026-11-01'\n"
                    "GROUP BY bureau_band\nORDER BY bureau_band"),
    (CREDIT, PG, 1, "SELECT decision_reason, COUNT(*) AS declines\nFROM loan_applications\n"
                    "WHERE decision = 'Declined' AND applied_on >= DATE '2026-12-01'\nGROUP BY decision_reason\n"
                    "ORDER BY declines DESC"),
    (CREDIT, PG, 1, "SELECT income_band, ROUND(AVG(requested_amount)) AS avg_requested\nFROM loan_applications\n"
                    "WHERE product = 'Personal loan' AND applied_on >= DATE '2026-09-01'\nGROUP BY income_band\n"
                    "ORDER BY income_band"),
    (CREDIT, PG, 1, "SELECT partner_name, COUNT(*) AS applications\nFROM loan_applications\n"
                    "WHERE product = 'BNPL' AND applied_on >= DATE '2026-12-01'\nGROUP BY partner_name\n"
                    "ORDER BY applications DESC\nLIMIT 15"),
    (CREDIT, PG, 1, "SELECT underwriting_model, COUNT(*) FROM loan_applications GROUP BY 1"),
    (DATA, PG, 1, "SELECT COUNT(*) FROM loan_applications WHERE applied_on = DATE '2026-12-23'"),
    (DATA, PG, 1, "SELECT MAX(disbursed_on) AS last_disbursal, MAX(closed_on) AS last_closure FROM loans"),
    (DATA, PG, 1, "SELECT zone_name, zone_head, collections_manager FROM zones ORDER BY zone_name"),
    (DATA, PG, 1, "SELECT state, COUNT(*) AS cities FROM cities GROUP BY state ORDER BY cities DESC"),
    # --- payments, MySQL ------------------------------------------------------------------------------------------
    (PAY, MY, 3, "SELECT payer_bank, COUNT(*) AS payments, ROUND(SUM(status = 'Success') / COUNT(*), 4) AS "
                 "success_rate\nFROM upi_transactions\nWHERE txn_date = DATE '2026-12-23'\nGROUP BY payer_bank\n"
                 "ORDER BY success_rate"),
    (PAY, MY, 3, "SELECT failure_reason, COUNT(*) AS failed FROM upi_transactions "
                 "WHERE status = 'Failed' AND txn_date = DATE '2026-12-23' GROUP BY 1 ORDER BY 2 DESC"),
    (PAY, MY, 3, "SELECT HOUR(txn_ts) AS hour, COUNT(*) AS payments, SUM(status = 'Failed') AS failed\n"
                 "FROM upi_transactions\nWHERE txn_date = DATE '2026-12-23'\nGROUP BY HOUR(txn_ts)\nORDER BY hour"),
    (PAY, MY, 3, "SELECT payer_app, COUNT(*) AS payments, ROUND(SUM(amount)) AS value_inr\nFROM upi_transactions\n"
                 "WHERE txn_date >= DATE '2026-12-01' AND status = 'Success'\nGROUP BY payer_app\n"
                 "ORDER BY payments DESC"),
    (PAY, MY, 3, "SELECT response_code, COUNT(*) FROM upi_transactions WHERE status = 'Failed' AND txn_date >= "
                 "DATE '2026-12-17' GROUP BY response_code ORDER BY 2 DESC"),
    (PAY, MY, 8, "SELECT txn_date, COUNT(*) AS payments, ROUND(SUM(status = 'Success') / COUNT(*), 4) AS rate\n"
                 "FROM upi_transactions\nWHERE txn_date >= DATE '2026-11-24'\nGROUP BY txn_date\nORDER BY txn_date"),
    (PAY, MY, 3, "SELECT m.category, COUNT(*) AS payments, ROUND(SUM(t.amount)) AS value_inr\n"
                 "FROM upi_transactions t\nJOIN merchants m ON m.merchant_id = t.merchant_id\n"
                 "WHERE t.txn_date >= DATE '2026-12-01' AND t.status = 'Success'\nGROUP BY m.category\n"
                 "ORDER BY value_inr DESC"),
    (PAY, MY, 1, "SELECT status, COUNT(*) AS settlements, SUM(net_settled) AS net_inr\nFROM settlements\n"
                 "WHERE period_start >= DATE '2026-12-01'\nGROUP BY status"),
    (PAY, MY, 1, "SELECT m.merchant_code, m.merchant_name, s.period_end, s.status, s.delay_days\nFROM settlements s\n"
                 "JOIN merchants m ON m.merchant_id = s.merchant_id\nWHERE s.delay_days > 2 AND s.period_start >= "
                 "DATE '2026-11-01'\nORDER BY s.delay_days DESC\nLIMIT 50"),
    (PAY, MY, 1, "SELECT merchant_tier, COUNT(*) AS merchants FROM merchants WHERE status = 'Active' "
                 "GROUP BY merchant_tier"),
    (PAY, MY, 1, "SELECT city, COUNT(*) AS merchants\nFROM merchants\nWHERE onboarded_on >= DATE '2026-12-01'\n"
                 "GROUP BY city\nORDER BY merchants DESC"),
    (PAY, MY, 1, "SELECT qr_type, ROUND(AVG(mdr_pct), 3) AS avg_mdr FROM merchants GROUP BY qr_type"),
    (FRAUD, MY, 1, "SELECT dispute_type, status, COUNT(*) FROM disputes WHERE raised_on >= '2026-12-01' "
                   "GROUP BY 1, 2 ORDER BY 1, 2"),
    (FRAUD, MY, 1, "SELECT COUNT(*) AS open_disputes FROM disputes WHERE status IN ('Open', 'Under review')"),
    (FRAUD, MY, 1, "SELECT dispute_ref, raised_on, dispute_type, amount, status\nFROM disputes\n"
                   "WHERE status = 'Open'\nORDER BY raised_on\nLIMIT 50"),
    (FRAUD, MY, 1, "SELECT ROUND(AVG(tat_days), 1) AS avg_days FROM disputes WHERE resolved_on >= DATE '2026-11-01'"),
    (FRAUD, MY, 3, "SELECT m.merchant_code, m.merchant_name, COUNT(*) AS disputes\nFROM disputes d\n"
                   "JOIN merchants m ON m.merchant_id = d.merchant_id\nWHERE d.raised_on >= DATE '2026-10-01'\n"
                   "GROUP BY m.merchant_code, m.merchant_name\nHAVING COUNT(*) >= 3\nORDER BY disputes DESC"),
    (FRAUD, MY, 3, "SELECT payer_device_os, COUNT(*) AS payments, SUM(is_fraud_ring) AS ring\n"
                   "FROM upi_transactions\nWHERE txn_date >= DATE '2026-12-01'\nGROUP BY payer_device_os"),
    (FRAUD, MY, 1, "SELECT risk_tier, kyc_status, COUNT(*) FROM merchants GROUP BY 1, 2 ORDER BY 1, 2"),
    # --- uploaded files (DuckDB) ----------------------------------------------------------------------------------
    (FIN, PLANF, 1, "SELECT month, interest_income + fee_income + payments_revenue AS total_income, profit_before_tax "
                    "FROM Finance_plan_FY_Profit_and_loss "
                    "WHERE financial_year = 'FY 2026-27' ORDER BY month"),
    (FIN, PLANF, 1, "SELECT month, profit_before_tax FROM Finance_plan_FY_Profit_and_loss ORDER BY month"),
    (FIN, PLANF, 1, "SELECT cost_head, SUM(budget_amount) AS budget, SUM(actual_amount) AS actual\n"
                    "FROM Finance_plan_FY_Opex_budget\nWHERE financial_year = 'FY 2026-27'\nGROUP BY cost_head\n"
                    "ORDER BY actual DESC"),
    (FIN, PLANF, 1, "SELECT zone_name, SUM(target_amount) AS target, SUM(actual_amount) AS actual\n"
                    "FROM Finance_plan_FY_Disbursal_targets\nWHERE financial_year = 'FY 2026-27'\n"
                    "GROUP BY zone_name\nORDER BY zone_name"),
    (DATA, PARTF, 1, "SELECT status, COUNT(*) AS shops FROM BNPL_partner_shops GROUP BY status"),
    (DATA, PARTF, 1, "SELECT category, COUNT(*) AS shops, SUM(monthly_gmv_target_inr) AS target\n"
                     "FROM BNPL_partner_shops\nGROUP BY category\nORDER BY target DESC"),
    (FRAUD, RULESF, 1, "SELECT rule_id, rule_name, status, hits_last_30_days FROM Fraud_rules "
                       "ORDER BY hits_last_30_days DESC"),
]  # fmt: skip

# Typing goes wrong too. Each one fails the way the source (or the SQL editor's own check) answers it.
MISTAKES: list[Statement] = [
    (RISK, PG, 1, "SELECT zone, SUM(principal_outstanding) FROM loans GROUP BY zone"),
    (RISK, PG, 1, "SELECT * FROM emi_schedules WHERE due_date >= DATE '2026-12-01' LIMIT 100"),
    (RISK, PG, 1, "SELECT loan_id, SUM(amount_paid) FROM emi_schedule WHERE due_date >= DATE '2026-11-01'"),
    (RISK, PG, 1, "SELECT zone_name, AVG(current_dpd) FROM loans WHERE status = Active GROUP BY 1"),
    (RISK, PG, 1, "SELECT product, SUM(amount) FROM loans WHERE disbursal_on >= DATE '2026-12-01' GROUP BY 1"),
    (CREDIT, PG, 1, "SELECT bureau_band, COUNT(*) FROM loan_application GROUP BY 1"),
    (CREDIT, PG, 1, "SELECT COUNT(*) FROM loan_applications WHERE applied_on >= '2026-13-01'"),
    (CREDIT, PG, 1, "SELECT decision_reason, COUNT(*) FROM loan_applications WHERE decision = 'Declined GROUP BY 1"),
    (PAY, MY, 1, "SELECT bank, COUNT(*) FROM upi_transactions WHERE txn_date = DATE '2026-12-23' GROUP BY bank"),
    (PAY, MY, 1, "SELECT payer_bank, COUNT(*) FROM upi_transaction GROUP BY payer_bank"),
    (PAY, MY, 1, "SELECT DATE_TRUNC('month', txn_date) AS month, COUNT(*) FROM upi_transactions GROUP BY 1"),
    (PAY, MY, 1, "SELEC payer_app, COUNT(*) FROM upi_transactions GROUP BY payer_app"),
    (FRAUD, MY, 1, "SELECT * FROM disputes WHERE status = 'Open' ORDER BY raised_on DESC LIMT 50"),
    (FRAUD, MY, 1, "UPDATE merchants SET status = 'Suspended' WHERE merchant_code = 'PLM10421'"),
    (FIN, PLANF, 1, "SELECT department, SUM(budget) FROM Finance_plan_FY_Opex_budget GROUP BY department"),
]  # fmt: skip

# Too big for the 30 second limit: a full payments scan sorted by amount, and a cross join by mistake.
TOO_SLOW: list[Statement] = [
    (PAY, MY, 8, "SELECT t.*, m.merchant_name FROM upi_transactions t JOIN merchants m ON m.merchant_id = "
                 "t.merchant_id ORDER BY t.amount DESC"),
    (RISK, PG, 8, "SELECT l.loan_ref, e.due_date, e.amount_paid FROM loans l, emi_schedule e "
                  "WHERE e.due_date >= DATE '2026-01-01'"),
]  # fmt: skip

# Kabir's own saved queries: name -> ((source, schema), SQL, saved at, India time).
KABIR_SAVED: dict[str, tuple[tuple[str, str], str, str]] = {
    "CDO weekly: book, 30+ DPD and NPA by product": (
        PG,
        """SELECT product,
       ROUND(SUM(principal_outstanding)) AS book_inr,
       ROUND((SUM(CASE WHEN current_dpd > 30 THEN principal_outstanding ELSE 0 END)
             / NULLIF(SUM(principal_outstanding), 0))::numeric, 4) AS par30,
       ROUND((SUM(CASE WHEN current_dpd > 90 THEN principal_outstanding ELSE 0 END)
             / NULLIF(SUM(principal_outstanding), 0))::numeric, 4) AS gnpa
FROM loans
WHERE status = 'Active'
GROUP BY product
ORDER BY book_inr DESC""",
        "2025-05-19 09:40",
    ),
    "UPI success rate by bank, yesterday": (
        MY,
        """SELECT payer_bank, COUNT(*) AS payments,
       ROUND(SUM(status = 'Success') / COUNT(*), 4) AS success_rate
FROM upi_transactions
WHERE txn_date = CURDATE() - INTERVAL 1 DAY
GROUP BY payer_bank
ORDER BY success_rate""",
        "2025-06-16 10:05",
    ),
    "Top 25 merchants by payments value, this month": (
        MY,
        """SELECT m.merchant_code, m.merchant_name, m.city,
       COUNT(*) AS payments, ROUND(SUM(t.amount)) AS value_inr
FROM upi_transactions t
JOIN merchants m ON m.merchant_id = t.merchant_id
WHERE t.status = 'Success' AND t.txn_date >= DATE_FORMAT(CURDATE(), '%Y-%m-01')
GROUP BY m.merchant_code, m.merchant_name, m.city
ORDER BY value_inr DESC
LIMIT 25""",
        "2025-11-03 18:20",
    ),
    "Disbursed against plan, by zone": (
        PLANF,
        """SELECT zone_name, financial_year,
       SUM(target_amount) AS target, SUM(actual_amount) AS actual,
       ROUND(SUM(actual_amount) / NULLIF(SUM(target_amount), 0), 3) AS attainment
FROM Finance_plan_FY_Disbursal_targets
GROUP BY zone_name, financial_year
ORDER BY financial_year, zone_name""",
        "2026-02-02 17:15",
    ),
}

# The corpus: every saved query and quick question from queries.py, then the everyday ones above.
SAVED_AS_STATEMENTS: list[Statement] = [
    ([who], where, 3 if where == MY else 1, sql) for who, where, sql in SAVED_QUERIES.values()
] + [([who], where, 1, sql) for who, where, sql in AD_HOC[:12]]
KABIR_AS_STATEMENTS: list[Statement] = [
    (["Kabir Malhotra"], where, 3 if where == MY else 1, sql) for where, sql, _at in KABIR_SAVED.values()
]
SOURCES = {"pg": PG, "my": MY, "plan": PLANF, "partners": PARTF, "rules": RULESF}
