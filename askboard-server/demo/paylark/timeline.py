"""When Paylark made each thing on Askboard (India time; sample data for local development only).

history.py starts each board's comment thread after its board exists; backdate.py moves the creation dates of the
objects build.py made today back to these moments. The order follows the story: lending first (April 2025), payments
in June, collections in August, finance and compliance in early 2026, the fraud board during the September 2026 ring.
"""

from __future__ import annotations

BOARD_MADE: dict[str, str] = {
    "Lending portfolio overview": "2025-04-15 10:40",
    "Credit risk": "2025-05-05 11:30",
    "Underwriting funnel": "2025-05-26 15:00",
    "Paylark Pay payments": "2025-06-05 16:30",
    "Collections": "2025-08-11 17:00",
    "Finance & treasury": "2026-02-03 15:40",
    "Compliance": "2026-02-16 12:00",
    "Fraud & disputes": "2026-09-12 10:50",
}

# Sources, as connected (the owner connects lending on the first morning).
SOURCE_MADE: dict[str, str] = {
    "Paylark Lending": "2025-04-01 10:15",
    "Paylark Payments": "2025-04-03 16:20",
    "Paylark App": "2025-06-23 12:30",
    "BNPL partner shops": "2025-09-15 11:10",
    "Finance plan FY": "2026-01-27 16:45",
    "Fraud rules": "2026-09-20 10:30",
}

# Saved queries, when each was first saved.
SAVED_MADE: dict[str, str] = {
    "Loan book by zone today": "2025-04-07 17:05",
    "Disbursals by product and month": "2025-04-09 12:10",
    "30+ DPD by zone at each month end": "2025-05-08 15:30",
    "Success rate by payer bank, last 7 days": "2025-06-09 10:30",
    "Approvals by bureau band, last 90 days": "2025-06-17 11:50",
    "Decline reasons this quarter": "2025-07-08 14:25",
    "Payouts held or late this month": "2025-08-18 12:45",
    "Vintages at six months on book": "2025-09-22 16:10",
    "Opex against budget by department, this FY": "2026-02-05 11:15",
    "Approval rate, v3 against v4": "2026-04-06 10:40",
    "East zone collections, flood months": "2026-07-14 11:20",
    "Disputes by merchant, fraud-ring shops": "2026-09-11 18:30",
    "Fraud rules by precision": "2026-09-21 10:05",
}

# Alerts and digests (by name): when each was set up. Their deliveries are written from 28 September 2026 only,
# since the app keeps 90 days of them.
ALERT_MADE: dict[str, str] = {
    "Monday credit risk pack": "2025-06-02 11:20",
    "Weekly failed payments by bank": "2025-07-07 12:40",
    "Collections huddle pack": "2025-08-18 18:05",
    "30+ DPD above 0.9% of the book": "2025-12-08 10:15",
    "Month-end finance pack": "2026-02-23 16:10",
    "UPI success rate below 96%": "2026-06-16 11:30",
    "Collection efficiency below 96%": "2026-07-14 09:50",
    "Loan book passes 100 crore": "2026-08-03 17:25",
    "Open disputes above 15": "2026-09-15 12:05",
}

# Automations: made (version 1), and the later versions with what changed. Runs start 28 September 2026.
WORKFLOW_MADE: dict[str, list[str]] = {
    "Collections overdue summary, every morning": ["2025-09-01 16:40"],
    "New merchants with heavy disputes": ["2026-09-29 11:00", "2026-10-12 11:38"],
    "Nightly UPI bank scorecard": ["2026-10-05 14:30", "2026-10-05 15:22"],
}
