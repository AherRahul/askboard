"""The small traces of everyday use that history.py writes: favorites, saved views, Meera's own saved queries and
Python script, and the SQL people run in the SQL editor.

Dates are "YYYY-MM-DD HH:MM", India time. Every one comes after the thing it points at was made (boards.py) and
after the person joined (team.py).
"""

from __future__ import annotations

from typing import Any

EXEC = "Executive overview"
GROWTH = "Growth & marketing"
APP = "App & funnel"
CATEGORY = "Category performance"
SUPPLY = "Supply chain & delivery"
CARE = "Returns & customer experience"
WAR_ROOM = "Diwali 2026 sale war room"
FINANCE = "Finance"
STOCK = "Stock cover by warehouse"  # built by Ask AI for Manoj on 15 September 2026

# --- Favorites --------------------------------------------------------------------------------------------------------

# person -> [(board, when they starred it)]
FAVORITE_BOARDS: dict[str, list[tuple[str, str]]] = {
    "Meera Iyer": [(EXEC, "2025-02-27 17:30"), (FINANCE, "2025-03-14 10:05"), (WAR_ROOM, "2026-10-15 09:10")],
    "Prakash Iyengar": [(EXEC, "2025-02-26 10:00"), (SUPPLY, "2025-03-21 18:00")],
    "Zoya Mirza": [(EXEC, "2025-02-25 15:20"), (CATEGORY, "2025-10-08 17:20"), (WAR_ROOM, "2026-10-14 18:05")],
    "Harish Kamath": [(EXEC, "2025-03-03 10:25"), (FINANCE, "2025-03-17 09:40")],
    "Lavanya Subramaniam": [(EXEC, "2025-03-03 12:10"), (FINANCE, "2025-03-14 11:00")],
    "Neeraj Goyal": [(FINANCE, "2025-03-14 11:20")],
    "Manoj Yadav": [(SUPPLY, "2025-03-25 18:00"), (STOCK, "2026-09-15 10:30")],
    "Sunil Patil": [(SUPPLY, "2025-03-26 09:30")],
    "Varun Saxena": [(GROWTH, "2025-04-29 17:10"), (APP, "2025-08-20 10:00")],
    "Tanya Fernandes": [(GROWTH, "2025-05-02 17:30"), (EXEC, "2025-05-05 09:45"), (WAR_ROOM, "2026-10-15 10:00")],
    "Siddharth Rao": [(GROWTH, "2025-05-02 17:40")],
    "Rekha Venkatesh": [(CARE, "2025-05-21 17:30")],
    "Ira Bhattacharya": [(CATEGORY, "2025-10-08 17:40")],
    "Kunal Ahuja": [(CATEGORY, "2025-10-09 09:50")],
    "Partha Dutta": [(SUPPLY, "2025-06-17 10:10")],
    "Aniket Deshpande": [(APP, "2025-08-20 16:20")],
    "Imran Shaikh": [(CARE, "2026-02-10 11:00")],
    "Divya Nair": [(CATEGORY, "2026-03-03 10:30")],
}  # fmt: skip

# person -> [(chart, when they starred it)]
FAVORITE_CHARTS: dict[str, list[tuple[str, str]]] = {
    "Meera Iyer": [("GMV by month", "2025-03-01 09:40"), ("Cash on delivery share of orders", "2025-06-10 18:15"),
                   ("On-time rate by warehouse, month by month", "2025-07-08 11:20"),
                   ("Festive season GMV, day by day", "2026-10-16 08:50")],
    "Harish Kamath": [("GMV by month", "2025-03-03 10:40")],
    "Zoya Mirza": [("GMV this month", "2025-02-25 15:25"), ("Subcategory scorecard by quarter", "2025-10-08 17:25")],
    "Lavanya Subramaniam": [("Collected and net received by month", "2025-03-14 11:05"),
                            ("Cost to collect ₹1,000, by payment method", "2025-03-14 11:10")],
    "Manoj Yadav": [("On-time rate by warehouse, month by month", "2025-03-25 18:05"),
                    ("RTO rate: cash on delivery against prepaid", "2025-04-08 12:30")],
    "Siddharth Rao": [("Return on ad spend by paid channel", "2025-05-02 17:45")],
    "Aniket Deshpande": [("Shopping funnel, last 90 days", "2025-08-20 16:25"),
                         ("Conversion: app 4 against app 5", "2026-03-27 10:30")],
    "Rekha Venkatesh": [("CSAT by time to solve", "2025-05-21 17:35")],
    "Ira Bhattacharya": [("Category group ranking by month", "2025-10-08 17:45")],
    "Kunal Ahuja": [("Rivet & Row jeans: share returned", "2026-06-10 12:15")],
}  # fmt: skip

