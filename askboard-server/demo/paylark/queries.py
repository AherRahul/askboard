"""What Paylark's people type into the SQL editor: saved queries, quick questions and verified answers.

build.py `sqlwork` saves the queries and runs each one once (so Run history holds real runs and real error
messages). history.py replays the same questions over 2025 and 2026, each by the people who ask them.
"""

from __future__ import annotations

LENDING, PAYMENTS = "Paylark Lending", "Paylark Payments"
PARTNERS, PLAN, RULES = "BNPL partner shops", "Finance plan FY", "Fraud rules"
PG = (LENDING, "public")
MY = (PAYMENTS, "paylark_payments")
PLANF, PARTF, RULESF = (PLAN, "main"), (PARTNERS, "main"), (RULES, "main")

# name -> (who saved it, (source, schema), SQL)
SAVED_QUERIES: dict[str, tuple[str, tuple[str, str], str]] = {
    "30+ DPD by zone at each month end": (
        "Zoya Sheikh",
        PG,
        """SELECT snapshot_month, zone_name,
       ROUND((SUM(CASE WHEN dpd_bucket IN ('31-60', '61-90', '90+') THEN principal_outstanding ELSE 0 END)
             / NULLIF(SUM(principal_outstanding), 0))::numeric, 4) AS par30
FROM dpd_snapshots
WHERE snapshot_month >= DATE '2026-01-01'
GROUP BY snapshot_month, zone_name
ORDER BY snapshot_month, zone_name""",
    ),
    "East zone collections, flood months": (
        "Zoya Sheikh",
        PG,
        """SELECT DATE_TRUNC('week', e.due_date)::date AS week, COUNT(*) AS emis,
       ROUND((SUM(LEAST(e.amount_paid, e.emi_amount)) / NULLIF(SUM(e.emi_amount), 0))::numeric, 4) AS efficiency
FROM emi_schedule e
JOIN loans l ON l.loan_id = e.loan_id
WHERE l.zone_name = 'East' AND e.due_date BETWEEN DATE '2026-06-01' AND DATE '2026-10-31'
GROUP BY 1
ORDER BY 1""",
    ),
    "Disbursals by product and month": (
        "Varun Bhatia",
        PG,
        """SELECT DATE_TRUNC('month', disbursed_on)::date AS month, product, COUNT(*) AS loans,
       ROUND(SUM(amount)) AS disbursed_inr
FROM loans
GROUP BY 1, 2
ORDER BY 1, 2""",
    ),
    "Loan book by zone today": (
        "Varun Bhatia",
        PG,
        """SELECT zone_name, product, COUNT(*) AS active_loans, ROUND(SUM(principal_outstanding)) AS book_inr
FROM loans
WHERE status = 'Active'
GROUP BY zone_name, product
ORDER BY book_inr DESC""",
    ),
    "Approval rate, v3 against v4": (
        "Ishita Chawla",
        PG,
        """SELECT DATE_TRUNC('month', applied_on)::date AS month, underwriting_model,
       COUNT(*) FILTER (WHERE decision = 'Approved') AS approved,
       COUNT(*) FILTER (WHERE decision IN ('Approved', 'Declined')) AS decided
FROM loan_applications
WHERE applied_on >= DATE '2025-10-01'
GROUP BY 1, 2
ORDER BY 1, 2""",
    ),
    "Decline reasons this quarter": (
        "Ishita Chawla",
        PG,
        """SELECT decision_reason, COUNT(*) AS applications
FROM loan_applications
WHERE decision = 'Declined' AND applied_on >= DATE '2026-10-01'
GROUP BY decision_reason
ORDER BY applications DESC""",
    ),
    "Approvals by bureau band, last 90 days": (
        "Prakash Hegde",
        PG,
        """SELECT bureau_band, underwriting_model, COUNT(*) AS applications,
       ROUND(AVG(CASE WHEN decision = 'Approved' THEN 1.0 ELSE 0 END), 3) AS approval_rate
FROM loan_applications
WHERE applied_on >= DATE '2026-09-26'
GROUP BY bureau_band, underwriting_model
ORDER BY bureau_band""",
    ),
    "Vintages at six months on book": (
        "Rhea Dsouza",
        PG,
        """SELECT vintage_month,
       CASE WHEN vintage_month >= DATE '2026-04-01' THEN 'Scorecard v4' ELSE 'Scorecard v3' END AS scorecard,
       ROUND((SUM(amount_30_plus) / NULLIF(SUM(amount_disbursed), 0))::numeric, 4) AS ever_30_plus
FROM vintage_curves
WHERE months_on_book = 6
GROUP BY vintage_month
ORDER BY vintage_month""",
    ),
    "Success rate by payer bank, last 7 days": (
        "Nikhil Fernandes",
        MY,
        """SELECT payer_bank, COUNT(*) AS payments,
       ROUND(SUM(status = 'Success') / COUNT(*), 4) AS success_rate
FROM upi_transactions
WHERE txn_date >= DATE_SUB(DATE '2026-12-25', INTERVAL 7 DAY)
GROUP BY payer_bank
ORDER BY success_rate""",
    ),
    "Payouts held or late this month": (
        "Nikhil Fernandes",
        MY,
        """SELECT m.merchant_code, m.merchant_name, s.period_start, s.period_end, s.status, s.delay_days, s.net_settled
FROM settlements s
JOIN merchants m ON m.merchant_id = s.merchant_id
WHERE s.status <> 'Settled' AND s.period_start >= DATE '2026-12-01'
ORDER BY s.delay_days DESC""",
    ),
    "Disputes by merchant, fraud-ring shops": (
        "Ayesha Khan",
        MY,
        """SELECT m.merchant_code, m.merchant_name, m.city, COUNT(*) AS disputes, ROUND(SUM(d.amount)) AS disputed_inr
FROM disputes d
JOIN merchants m ON m.merchant_id = d.merchant_id
JOIN upi_transactions t ON t.txn_id = d.txn_id
WHERE t.is_fraud_ring = 1
GROUP BY m.merchant_code, m.merchant_name, m.city
ORDER BY disputes DESC""",
    ),
    "Opex against budget by department, this FY": (
        "Deepa Venkatesh",
        PLANF,
        """SELECT department, SUM(budget_amount) AS budget, SUM(actual_amount) AS actual,
       SUM(actual_amount) - SUM(budget_amount) AS variance
FROM Finance_plan_FY_Opex_budget
WHERE financial_year = 'FY 2026-27' AND actual_amount IS NOT NULL
GROUP BY department
ORDER BY variance DESC""",
    ),
    "Fraud rules by precision": (
        "Omkar Deshpande",
        RULESF,
        """SELECT rule_id, rule_name, status, hits_total, confirmed_fraud, precision_pct, amount_saved_inr
FROM Fraud_rules
ORDER BY precision_pct DESC""",
    ),
}

