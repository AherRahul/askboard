"""Thread & Teak's day-to-day work in Askboard, besides boards and chat: alerts and digests, morning refreshes, the
Query library and Run history, verified answers, the Data glossary, Python editor scripts, automations and the
links the team shared. build.py makes them; history.py and backdate.py read the dates (India time,
"YYYY-MM-DD HH:MM"; the "send" lists are 2026 "MM-DD HH:MM"). An automation's run list only sets how many real runs
build.py makes: `history.py runs` puts them on the schedule and adds the earlier runs.

Who does what follows the roles in team.py. One thing shapes the SQL work: someone covered by an access rule on a
source's datasets can't query that source directly in the SQL editor, so growth, customer care and product run
their SQL on the uploads and the app analytics copy, and Siddharth's one try on the Shop database is refused.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta

from content import APP, CREATORS, DESK, SHOP, SPEND

# --- Alerts and digests -----------------------------------------------------------------------------------------------

# name -> spec. An alert watches a chart; a digest (type "report") sends a board. "send" lists when each send-now
# delivery is dated by backdate.py (one send now per date). Chat alerts post in the channel named in "channel_name".
ALERTS: dict[str, dict] = {
    "On-time delivery below 92%": {
        "owner": "Manoj Yadav", "made": "2025-07-08 10:30", "type": "alert",
        "description": "Posts in #supply-chain when on-time delivery over the last 30 days drops under 92%.",
        "chart": "On-time delivery, last 30 days", "condition": "on_time_rate < 0.92",
        "channel": "chat", "channel_name": "supply-chain", "format": "none", "cron": "0 8 * * *",
        "send": [],  # its firings are posted by history.py, in time order
    },
    "Open tickets above 20": {
        "owner": "Rekha Venkatesh", "made": "2025-06-05 11:00", "type": "alert",
        "description": "Emails the care leads when more than 20 tickets are still open or waiting on us.",
        "chart": "Open tickets", "condition": "tickets > 20",
        "channel": "email", "people": ["Rekha Venkatesh", "Imran Shaikh"], "format": "image",
        "cron": "0 9 * * 1-6", "send": ["12-24 09:00"],
    },
    "Cash on delivery share above 25%": {
        "owner": "Neeraj Goyal", "made": "2025-04-21 12:15", "type": "alert",
        "description": "Tells finance if cash on delivery climbs back above a quarter of orders in the latest month.",
        "chart": "Cash on delivery share of orders", "condition": "last(cod_share) > 0.25",
        "channel": "email", "people": ["Neeraj Goyal", "Lavanya Subramaniam"], "format": "csv",
        "cron": "0 9 * * 1", "send": ["12-21 09:00"],
    },
    "App conversion below 3%": {
        "owner": "Aniket Deshpande", "made": "2025-08-27 15:00", "type": "alert",
        "description": "Posts in #product-app when this month's app conversion falls under 3% (a broken release).",
        "chart": "App conversion this month", "condition": "last(conversion) < 0.03",
        "channel": "chat", "channel_name": "product-app", "format": "none", "cron": "30 9 * * *",
        "send": [],  # its firings are posted by history.py, in time order
    },
    "Average CSAT under 3.9": {
        "owner": "Rekha Venkatesh", "made": "2025-06-05 11:20", "type": "alert",
        "description": "Emails the care leads if this month's average CSAT slips under 3.9.",
        "chart": "Average CSAT this month", "condition": "last(avg_csat) < 3.9",
        "channel": "email", "people": ["Rekha Venkatesh", "Imran Shaikh"], "format": "image",
        "cron": "0 10 * * 1", "send": ["12-21 10:00"],
    },
    "Monday executive digest": {
        "owner": "Zoya Mirza", "made": "2025-03-07 10:00", "type": "report",
        "description": "The Executive overview board as a PDF, every Monday at 9 for the leadership call.",
        "board": "Executive overview", "channel": "email",
        "people": ["Harish Kamath", "Lavanya Subramaniam", "Tanya Fernandes", "Manoj Yadav", "Rekha Venkatesh",
                   "Meera Iyer"],
        "format": "pdf", "cron": "0 9 * * 1", "send": ["12-21 09:00"],
    },
    "Supply chain morning digest": {
        "owner": "Manoj Yadav", "made": "2025-04-02 10:45", "type": "report",
        "description": "The Supply chain & delivery board as a PDF before the 9 o'clock warehouse call.",
        "board": "Supply chain & delivery", "channel": "email",
        "people": ["Manoj Yadav", "Sunil Patil", "Partha Dutta"],
        "format": "pdf", "cron": "30 8 * * 1-6", "send": ["12-24 08:30"],
    },
    "Weekly returns and care digest": {
        "owner": "Rekha Venkatesh", "made": "2025-06-09 11:40", "type": "report",
        "description": "The Returns & customer experience board as a PDF on Monday mornings.",
        "board": "Returns & customer experience", "channel": "email",
        "people": ["Rekha Venkatesh", "Imran Shaikh", "Meera Iyer"],
        "format": "pdf", "cron": "0 10 * * 1", "send": [],
    },
    "Festive sale war room, every 2 hours": {
        "owner": "Zoya Mirza", "made": "2026-10-15 18:30", "type": "report",
        "description": "The war room board as a PDF every two hours from 10 am to 10 pm during the sale. "
                       "Paused after the sale ended.",
        "board": "Diwali 2026 sale war room", "channel": "email",
        "people": ["Harish Kamath", "Tanya Fernandes", "Manoj Yadav", "Siddharth Rao", "Zoya Mirza"],
        "format": "pdf", "cron": "0 10-22/2 * * *", "send": [], "paused": "2026-11-07 10:15",
    },
}  # fmt: skip

# Boards that refresh before people come in (owner sets it), and datasets copied into Askboard every morning.
BOARD_REFRESH = {
    "Executive overview": ("Zoya Mirza", "0 7 * * *", "2025-03-07 10:10"),
    "Supply chain & delivery": ("Zoya Mirza", "0 6 * * *", "2025-04-02 11:00"),
    "Finance": ("Neeraj Goyal", "0 7 * * 1-5", "2025-03-14 12:30"),
}
IMPORTED = {
    # dataset -> (who switched it, time of the daily copy, when)
    "Order lines": ("Prakash Iyengar", "06:00", "2025-07-15 18:10"),
    "Shipments": ("Prakash Iyengar", "06:15", "2025-07-15 18:20"),
}

# --- SQL editor: the Query library and Run history --------------------------------------------------------------------

PG = (SHOP, "public")
APP_COPY = (APP, "App_analytics")
TICKETS = (DESK, "Support_desk_tickets")
MEDIA = (SPEND, "Marketing_spend_tracker")
CREATOR = (CREATORS, "Influencer_campaigns")

# name -> (who saved it, saved on, (source, schema), SQL)
SAVED_QUERIES: dict[str, tuple[str, str, tuple[str, str], str]] = {
    "Daily GMV during the Big Festive Sale": ("Zoya Mirza", "2026-10-17 10:20", PG, """SELECT order_date,
       COUNT(DISTINCT order_id) AS orders,
       SUM(line_amount) AS gmv,
       SUM(line_amount) / COUNT(DISTINCT order_id) AS aov
