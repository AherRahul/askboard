"""Paylark Finance's charts and boards: who made each one, what it shows and how its tiles are laid out.

build.py makes them through the API, each signed in as the person named here. Chart titles say what the chart shows.
"""

from __future__ import annotations

from typing import Any


def by(column: str, grain: str) -> dict[str, Any]:
    return {"x": column, "timeGrains": {column: grain}}


def m(*keys: str) -> dict[str, Any]:
    """Dataset metrics: each carries its own formula and format."""
    return {"y": list(keys)}


def sums(*columns: str) -> dict[str, Any]:
    return {"y": list(columns), "metricAggregations": dict.fromkeys(columns, "sum")}


def since(column: str, preset: str) -> dict[str, Any]:
    return {"filters": [{"column": column, "op": "date_range", "value": {"preset": preset}}]}


def between(column: str, start: str, end: str) -> dict[str, Any]:
    return {"filters": [{"column": column, "op": "date_range", "value": {"start": start, "end": end}}]}


def where(column: str, op: str, value: Any) -> dict[str, Any]:
    return {"filters": [{"column": column, "op": op, "value": value}]}


def cfg(*parts: dict[str, Any]) -> dict[str, Any]:
    """Merge config parts; filters, grains and aggregations add up."""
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


# For charts on raw money columns (metrics carry their own format).
INR = {"yFormat": "currency", "currencyCode": "INR", "yDecimals": 0}
LABELS = {"showDataLabels": True}
FY = ("2026-04-01", "2026-11-30")  # this financial year, to the last month with actuals in the finance workbook


NO_DELTA = {"bigNumberComparisonMode": "none"}  # a number on its own: no comparison arrow


def target(value: float) -> dict[str, Any]:
    """A KPI read against a limit the team set: higher than the target is bad (late loans, NPAs)."""
    return {"bigNumberComparisonMode": "target", "bigNumberTarget": value, "bigNumberPositiveIsGood": False}


def desc(column: str) -> dict[str, Any]:
    return {"sort": {"column": column, "dir": "desc"}}


def asc(column: str) -> dict[str, Any]:
    return {"sort": {"column": column, "dir": "asc"}}


