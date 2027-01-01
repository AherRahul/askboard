"""Paylark's Data glossary and Python editor scripts (sample data for local development only).

build.py `glossary` writes the table and column descriptions, with the business terms each team uses; build.py
`python` saves the three Python editor scripts and runs each once.
"""

from __future__ import annotations

from queries import MY, PG

Col = tuple[str, str, str]  # name, label, description
# source -> (schema, {table: (description, [columns])}); Omkar keeps the glossary with Risk and Payments
GLOSSARY: dict[str, tuple[str, dict[str, tuple[str, list[Col]]]]] = {
    "Paylark Lending": ("public", {
        "loans": (
            "One row per loan: personal loans (PL), BNPL at partner shops and MSME loans. Principal outstanding is "
            "what the borrower still owes, before interest. DPD (days past due) counts days since the oldest unpaid "
            "EMI. PAR 30 is the share of principal more than 30 days past due; GNPA (gross non-performing assets) "
            "the share 90 or more days past due.",
            [("principal_outstanding", "Principal outstanding", "Principal still owed today, in rupees."),
             ("current_dpd", "Current DPD", "Days past due today; 0 when the borrower is up to date."),
             ("dpd_bucket", "DPD bucket", "0 (current), 1-30, 31-60, 61-90 or 90+."),
             ("status", "Status", "Active, Closed or Written off.")],
        ),
        "borrowers": (
            "One row per borrower. Personal data: masked PAN, masked phone and monthly income are seen only by "
            "Credit Underwriting and Collections (access rule). FOIR (fixed obligations to income ratio) is EMIs "
            "over monthly income; the credit policy caps it at 50%.",
            [("bureau_score", "Bureau score", "Credit bureau score when the borrower first applied (300 to 900)."),
             ("bureau_band", "Bureau band", "Under 650, 650-699, 700-749 or 750 and above."),
             ("kyc_mode", "KYC mode", "Video KYC, Aadhaar e-KYC or in-person at a partner shop."),
             ("pan_masked", "PAN (masked)", "Only the last four characters show.")],
        ),
        "loan_applications": (
            "Every application and its decision. Scorecard v3 decided applications until 31 March 2026; Scorecard v4 "
            "decides everything applied for from 1 April 2026 (adds bank-statement income, recent enquiries and the "
            "age of the phone number). Approval rate is approved over decided; withdrawn applications don't count.",
            [("underwriting_model", "Underwriting model", "Scorecard v3 or Scorecard v4."),
             ("decision_reason", "Decision reason", "Why an application was declined, or 'Fraud rule hit'."),
             ("turnaround_hours", "Hours to a decision", "From the application to the decision, in hours."),
             ("auto_decision", "Decided automatically", "False when an underwriter reviewed it (a manual review).")],
        ),
        "emi_schedule": (
            "Every EMI (equated monthly instalment) of every loan. Most EMIs are collected by NACH (an automatic bank "
            "debit mandate). Collection efficiency is collected over EMI due, counting at most the EMI amount, so "
            "arrears paid late don't push a month above 100%.",
            [("emi_amount", "EMI amount", "The instalment due, in rupees."),
             ("amount_paid", "Amount paid", "What the borrower paid against this EMI, arrears included."),
             ("payment_mode", "Payment mode", "NACH, UPI, cash at a branch or field collection.")],
        ),
        "collection_actions": (
            "Calls, field visits and legal notices on overdue loans. PTP (promise to pay): the borrower promises an "
            "amount by a date; it is kept when they pay it by then. Field visits stopped in flooded East districts in "
            "July and August 2026.",
            [("outcome", "Outcome", "Promise to pay, Paid in full, Could not reach, Refused and others."),
             ("promise_kept", "Promise kept", "True when the promised amount came in by the promised date."),
             ("agent_team", "Team", "Tele-calling, field or legal.")],
        ),
        "dpd_snapshots": (
            "The loan book at each month end by zone, product and DPD bucket. The current month is as of 25 "
            "December 2026. Roll rate: the share of loans that move to a worse bucket by the next month end.",
            [("snapshot_month", "Month end", "The first day of the month the snapshot closes."),
             ("principal_outstanding", "Principal outstanding", "Principal in this bucket at the month end.")],
        ),
        "vintage_curves": (
            "A vintage is one month's disbursals. MOB (months on book) counts months since disbursal. Ever 30+ is "
            "the share of the vintage's money that has ever been more than 30 days past due by that month on book.",
            [("vintage_month", "Vintage", "The month the loans were disbursed."),
             ("months_on_book", "Months on book", "0 to 24.")],
        ),
    }),
    "Paylark Payments": ("paylark_payments", {
        "upi_transactions": (
            "Every UPI payment to a Paylark Pay merchant since the 15 February 2025 launch. TPV (total payment "
            "value) counts successful payments only. The sponsor bank's switch outage on 14 June 2026 shows as "
            "failures with response code U31.",
            [("payer_bank", "Payer's bank", "The bank of the person paying."),
             ("failure_reason", "Failure reason", "Empty for successful payments."),
             ("is_fraud_ring", "Fraud ring", "1 for payments through the three shops in the September 2026 ring.")],
        ),
        "merchants": (
            "Paylark Pay merchants. MDR (merchant discount rate) is the fee we keep on each payment; most UPI "
            "payments under 2,000 rupees carry no MDR.",
            [("mdr_pct", "MDR", "Merchant discount rate, as a percentage of the payment."),
             ("risk_tier", "Risk tier", "Low, Medium or High, set at onboarding and reviewed by Fraud & Disputes.")],
        ),
        "settlements": (
            "Weekly payouts to merchants: what they took, our MDR fee and GST on it, and what we paid them. 'Held - "
            "fraud review' payouts were stopped while the September 2026 fraud ring was checked.",
            [("delay_days", "Days late", "Days after the promised payout date; 0 when on time.")],
        ),
        "disputes": (
            "Disputes customers raised on payments. A chargeback is money taken back from the merchant. The RBI "
            "turnaround rule we track is closing a dispute within 30 days.",
            [("tat_days", "Days to resolve", "Days from raising to closing; empty while open."),
             ("dispute_type", "Type", "Fraudulent transaction, Goods not received, Duplicate debit and others.")],
        ),
    }),
}  # fmt: skip