FROM order_lines
WHERE status <> 'Cancelled'
  AND order_date BETWEEN DATE '2026-10-16' AND DATE '2026-11-06'
GROUP BY order_date
ORDER BY order_date"""),
    "RTO by pincode, cash on delivery": ("Manoj Yadav", "2025-05-12 16:40", PG, """SELECT o.ship_pincode, o.ship_city,
       COUNT(*) AS cod_shipments,
       SUM(CASE WHEN s.is_rto THEN 1 ELSE 0 END) AS rto,
       ROUND(AVG(CASE WHEN s.is_rto THEN 1.0 ELSE 0 END), 3) AS rto_rate
FROM orders o
JOIN shipments s ON s.order_id = o.order_id
WHERE o.payment_method = 'Cash on delivery'
  AND s.dispatched_at >= DATE '2026-04-01'
GROUP BY o.ship_pincode, o.ship_city
HAVING COUNT(*) >= 20
ORDER BY rto_rate DESC
LIMIT 50"""),
    "Courier on-time in the peak weeks": ("Manoj Yadav", "2026-10-27 11:05", PG, """SELECT s.courier, w.warehouse_code,
       COUNT(*) AS shipments,
       ROUND(AVG(CASE WHEN s.delivered_at::date <= s.promised_date THEN 1.0 ELSE 0 END), 3) AS on_time,
       ROUND(AVG(s.delivered_at::date - s.dispatched_at::date), 1) AS avg_days
FROM shipments s
JOIN warehouses w ON w.warehouse_id = s.warehouse_id
WHERE s.status = 'Delivered'
  AND s.dispatched_at >= DATE '2026-10-12' AND s.dispatched_at < DATE '2026-11-09'
GROUP BY s.courier, w.warehouse_code
ORDER BY on_time"""),
    "Refunds by mode, this financial year": (
        "Neeraj Goyal",
        "2025-04-16 15:30",
        PG,
        """SELECT DATE_TRUNC('month', requested_at)::date AS month,
       COALESCE(refund_mode, 'Not refunded yet') AS refund_mode,
       COUNT(*) AS returns,
       SUM(refund_amount) AS refunded
FROM returns
WHERE requested_at >= DATE '2026-04-01'
GROUP BY 1, 2
ORDER BY 1, 2""",
    ),
    "Gateway and COD fees by provider, monthly": (
        "Neeraj Goyal",
        "2025-03-19 12:10",
        PG,
        """SELECT DATE_TRUNC('month', paid_at)::date AS month, method, provider,
       COUNT(*) AS payments,
       SUM(amount) AS collected,
       SUM(gateway_fee + cod_handling_fee) AS fees,
       ROUND((SUM(gateway_fee + cod_handling_fee) * 1000 / NULLIF(SUM(amount), 0))::numeric, 1) AS fee_per_1000
FROM payments
WHERE paid_at >= DATE '2026-04-01' AND status IN ('Captured', 'Collected on delivery')
GROUP BY 1, 2, 3
ORDER BY 1, fees DESC""",
    ),
    "Rivet & Row slim fit returns by reason": (
        "Shreya Banerjee",
        "2026-05-27 16:15",
        PG,
        """SELECT DATE_TRUNC('month', r.requested_at)::date AS month, r.reason,
       COUNT(*) AS returns
FROM returns r
JOIN products p ON p.product_id = r.product_id
WHERE p.brand_name = 'Rivet & Row' AND p.product_name ILIKE '%slim fit%'
  AND r.requested_at >= DATE '2026-03-01'
GROUP BY 1, 2
ORDER BY 1, returns DESC""",
    ),
    "Repeat customers by first order month": ("Varun Saxena", "2025-04-23 12:30", PG, """WITH firsts AS (
  SELECT customer_id, MIN(order_date) AS first_order
  FROM orders WHERE status <> 'Cancelled'
  GROUP BY customer_id
)
SELECT DATE_TRUNC('month', f.first_order)::date AS first_month,
       COUNT(DISTINCT f.customer_id) AS new_customers,
       COUNT(DISTINCT CASE WHEN o.order_date > f.first_order THEN f.customer_id END) AS ordered_again,
       ROUND(COUNT(DISTINCT CASE WHEN o.order_date > f.first_order THEN f.customer_id END) * 1.0
             / COUNT(DISTINCT f.customer_id), 3) AS repeat_rate