# Quick questions typed straight into the SQL editor: (who, (source, schema), SQL). The last few fail, as real typing
# does: a misspelt column, a table that isn't there, a Postgres function on MySQL, a typo, and a question about the
# lending database from someone whose role keeps them off it (the access rules refuse it).
AD_HOC: list[tuple[str, tuple[str, str], str]] = [
    ("Varun Bhatia", PG, "SELECT COUNT(*) AS active_loans FROM loans WHERE status = 'Active'"),
    (
        "Varun Bhatia",
        PG,
        "SELECT product, ROUND(AVG(amount)) AS avg_ticket FROM loans "
        "WHERE disbursed_on >= DATE '2026-04-01' GROUP BY product",
    ),
    (
        "Zoya Sheikh",
        PG,
        "SELECT dpd_bucket, COUNT(*) AS loans FROM loans WHERE status = 'Active' GROUP BY 1 ORDER BY 1",
    ),
    (
        "Zoya Sheikh",
        PG,
        "SELECT outcome, COUNT(*) FROM collection_actions WHERE action_date >= DATE '2026-12-01' "
        "GROUP BY 1 ORDER BY 2 DESC",
    ),
    (
        "Rhea Dsouza",
        PG,
        "SELECT channel, COUNT(*) AS applications FROM loan_applications "
        "WHERE applied_on >= DATE '2026-05-01' GROUP BY channel ORDER BY 2 DESC",
    ),
    (
        "Ishita Chawla",
        PG,
        "SELECT ROUND(AVG(turnaround_hours), 1) AS hours FROM loan_applications WHERE applied_on >= DATE '2026-12-01'",
    ),
    ("Prakash Hegde", PG, "SELECT underwriting_model, COUNT(*) FROM loan_applications GROUP BY 1"),
    (
        "Nikhil Fernandes",
        MY,
        "SELECT failure_reason, COUNT(*) AS failed FROM upi_transactions "
        "WHERE status = 'Failed' AND txn_date = DATE '2026-12-24' GROUP BY 1 ORDER BY 2 DESC",
    ),
    (
        "Tejas Patil",
        MY,
        "SELECT txn_date, COUNT(*) AS payments, ROUND(SUM(status = 'Success') / COUNT(*), 4) AS rate "
        "FROM upi_transactions WHERE txn_date BETWEEN '2026-06-12' AND '2026-06-16' GROUP BY txn_date",
    ),
    (
        "Ayesha Khan",
        MY,
        "SELECT dispute_type, status, COUNT(*) FROM disputes WHERE raised_on >= '2026-11-01' "
        "GROUP BY 1, 2 ORDER BY 1, 2",
    ),
    ("Deepa Venkatesh", PLANF, "SELECT month, profit_before_tax FROM Finance_plan_FY_Profit_and_loss ORDER BY month"),
    ("Omkar Deshpande", PARTF, "SELECT status, COUNT(*) AS shops FROM BNPL_partner_shops GROUP BY status"),
    # the failures
    ("Varun Bhatia", PG, "SELECT product, SUM(amount) FROM loans WHERE disbursal_on >= DATE '2026-11-01' GROUP BY 1"),
    ("Rhea Dsouza", PG, "SELECT bureau_band, COUNT(*) FROM loan_application GROUP BY 1"),
    (
        "Nikhil Fernandes",
        MY,
        "SELECT DATE_TRUNC('month', txn_date) AS month, COUNT(*) FROM upi_transactions GROUP BY 1",
    ),
    ("Ayesha Khan", MY, "SELECT * FROM disputes WHERE status = 'Open' ORDER BY raised_on DESC LIMT 50"),
    ("Nikhil Fernandes", PG, "SELECT zone_name, COUNT(*) FROM loans GROUP BY zone_name"),
]