# chart name -> (made by, type, dataset, description, config)
CHARTS: dict[str, tuple[str, str, str, str, dict[str, Any]]] = {
    # --- Lending portfolio -------------------------------------------------------------------------------------------
    "Loan book today": (
        "Varun Bhatia", "big_number", "Loan book",
        "What borrowers still owe us in principal, across every product and zone.",
        cfg(m("loan_book")),
    ),
    "Disbursed this month": (
        "Varun Bhatia", "big_number", "Loan book",
        "Money disbursed this month against last month.",
        cfg(m("disbursed"), by("disbursed_on", "month")),
    ),
    "Disbursals by month and product": (
        "Varun Bhatia", "bar", "Loan book",
        "Two years of monthly disbursals by product: the push before each March year end and the BNPL rush in "
        "Diwali months.",
        cfg(by("disbursed_on", "month"), m("disbursed"), {"series": "product", "stackMode": "stacked"}),
    ),
    "Loan book by product": (
        "Varun Bhatia", "pie", "Loan book",
        "Each product's share of what borrowers owe us today.",
        cfg({"x": "product"}, m("loan_book")),
    ),
    "Disbursals by zone and product": (
        "Varun Bhatia", "marimekko", "Loan book",
        "This financial year: column width is each zone's share of disbursals, the blocks inside are its products.",
        cfg({"x": "zone_name", "series": "product"}, m("disbursed"),
            between("disbursed_on", "2026-04-01", "2026-12-25")),
    ),
    "Personal-loan rate, month by month": (
        "Varun Bhatia", "line", "Loan book",
        "Average rate on new personal loans, weighted by amount: down from about 24% to about 20% as competition "
        "grew.",
        cfg(by("disbursed_on", "month"), m("avg_rate"), where("product", "in", ["Personal loan"]),
            {"highlightMinMax": True}),
    ),
    "Disbursals by city": (
        "Varun Bhatia", "geo_bubble", "Disbursals by city",
        "Every city we lend in, sized by money disbursed since January 2025.",
        cfg({"x": "latitude", "series": "longitude", "y": ["disbursed"], "geoBubbleLabelColumn": "city"}, INR),
    ),
    "Partner shops: sales target and commission": (
        "Ishita Chawla", "scatter", "BNPL partner shops",
        "Each dot is a BNPL partner shop: its monthly sales target against the commission we pay it, by category.",
        cfg({
            "scatterPointColumn": "partner_name",
            "x": "monthly_gmv_target",
            "y": "commission_pct",
            "series": "category",
            "metricAggregations": {"monthly_gmv_target": "sum", "commission_pct": "avg"},
        }),
    ),
    "Disbursals against target by zone": (
        "Deepa Venkatesh", "bullet", "Disbursal targets",
        "April to November 2026: what each zone disbursed against its plan.",
        cfg({"x": "zone_name", "y": ["actual_amount", "target_amount"]}, between("month", *FY), INR),
    ),
    # --- Credit risk -------------------------------------------------------------------------------------------------
    "30+ DPD today": (
        "Zoya Sheikh", "big_number", "Loan book",
        "Share of the loan book more than 30 days past due today.",
        cfg(m("par30")),
    ),
    "30+ DPD by zone, month by month": (
        "Zoya Sheikh", "line", "Loan book by DPD bucket",
        "The East jumps in July and August 2026 when floods stop collections, and is back to normal by November.",
        cfg(by("snapshot_month", "month"), m("par30_share"), {"series": "zone_name"},
            between("snapshot_month", "2025-07-01", "2026-12-31")),
    ),
    "Loan book by DPD bucket, month by month": (
        "Zoya Sheikh", "bar", "Loan book by DPD bucket",
        "The loan book at each month end, by how many days past due the loans were.",
        cfg(by("snapshot_month", "month"), m("outstanding"), {"series": "dpd_bucket", "stackMode": "stacked"}),
    ),
    "DPD buckets by product and zone": (
        "Zoya Sheikh", "pivot", "Loan book by DPD bucket",
        "The loan book today: product and zone down the side, DPD buckets across.",
        cfg({"pivotRows": ["product", "zone_name"], "pivotColumns": ["dpd_bucket"]}, m("outstanding"),
            between("snapshot_month", "2026-12-01", "2026-12-31")),
    ),
    "Vintage curves": (
        "Rhea Dsouza", "line", "Vintage curves",
        "Share of each quarter's disbursals that has ever been 30+ DPD, by months on book. The 2026 Q2 and Q3 "
        "vintages, approved on Scorecard v4, sit lowest.",
        cfg({"x": "months_on_book", "series": "vintage_quarter"}, m("ever_30"),
            where("months_on_book", "<=", 12), asc("months_on_book")),
    ),
    "30+ DPD at six months, by vintage": (
        "Rhea Dsouza", "bar", "Vintage curves",
        "Each month's loans six months after disbursal: Scorecard v4 vintages from April 2026 go 30+ DPD about half "
        "as often.",
        cfg(by("vintage_month", "month"), m("ever_30"), {"series": "scorecard"}, where("months_on_book", "=", 6)),
    ),
    "How loans move between DPD buckets": (
        "Rhea Dsouza", "chord", "Roll rates",
        "Loans that changed bucket from one month end to the next, over the last six months.",
        cfg({"x": "from_bucket", "series": "to_bucket"}, m("roll_loans"), where("moved", "=", 1),
            between("snapshot_month", "2026-07-01", "2026-12-31")),
    ),
    # --- Collections -------------------------------------------------------------------------------------------------
    "Collection efficiency, last 30 days": (
        "Zoya Sheikh", "gauge", "EMI collections",
        "Collected against EMI due, for EMIs that fell due in the last 30 days.",
        cfg(m("collection_efficiency"), since("due_date", "last_30_days"),
            {"gaugeMin": 0.8, "gaugeMax": 1, "gaugeTarget": 0.96}),
    ),
    "Collection efficiency by zone, month by month": (
        "Zoya Sheikh", "line", "EMI collections",
        "Collected against EMI due, by the month the EMI fell due. The East dips in the July and August floods.",
        cfg(by("due_date", "month"), m("collection_efficiency"), {"series": "zone_name"},
            between("due_date", "2026-01-01", "2026-11-30")),
    ),
    "Collected against target by zone": (
        "Deepa Venkatesh", "dot_plot", "Collections targets",
        "This financial year: each zone's collection efficiency against the target finance set.",
        cfg({"x": "zone_name"}, m("target_eff", "actual_eff"), between("month", *FY)),
    ),
    "Promises to pay kept, by zone": (
        "Zoya Sheikh", "bar", "Collections actions",
        "Of the promises to pay borrowers made in the last 90 days, the share they kept.",
        cfg({"x": "zone_name"}, m("ptp_kept_rate"), since("action_date", "last_90_days"), LABELS,
            desc("ptp_kept_rate")),
    ),
    "Collections outcomes, week by week": (
        "Zoya Sheikh", "stream", "Collections actions",
        "What came of collections calls and visits, the main outcomes. 'Could not reach - flooding' fills July and "
        "August.",
        cfg(by("action_date", "week"), m("actions"), {"series": "outcome"},
            where("outcome", "not_in", ["Door locked", "Wrong number", "Refused", "Notice sent"]),
            between("action_date", "2026-05-01", "2026-12-25")),
    ),
    "Overdue accounts to call": (
        "Kabir Malhotra", "table", "Borrower loans",
        "Every active loan that is past due, most overdue first, with the borrower's phone. Collections managers "
        "see their own zones only.",
        cfg({
            "queryMode": "raw",
            "rawColumns": ["loan_ref", "customer_ref", "borrower_phone", "product", "city", "zone_name",
                           "current_dpd", "emi_amount", "principal_outstanding"],
            "limit": 200,
        }, where("current_dpd", ">", 0), where("status", "in", ["Active"]), desc("current_dpd")),
    ),
    # --- Underwriting ------------------------------------------------------------------------------------------------
    "Applications this month": (
        "Ishita Chawla", "big_number", "Loan applications",
        "Loan applications this month against last month.",
        cfg(m("applications"), by("applied_on", "month")),
    ),
    "Applications to disbursal": (
        "Ishita Chawla", "funnel", "Loan applications",
        "Applications since 1 April 2026 (Scorecard v4): how many were decided, approved and disbursed.",
        cfg(sums("applied", "decided", "approved", "disbursed"), between("applied_on", "2026-04-01", "2026-12-25")),
    ),
    "Approval rate by month, v3 and v4": (
        "Ishita Chawla", "line", "Loan applications",
        "Approvals fell from about 64% to about 52% of decided applications when Scorecard v4 took over on 1 April "
        "2026.",
        cfg(by("applied_on", "month"), m("approval_rate"), {"series": "underwriting_model"}),
    ),
    "Why applications are declined": (
        "Prakash Hegde", "bar", "Loan applications",
        "Declined applications since April 2026, by the main reason.",
        cfg({"x": "decision_reason", "horizontal": True}, m("applications"), where("decision", "in", ["Declined"]),
            between("applied_on", "2026-04-01", "2026-12-25"), desc("applications")),
    ),
    "Approval rate by bureau band, v3 against v4": (
        "Prakash Hegde", "slope", "Loan applications",
        "How each bureau band's approval rate moved from Scorecard v3 to v4: the lower bands lost the most.",
        cfg({"x": "underwriting_model", "series": "bureau_band"}, m("approval_rate")),
    ),
    "App onboarding funnel": (
        "Omkar Deshpande", "funnel", "App onboarding journeys",
        "Journeys in the Paylark app in the last 90 days, from install to accepting a loan offer.",
        cfg(sums("installed_app", "signed_up", "started_kyc", "completed_kyc", "bureau_checked", "saw_offer",
                 "accepted_offer"), since("started_on", "last_90_days")),
    ),
    "KYC completion by app version": (
        "Omkar Deshpande", "bar", "App onboarding journeys",
        "Version 4.2 (May 2026) brought video KYC: more of the people who start KYC finish it.",
        cfg({"x": "app_version"}, m("kyc_completion"), LABELS, asc("app_version")),
    ),
    "KYC mode of borrowers": (
        "Prakash Hegde", "waffle", "Borrower loans",
        "How our borrowers did their KYC: each square is one per cent of them.",
        cfg({"x": "kyc_mode"}, m("borrowers")),
    ),
    # --- Paylark Pay -------------------------------------------------------------------------------------------------
    "Payment success rate, last 30 days": (
        "Nikhil Fernandes", "gauge", "UPI payments",
        "Share of UPI payments to our merchants that went through in the last 30 days.",
        cfg(m("success_rate"), since("txn_date", "last_30_days"),
            {"gaugeMin": 0.8, "gaugeMax": 1, "gaugeTarget": 0.97}),
    ),
    "Payments value this month": (
        "Nikhil Fernandes", "big_number", "UPI payments",
        "Successful Paylark Pay payments this month against last month.",
        cfg(m("tpv"), by("txn_date", "month")),
    ),
    "Payments value, month by month": (
        "Nikhil Fernandes", "line", "UPI payments",
        "Successful payments through Paylark Pay every full month since the February 2025 launch. The August and "
        "September bump is the fraud ring's payments.",
        cfg(by("txn_date", "month"), m("tpv"), {"areaFill": True}, between("txn_date", "2025-02-01", "2026-11-30")),
    ),
    "Success rate, day by day": (
        "Nikhil Fernandes", "control", "UPI payments",
        "The daily success rate against its normal range: Sunday 14 June 2026, when our sponsor bank's switch went "
        "down, stands out.",
        cfg(by("txn_date", "day"), m("success_rate"), between("txn_date", "2026-05-01", "2026-07-31")),
    ),
    "Failed payments by bank and reason": (
        "Tejas Patil", "bar", "UPI payments",
        "Failed payments this year by the payer's bank and why they failed.",
        cfg({"x": "payer_bank", "series": "failure_reason", "horizontal": True, "stackMode": "stacked"},
            m("failed_payments"), where("failure_reason", "is_not_null", None), since("txn_date", "year_to_date"),
            desc("failed_payments")),
    ),
    "Daily payments": (
        "Tejas Patil", "calendar_heatmap", "UPI payments",
        "UPI payments each day this year: busy around Diwali, quiet on 14 June.",
        cfg({"x": "txn_date"}, m("payments"), since("txn_date", "year_to_date")),
    ),
    "Merchants by category and zone": (
        "Tejas Patil", "circle_pack", "Merchants",
        "Active Paylark Pay merchants by category, and the zones inside each.",
        cfg({"x": "category", "series": "zone_name"}, m("merchants"), where("status", "in", ["Active"])),
    ),
    "Where our merchants are": (
        "Tejas Patil", "geo_density", "Merchants",
        "Where Paylark Pay merchants are, weighted by what they took in the last 90 days.",
        cfg({"x": "latitude", "series": "longitude", "y": ["tpv_90d"]}),
    ),
    "Merchant payouts by status, week by week": (
        "Tejas Patil", "bar", "Merchant settlements",
        "What we paid merchants each week: late in the outage week of June, held for fraud review in August and "
        "September.",
        cfg(by("period_start", "week"), m("net_paid"), {"series": "status", "stackMode": "stacked"},
            between("period_start", "2026-05-01", "2026-12-25")),
    ),
    # --- Fraud and disputes ------------------------------------------------------------------------------------------
    "Open disputes": (
        "Ayesha Khan", "big_number", "Disputes and chargebacks",
        "Disputes customers raised that we haven't closed yet.",
        cfg(m("open_disputes")),
    ),
    "Disputes by week and type": (
        "Ayesha Khan", "stream", "Disputes and chargebacks",
        "Disputes raised each week by type: 'Fraudulent transaction' swells in August and September with the "
        "fraud ring.",
        cfg(by("raised_on", "week"), m("disputes"), {"series": "dispute_type"},
            between("raised_on", "2026-03-01", "2026-12-25")),
    ),
    "Fraud-ring payments, day by day": (
        "Ayesha Khan", "bar", "UPI payments",
        "Payments through the three phone shops in the fraud ring, until we blocked them on 18 September 2026.",
        cfg(by("txn_date", "day"), m("payments"), where("is_fraud_ring", "=", 1),
            between("txn_date", "2026-07-20", "2026-10-15")),
    ),
    "Fraud rules: hits, precision and money saved": (
        "Ayesha Khan", "bubble", "Fraud rules",
        "Each bubble is a fraud rule: how often it fired, how many hits were real fraud, sized by the money saved.",
        cfg({
            "scatterPointColumn": "rule_name",
            "x": "hits_total",
            "y": "precision_pct",
            "size": "amount_saved",
            "series": "action",
            "metricAggregations": {"hits_total": "sum", "precision_pct": "avg", "amount_saved": "sum"},
        }),
    ),
    "Applications stopped by fraud rules": (
        "Ayesha Khan", "bar", "Loan applications",
        "Applications declined by a fraud rule each week: rule FR-031 went live on 18 September 2026 and caught "
        "the ring's last attempts.",
        cfg(by("applied_on", "week"), m("applications"), where("decision_reason", "in", ["Fraud rule hit"]),
            between("applied_on", "2026-06-01", "2026-12-25")),
    ),
    # --- Finance -----------------------------------------------------------------------------------------------------
    "Profit before tax this year": (
        "Deepa Venkatesh", "big_number", "Profit and loss",
        "Profit before tax for April to November 2026, from the finance workbook.",
        cfg(m("pbt"), between("month", *FY)),
    ),
    "Income and profit, month by month": (
        "Deepa Venkatesh", "line", "Profit and loss",
        "Total income and profit before tax each month since April 2025.",
        cfg(by("month", "month"), m("income", "pbt"), between("month", "2025-04-01", "2026-11-30")),
    ),
    "Profit before tax at your cost of funds": (
        "Deepa Venkatesh", "bar", "Profit and loss",
        "Move the cost of funds slider on the Finance & treasury board: the first bar is profit before tax at "
        "that rate, the second at the 10.5% we pay today.",
        cfg(
            by("month", "month"),
            {
                "y": ["profit_at_your_rate", "pbt"],
                "calculatedFields": [
                    {
                        "name": "profit_at_your_rate",
                        "formula": "SUM([total_income]) - SUM([cost_of_funds]) * COALESCE({{param.cof_rate}}, 10.5)"
                        " / 10.5 - SUM([credit_cost]) - SUM([operating_expenses])",
                    }
                ],
                "columnAliases": {"profit_at_your_rate": "Profit before tax at your rate"},
            },
            between("month", *FY),
            INR,
        ),
    ),
    "Opex over or under budget, month by month": (
        "Deepa Venkatesh", "waterfall", "Opex budget vs actual",
        "How operating costs ran over or under budget each month of this financial year, and the total.",
        cfg(by("month", "month"), m("variance_total"), between("month", *FY)),
    ),
    "Variance by cost head": (
        "Deepa Venkatesh", "tornado", "Opex budget vs actual",
        "Over budget to the right, under to the left, this financial year.",
        cfg({"x": "cost_head"}, m("variance_total"), between("month", *FY)),
    ),
    # --- Compliance --------------------------------------------------------------------------------------------------
    "Disputes resolved within 30 days": (
        "Kabir Malhotra", "gauge", "Disputes and chargebacks",
        "Of the disputes raised in the last 90 days and closed, the share closed within 30 days.",
        cfg(m("within_30"), since("raised_on", "last_90_days"), {"gaugeMin": 0, "gaugeMax": 1, "gaugeTarget": 0.95}),
    ),
    # --- KPI tiles: the numbers each team watches, computed from the data ---------------------------------------------
    "Active loans": (
        "Varun Bhatia", "big_number", "Loan book",
        "Loans with principal still outstanding today, across every product and zone.",
        cfg(m("active_loans"), NO_DELTA),
    ),
    "Partner shops by status": (
        "Ishita Chawla", "pie", "BNPL partner shops",
        "BNPL partner shops by status. The three phone shops in Thane, Surat and Mumbai that ran the fraud ring "
        "were suspended on 18 September 2026; see the Fraud & disputes board.",
        cfg({"x": "status"}, m("partners"), LABELS),
    ),
    "30+ DPD in the East": (
        "Zoya Sheikh", "big_number", "Loan book",
        "Share of the East zone's loan book more than 30 days late, against the 2% Risk aims to stay under. The "
        "July and August 2026 floods in Assam, West Bengal and Odisha pushed it to about 10%.",
        cfg(m("par30"), where("zone_name", "=", "East"), target(0.02)),
    ),
    "Gross NPA today": (
        "Zoya Sheikh", "big_number", "Loan book",
        "Share of the loan book 90 or more days past due (gross non-performing assets), against the 2% ceiling in "
        "the credit policy. Fraud-ring BNPL loans from August and September 2026 are rolling into it.",
        cfg(m("gnpa"), target(0.02)),
    ),
    "BNPL 30+ DPD today": (
        "Zoya Sheikh", "big_number", "Loan book",
        "Share of the BNPL book more than 30 days late, against a 3% limit. Higher since the September 2026 fraud "
        "ring.",
        cfg(m("par30"), where("product", "=", "BNPL"), target(0.03)),
    ),
    "Approval rate this month": (
        "Ishita Chawla", "big_number", "Loan applications",
        "Decided applications approved this month, against the same days last month. Scorecard v4 (from 1 April "
        "2026) approves fewer applications than v3 did, and its loans go late less often.",
        cfg(m("approval_rate"), by("applied_on", "month")),
    ),
    "Hours to a decision this month": (
        "Ishita Chawla", "big_number", "Loan applications",
        "Average hours from application to decision this month, against the same days last month. Lower is "
        "better.",
        cfg(m("avg_tat"), by("applied_on", "month"), {"bigNumberPositiveIsGood": False}),
    ),
    "Approved and disbursed this month": (
        "Ishita Chawla", "big_number", "Loan applications",
        "Share of approved applications that took the money this month, against the same days last month.",
        cfg(m("take_up"), by("applied_on", "month")),
    ),
    "Failed payments this month": (
        "Nikhil Fernandes", "big_number", "UPI payments",
        "UPI payments to our merchants that failed this month, against the same days last month. Lower is better.",
        cfg(m("failed_payments"), by("txn_date", "month"), {"bigNumberPositiveIsGood": False}),
    ),
    "Active merchants": (
        "Nikhil Fernandes", "big_number", "Merchants",
        "Paylark Pay merchants that can take payments today.",
        cfg(m("active_merchants"), NO_DELTA),
    ),
    "Disputes raised this month": (
        "Ayesha Khan", "big_number", "Disputes and chargebacks",
        "Disputes customers raised this month, against the same days last month. Lower is better.",
        cfg(m("disputes"), by("raised_on", "month"), {"bigNumberPositiveIsGood": False}),
    ),
    "Chargebacks this year": (
        "Ayesha Khan", "big_number", "Disputes and chargebacks",
        "Money charged back to Paylark Pay merchants this calendar year, most of it from the September 2026 fraud "
        "ring.",
        cfg(m("chargebacks"), since("raised_on", "this_year"), NO_DELTA),
    ),
    "Money saved by fraud rules": (
        "Ayesha Khan", "big_number", "Fraud rules",
        "Money the fraud rules stopped from going out, all rules since they went live. From the rules engine "
        "export every Monday.",
        cfg(m("saved"), NO_DELTA),
    ),
    "Fraud rules, newest first": (
        "Ayesha Khan", "table", "Fraud rules",
        "Every fraud rule, newest first. FR-031 (same phone, 3+ applications in 7 days) went live on 18 September "
        "2026 and FR-032 (new merchant, refund-heavy in the first 30 days) on 22 September.",
        cfg({"queryMode": "raw", "rawColumns": ["rule_id", "rule_name", "created_on", "status", "precision_pct"],
             "limit": 50}, desc("created_on")),
    ),
    "Total income this year": (
        "Deepa Venkatesh", "big_number", "Profit and loss",
        "Interest, fees and MDR income for April to November 2026, from the finance workbook.",
        cfg(m("income"), between("month", *FY), NO_DELTA),
    ),
    "Cost of funds this year": (
        "Deepa Venkatesh", "big_number", "Profit and loss",
        "Interest we paid on our borrowings, April to November 2026. Try another rate with the Cost of funds "
        "slider.",
        cfg(m("funding_cost"), between("month", *FY), NO_DELTA),
    ),
    "Opex over or under budget this year": (
        "Deepa Venkatesh", "big_number", "Opex budget vs actual",
        "Operating costs against budget, April to November 2026: below zero means under budget.",
        cfg(m("variance_total"), between("month", *FY), NO_DELTA),
    ),
}  # fmt: skip