FROM firsts f
JOIN orders o ON o.customer_id = f.customer_id AND o.status <> 'Cancelled'
WHERE f.first_order >= DATE '2025-01-01'
GROUP BY 1
ORDER BY 1"""),
    "Stock cover under 45 days, latest count": (
        "Prakash Iyengar",
        "2025-03-18 17:20",
        PG,
        """SELECT w.warehouse_code, c.category_group, c.category_name,
       i.units_on_hand, i.days_of_cover, i.stockout_skus
FROM inventory_snapshots i
JOIN warehouses w ON w.warehouse_id = i.warehouse_id
JOIN categories c ON c.category_id = i.category_id
WHERE i.snapshot_date = (SELECT MAX(snapshot_date) FROM inventory_snapshots)
  AND i.days_of_cover < 45
ORDER BY i.days_of_cover""",
    ),
    "Teak Club tiers: share of GMV this year": ("Varun Saxena", "2025-05-07 18:05", PG, """SELECT lifetime_tier,
       COUNT(DISTINCT customer_id) AS customers,
       SUM(line_amount) AS gmv,
       ROUND((SUM(line_amount) / SUM(SUM(line_amount)) OVER ())::numeric, 3) AS share_of_gmv
FROM order_lines
WHERE status <> 'Cancelled' AND order_date >= DATE '2026-01-01'
GROUP BY lifetime_tier
ORDER BY gmv DESC"""),
    "ROAS by channel and month": (
        "Siddharth Rao",
        "2025-04-29 12:20",
        MEDIA,
        """SELECT DATE_TRUNC('month', CAST(date AS DATE)) AS month, channel,
       SUM(spend_inr) AS spend,
       SUM(attributed_revenue_inr) AS revenue,
       ROUND(SUM(attributed_revenue_inr) / NULLIF(SUM(spend_inr), 0), 2) AS roas
FROM Marketing_spend_tracker_Paid_media
WHERE CAST(date AS DATE) >= DATE '2026-04-01'
GROUP BY 1, 2
ORDER BY 1, roas DESC""",
    ),
    "Creator fees against revenue, by tier": (
        "Gautam Rawat",
        "2026-01-21 14:45",
        CREATOR,
        """SELECT tier, COUNT(*) AS campaigns,
       SUM(fee_inr) AS fees,
       SUM(revenue_inr) AS revenue,
       ROUND(SUM(revenue_inr) / NULLIF(SUM(fee_inr), 0), 2) AS revenue_per_rupee
FROM Influencer_campaigns
WHERE CAST(start_date AS DATE) >= DATE '2026-01-01'
GROUP BY tier
ORDER BY revenue_per_rupee DESC""",
    ),
    "Funnel by app version, last 90 days": (
        "Aniket Deshpande",
        "2025-08-21 11:40",
        APP_COPY,
        """SELECT platform, app_version,
       COUNT(*) AS sessions,
       ROUND(AVG(CASE WHEN funnel_added_to_cart THEN 1 ELSE 0 END), 3) AS cart_rate,
       ROUND(AVG(CASE WHEN funnel_placed_order THEN 1 ELSE 0 END), 4) AS conversion
FROM app_sessions
WHERE started_at >= TIMESTAMP '2026-09-27'
GROUP BY platform, app_version
HAVING COUNT(*) >= 100
ORDER BY platform, app_version""",
    ),
    "Tickets open more than 48 hours": (
        "Imran Shaikh",
        "2026-02-17 10:30",
        TICKETS,
        """SELECT category, priority, COUNT(*) AS tickets,
       ROUND(AVG(resolution_hours), 1) AS avg_hours
FROM tickets
WHERE resolution_hours > 48
  AND CAST(created_at AS TIMESTAMP) >= TIMESTAMP '2026-10-01'
GROUP BY category, priority
ORDER BY tickets DESC""",
    ),
    "CSAT by agent team, last 90 days": (
        "Rekha Venkatesh",
        "2025-10-08 16:00",
        TICKETS,
        """SELECT a.team, COUNT(*) AS tickets,
       ROUND(AVG(t.csat), 2) AS csat,
       ROUND(AVG(t.first_response_minutes), 0) AS first_reply_minutes
FROM tickets t
JOIN agents a ON a.agent_id = t.agent_id
WHERE CAST(t.created_at AS TIMESTAMP) >= TIMESTAMP '2026-09-27'
  AND t.csat IS NOT NULL