VINTAGE_SQL = (
    "SELECT vintage_month, months_on_book, SUM(amount_disbursed) AS disbursed, SUM(amount_30_plus) AS ever_30\n"
    """FROM vintage_curves
WHERE months_on_book <= 9 AND vintage_month >= DATE '2025-07-01'
GROUP BY vintage_month, months_on_book"""
)
VINTAGE_CODE = """import matplotlib.pyplot as plt
import pandas as pd

# Ever 30+ DPD by months on book: loans decided on Scorecard v3 against v4 (vintages from April 2026).
df = vintages.assign(vintage_month=pd.to_datetime(vintages["vintage_month"]))
df["scorecard"] = df["vintage_month"].ge("2026-04-01").map({True: "Scorecard v4", False: "Scorecard v3"})
curve = df.groupby(["scorecard", "months_on_book"])[["ever_30", "disbursed"]].sum()
curve = (curve["ever_30"] / curve["disbursed"]).unstack(0).round(4)
print(curve.tail(4))

fig, ax = plt.subplots(figsize=(9, 4))
for name in curve.columns:
    ax.plot(curve.index, curve[name] * 100, marker="o", label=name)
ax.set_xlabel("Months on book")
ax.set_ylabel("Ever 30+ DPD, %")
ax.set_title("Scorecard v4 vintages go late less often")
ax.legend()
lab.output("Ever 30+ DPD by months on book", fig)
lab.output("Curve table", curve.reset_index())
"""
EAST_SQL = """SELECT date_trunc('week', e.due_date)::date AS week, l.zone_name,
       SUM(LEAST(e.amount_paid, e.emi_amount)) AS collected, SUM(e.emi_amount) AS due
FROM emi_schedule e
JOIN loans l ON l.loan_id = e.loan_id
WHERE e.due_date BETWEEN DATE '2026-05-01' AND DATE '2026-12-20'
GROUP BY 1, 2"""
EAST_CODE = """import matplotlib.pyplot as plt
import pandas as pd

# Weekly collection efficiency: the East against the other four zones, through the July-August floods.
df = weekly.assign(week=pd.to_datetime(weekly["week"]))
df["group"] = df["zone_name"].where(df["zone_name"].eq("East"), "Other zones")
eff = df.groupby(["week", "group"])[["collected", "due"]].sum()
eff = (eff["collected"] / eff["due"]).unstack().round(4)
worst = eff["East"].idxmin()
print(f"East was lowest in the week of {worst:%d %b %Y}: {eff.loc[worst, 'East']:.1%}")

fig, ax = plt.subplots(figsize=(9, 4))
for name in eff.columns:
    ax.plot(eff.index, eff[name] * 100, label=name)
ax.axvspan(pd.Timestamp("2026-07-01"), pd.Timestamp("2026-08-31"), alpha=0.12, label="Floods")
ax.set_ylabel("Collection efficiency, %")
ax.set_title("East collections through the floods")
ax.legend()
lab.output("East against the other zones", fig)
lab.output("Weekly efficiency", eff.reset_index())
"""
FAILURES_SQL = """SELECT HOUR(txn_ts) AS hour_of_day, payer_bank, COUNT(*) AS payments, SUM(status = 'Failed') AS failed
FROM upi_transactions
WHERE txn_date >= DATE '2026-11-01'
GROUP BY HOUR(txn_ts), payer_bank"""
FAILURES_CODE = """import matplotlib.pyplot as plt

# Failure rate by hour of day and payer bank since 1 November: when to ask the banks about their switches.
df = failures.assign(rate=failures["failed"] / failures["payments"])
grid = df.pivot_table(index="payer_bank", columns="hour_of_day", values="rate").fillna(0)
print("Worst bank-hour:", df.sort_values("rate").iloc[-1][["payer_bank", "hour_of_day", "rate"]].to_dict())

fig, ax = plt.subplots(figsize=(10, 4))
image = ax.imshow(grid.values * 100, aspect="auto", cmap="Reds")
ax.set_yticks(range(len(grid.index)), grid.index)
ax.set_xticks(range(0, len(grid.columns), 2), grid.columns[::2])
ax.set_xlabel("Hour of day")
ax.set_title("UPI failure rate by bank and hour, %")
fig.colorbar(image, ax=ax)
lab.output("Failure rate by bank and hour", fig)
lab.output("Rates", grid.reset_index())
"""
# name -> (who wrote it, description, input alias, (source, schema), SQL, code)
SCRIPTS = {
    "Scorecard v4 vintage check": ("Varun Bhatia", "Ever 30+ DPD by months on book for Scorecard v3 and v4 "
                                   "vintages, for the credit committee.", "vintages", PG, VINTAGE_SQL, VINTAGE_CODE),
    "East collections through the floods": ("Zoya Sheikh", "Weekly collection efficiency in the East against the "
                                            "other zones, May to December 2026.", "weekly", PG, EAST_SQL, EAST_CODE),
    "UPI failures by hour and bank": ("Omkar Deshpande", "Failure rate by payer bank and hour of day since "
                                      "November, for the sponsor bank review.", "failures", MY, FAILURES_SQL,
                                      FAILURES_CODE),
}  # fmt: skip