# --- Saved views ------------------------------------------------------------------------------------------------------
# A saved view keeps a board's tab and filter picks under a name, for everyone who opens the board. The filters are
# the board's own, in order: f0 is the first filter, f1 the second (boards.py). Only people who may edit boards save
# views, so category heads ask the data team.

# (board, view name, saved by, when, tab or None, {filter key: [values]})
VIEWS: list[tuple[str, str, str, str, str | None, dict[str, list[str]]]] = [
    (EXEC, "South and West", "Meera Iyer", "2025-06-18 11:20", None, {"f1": ["South", "West"]}),
    (EXEC, "Fashion groups", "Zoya Mirza", "2025-07-02 16:40", None, {"f0": ["Women's fashion", "Men's fashion"]}),
    (SUPPLY, "Delhivery and Blue Dart", "Manoj Yadav", "2025-09-10 12:15", None,
     {"f1": ["Delhivery", "Blue Dart"]}),
    (SUPPLY, "Kolkata and Hyderabad", "Meera Iyer", "2026-07-09 10:35", None, {"f0": ["CCU", "HYD"]}),
    (SUPPLY, "Gurugram only", "Manoj Yadav", "2026-12-15 09:20", None, {"f0": ["GGN"]}),
    (CATEGORY, "Women's fashion and kids", "Shreya Banerjee", "2025-10-09 11:30", None,
     {"f0": ["Women's fashion", "Kids"]}),
    (CATEGORY, "Men's fashion and footwear", "Shreya Banerjee", "2025-10-09 11:40", None,
     {"f0": ["Men's fashion", "Footwear"]}),
    (CATEGORY, "Fashion returns", "Zoya Mirza", "2026-06-11 15:10", "quality",
     {"f0": ["Women's fashion", "Men's fashion"]}),
    (CATEGORY, "Home & living and beauty", "Zoya Mirza", "2026-03-04 12:00", None,
     {"f0": ["Home & living", "Beauty"]}),
    (APP, "Android and iOS", "Aniket Deshpande", "2025-08-22 11:10", None, {"f0": ["Android", "iOS"]}),
    (GROWTH, "Google and Meta", "Siddharth Rao", "2025-06-04 15:30", None, {"f0": ["Google Shopping", "Meta Ads"]}),
    (CARE, "East and North-East", "Rekha Venkatesh", "2026-07-10 10:05", None, {"f0": ["East", "North-East"]}),
    (WAR_ROOM, "Fashion in the sale", "Tanya Fernandes", "2026-10-17 10:20", None,
     {"f0": ["Women's fashion", "Men's fashion"]}),
    (WAR_ROOM, "After the sale", "Zoya Mirza", "2026-11-07 10:50", "review", {}),
]  # fmt: skip


def view_state(tab: str | None, picks: dict[str, list[str]]) -> dict[str, Any]:
    """The state a saved view stores, as the board page writes it."""
    return {"tab": tab, "filters": picks, "cross_filters": [], "parameters": {}}


# --- Meera's own work -------------------------------------------------------------------------------------------------

SHOP = "Shop database"

# name -> (saved on, source, schema, SQL)
MEERA_QUERIES: dict[str, tuple[str, str, str, str]] = {
    "Monthly GMV, orders and order value": (
        "2025-03-11 18:05",
        SHOP,
        "public",
        """SELECT date_trunc('month', order_date)::date AS month,
       COUNT(*) AS orders,
       SUM(items_total) AS gmv,
       ROUND(SUM(items_total) / COUNT(*), 0) AS aov
FROM orders
WHERE status <> 'Cancelled'
GROUP BY 1
ORDER BY 1""",
    ),
    "Board pack: the month in five numbers": (
        "2026-04-02 09:40",
        SHOP,
        "public",
        """SELECT date_trunc('month', order_date)::date AS month,
       SUM(items_total) AS gmv,
       COUNT(*) AS orders,
       ROUND(AVG(CASE WHEN is_first_order THEN 1.0 ELSE 0 END), 3) AS first_order_share,
       ROUND(AVG(CASE WHEN payment_method = 'Cash on delivery' THEN 1.0 ELSE 0 END), 3) AS cod_share,
       ROUND(SUM(items_total) / COUNT(*), 0) AS aov
FROM orders
WHERE status <> 'Cancelled' AND order_date >= DATE '2025-04-01'
GROUP BY 1
ORDER BY 1 DESC""",
    ),
    "Festive sale pace, 2026 against 2025": ("2026-10-17 21:30", SHOP, "public", """SELECT sale_event, order_date,
       COUNT(*) AS orders,
       SUM(items_total) AS gmv
FROM orders
WHERE status <> 'Cancelled'
  AND sale_event IN ('Big Festive Sale 2025', 'Big Festive Sale 2026')
GROUP BY sale_event, order_date
ORDER BY sale_event, order_date"""),
}  # fmt: skip

