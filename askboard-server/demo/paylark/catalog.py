"""Paylark Finance's datasets, as its analysts wrote them: who made each one, what it holds, its SQL and its metrics.

build.py makes them through the API. `{table:Source}`, `{sheet:Source:Sheet}` and `{coll:Source:collection}` are
filled in with the table name Askboard gave an uploaded file or copied collection.

Every lending dataset carries the zone head's and the zone's collections manager's email, so one row rule can keep
each zonal person to their own zone (build.py policies). The files and the copied app events can't join the zones
table, so their SQL writes the same two emails from the zone name (ZONE_EMAILS).
"""

from __future__ import annotations

from team import ZONE_PEOPLE, email_of

LENDING, PAYMENTS, APP = "Paylark Lending", "Paylark Payments", "Paylark App"
PARTNERS, PLAN, RULES = "BNPL partner shops", "Finance plan FY", "Fraud rules"
TODAY = "2026-12-25"  # the last day of data


def _zone_case(column: str, which: int) -> str:
    whens = " ".join(f"WHEN '{zone}' THEN '{email_of(people[which])}'" for zone, people in ZONE_PEOPLE.items())
    return f"CASE {column} {whens} END"


ZONE_EMAILS = (
    f"{_zone_case('zone_name', 0)} AS zone_head_email,\n"
    f"       {_zone_case('zone_name', 1)} AS collections_manager_email"
)
JOIN_ZONES = "z.zone_head_email, z.collections_manager_email"

# How each metric reads: d3-format text, as the charts read it. "$" is the workspace currency (rupees here);
# "$s" writes lakh and crore ("₹9.7 L", "₹111.2 Cr"), "$,.0f" whole rupees, ",.1f h" a number with a unit.
FORMATS = {
    "money": "$s",
    "rupees": "$,.0f",
    "percent": ".1%",
    "number": ",.0f",
    "hours": ",.1f h",
    "days": ",.1f days",
}

# Bucket names that sort in the right order ("0 DPD (current)" before "1-30 DPD" and so on).
BUCKET = """CASE {col} WHEN 'Current' THEN '0 DPD (current)' WHEN '1-30' THEN '1-30 DPD'
            WHEN '31-60' THEN '31-60 DPD' WHEN '61-90' THEN '61-90 DPD' WHEN '90+' THEN '90+ DPD'
            ELSE {col} END"""