# Kabir's own Monday script. history.py saves it as him (never through a sign-in) on 28 September 2026; the first
# run fails on a column name typed wrong, version 2 fixes it the same morning, then it runs every Monday.
KABIR_SQL = """SELECT product, zone_name, COUNT(*) AS active_loans, SUM(principal_outstanding) AS book,
       SUM(CASE WHEN current_dpd > 30 THEN principal_outstanding ELSE 0 END) AS book_30_plus
FROM loans
WHERE status = 'Active'
GROUP BY product, zone_name"""
KABIR_CODE_V1 = """import matplotlib.pyplot as plt

# Monday pack for the leadership call: the book by product and zone, and the 30+ DPD share of each.
book["par30"] = book["book_30_plus"] / book["book"]
by_product = book.groupby("product")[["book", "book_30_plus"]].sum()
by_product["par30_share"] = by_product["book_30_plus"] / by_product["principal"]
"""
KABIR_CODE = """import matplotlib.pyplot as plt

# Monday pack for the leadership call: the book by product and zone, and the 30+ DPD share of each.
book["par30"] = book["book_30_plus"] / book["book"]
by_product = book.groupby("product")[["book", "book_30_plus"]].sum()
by_product["par30_share"] = by_product["book_30_plus"] / by_product["book"]
print("Loan book, crore:", round(book["book"].sum() / 1e7, 1))
print(by_product.assign(book_crore=by_product["book"] / 1e7).round(4).to_string())

grid = book.pivot_table(index="zone_name", columns="product", values="book", aggfunc="sum").fillna(0) / 1e7
fig, ax = plt.subplots(figsize=(9, 4))
grid.plot(kind="bar", stacked=True, ax=ax)
ax.set_ylabel("Loan book, crore")
ax.set_xlabel("")
ax.set_title("Loan book by zone and product")
lab.output("Loan book by zone and product", fig)
lab.output("30+ DPD share by product", by_product.reset_index())
"""
KABIR_SCRIPT = ("CDO Monday pack", "Kabir Malhotra", "The loan book by zone and product and the 30+ DPD share, for "
                "the Monday leadership call.", "book", KABIR_SQL)  # fmt: skip

# Quick runs in the Python editor that nobody saved: (who, India time, input alias, (source, schema), SQL, code).
QUICK_RUNS = [
    ("Omkar Deshpande", "2026-10-09 15:40", "apps", ("Paylark Payments", "paylark_payments"),
     "SELECT payer_app, COUNT(*) AS payments FROM upi_transactions WHERE txn_date >= DATE '2026-10-01' "
     "GROUP BY payer_app", 'print(apps.sort_values("payments", ascending=False).to_string(index=False))\n'),
    ("Zoya Sheikh", "2026-11-12 12:05", "dpd", ("Paylark Lending", "public"),
     "SELECT current_dpd FROM loans WHERE status = 'Active' AND current_dpd > 0",
     'print(dpd["current_dpd"].describe().round(1).to_string())\n'),
    ("Varun Bhatia", "2026-12-15 17:20", "apps", ("Paylark Lending", "public"),
     "SELECT channel, decision FROM loan_applications WHERE applied_on >= DATE '2026-12-01'",
     'import pandas as pd\n\n'
     'print(pd.crosstab(apps["channel"], apps["decision"], normalize="index").round(3).to_string())\n'),
]  # fmt: skip