# Verified answers: (question, who wrote it, dataset, SQL over the dataset, note). Varun verifies Zoya's and Ishita's;
# Zoya verifies Varun's.
VERIFIED: list[tuple[str, str, str, str, str]] = [
    (
        "What is the loan book today?",
        "Varun Bhatia",
        "Loan book",
        "SELECT SUM(principal_outstanding) AS loan_book FROM dataset",
        "Principal still owed on every loan, all products and zones. Excludes interest and written-off loans.",
    ),
    (
        "What share of the book is 30+ DPD?",
        "Zoya Sheikh",
        "Loan book",
        "SELECT SUM(outstanding_30_plus) / SUM(principal_outstanding) AS par30 FROM dataset",
        "PAR 30: principal of loans more than 30 days past due, over the whole loan book. Risk's headline number.",
    ),
    (
        "What was collection efficiency last month?",
        "Zoya Sheikh",
        "EMI collections",
        "SELECT SUM(collected) / SUM(emi_amount) AS efficiency FROM dataset "
        "WHERE due_date >= DATE '2026-11-01' AND due_date < DATE '2026-12-01'",
        "EMIs that fell due in November: collected (capped at each EMI) over the EMI amount due.",
    ),
    (
        "What is the approval rate on Scorecard v4?",
        "Ishita Chawla",
        "Loan applications",
        "SELECT SUM(approved) * 1.0 / SUM(decided) AS approval_rate FROM dataset "
        "WHERE underwriting_model = 'Scorecard v4'",
        "Approved over decided applications since v4 took over on 1 April 2026. Withdrawn applications don't count.",
    ),
]