GROUP BY a.team
ORDER BY csat DESC""",
    ),
}  # fmt: skip

# How often each saved query was run and by whom (the owner first). Shreya's and Gautam's runs are all before they
# left; backdate.py spreads the runs over weekday working hours between the save date and 24 December.
SAVED_RUNS: dict[str, list[str]] = {
    "Daily GMV during the Big Festive Sale": ["Zoya Mirza"] * 7 + ["Prakash Iyengar"] * 2 + ["Varun Saxena"] * 2,
    "RTO by pincode, cash on delivery": ["Manoj Yadav"] * 4 + ["Prakash Iyengar"] * 2 + ["Zoya Mirza"],
    "Courier on-time in the peak weeks": ["Manoj Yadav"] * 6 + ["Zoya Mirza"],
    "Refunds by mode, this financial year": ["Neeraj Goyal"] * 5 + ["Zoya Mirza"],
    "Gateway and COD fees by provider, monthly": ["Neeraj Goyal"] * 5,
    "Rivet & Row slim fit returns by reason": ["Shreya Banerjee"] * 4 + ["Zoya Mirza"],
    "Repeat customers by first order month": ["Varun Saxena"] * 4 + ["Zoya Mirza"],
    "Stock cover under 45 days, latest count": ["Prakash Iyengar"] * 3 + ["Manoj Yadav"] * 3,
    "Teak Club tiers: share of GMV this year": ["Varun Saxena"] * 2 + ["Neeraj Goyal"],
    "ROAS by channel and month": ["Siddharth Rao"] * 6 + ["Varun Saxena"] * 2,
    "Creator fees against revenue, by tier": ["Gautam Rawat"] * 4 + ["Siddharth Rao"] * 2,
    "Funnel by app version, last 90 days": ["Aniket Deshpande"] * 6 + ["Varun Saxena"],
    "Tickets open more than 48 hours": ["Imran Shaikh"] * 6 + ["Rekha Venkatesh"] * 2,
    "CSAT by agent team, last 90 days": ["Rekha Venkatesh"] * 4 + ["Imran Shaikh"],
}

# Quick questions typed straight into the SQL editor: (who, when, (source, schema), SQL). Some fail with the
# database's own error, the way real typing does; the next one is the fixed run.
AD_HOC: list[tuple[str, str, tuple[str, str], str]] = [
    ("Prakash Iyengar", "2025-02-04 11:05", PG, "SELECT COUNT(*) FROM orders"),
    ("Prakash Iyengar", "2025-02-04 11:07", PG, "SELECT MIN(order_date), MAX(order_date) FROM orders"),
    ("Zoya Mirza", "2025-02-11 12:10", PG, "SELECT status, COUNT(*) FROM order_line GROUP BY status"),
    ("Zoya Mirza", "2025-02-11 12:11", PG, "SELECT status, COUNT(*) FROM order_lines GROUP BY status"),
    ("Zoya Mirza", "2025-02-11 15:30", PG, "SELECT payment_method, COUNT(*) AS orders FROM orders GROUP BY 1 ORDER BY "
                                           "2 DESC"),
    ("Prakash Iyengar", "2025-02-05 16:00", PG, "SELECT warehouse_code, warehouse_name, manager_email FROM warehouses"),
    ("Prakash Iyengar", "2025-02-06 10:45", APP_COPY, "SELECT COUNT(*) AS sessions, MIN(started_at), MAX(started_at) "
     "FROM app_sessions"),
    ("Prakash Iyengar", "2025-02-07 15:40", TICKETS, "SELECT status, COUNT(*) FROM tickets GROUP BY status"),
    ("Varun Saxena", "2025-04-08 11:20", PG, "SELECT acquisition_source, COUNT(*) FROM customers GROUP BY 1 ORDER BY "
                                             "2 DESC"),
    ("Varun Saxena", "2025-04-10 17:05", APP_COPY, "SELECT traffic_source, AVG(funnel.placed_order) FROM app_sessions "
     "GROUP BY 1"),
    ("Varun Saxena", "2025-04-10 17:07", APP_COPY, "SELECT traffic_source, AVG(CASE WHEN funnel_placed_order THEN 1 "
                                                   "ELSE 0 "
     "END) AS conversion FROM app_sessions GROUP BY 1 ORDER BY 2 DESC"),
    ("Neeraj Goyal", "2025-02-26 11:30", PG, "SELECT method, SUM(gateway_fee) / SUM(amount) * 1000 FROM payments "
     "WHERE method = 'UPI' GROUP BY method HAVING SUM(gateway_fee) / SUM(gateway_fee) > 0"),
    ("Neeraj Goyal", "2025-02-26 11:34", PG, "SELECT method, SUM(gateway_fee + cod_handling_fee) * 1000 / SUM(amount) "
     "AS cost_per_1000 FROM payments WHERE status IN ('Captured', 'Collected on delivery') GROUP BY method "
     "ORDER BY 2 DESC"),
    ("Neeraj Goyal", "2025-02-27 10:15", PG, "SELECT status, COUNT(*), SUM(amount) FROM payments GROUP BY status"),
    ("Siddharth Rao", "2026-09-11 16:20", PG, "SELECT payment_method, COUNT(*) FROM orders WHERE order_date >= "
     "DATE '2026-08-01' GROUP BY 1"),
    ("Siddharth Rao", "2026-09-11 16:28", MEDIA, "SELECT channel, SUM(spend_inr) AS spend FROM "
     "Marketing_spend_tracker_Paid_media GROUP BY channel ORDER BY spend DESC"),
    ("Gautam Rawat", "2026-01-14 12:40", CREATOR, "SELECT platform, tier, COUNT(*) FROM Influencer_campaigns GROUP BY "
                                                  "1, 2"),
    ("Manoj Yadav", "2026-09-15 12:30", PG, "SELECT courier, COUNT(*) FROM shipments WHERE dispatched_at > '2026-09-01 "
     "GROUP BY courier"),
    ("Manoj Yadav", "2026-09-15 12:31", PG, "SELECT courier, COUNT(*) FROM shipments WHERE dispatched_at > "
                                            "'2026-09-01' "
     "GROUP BY courier ORDER BY 2 DESC"),
    ("Manoj Yadav", "2026-09-16 18:10", PG, "SELECT w.warehouse_code, AVG(CASE WHEN s.is_rto THEN 1.0 ELSE 0 END) AS "
                                            "rto "
     "FROM shipments s JOIN warehouses w ON w.warehouse_id = s.warehouse_id GROUP BY 1 ORDER BY 2 DESC"),
    ("Shreya Banerjee", "2025-09-22 11:15", PG, "SELECT retrun_id, reason FROM returns LIMIT 20"),
    ("Shreya Banerjee", "2025-09-22 11:16", PG, "SELECT return_id, reason, detail FROM returns ORDER BY requested_at "
                                                "DESC "
     "LIMIT 20"),
    ("Shreya Banerjee", "2026-02-10 15:50", PG, "SELECT category_group, category_name, SUM(line_amount) AS gmv FROM "
     "order_lines WHERE order_date >= DATE '2026-01-01' GROUP BY category_group ORDER BY gmv DESC"),
    ("Shreya Banerjee", "2026-02-10 15:52", PG, "SELECT category_group, category_name, SUM(line_amount) AS gmv FROM "
     "order_lines WHERE order_date >= DATE '2026-01-01' GROUP BY 1, 2 ORDER BY gmv DESC"),
    ("Aniket Deshpande", "2025-08-12 15:10", APP_COPY, "SELECT app_version, COUNT(*) FROM app_sessions WHERE platform "
                                                       "= "
     "'Android' GROUP BY 1 ORDER BY 1"),
    ("Aniket Deshpande", "2026-11-25 11:30", APP_COPY, "SELECT platform, COUNT(*) AS sessions FROM app_sessions WHERE "
     "app_version LIKE '5.3%' GROUP BY 1"),
    ("Imran Shaikh", "2026-02-11 10:40", TICKETS, "SELECT category, COUNT(*) FROM tickets WHERE status = 'Open' GROUP "
                                                  "BY 1"),
    ("Rekha Venkatesh", "2025-05-08 17:15", TICKETS, "SELECT strftime(CAST(created_at AS TIMESTAMP), '%Y-%m') AS "
                                                     "month, "
     "COUNT(*), AVG(csat) FROM tickets GROUP BY 1 ORDER BY 1"),
    ("Zoya Mirza", "2026-10-16 23:40", PG, "SELECT COUNT(*) AS orders, SUM(net_amount) AS gmv FROM orders WHERE "
     "order_date = DATE '2026-10-16' AND status <> 'Cancelled'"),
    ("Zoya Mirza", "2026-10-19 10:05", PG, "SELECT w.warehouse_code, COUNT(*) FROM shipments s JOIN warehouses w ON "
     "w.warehouse_id = s.warehouse_id WHERE s.status = 'In transit' GROUP BY 1"),
    ("Prakash Iyengar", "2026-12-02 16:30", PG, "SELECT o.ship_pincode, COUNT(*) FROM orders o WHERE o.payment_method "
                                                "= "
     "'Cash on delivery' AND o.order_date >= DATE '2026-12-01' GROUP BY 1 ORDER BY 2 DESC LIMIT 20"),
    ("Varun Saxena", "2026-12-02 12:20", PG, "SELECT DATE_TRUNC('month', order_date) AS month, COUNT(*) FILTER (WHERE "
     "is_first_order) AS new_customers FROM orders WHERE order_date >= DATE '2026-07-01' GROUP BY 1 ORDER BY 1"),
    ("Varun Saxena", "2026-12-08 15:45", PG, "SELECT coupon_code, COUNT(*) AS orders, SUM(coupon_discount) AS discount "
     "FROM orders WHERE coupon_code IS NOT NULL AND order_date >= DATE '2026-10-16' AND order_date <= "
     "DATE '2026-11-06' GROUP BY 1 ORDER BY 2 DESC LIMIT 15"),
    ("Neeraj Goyal", "2026-12-15 11:10", PG, "SELECT DATE_TRUNC('month', paid_at) AS month, SUM(refund_amount) "
     "FROM payments GROUP BY 1 ORDER BY 1 DESC LIMIT 6"),
    ("Manoj Yadav", "2026-12-23 09:50", PG, "SELECT w.warehouse_code, AVG(CASE WHEN s.delivered_at::date <= "
     "s.promised_date THEN 1.0 ELSE 0 END) AS on_time FROM shipments s JOIN warehouses w ON w.warehouse_id = "
     "s.warehouse_id WHERE s.dispatched_at >= DATE '2026-12-01' AND s.status = 'Delivered' GROUP BY 1 ORDER BY 2"),
]  # fmt: skip

# Working days between two dates (weekends left out), so spread-out runs land on office days.
YEAR = 2026


def when(stamp: str) -> datetime:
    """'MM-DD HH:MM' in 2026, India time."""
    return datetime.strptime(f"{YEAR}-{stamp}", "%Y-%m-%d %H:%M")


def spread(key: str, start: str, end: str, count: int) -> list[datetime]:
    """`count` sorted weekday times between start and end, 09:30 to 19:30, the same every run (seeded by key)."""
    rng = random.Random(key)
    first, last = when(start), when(end)
    days = [first.date() + timedelta(days=i) for i in range((last.date() - first.date()).days + 1)]
    days = [d for d in days if d.weekday() < 5] or [first.date()]
    out = []
    for _ in range(count):
        day = rng.choice(days)
        moment = datetime(day.year, day.month, day.day, 9, 30) + timedelta(minutes=rng.randint(0, 600))
        out.append(min(max(moment, first + timedelta(minutes=3)), last))
    return sorted(out)


# --- Verified answers -------------------------------------------------------------------------------------------------

# (question, who wrote it, when, dataset, SQL over the dataset, note). Prakash verifies each one.
VERIFIED: list[tuple[str, str, str, str, str, str]] = [
    ("What was GMV in the Big Festive Sale 2026?", "Zoya Mirza", "2026-11-09 12:30", "Sale calendar",
     "SELECT sale_name, planned_gmv_inr, actual_gmv_inr FROM dataset WHERE sale_name = 'Big Festive Sale 2026'",
     "GMV of non-cancelled items ordered 16 October to 6 November 2026, after item discounts and before coupons."),
    ("What share of orders is cash on delivery this month?", "Zoya Mirza", "2026-10-01 15:10", "Orders",
     "SELECT AVG(is_cod * 1.0) AS cod_share, COUNT(*) AS orders FROM dataset "
     "WHERE order_date >= DATE '2026-12-01'",
     "Counts orders, not rupees; cancelled orders are included because the customer chose the payment method."),
    ("How many parcels came back undelivered (RTO) this year?", "Zoya Mirza", "2026-10-01 15:40", "Shipments",
     "SELECT payment_type, COUNT(*) AS shipments, SUM(rto) AS rto, AVG(rto * 1.0) AS rto_rate FROM dataset "
     "WHERE dispatch_date >= DATE '2026-01-01' GROUP BY payment_type",
     "RTO means the courier brought the parcel back to us; split into cash on delivery and prepaid."),
    ("What was on-time delivery last month?", "Varun Saxena", "2026-12-02 10:20", "Shipments",
     "SELECT AVG(on_time * 1.0) AS on_time_rate, COUNT(*) AS parcels FROM dataset "
     "WHERE dispatch_date >= DATE '2026-11-01' AND dispatch_date < DATE '2026-12-01'",
     "Delivered on or before the date promised at checkout, over parcels dispatched in November 2026."),
    ("Which category group grew fastest this financial year?", "Zoya Mirza", "2026-12-03 16:45", "Order lines",
     "SELECT category_group, SUM(CASE WHEN order_date >= DATE '2026-04-01' THEN line_amount END) / "
     "SUM(CASE WHEN order_date >= DATE '2025-04-01' AND order_date < DATE '2025-12-01' THEN line_amount END) - 1 "
     "AS growth FROM dataset WHERE status <> 'Cancelled' AND order_date < DATE '2026-12-01' GROUP BY 1 "
     "ORDER BY growth DESC",
     "April to November 2026 against April to November 2025. Home & living leads."),
]  # fmt: skip

# --- Data glossary ----------------------------------------------------------------------------------------------------

TERMS = (
    "Business terms. GMV: what customers paid for items, after item discounts, before coupons, cancelled orders "
    "left out. AOV: GMV per order. COD: cash on delivery. RTO: return to origin, a parcel the courier brings back "
    "undelivered (refused, not reachable, wrong address). FC: fulfilment centre, one of our five warehouses (BHW "
    "Bhiwandi, GGN Gurugram, BLR Bengaluru, CCU Kolkata, HYD Hyderabad). Own label: brands Thread & Teak makes; "
    "partner brands sell through us on commission. Teak Club: the loyalty programme (Member, Silver, Gold, "
    "Platinum). EOSS: end of season sale (January and July). BFS: the Big Festive Sale before Diwali."
)
Col = tuple[str, str, str]  # column, label, description
# source -> (who writes it, when, schema, {table: (description, [columns])})
GLOSSARY: dict[str, tuple[str, str, str, dict[str, tuple[str, list[Col]]]]] = {
    SHOP: ("Prakash Iyengar", "2025-03-05 16:30", "public", {
        "orders": (
            "One row per order placed on the Android app, the iOS app or the website. items_total is GMV for the "
            "order; net_amount is what the customer paid after the coupon, plus shipping. " + TERMS,
            [("items_total", "GMV", "Sum of the items' selling prices after item discounts, before the coupon."),
             ("net_amount", "Amount paid", "items_total minus the coupon, plus the shipping fee."),
             ("payment_method", "Payment method", "UPI, Card, Cash on delivery, Pay later, Wallet or Net banking."),
             ("status", "Status", "Processing, Shipped, Delivered, Returned, RTO or Cancelled."),
             ("sale_event", "Sale", "The sale running when the order was placed, empty outside sales.")],
        ),
        "order_items": (
            "One row per item in an order. line_amount is the item's GMV; line_cost is what we paid for it.",
            [("line_amount", "GMV", "Quantity times the selling price after the item discount."),
             ("line_cost", "Cost", "Quantity times the buying cost. Hidden from teams that don't price."),
             ("is_returned", "Returned", "True when the customer sent the item back.")],
        ),
        "shipments": (
            "One parcel per order from one of the five fulfilment centres. promised_date is the date shown at "
            "checkout; on time means delivered_at on or before it.",
            [("is_rto", "RTO", "True when the courier brought the parcel back undelivered."),
             ("courier", "Courier", "Delhivery, Ekart, Xpressbees, Blue Dart, Shadowfax, Ecom Express or India Post."),
             ("zone", "Zone", "Local, Regional or Remote, by distance from the fulfilment centre.")],
        ),
        "payments": (
            "One payment per order. gateway_fee is what the payment gateway charged; cod_handling_fee is the "
            "courier's fee for collecting cash.",
            [("provider", "Provider", "PhonePe, Google Pay, Paytm, BHIM, card networks, wallets or pay-later firms."),
             ("refund_amount", "Refunded", "Money sent back for returns and cancellations.")],
        ),
        "inventory_snapshots": (
            "Stock on hand every Monday by fulfilment centre and category, valued at cost.",
            [("days_of_cover", "Days of cover", "Units on hand divided by the average units sold a day."),
             ("stockout_skus", "SKUs out of stock", "Products in the category with nothing left in that warehouse.")],
        ),
    }),
    DESK: ("Prakash Iyengar", "2025-05-06 11:15", "Support_desk_tickets", {
        "tickets": (
            "Every customer care ticket since January 2025, exported from the help desk each night.",
            [("first_response_minutes", "First reply (minutes)", "Minutes from the ticket to our first reply."),
             ("resolution_hours", "Hours to solve", "Hours from the ticket to solved; empty while open."),
             ("csat", "CSAT", "The customer's score from 1 to 5, when they gave one.")],
        ),
    }),
    APP: ("Prakash Iyengar", "2025-08-06 18:20", "App_analytics", {
        "app_sessions": (
            "A sample of visits to the apps and the website, copied from MongoDB every hour. started_at is UTC; "
            "the App sessions dataset adds 5.5 hours for India time.",
            [("funnel_placed_order", "Placed an order", "True when the visit ended in an order."),
             ("app_version", "App version", "4.x before 12 March 2026, 5.x after; web for the website.")],
        ),
    }),
}  # fmt: skip

# --- Python editor ----------------------------------------------------------------------------------------------------

RTO_SQL = """SELECT o.ship_pincode, o.ship_city, o.ship_region, o.payment_method,
       CASE WHEN s.is_rto THEN 1 ELSE 0 END AS rto
