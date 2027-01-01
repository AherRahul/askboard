"""Paylark Finance's Team chat: the channels, who is in them, and what people wrote, in order, with the time each
message was sent (India time). build.py posts them as the people themselves; backdate.py moves each message to
its time. Text is plain workplace English; "@Name" becomes a real mention when posted, "[card t05]" attaches a
board tile as a chart card.
"""

from __future__ import annotations

EVERYONE = "everyone"

# channel -> (made by, topic, private, members ("everyone" or names), made at)
CHANNELS: dict[str, tuple[str, str, bool, list[str] | str, str]] = {
    "general": ("Kabir Malhotra", "Everyone in the workspace", False, EVERYONE, "2025-04-01 10:05"),
    "data-requests": (
        "Kabir Malhotra",
        "Ask the data team for a dataset, a chart, a fix or access. Omkar and Kabir pick these up.",
        False,
        EVERYONE,
        "2025-04-02 12:30",
    ),
    "risk-and-credit": (
        "Varun Bhatia",
        "Delinquency, vintages, Scorecard v4 and credit policy. Credit risk board is the source of truth.",
        False,
        ["Varun Bhatia", "Zoya Sheikh", "Rhea Dsouza", "Prakash Hegde", "Ishita Chawla", "Nandita Sen",
         "Kabir Malhotra", "Ayesha Khan"],
        "2025-04-21 15:10",
    ),
    "collections": (
        "Debjani Ghosh",
        "Daily huddle notes, call list questions, promises to pay and agency issues.",
        False,
        ["Debjani Ghosh", "Manoj Pandey", "Sreeja Nair", "Zoya Sheikh", "Kabir Malhotra", "Varun Bhatia",
         "Amrita Saxena", "Karthik Subramanian"],
        "2025-08-04 11:30",
    ),
    "paylark-pay-ops": (
        "Nikhil Fernandes",
        "Paylark Pay: success rate, bank issues, settlements and merchant escalations.",
        False,
        ["Nikhil Fernandes", "Tejas Patil", "Omkar Deshpande", "Ayesha Khan", "Kabir Malhotra", "Mohit Khanna"],
        "2025-06-02 11:00",
    ),
    "fraud-and-disputes": (
        "Ayesha Khan",
        "Disputes, chargebacks and fraud rules. Alerts from Askboard post here.",
        False,
        ["Ayesha Khan", "Nikhil Fernandes", "Tejas Patil", "Varun Bhatia", "Lalitha Srinivasan", "Kabir Malhotra",
         "Prakash Hegde"],
        "2025-07-01 10:15",
    ),
    "finance-close": (
        "Kabir Malhotra",
        "Month-end close, the finance workbook, budgets and the P&L.",
        False,
        ["Deepa Venkatesh", "Mohit Khanna", "Kabir Malhotra", "Omkar Deshpande", "Varun Bhatia"],
        "2026-01-19 12:00",
    ),
    "leadership": (
        "Raghav Menon",
        "CEO, CFO, CRO and CDO. Private.",
        True,
        ["Raghav Menon", "Mohit Khanna", "Nandita Sen", "Kabir Malhotra"],
        "2025-12-01 18:20",
    ),
    "fraud-ring-war-room": (
        "Ayesha Khan",
        "The BNPL and QR fraud ring, September 2026. Private until we close it out.",
        True,
        ["Ayesha Khan", "Nikhil Fernandes", "Tejas Patil", "Varun Bhatia", "Zoya Sheikh", "Omkar Deshpande",
         "Prakash Hegde", "Kabir Malhotra", "Nandita Sen"],
        "2026-09-10 16:40",
    ),
}  # fmt: skip