PACE_SQL = MEERA_QUERIES["Festive sale pace, 2026 against 2025"][3]
PACE_CODE = """import matplotlib.pyplot as plt

# Was the Big Festive Sale 2026 ahead of last year's at the same point? Both sales are lined up by sale day
# (day 1 is each sale's first day) and GMV is added up day by day, in lakh rupees.
days["gmv"] = days["gmv"].astype(float)  # Postgres sends numeric as Decimal
days["sale_day"] = days.groupby("{group}").cumcount() + 1
pace = days.pivot(index="sale_day", columns="sale_event", values="gmv").cumsum() / 1e5
pace.columns = [name.replace("Big Festive Sale ", "") for name in pace.columns]
pace["ahead"] = (pace["2026"] / pace["2025"] - 1).round(3)
print(pace.round(2).to_string())

totals = days.groupby("sale_event").agg(days=("sale_day", "max"), orders=("orders", "sum"), gmv=("gmv", "sum"))
print(totals.to_string())

fig, ax = plt.subplots(figsize=(9, 4))
pace[["2025", "2026"]].plot(ax=ax)
ax.set_xlabel("Day of the sale")
ax.set_ylabel("GMV so far, lakh rupees")
ax.set_title("Big Festive Sale: 2026 against 2025, day by day")
lab.output("GMV so far by sale day", pace.reset_index())
lab.output("Sale pace", fig)
"""

# The script's first version grouped by a column that isn't there (sale_events): that run fails with a KeyError,
# Meera fixes it and saves version 2. Python runs are kept for 90 days, so only runs from late September 2026 on
# are here.
MEERA_SCRIPT: dict[str, Any] = {
    "name": "Festive sale pace: 2026 against 2025",
    "description": "Both Big Festive Sales lined up by sale day, with GMV added up day by day, to see whether this "
    "year's sale was ahead of last year's at the same point.",
    "saved": "2026-11-07 09:05",
    "alias": "days",
    "source": (SHOP, "public"),
    "sql": PACE_SQL,
    "first_code": PACE_CODE.replace("{group}", "sale_events"),
    "code": PACE_CODE.replace("{group}", "sale_event"),
    "fixed": "2026-11-07 09:14",
    # (when, which version ran)
    "runs": [("2026-11-07 09:06", 1), ("2026-11-07 09:15", 2), ("2026-12-02 10:30", 2)],
}


# --- The SQL editor: who runs what ------------------------------------------------------------------------------------
# Run history from 4 February 2025: the saved queries in the Query library (work.py, and Meera's above), run again and
# again by the people who use them, and everyday checks typed in the editor. An access rule on a source's datasets
# keeps a person out of that source in the SQL editor, so growth, care and product query their own sources only.

DESK, SPEND, APP_DATA = "Support desk tickets", "Marketing spend tracker", "App analytics"
SOURCES = {"shop": (SHOP, "public"), "desk": (DESK, "Support_desk_tickets"),
           "spend": (SPEND, "Marketing_spend_tracker"), "app": (APP_DATA, "App_analytics")}  # fmt: skip

# How likely each person is to sit down with the SQL editor on a working day.
SQL_RATE: dict[str, float] = {
    "Zoya Mirza": 0.42, "Prakash Iyengar": 0.34, "Varun Saxena": 0.34, "Shreya Banerjee": 0.34, "Meera Iyer": 0.12,
    "Neeraj Goyal": 0.2, "Manoj Yadav": 0.18, "Siddharth Rao": 0.14, "Tanya Fernandes": 0.04, "Gautam Rawat": 0.16,
    "Rekha Venkatesh": 0.12, "Imran Shaikh": 0.16, "Aniket Deshpande": 0.18,
}  # fmt: skip