FROM orders o
JOIN shipments s ON s.order_id = o.order_id
WHERE s.dispatched_at >= DATE '2026-04-01'"""
RTO_CODE = """import pandas as pd

# Which pincodes send cash-on-delivery parcels back most often? A raw rate is noisy for small pincodes, so each
# one is pulled towards the overall COD rate (empirical Bayes, worth 30 parcels), then ranked.
cod = parcels[parcels["payment_method"] == "Cash on delivery"]
overall = cod["rto"].mean()
by_pin = cod.groupby(["ship_pincode", "ship_city", "ship_region"]).agg(parcels=("rto", "size"), rto=("rto", "sum"))
by_pin["raw_rate"] = by_pin["rto"] / by_pin["parcels"]
by_pin["smoothed_rate"] = (by_pin["rto"] + 30 * overall) / (by_pin["parcels"] + 30)
risky = by_pin[by_pin["parcels"] >= 15].sort_values("smoothed_rate", ascending=False).reset_index()

prepaid = parcels.loc[parcels["payment_method"] != "Cash on delivery", "rto"].mean()
print(f"COD parcels since April: {len(cod):,}, RTO {overall:.1%} (prepaid {prepaid:.1%})")
print(risky.head(10).to_string(index=False))
lab.output("Riskiest pincodes for cash on delivery", risky.head(25))
lab.output("RTO by region", cod.groupby("ship_region")["rto"].mean().sort_values(ascending=False).to_frame("rto_rate"))
"""
LIFT_SQL = """SELECT platform, app_version, CAST(started_at AS DATE) AS day,
       CASE WHEN funnel_placed_order THEN 1 ELSE 0 END AS ordered