Metric = tuple[str, str, str, str]  # key, label, formula, format
# name -> (made by, source, description, SQL, metrics)
DATASETS: dict[str, tuple[str, str, str, str, list[Metric]]] = {
    # --- Lending -----------------------------------------------------------------------------------------------------
    "Loan book": (
        "Varun Bhatia",
        LENDING,
        "One row per loan ever disbursed, with what is still owed and how late it is today. principal_outstanding is "
        "the principal still to be repaid; 30+ DPD counts loans more than 30 days past due.",
        f"""SELECT l.loan_id, l.loan_ref, l.product, l.channel, l.partner_name, l.zone_name, l.city, l.state,
       l.disbursed_on, l.vintage_month, l.amount, l.tenure_months, l.interest_rate, l.processing_fee, l.emi_amount,
       l.risk_grade, l.bureau_band, l.underwriting_model, l.status, l.closed_on, l.principal_outstanding,
       l.current_dpd, {BUCKET.format(col="l.dpd_bucket")} AS dpd_bucket, l.is_npa, l.written_off_amount,
       CASE WHEN l.status = 'Active' THEN 1 ELSE 0 END AS active_loan,
       CASE WHEN l.current_dpd > 30 THEN l.principal_outstanding ELSE 0 END AS outstanding_30_plus,
       CASE WHEN l.current_dpd > 90 THEN l.principal_outstanding ELSE 0 END AS outstanding_90_plus,
       l.amount * l.interest_rate / 100 AS rate_weight,
       {JOIN_ZONES}
FROM loans l
JOIN zones z ON z.zone_name = l.zone_name""",
        [
            ("loan_book", "Loan book", "SUM([principal_outstanding])", "money"),
            ("disbursed", "Disbursed", "SUM([amount])", "money"),
            ("loans_disbursed", "Loans disbursed", "COUNT(*)", "number"),
            ("active_loans", "Active loans", "SUM([active_loan])", "number"),
            ("par30", "30+ DPD", "SUM([outstanding_30_plus]) / NULLIF(SUM([principal_outstanding]), 0)", "percent"),
            ("gnpa", "Gross NPA", "SUM([outstanding_90_plus]) / NULLIF(SUM([principal_outstanding]), 0)", "percent"),
            ("avg_rate", "Average rate", "SUM([rate_weight]) / NULLIF(SUM([amount]), 0)", "percent"),
            ("avg_ticket", "Average loan size", "SUM([amount]) / NULLIF(COUNT(*), 0)", "rupees"),
            ("written_off", "Written off", "SUM([written_off_amount])", "money"),
        ],
    ),
    "Loan applications": (
        "Rhea Dsouza",
        LENDING,
        "Every loan application since January 2025 and what was decided. Scorecard v4 decides everything applied "
        "for from 1 April 2026. turnaround_hours is the time from applying to a decision.",
        f"""SELECT a.application_id, a.application_ref, a.applied_at, a.applied_on, a.product, a.channel,
       a.partner_name, a.zone_name, a.city, a.state, a.requested_amount, a.tenure_months, a.bureau_score,
       a.bureau_band, a.income_band, a.underwriting_model, a.risk_grade, a.auto_decision, a.decision,
       a.decision_reason, a.decided_at, a.turnaround_hours, a.status,
       CASE WHEN a.auto_decision THEN 'Automatic' ELSE 'Manual review' END AS decision_route,
       1 AS applied,
       CASE WHEN a.decision IN ('Approved', 'Declined') THEN 1 ELSE 0 END AS decided,
       CASE WHEN a.decision = 'Approved' THEN 1 ELSE 0 END AS approved,
       CASE WHEN a.status = 'Disbursed' THEN 1 ELSE 0 END AS disbursed,
       {JOIN_ZONES}
FROM loan_applications a
JOIN zones z ON z.zone_name = a.zone_name""",
        [
            ("applications", "Applications", "COUNT(*)", "number"),
            ("approval_rate", "Approval rate", "SUM([approved]) / NULLIF(SUM([decided]), 0)", "percent"),
            ("take_up", "Approved and disbursed", "SUM([disbursed]) / NULLIF(SUM([approved]), 0)", "percent"),
            ("avg_tat", "Hours to a decision", "AVG([turnaround_hours])", "hours"),
            ("requested", "Amount asked for", "SUM([requested_amount])", "money"),
        ],
    ),
    "EMI collections": (
        "Zoya Sheikh",
        LENDING,
        "Every EMI that has fallen due, what was collected against it and when. collected counts up to the EMI "
        "amount, so paying arrears doesn't push a month above 100%.",
        f"""SELECT e.emi_id, l.loan_ref, l.product, l.zone_name, l.city, e.installment_no, e.due_date, e.emi_amount,
       e.amount_paid, LEAST(e.amount_paid, e.emi_amount) AS collected, e.paid_on, e.payment_mode, e.days_late,
       e.emi_status, CASE WHEN e.emi_status = 'Paid on time' THEN 1 ELSE 0 END AS paid_on_time,
       {JOIN_ZONES}
FROM emi_schedule e
JOIN loans l ON l.loan_id = e.loan_id
JOIN zones z ON z.zone_name = l.zone_name
WHERE e.due_date <= DATE '{TODAY}'""",
        [
            ("emis", "EMIs due", "COUNT(*)", "number"),
            ("emi_due", "EMI amount due", "SUM([emi_amount])", "money"),
            ("emi_collected", "Collected", "SUM([collected])", "money"),
            (
                "collection_efficiency",
                "Collection efficiency",
                "SUM([collected]) / NULLIF(SUM([emi_amount]), 0)",
                "percent",
            ),
            ("on_time_rate", "Paid on time", "SUM([paid_on_time]) / NULLIF(COUNT(*), 0)", "percent"),
        ],
    ),
    "Collections actions": (
        "Zoya Sheikh",
        LENDING,
        "Every call, field visit and legal notice on an overdue loan, and what came of it. A promise to pay (PTP) "
        "is kept when the borrower pays the promised amount by the promised date.",
        f"""SELECT c.action_id, l.loan_ref, l.product, c.zone_name, c.city, c.action_date, c.action_type, c.agent_team,
       c.dpd_at_action,
       CASE WHEN c.dpd_at_action <= 30 THEN '1-30 DPD' WHEN c.dpd_at_action <= 60 THEN '31-60 DPD'
            WHEN c.dpd_at_action <= 90 THEN '61-90 DPD' ELSE '90+ DPD' END AS dpd_bucket_at_action,
       c.outcome, c.promised_amount, c.promise_date, c.promise_kept,
       CASE WHEN c.outcome = 'Promise to pay' THEN 1 ELSE 0 END AS promise_made,
       CASE WHEN c.outcome = 'Promise to pay' AND c.promise_kept THEN 1 ELSE 0 END AS promise_was_kept,
       c.amount_recovered, {JOIN_ZONES}
FROM collection_actions c
JOIN loans l ON l.loan_id = c.loan_id
JOIN zones z ON z.zone_name = c.zone_name""",
        [
            ("actions", "Actions", "COUNT(*)", "number"),
            ("promises", "Promises to pay", "SUM([promise_made])", "number"),
            ("ptp_kept_rate", "Promises kept", "SUM([promise_was_kept]) / NULLIF(SUM([promise_made]), 0)", "percent"),
            ("recovered", "Recovered", "SUM([amount_recovered])", "money"),
        ],
    ),
    "Loan book by DPD bucket": (
        "Zoya Sheikh",
        LENDING,
        "The loan book at each month end, split by zone, product and how many days past due (DPD) the loans were. "
        "The current month is as of 25 December 2026.",
        f"""SELECT s.snapshot_month, s.zone_name, s.product, {BUCKET.format(col="s.dpd_bucket")} AS dpd_bucket,
       s.bucket_order, s.loans, s.principal_outstanding,
       CASE WHEN s.dpd_bucket IN ('31-60', '61-90', '90+') THEN s.principal_outstanding ELSE 0 END
           AS outstanding_30_plus,
       {JOIN_ZONES}
FROM dpd_snapshots s
JOIN zones z ON z.zone_name = s.zone_name""",
        [
            ("outstanding", "Loan book", "SUM([principal_outstanding])", "money"),
            ("bucket_loans", "Loans", "SUM([loans])", "number"),
            (
                "par30_share",
                "30+ DPD",
                "SUM([outstanding_30_plus]) / NULLIF(SUM([principal_outstanding]), 0)",
                "percent",
            ),
        ],
    ),
    "Vintage curves": (
        "Varun Bhatia",
        LENDING,
        "For each month's disbursals (a vintage): the share of money that has ever been 30+ days past due, by "
        "months on book. Vintages from April 2026 were approved on Scorecard v4.",
        f"""SELECT v.vintage_month,
       CAST(EXTRACT(YEAR FROM v.vintage_month) AS TEXT) || ' Q' || CAST(EXTRACT(QUARTER FROM v.vintage_month) AS TEXT)
           AS vintage_quarter,
       CASE WHEN v.vintage_month >= DATE '2026-04-01' THEN 'Scorecard v4' ELSE 'Scorecard v3' END AS scorecard,
       v.product, v.zone_name, v.months_on_book, v.loans_disbursed, v.amount_disbursed, v.loans_30_plus,
       v.amount_30_plus, {JOIN_ZONES}
FROM vintage_curves v
JOIN zones z ON z.zone_name = v.zone_name""",
        [
            ("ever_30", "Ever 30+ DPD", "SUM([amount_30_plus]) / NULLIF(SUM([amount_disbursed]), 0)", "percent"),
            ("vintage_disbursed", "Disbursed", "SUM([amount_disbursed])", "money"),
        ],
    ),
    "Roll rates": (
        "Zoya Sheikh",
        LENDING,
        "How loans moved between DPD buckets from one month end to the next: from_bucket last month, to_bucket "
        "this month. moved is 1 when a loan changed bucket.",
        f"""SELECT r.snapshot_month, r.product, r.zone_name, {BUCKET.format(col="r.from_bucket")} AS from_bucket,
       {BUCKET.format(col="r.to_bucket")} AS to_bucket, r.loans, r.principal_outstanding,
       CASE WHEN r.from_bucket <> r.to_bucket THEN 1 ELSE 0 END AS moved,
       {JOIN_ZONES}
FROM roll_rates r
JOIN zones z ON z.zone_name = r.zone_name""",
        [
            ("roll_loans", "Loans", "SUM([loans])", "number"),
            ("roll_amount", "Principal", "SUM([principal_outstanding])", "money"),
        ],
    ),
    "Borrower loans": (
        "Omkar Deshpande",
        LENDING,
        "Each loan with its borrower. Holds personal data: borrower phone, masked PAN and monthly income are seen "
        "only by Credit Underwriting and Collections (access rule).",
        f"""SELECT l.loan_ref, b.customer_ref, b.gender, b.age, b.occupation, b.kyc_mode, b.acquisition_channel,
       b.monthly_income, b.income_band, b.bureau_score, b.bureau_band, b.pan_masked, b.phone_masked AS borrower_phone,
       l.product, l.zone_name, l.city, l.disbursed_on, l.amount, l.emi_amount, l.principal_outstanding,
       l.current_dpd, {BUCKET.format(col="l.dpd_bucket")} AS dpd_bucket, l.status, {JOIN_ZONES}
FROM loans l
JOIN borrowers b ON b.borrower_id = l.borrower_id
JOIN zones z ON z.zone_name = l.zone_name""",
        [
            ("borrowers", "Borrowers", "DISTINCTCOUNT([customer_ref])", "number"),
            ("borrower_book", "Loan book", "SUM([principal_outstanding])", "money"),
        ],
    ),
    "Disbursals by city": (
        "Varun Bhatia",
        LENDING,
        "Each city we lend in, with its place on the map: loans, money disbursed, what is still owed, the average "
        "loan and rate, and the share 30+ days past due.",
        f"""SELECT l.city, l.state, l.zone_name, ci.latitude, ci.longitude,
       COUNT(*) AS loans, SUM(l.amount) AS disbursed, SUM(l.principal_outstanding) AS outstanding,
       ROUND(CAST(AVG(l.amount) AS NUMERIC), 0) AS avg_ticket,
       ROUND(CAST(SUM(l.amount * l.interest_rate) / NULLIF(SUM(l.amount), 0) AS NUMERIC), 2) AS avg_rate_pct,
       ROUND(CAST(100.0 * SUM(CASE WHEN l.current_dpd > 30 THEN l.principal_outstanding ELSE 0 END)
             / NULLIF(SUM(l.principal_outstanding), 0) AS NUMERIC), 2) AS par30_pct,
       {JOIN_ZONES}
FROM loans l
JOIN cities ci ON ci.city = l.city
JOIN zones z ON z.zone_name = l.zone_name
GROUP BY l.city, l.state, l.zone_name, ci.latitude, ci.longitude, z.zone_head_email, z.collections_manager_email""",
        [("city_disbursed", "Disbursed", "SUM([disbursed])", "money")],
    ),
    # --- Paylark Pay -------------------------------------------------------------------------------------------------
    "UPI payments": (
        "Omkar Deshpande",
        PAYMENTS,
        "Every UPI payment to a Paylark Pay merchant since the launch on 15 February 2025, with the payer's bank and "
        "app and why a payment failed. Payments value counts successful payments only.",
        """SELECT t.txn_id, t.txn_ref, t.txn_ts, t.txn_date, HOUR(t.txn_ts) AS hour_of_day, t.payer_bank, t.payer_app,
       t.payer_device_os, t.amount, t.status, t.failure_reason, t.response_code, t.is_fraud_ring,
       CASE WHEN t.status = 'Success' THEN 1 ELSE 0 END AS is_success,
       CASE WHEN t.status = 'Failed' THEN 1 ELSE 0 END AS is_failed,
       CASE WHEN t.status = 'Success' THEN t.amount ELSE 0 END AS success_amount,
       m.merchant_code, m.merchant_name, m.category, m.city, m.zone_name, m.merchant_tier, m.qr_type
FROM upi_transactions t
JOIN merchants m ON m.merchant_id = t.merchant_id""",
        [
            ("payments", "Payments", "COUNT(*)", "number"),
            ("tpv", "Payments value", "SUM([success_amount])", "money"),
            ("success_rate", "Success rate", "SUM([is_success]) / NULLIF(COUNT(*), 0)", "percent"),
            ("failed_payments", "Failed payments", "SUM([is_failed])", "number"),
            ("avg_payment", "Average payment", "SUM([success_amount]) / NULLIF(SUM([is_success]), 0)", "rupees"),
        ],
    ),
    "Merchants": (
        "Omkar Deshpande",
        PAYMENTS,
        "Every Paylark Pay merchant, where it is on the map and what it took in the last 90 days.",
        """SELECT m.merchant_id, m.merchant_code, m.merchant_name, m.category, m.city, m.state, m.zone_name, m.latitude,
       m.longitude, m.onboarded_on, m.qr_type, m.merchant_tier, m.mdr_pct, m.kyc_status, m.risk_tier, m.status,
       CASE WHEN m.status = 'Active' THEN 1 ELSE 0 END AS is_active,
       COALESCE(p.payments, 0) AS payments_90d, COALESCE(p.tpv, 0) AS tpv_90d
FROM merchants m
LEFT JOIN (
  SELECT merchant_id, COUNT(*) AS payments, SUM(amount) AS tpv
  FROM upi_transactions
  WHERE status = 'Success' AND txn_date > DATE_SUB(DATE '2026-12-25', INTERVAL 90 DAY)
  GROUP BY merchant_id
) p ON p.merchant_id = m.merchant_id""",
        [
            ("merchants", "Merchants", "COUNT(*)", "number"),
            ("active_merchants", "Active merchants", "SUM([is_active])", "number"),
            ("merchant_tpv", "Payments value, 90 days", "SUM([tpv_90d])", "money"),
        ],
    ),
    "Merchant settlements": (
        "Omkar Deshpande",
        PAYMENTS,
        "Weekly payouts to merchants: what they took, the MDR fee and GST we kept, and what we paid them. "
        "'Held - fraud review' payouts were stopped while the September 2026 fraud ring was checked.",
        """SELECT s.settlement_id, s.settlement_ref, s.period_start, s.period_end, s.settled_on, s.txn_count,
       s.gross_amount, s.mdr_fee, s.gst_on_fee, s.net_settled, s.status, s.delay_days,
       CASE WHEN s.status = 'Settled late' THEN 1 ELSE 0 END AS was_late,
       m.merchant_code, m.merchant_name, m.category, m.city, m.zone_name, m.merchant_tier
FROM settlements s
JOIN merchants m ON m.merchant_id = s.merchant_id""",
        [
            ("settled_gross", "Taken by merchants", "SUM([gross_amount])", "money"),
            ("mdr_income", "MDR income", "SUM([mdr_fee])", "money"),
            ("net_paid", "Paid to merchants", "SUM([net_settled])", "money"),
            ("late_share", "Paid late", "SUM([was_late]) / NULLIF(COUNT(*), 0)", "percent"),
        ],
    ),
    "Disputes and chargebacks": (
        "Omkar Deshpande",
        PAYMENTS,
        "Every dispute a customer raised on a Paylark Pay payment, how it ended and how many days it took. A "
        "chargeback is money taken back from the merchant.",
        """SELECT d.dispute_id, d.dispute_ref, d.raised_at, d.raised_on, d.dispute_type, d.amount, d.status,
       d.resolved_on, d.tat_days, CASE WHEN d.status = 'Open' THEN 1 ELSE 0 END AS is_open,
       CASE WHEN d.tat_days <= 30 THEN 1 ELSE 0 END AS resolved_within_30,
       CASE WHEN d.status = 'Chargeback accepted' THEN d.amount ELSE 0 END AS chargeback_amount,
       t.payer_bank, t.payer_app, t.is_fraud_ring, m.merchant_code, m.merchant_name, m.category, m.city, m.zone_name
FROM disputes d
JOIN upi_transactions t ON t.txn_id = d.txn_id
JOIN merchants m ON m.merchant_id = d.merchant_id""",
        [
            ("disputes", "Disputes", "COUNT(*)", "number"),
            ("open_disputes", "Open disputes", "SUM([is_open])", "number"),
            ("avg_tat", "Days to resolve", "AVG([tat_days])", "days"),
            (
                "within_30",
                "Resolved within 30 days",
                "SUM([resolved_within_30]) / NULLIF(COUNT([tat_days]), 0)",
                "percent",
            ),
            ("chargebacks", "Chargebacks", "SUM([chargeback_amount])", "money"),
            ("disputed", "Disputed amount", "SUM([amount])", "money"),
        ],
    ),
    # --- The app (MongoDB, copied) ------------------------------------------------------------------------------------
    "App onboarding journeys": (
        "Omkar Deshpande",
        APP,
        "One row per journey in the Paylark app, from install to accepting a loan offer, with how far it got. "
        "App version 4.2 (6 May 2026) brought the new video KYC screen.",
        """SELECT journey_id, MIN(ts) AS started_at, CAST(MIN(ts) AS DATE) AS started_on,
       ANY_VALUE(product_interest) AS product, ANY_VALUE(channel) AS channel, ANY_VALUE(device_os) AS phone_os,
       ANY_VALUE(device_model) AS phone_model, ANY_VALUE(device_app_version) AS app_version,
       ANY_VALUE(location_city) AS city, ANY_VALUE(location_state) AS state, ANY_VALUE(location_zone) AS zone_name,
       ANY_VALUE(kyc_mode) AS kyc_mode, MAX(offer_amount) AS offer_amount,
       MAX(CASE WHEN event = 'app_install' THEN 1 ELSE 0 END) AS installed_app,
       MAX(CASE WHEN event = 'signup' THEN 1 ELSE 0 END) AS signed_up,
       MAX(CASE WHEN event = 'kyc_started' THEN 1 ELSE 0 END) AS started_kyc,
       MAX(CASE WHEN event = 'kyc_completed' THEN 1 ELSE 0 END) AS completed_kyc,
       MAX(CASE WHEN event = 'bureau_pulled' THEN 1 ELSE 0 END) AS bureau_checked,
       MAX(CASE WHEN event = 'offer_shown' THEN 1 ELSE 0 END) AS saw_offer,
       MAX(CASE WHEN event = 'offer_accepted' THEN 1 ELSE 0 END) AS accepted_offer
FROM {coll:Paylark App:onboarding_events}
GROUP BY journey_id""",
        [
            ("journeys", "Journeys", "COUNT(*)", "number"),
            ("kyc_completion", "KYC completed", "SUM([completed_kyc]) / NULLIF(SUM([started_kyc]), 0)", "percent"),
            ("offer_acceptance", "Offers accepted", "SUM([accepted_offer]) / NULLIF(SUM([saw_offer]), 0)", "percent"),
        ],
    ),
    # --- Uploaded files ----------------------------------------------------------------------------------------------
    "BNPL partner shops": (
        "Omkar Deshpande",
        PARTNERS,
        "The shops that offer Paylark BNPL at checkout: commission we pay them, the subvention they pay us on 0% "
        "plans, and their monthly sales target. Kept by Credit in a spreadsheet and uploaded each month.",
        f"""SELECT partner_id, partner_name, category, city, state, zone_name, onboarded_on, commission_pct,
       subvention_pct, monthly_gmv_target_inr AS monthly_gmv_target, status, latitude, longitude,
       {ZONE_EMAILS}
FROM {{table:BNPL partner shops}}""",
        [
            ("partners", "Partner shops", "COUNT(*)", "number"),
            ("gmv_target", "Monthly sales target", "SUM([monthly_gmv_target])", "money"),
        ],
    ),
    "Disbursal targets": (
        "Deepa Venkatesh",
        PLAN,
        "The disbursal plan for each zone and product, month by month, and what was actually disbursed (to "
        "November 2026). From the finance workbook.",
        "SELECT CAST(month || '-01' AS DATE) AS month, financial_year, zone_name, product, target_amount, "
        f"""actual_amount,
       actual_amount - target_amount AS variance, {ZONE_EMAILS}
FROM {{sheet:Finance plan FY:Disbursal targets}}""",
        [
            ("target", "Target", "SUM([target_amount])", "money"),
            ("actual", "Actual", "SUM([actual_amount])", "money"),
            ("attainment", "Against target", "SUM([actual_amount]) / NULLIF(SUM([target_amount]), 0)", "percent"),
        ],
    ),
    "Collections targets": (
        "Deepa Venkatesh",
        PLAN,
        "Each zone's EMI due, the collection efficiency it was asked for, and what it collected, month by month.",
        f"""SELECT CAST(month || '-01' AS DATE) AS month, financial_year, zone_name, emi_due_amount, target_efficiency,
       collected_amount, emi_due_amount * target_efficiency AS target_collection, {ZONE_EMAILS}
FROM {{sheet:Finance plan FY:Collections targets}}""",
        [
            (
                "target_eff",
                "Target efficiency",
                "SUM([target_collection]) / NULLIF(SUM([emi_due_amount]), 0)",
                "percent",
            ),
            (
                "actual_eff",
                "Actual efficiency",
                "SUM([collected_amount]) / NULLIF(SUM([emi_due_amount]), 0)",
                "percent",
            ),
        ],
    ),
    "Opex budget vs actual": (
        "Deepa Venkatesh",
        PLAN,
        "Operating costs against budget by department and cost head, month by month. variance is actual less "
        "budget: above zero is overspend.",
        "SELECT CAST(month || '-01' AS DATE) AS month, financial_year, department, cost_head, budget_amount, "
        """actual_amount,
       actual_amount - budget_amount AS variance
FROM {sheet:Finance plan FY:Opex budget}""",
        [
            ("budget_total", "Budget", "SUM([budget_amount])", "money"),
            ("actual_total", "Actual", "SUM([actual_amount])", "money"),
            ("variance_total", "Over or under budget", "SUM([variance])", "money"),
        ],
    ),
    "Profit and loss": (
        "Deepa Venkatesh",
        PLAN,
        "The monthly profit and loss from the finance workbook. Cost of funds is the interest we pay our lenders, "
        "about 10.5% a year on the loan book; credit cost is provisions and write-offs.",
        """SELECT CAST(month || '-01' AS DATE) AS month, financial_year, interest_income, fee_income, payments_revenue,
       interest_income + fee_income + payments_revenue AS total_income, cost_of_funds, credit_cost,
       operating_expenses, profit_before_tax
FROM {sheet:Finance plan FY:Profit and loss}""",
        [
            ("pbt", "Profit before tax", "SUM([profit_before_tax])", "money"),
            ("income", "Total income", "SUM([total_income])", "money"),
            ("funding_cost", "Cost of funds", "SUM([cost_of_funds])", "money"),
        ],
    ),
    "Fraud rules": (
        "Omkar Deshpande",
        RULES,
        "The fraud rules that check every application and payment: how often each fired, how many hits were real "
        "fraud (precision) and the money it saved. Exported from the rules engine every Monday.",
        """SELECT rule_id, rule_name, description, product_scope, action, severity, created_on, owner, status,
       hits_total, hits_last_30_days, confirmed_fraud, precision_pct, amount_saved_inr AS amount_saved
FROM {table:Fraud rules}""",
        [
            ("rule_hits", "Hits", "SUM([hits_total])", "number"),
            ("saved", "Money saved", "SUM([amount_saved])", "money"),
        ],
    ),
}