# --- Boards ----------------------------------------------------------------------------------------------------------


def chart(name: str, x: int, y: int, w: int, h: int, tab: str | None = None) -> dict[str, Any]:
    return {"kind": "chart", "chart": name, "x": x, "y": y, "w": w, "h": h, "tab": tab}


def note(markdown: str, x: int, y: int, w: int, h: int, tab: str | None = None) -> dict[str, Any]:
    """The board's one short note (how to read it, or a rule of the desk): no figures, no border, sized to its text."""
    return {"kind": "text", "config": {"markdown": markdown, "border": False, "padding": "small"}, "x": x, "y": y,
            "w": w, "h": h, "tab": tab}  # fmt: skip


def header(title: str, subtitle: str, y: int = 0, tab: str | None = None) -> dict[str, Any]:
    return {"kind": "header", "config": {"title": title, "subtitle": subtitle, "size": "large"}, "x": 0, "y": y,
            "w": 12, "h": 2, "tab": tab}  # fmt: skip


# board name -> (made by, theme, description, tabs [(key, name)], tiles, filters [(name, dataset, column)],
#                settings beyond the theme)
BOARDS: dict[str, tuple[str, str, str, list[tuple[str, str]], list[dict[str, Any]], list[tuple[str, str, str]],
                        dict[str, Any]]] = {
    "Lending portfolio overview": (
        "Varun Bhatia",
        "ledger-blue",
        "The loan book at a glance: what we lend, where, at what rate, and how much is late. For leadership, zone "
        "heads and the Monday business review.",
        [("c", "Cities and partners")],
        [
            header("Lending portfolio overview", "Personal loans, BNPL and MSME loans across five zones. Figures to "
                   "25 December 2026."),
            chart("Loan book today", 0, 2, 3, 4),
            chart("Disbursed this month", 3, 2, 3, 4),
            chart("30+ DPD today", 6, 2, 3, 4),
            chart("Active loans", 9, 2, 3, 4),
            chart("Disbursals by month and product", 0, 6, 8, 9),
            chart("Loan book by product", 8, 6, 4, 9),
            chart("Personal-loan rate, month by month", 0, 15, 6, 8),
            chart("Disbursals against target by zone", 6, 15, 6, 8),
            chart("Disbursals by city", 0, 0, 7, 10, "c"),
            chart("Disbursals by zone and product", 7, 0, 5, 10, "c"),
            chart("Partner shops: sales target and commission", 0, 10, 8, 9, "c"),
            chart("Partner shops by status", 8, 10, 4, 9, "c"),
        ],
        [("Zone", "Loan book", "zone_name"), ("Product", "Loan book", "product")],
        {
            "story": {
                "slides": [
                    {"id": "s1", "title": "Where we stand", "tab": None,
                     "narrative": "The loan book is about 104 crore, from 18,800 loans since January 2025. MSME "
                     "loans are the fastest growing and the best repaid."},
                    {"id": "s2", "title": "The March push", "tab": None,
                     "narrative": "Every March the sales teams push disbursals to close the financial year. March "
                     "2026 was our biggest month for personal loans."},
                    {"id": "s3", "title": "Festive BNPL", "filters": {"f1": ["BNPL"]},
                     "narrative": "BNPL at partner shops jumps in the Diwali months: October 2025 and November "
                     "2026."},
                    {"id": "s4", "title": "Rates are coming down", "filters": {"f1": ["Personal loan"]},
                     "narrative": "Personal-loan rates fell from about 24% to about 20% in two years. Finance is "
                     "watching what that does to margin."},
                    {"id": "s5", "title": "Cities and partners", "tab": "c",
                     "narrative": "Where we lend, and the partner shops that bring BNPL. Next: the East after the "
                     "floods, on the Credit risk board."},

                ]
            }
        },
    ),
    "Credit risk": (
        "Zoya Sheikh",
        "skyline",
        "Delinquency by zone and product, vintage curves and roll rates. Owned by Risk Analytics; reviewed every "
        "Monday by the Chief Risk Officer.",
        [("v", "Vintages and roll rates")],
        [
            header("Credit risk", "How much of the book is late, where, and whether new loans are better than old "
                   "ones."),
            chart("30+ DPD today", 0, 2, 3, 5),
            chart("30+ DPD in the East", 3, 2, 3, 5),
            chart("BNPL 30+ DPD today", 6, 2, 3, 5),
            chart("Gross NPA today", 9, 2, 3, 5),
            chart("30+ DPD by zone, month by month", 0, 7, 12, 8),
            chart("Loan book by DPD bucket, month by month", 0, 15, 7, 9),
            chart("DPD buckets by product and zone", 7, 15, 5, 9),
            chart("Vintage curves", 0, 0, 12, 9, "v"),
            chart("30+ DPD at six months, by vintage", 0, 9, 7, 9, "v"),
            chart("How loans move between DPD buckets", 7, 9, 5, 9, "v"),
        ],
        [("Product", "Loan book by DPD bucket", "product"), ("Zone", "Loan book by DPD bucket", "zone_name")],
        {},
    ),
    "Collections": (
        "Kabir Malhotra",
        "sage-garden",
        "EMI collections, promises to pay and the daily call list. Each collections manager sees their own zones.",
        [("l", "Call list")],
        [
            header("Collections", "Built with Debjani, Manoj and Sreeja for the 9 am collections huddle."),
            chart("Collection efficiency, last 30 days", 0, 2, 4, 8),
            chart("Collection efficiency by zone, month by month", 4, 2, 8, 8),
            chart("Collected against target by zone", 0, 10, 6, 8),
            chart("Promises to pay kept, by zone", 6, 10, 6, 8),
            chart("Collections outcomes, week by week", 0, 18, 12, 9),
            note("**Call list.** Most overdue first. Calls only between 8 am and 7 pm, borrower's time. Log every "
                 "promise to pay with an amount and a date (Collections code of conduct, in Documents).",
                 0, 0, 12, 2, "l"),
            chart("Overdue accounts to call", 0, 2, 12, 12, "l"),
        ],
        [("Zone", "EMI collections", "zone_name"), ("Product", "EMI collections", "product")],
        {},
    ),
    "Underwriting funnel": (
        "Ishita Chawla",
        "lavender-studio",
        "From app install to disbursal: applications, approvals, decline reasons and what Scorecard v4 changed.",
        [],
        [
            header("Underwriting funnel", "Credit Underwriting's board. Scorecard v4 decides every application "
                   "from 1 April 2026."),
            chart("Applications this month", 0, 2, 3, 5),
            chart("Approval rate this month", 3, 2, 3, 5),
            chart("Hours to a decision this month", 6, 2, 3, 5),
            chart("Approved and disbursed this month", 9, 2, 3, 5),
            chart("Applications to disbursal", 0, 7, 5, 9),
            chart("Approval rate by month, v3 and v4", 5, 7, 7, 9),
            chart("Why applications are declined", 0, 16, 6, 9),
            chart("Approval rate by bureau band, v3 against v4", 6, 16, 6, 9),
            chart("App onboarding funnel", 0, 25, 5, 9),
            chart("KYC completion by app version", 5, 25, 4, 9),
            chart("KYC mode of borrowers", 9, 25, 3, 9),
        ],
        [("Product", "Loan applications", "product"), ("Channel", "Loan applications", "channel")],
        {},
    ),
    "Paylark Pay payments": (
        "Nikhil Fernandes",
        "o2f-operations",
        "UPI payments to our merchants: value, success rate, failures by bank, merchants and payouts. On the TV in "
        "the payments operations room.",
        [],
        [
            header("Paylark Pay payments", "UPI payments to Paylark Pay merchants since the February 2025 launch."),
            chart("Payment success rate, last 30 days", 0, 2, 3, 6),
            chart("Payments value this month", 3, 2, 3, 6),
            chart("Failed payments this month", 6, 2, 3, 6),
            chart("Active merchants", 9, 2, 3, 6),
            chart("Payments value, month by month", 0, 8, 7, 8),
            chart("Daily payments", 7, 8, 5, 8),
            chart("Success rate, day by day", 0, 16, 7, 8),
            chart("Failed payments by bank and reason", 7, 16, 5, 8),
            chart("Merchants by category and zone", 0, 24, 4, 9),
            chart("Where our merchants are", 4, 24, 4, 9),
            chart("Merchant payouts by status, week by week", 8, 24, 4, 9),
        ],
        [("Zone", "UPI payments", "zone_name"), ("Category", "UPI payments", "category")],
        {},
    ),
    "Fraud & disputes": (
        "Ayesha Khan",
        "rose-editorial",
        "Disputes, chargebacks, the September 2026 fraud ring and how the fraud rules are doing.",
        [],
        [
            header("Fraud & disputes", "Fraud and disputes across BNPL and Paylark Pay."),
            chart("Open disputes", 0, 2, 3, 5),
            chart("Disputes raised this month", 3, 2, 3, 5),
            chart("Chargebacks this year", 6, 2, 3, 5),
            chart("Money saved by fraud rules", 9, 2, 3, 5),
            chart("Fraud-ring payments, day by day", 0, 7, 6, 8),
            chart("Applications stopped by fraud rules", 6, 7, 6, 8),
            chart("Disputes by week and type", 0, 15, 12, 8),
            chart("Fraud rules: hits, precision and money saved", 0, 23, 7, 9),
            chart("Fraud rules, newest first", 7, 23, 5, 9),
        ],
        [("Zone", "Disputes and chargebacks", "zone_name"), ("Category", "Disputes and chargebacks", "category")],
        {},
    ),
    "Finance & treasury": (
        "Deepa Venkatesh",
        "mono-report",
        "Profit and loss, operating costs against budget, disbursal targets, and what a change in our cost of "
        "funds would do to profit.",
        [],
        [
            header("Finance & treasury", "From the finance workbook (Finance plan FY), updated after each month-end "
                   "close."),
            chart("Profit before tax this year", 0, 2, 3, 5),
            chart("Total income this year", 3, 2, 3, 5),
            chart("Cost of funds this year", 6, 2, 3, 5),
            chart("Opex over or under budget this year", 9, 2, 3, 5),
            note("**Try a cost of funds.** Move the Cost of funds slider at the top: the profit chart on the right "
                 "works it out again for you only. Nothing is saved.", 0, 7, 12, 2),
            chart("Income and profit, month by month", 0, 9, 6, 8),
            chart("Profit before tax at your cost of funds", 6, 9, 6, 8),
            chart("Opex over or under budget, month by month", 0, 17, 6, 9),
            chart("Variance by cost head", 6, 17, 6, 9),
            chart("Disbursals against target by zone", 0, 26, 12, 8),
        ],
        [("Department", "Opex budget vs actual", "department")],
        {
            "parameters": [
                {"key": "cof_rate", "label": "Cost of funds (% a year)", "control": "slider", "type": "number",
                 "default": 10.5, "min": 8, "max": 14, "step": 0.25}
            ]
        },
    ),
    "Compliance": (
        "Kabir Malhotra",
        "sunlit-sand",
        "Personal data, access rules, disputes turnaround and decline reasons, for the compliance review.",
        [],
        [
            header("Compliance", "For Lalitha's monthly compliance review. Rules and records live in Team & roles, "
                   "Access rules and the Audit trail."),
            note("**Personal data.** Borrower phone, masked PAN and income show only to Credit Underwriting and "
                 "Collections. Zone heads and collections managers see their own zones. The rules are in Access "
                 "rules, and every change is in the Audit trail.", 0, 2, 12, 2),
            chart("Open disputes", 0, 4, 3, 4),
            chart("Disputes raised this month", 3, 4, 3, 4),
            chart("Chargebacks this year", 6, 4, 3, 4),
            chart("30+ DPD today", 9, 4, 3, 4),
            chart("Disputes resolved within 30 days", 0, 8, 4, 8),
            chart("KYC mode of borrowers", 4, 8, 4, 8),
            chart("Why applications are declined", 8, 8, 4, 8),
            chart("Fraud rules: hits, precision and money saved", 0, 16, 12, 9),

        ],
        [],
        {},
    ),
}  # fmt: skip