FROM app_sessions
WHERE platform <> 'Web' AND started_at >= TIMESTAMP '2025-12-01' AND started_at < TIMESTAMP '2026-06-01'"""
LIFT_CODE = """import matplotlib.pyplot as plt
import pandas as pd
from statsmodels.stats.proportion import proportions_ztest

# Did app 5.0 (12 March 2026) really lift conversion, or is it the sale calendar? Compare app 4.x and 5.x visits
# in the same months, platform by platform, with a two-proportion z-test.
visits["generation"] = visits["app_version"].str.startswith("5.").map({True: "App 5", False: "App 4"})
rows = []
for platform, part in visits.groupby("platform"):
    counts = part.groupby("generation")["ordered"].agg(["sum", "count"])
    z, p = proportions_ztest(counts["sum"].values, counts["count"].values)
    rate = counts["sum"] / counts["count"]
    rows.append({"platform": platform, "app_4": round(rate["App 4"], 4), "app_5": round(rate["App 5"], 4),
                 "lift": round(rate["App 5"] / rate["App 4"] - 1, 3), "p_value": round(p, 6)})
result = pd.DataFrame(rows)
print(result.to_string(index=False))

weekly = visits.assign(week=pd.to_datetime(visits["day"]).dt.to_period("W").dt.start_time)
weekly = weekly.groupby(["week", "platform"])["ordered"].mean().unstack()
fig, ax = plt.subplots(figsize=(9, 4))
(weekly * 100).plot(ax=ax)
ax.axvline(pd.Timestamp("2026-03-12"), color="grey", linestyle="--")
ax.set_ylabel("Conversion, %")
ax.set_title("Weekly app conversion around the 5.0 launch")
lab.output("Conversion lift by platform", result)
lab.output("Weekly conversion", fig)
"""
DENIM_SQL = """SELECT CAST(created_at AS DATE) AS day, product_name, size_feedback, rating
FROM product_reviews
WHERE brand = 'Rivet & Row' AND category = 'Jeans'"""
DENIM_CODE = """import pandas as pd