# Most column names read well with the underscores taken out ("bureau_band" is "Bureau band"); these need their own.
COLUMN_LABELS = {
    "amount_saved": "Money saved",
    "avg_rate_pct": "Average rate %",
    "avg_ticket": "Average loan size",
    "borrower_phone": "Borrower phone",
    "bureau_checked": "Bureau checked",
    "collections_manager_email": "Collections manager email",
    "current_dpd": "Days past due",
    "dpd_at_action": "Days past due at the action",
    "dpd_bucket": "DPD bucket",
    "dpd_bucket_at_action": "DPD bucket at the action",
    "emi_amount": "EMI",
    "emi_due_amount": "EMI due",
    "emi_status": "EMI status",
    "is_npa": "NPA",
    "monthly_gmv_target": "Monthly sales target",
    "outstanding_30_plus": "Outstanding, 30+ DPD",
    "outstanding_90_plus": "Outstanding, 90+ DPD",
    "pan_masked": "PAN (masked)",
    "par30_pct": "30+ DPD %",
    "payments_90d": "Payments, 90 days",
    "principal_outstanding": "Principal outstanding",
    "rate_weight": "Rate weight",
    "tat_days": "Days to resolve",
    "tpv_90d": "Payments value, 90 days",
    "turnaround_hours": "Hours to a decision",
    "txn_ts": "Paid at",
    "txn_date": "Payment date",
    "txn_ref": "UPI reference",
    "txn_id": "Payment ID",
    "zone_name": "Zone",
}
WORDS = {
    "id": "ID",
    "emi": "EMI",
    "emis": "EMIs",
    "mdr": "MDR",
    "gst": "GST",
    "kyc": "KYC",
    "upi": "UPI",
    "dpd": "DPD",
    "os": "OS",
    "pct": "%",
    "avg": "Average",
    "ptp": "PTP",
    "qr": "QR",
    "gmv": "GMV",
    "inr": "(₹)",
}


def column_label(name: str) -> str:
    if name in COLUMN_LABELS:
        return COLUMN_LABELS[name]
    text = " ".join(WORDS.get(word, word) for word in name.split("_"))
    return text[:1].upper() + text[1:]


def metric_pattern(fmt: str) -> str:
    return FORMATS.get(fmt, fmt)