# Everyday checks: (who, source, SQL, slips). {week_ago}, {yesterday} and {month_start} are filled in for the day;
# each slip is (what is typed, instead of) and fails the way the database answers it, then gets fixed.
DAILY_SQL: list[tuple[list[str], str, str, list[tuple[str, str]]]] = [
    (["Zoya Mirza", "Prakash Iyengar", "Varun Saxena", "Meera Iyer", "Shreya Banerjee"], "shop",
     """SELECT order_date, COUNT(*) AS orders, SUM(items_total) AS gmv
FROM orders
WHERE status <> 'Cancelled' AND order_date >= DATE '{week_ago}'
GROUP BY order_date
ORDER BY order_date""", [("order_dte >=", "order_date >="), ("SUM(item_total)", "SUM(items_total)")]),
    (["Prakash Iyengar", "Zoya Mirza"], "shop",
     """SELECT MAX(order_ts) AS latest_order, COUNT(*) AS orders
FROM orders
WHERE order_date = DATE '{yesterday}'""", [("FROM order\n", "FROM orders\n")]),
    (["Shreya Banerjee", "Zoya Mirza", "Varun Saxena"], "shop",
     """SELECT category_group, SUM(line_amount) AS gmv, SUM(quantity) AS units
FROM order_lines
WHERE status <> 'Cancelled' AND order_date >= DATE '{week_ago}'
GROUP BY category_group
ORDER BY gmv DESC""", [("GROUP BY category_group\n", "GROUP BY category_name\n")]),
    (["Manoj Yadav", "Prakash Iyengar", "Zoya Mirza"], "shop",
     """SELECT courier, COUNT(*) AS parcels,
       ROUND(AVG(CASE WHEN delivered_at::date <= promised_date THEN 1.0 ELSE 0 END), 3) AS on_time
FROM shipments
WHERE status = 'Delivered' AND dispatched_at >= DATE '{week_ago}' AND dispatched_at < DATE '{yesterday}'
GROUP BY courier
ORDER BY on_time""", [("promised_date THEN 1.0", "promise_date THEN 1.0")]),
    (["Neeraj Goyal", "Zoya Mirza"], "shop",
     """SELECT method, COUNT(*) AS payments, SUM(amount) AS collected, SUM(refund_amount) AS refunded
FROM payments
WHERE paid_at >= DATE '{month_start}'
GROUP BY method
ORDER BY collected DESC""", [("SUM(refund_amount) AS refunded\nFROM payments", "SUM(refund) AS refunded\nFROM "
                                                                               "payments")]),
    (["Rekha Venkatesh", "Imran Shaikh"], "desk",
     """SELECT category, COUNT(*) AS tickets, ROUND(AVG(csat), 2) AS csat
FROM tickets
WHERE CAST(created_at AS TIMESTAMP) >= TIMESTAMP '{week_ago}'
GROUP BY category
ORDER BY tickets DESC""", [("FROM ticket\n", "FROM tickets\n")]),
    (["Siddharth Rao", "Tanya Fernandes", "Varun Saxena", "Gautam Rawat"], "spend",
     """SELECT channel, SUM(spend_inr) AS spend,
       ROUND(SUM(attributed_revenue_inr) / NULLIF(SUM(spend_inr), 0), 2) AS roas
FROM Marketing_spend_tracker_Paid_media
WHERE CAST(date AS DATE) >= DATE '{week_ago}'
GROUP BY channel
ORDER BY spend DESC""", [("SUM(spend) AS spend", "SUM(spend_inr) AS spend")]),
    (["Aniket Deshpande", "Varun Saxena"], "app",
     """SELECT platform, COUNT(*) AS sessions,
       ROUND(AVG(CASE WHEN funnel_placed_order THEN 1 ELSE 0 END), 4) AS conversion
FROM app_sessions
WHERE started_at >= TIMESTAMP '{week_ago}'
GROUP BY platform""", [("funnel.placed_order", "funnel_placed_order")]),
]  # fmt: skip

# How a saved query's dates move with time: "fixed" (one event: run only in its window), "year" (this year or this
# financial year: people run last year's version before the new year starts) or "rolling" (last 90 days).
# name -> (how, last day it is run or None, how heavy: light, medium or heavy)
SAVED_HABITS: dict[str, tuple[str, str | None, str]] = {
    "Daily GMV during the Big Festive Sale": ("fixed", "2026-11-20", "medium"),
    "RTO by pincode, cash on delivery": ("year", None, "heavy"),
    "Courier on-time in the peak weeks": ("fixed", None, "heavy"),
    "Refunds by mode, this financial year": ("year", None, "medium"),
    "Gateway and COD fees by provider, monthly": ("year", None, "medium"),
    "Rivet & Row slim fit returns by reason": ("fixed", "2026-07-31", "medium"),
    "Repeat customers by first order month": ("fixed", None, "heavy"),
    "Stock cover under 45 days, latest count": ("fixed", None, "light"),
    "Teak Club tiers: share of GMV this year": ("year", None, "medium"),
    "ROAS by channel and month": ("year", None, "medium"),
    "Creator fees against revenue, by tier": ("year", None, "light"),
    "Funnel by app version, last 90 days": ("rolling", None, "heavy"),
    "Tickets open more than 48 hours": ("rolling", None, "medium"),
    "CSAT by agent team, last 90 days": ("rolling", None, "medium"),
    "Monthly GMV, orders and order value": ("fixed", None, "medium"),
    "Board pack: the month in five numbers": ("fixed", None, "medium"),
    "Festive sale pace, 2026 against 2025": ("fixed", "2026-11-15", "medium"),
}