# What did customers say about Rivet & Row jeans' sizes, month by month? The May 2026 lot was cut a size small.
reviews["month"] = pd.to_datetime(reviews["day"]).dt.to_period("M").astype(str)
share = pd.crosstab(reviews["month"], reviews["size_feedback"], normalize="index").round(3)
stars = reviews.groupby("month")["rating"].mean().round(2).rename("average_rating")
table = share.join(stars).loc["2026-01":]
print(table.to_string())
lab.output("Size feedback on Rivet & Row jeans, by month", table)
"""
# name -> (who wrote it, when, description, input alias, (source, schema), SQL, code)
SCRIPTS: dict[str, tuple[str, str, str, str, tuple[str, str], str, str]] = {
    "COD pincodes most likely to come back (RTO)": (
        "Zoya Mirza", "2026-10-29 16:10",
        "Cash-on-delivery RTO rate by pincode since the address checks began in April, smoothed towards the "
        "overall rate so small pincodes don't top the list. Feeds the morning call list.",
        "parcels", PG, RTO_SQL, RTO_CODE),
    "App 5.0 conversion lift, tested": (
        "Varun Saxena", "2026-06-03 12:30",
        "App 4 against app 5 conversion on Android and iOS from December 2025 to May 2026, with a "
        "two-proportion z-test and the weekly trend around the launch.",
        "visits", APP_COPY, LIFT_SQL, LIFT_CODE),
    "Rivet & Row jeans: size feedback by month": (
        "Shreya Banerjee", "2026-06-08 15:20",
        "Runs small, true to size or runs large, from product reviews of Rivet & Row jeans, month by month, "
        "with the average rating. Shows the May 2026 lot and the fix.",
        "reviews", APP_COPY, DENIM_SQL, DENIM_CODE),
}  # fmt: skip

# --- Automations ------------------------------------------------------------------------------------------------------

DAILY_SQL = """SELECT order_date, category_group,
       COUNT(DISTINCT order_id) AS orders,
       SUM(quantity) AS units,
       SUM(line_amount) AS gmv
FROM order_lines
WHERE status <> 'Cancelled' AND order_date >= DATE '2026-01-01'
GROUP BY order_date, category_group"""
CALL_SQL = """WITH history AS (
  SELECT o.ship_pincode, AVG(CASE WHEN s.is_rto THEN 1.0 ELSE 0 END) AS pincode_rto, COUNT(*) AS pincode_parcels
  FROM orders o JOIN shipments s ON s.order_id = o.order_id
  WHERE o.payment_method = 'Cash on delivery' AND s.dispatched_at >= DATE '2026-04-01'
  GROUP BY o.ship_pincode
)
SELECT o.order_number, o.order_date, o.ship_city, o.ship_pincode, o.net_amount, o.is_first_order,
       h.pincode_rto, h.pincode_parcels
FROM orders o
LEFT JOIN history h ON h.ship_pincode = o.ship_pincode
WHERE o.payment_method = 'Cash on delivery' AND o.order_date >= DATE '2026-12-22'"""
CALL_CODE = '''import pandas as pd


def transform(input_df: pd.DataFrame) -> pd.DataFrame:
    """Cash-on-delivery orders to confirm by phone before dispatch: first orders, big baskets and pincodes that
    often send parcels back come first."""
    df = input_df.copy()
    df["pincode_rto"] = df["{column}"].astype(float)  # Postgres sends numeric as Decimal
    df["pincode_rto"] = df["pincode_rto"].fillna(df["pincode_rto"].mean())
    first_order = df["is_first_order"].map({{True: 1.5, False: 1.0}})
    big_basket = (df["net_amount"] > 3000).map({{True: 1.3, False: 1.0}})
    df["risk"] = (df["pincode_rto"] * first_order * big_basket).round(3)
    df = df[df["risk"] >= 0.2].sort_values("risk", ascending=False)
    return df[["order_number", "order_date", "ship_city", "ship_pincode", "net_amount", "is_first_order", "risk"]]
'''
STOCK_SQL = """SELECT w.warehouse_code, w.warehouse_name, c.category_group, c.category_name,
       i.units_on_hand, i.days_of_cover, i.stockout_skus
FROM inventory_snapshots i
JOIN warehouses w ON w.warehouse_id = i.warehouse_id
JOIN categories c ON c.category_id = i.category_id
WHERE i.snapshot_date = (SELECT MAX(snapshot_date) FROM inventory_snapshots) AND i.days_of_cover < 45"""
# The call list's first version read a column called pin_rto, which the query names pincode_rto: the first run
# fails with that KeyError, Prakash fixes it the same afternoon and the second run goes through.
CALL_CODE_FIRST = CALL_CODE.format(column="pin_rto")
CALL_CODE_FIXED = CALL_CODE.format(column="pincode_rto")

# name -> (owner, made, description, cron, first runs). build.py makes one real run per entry in the last list;
# `history.py runs` dates them by the schedule (the entries' own dates are not used).
FLOWS: dict[str, tuple[str, str, str, str, list[str]]] = {
    "Daily sales by category, every morning": (
        "Prakash Iyengar", "2025-11-18 17:30",
        "Adds up yesterday's orders, units and GMV by category group from the Shop database and keeps them as "
        "the Daily sales by category dataset, before anyone is in.",
        "45 5 * * *", ["10-20 17:45", "10-21 05:45", "10-22 05:45"],
    ),
    "COD orders to call before dispatch": (
        "Prakash Iyengar", "2026-11-10 15:20",
        "Each morning: new cash-on-delivery orders, scored in a Python step by their pincode's RTO history, first "
        "order and basket size, mailed to customer care and supply chain as a call list.",
        "0 7 * * 1-6", ["11-10 15:40", "11-10 17:05", "11-11 07:00"],
    ),
    "Low stock cover to warehouse managers, Mondays": (
        "Prakash Iyengar", "2026-07-13 11:00",
        "Every Monday: categories with under 45 days of stock cover at each fulfilment centre, after the weekend "
        "count, mailed to supply chain and the warehouse managers.",
        "0 8 * * 1", ["12-01 11:10", "12-07 08:00", "12-14 08:00", "12-21 08:00"],
    ),
}  # fmt: skip

# --- Sharing ----------------------------------------------------------------------------------------------------------

SHARE_LINKS = [
    # (board, kind, name, who, when, role the link sees as, trusted origins)
    ("Diwali 2026 sale war room", "public", "For the media agency during the sale", "Tanya Fernandes", "2026-10-15 "
                                                                                                       "19:10",
     "Growth & Marketing", []),
    ("Diwali 2026 sale war room", "embed", "Office lobby screen page", "Zoya Mirza", "2026-10-15 19:25",
     "Growth & Marketing", ["https://intranet.threadteak.example"]),
]  # fmt: skip
TV = ("Bhiwandi FC floor screen", "Supply chain & delivery", "Manoj Yadav", "2025-04-14 12:00", "Supply Chain")
PDF_EXPORT = ("Executive overview", "Zoya Mirza", "2026-12-21 08:40")
