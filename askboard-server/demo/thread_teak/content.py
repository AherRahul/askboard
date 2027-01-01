"""What Thread & Teak's team builds in Askboard: sources, datasets, charts and boards, with who made each one and
when (dates are 2026, "MM-DD HH:MM" in India time). build.py makes them through the API as that person;
backdate.py sets the dates afterwards.
"""

from __future__ import annotations

from typing import Any

from team import READER_PASSWORD

# --- Sources ----------------------------------------------------------------------------------------------------------

SHOP = "Shop database"
APP = "App analytics"
DESK = "Support desk tickets"
SPEND = "Marketing spend tracker"
CREATORS = "Influencer campaigns"
CALENDAR = "Sale calendar"

# name -> (who connects it, when, description, form). Databases carry a connection form; files carry (type, file).
DATABASES: dict[str, tuple[str, str, str, dict[str, Any]]] = {
    SHOP: (
        "Meera Iyer",
        "2025-02-03 11:20",
        "The shop's own PostgreSQL read copy: orders, items, payments, shipments, returns, customers, catalogue and "
        "weekly stock. Read-only login.",
        {
            "db_type": "postgres",
            "host": "host.docker.internal",
            "port": 5434,
            "database_name": "threadteak_shop",
            "username": "threadteak_reader",
            "password": READER_PASSWORD,
            "tls_enabled": False,
        },
    ),
    APP: (
        "Prakash Iyengar",
        "2025-02-05 16:30",
        "MongoDB events store behind the Android, iOS and web apps: sessions with their funnel steps, product "
        "reviews and push notification campaigns. Copied every hour.",
        {
            "db_type": "mongodb",
            "host": "host.docker.internal",
            "port": 27018,
            "username": "threadteak_reader",
            "password": READER_PASSWORD,
            "options": {"connect_with": "host", "auth_source": "threadteak_app", "database": "threadteak_app"},
        },
    ),
}
UPLOADS: dict[str, tuple[str, str, str, str, str]] = {
    DESK: (
        "Prakash Iyengar",
        "2025-02-06 15:10",
        "Export of the support desk (tickets and agents) since January 2025, from the helpdesk's SQLite backup.",
        "sqlite",
        "threadteak_support.sqlite",
    ),
    SPEND: (
        "Prakash Iyengar",
        "2025-04-15 16:40",
        "Growth team's spend tracker: paid media by day, influencers and offline by month, one sheet each.",
        "excel",
        "marketing_spend.xlsx",
    ),
    CREATORS: (
        "Prakash Iyengar",
        "2026-01-13 16:55",
        "Every creator campaign with its fee, coupon code, clicks, orders and revenue.",
        "csv",
        "influencer_campaigns.csv",
    ),
    CALENDAR: (
        "Prakash Iyengar",
        "2025-03-04 12:15",
        "The sale calendar: each sale, its dates and offer, the growth team's GMV plan and what finance booked.",
        "json",
        "sale_calendar.json",
    ),
}

# Documents: company playbooks the team wrote, searchable by everyone (files in docs/).
DOCUMENTS = (
    "Meera Iyer",
    "2025-06-10 16:00",
    "Company playbooks",
    "Policies and playbooks the teams work to: returns and refunds, cash on delivery, and the festive sale.",
    ["returns-and-refunds-policy.md", "cod-and-rto-guidelines.md", "big-festive-sale-2026-playbook.md"],
)

# --- Datasets ---------------------------------------------------------------------------------------------------------

# Metric formats are d3-format text; "$" is the workspace currency, so "$,.0f" is whole rupees.
CUR, PCT, NUM = "$,.0f", ".1%", ",.0f"
Metric = tuple[str, str, str, str]  # key, label, formula, format

# name -> (who, when, source, description, SQL (or "table:<name>"), metrics, extra fields for the create call)
DATASETS: dict[str, tuple[str, str, str, str, str, list[Metric], dict[str, Any]]] = {
    "Order lines": (
        "Zoya Mirza",
        "2025-02-11 15:40",
        SHOP,
        "One row per item sold since January 2025 (cancelled orders left out), with its order, product, category, "
        "brand and warehouse. GMV is the item's selling price after its discount, before coupons.",
        """SELECT order_item_id, order_id, order_number, order_date, order_ts,
       CAST(EXTRACT(MONTH FROM order_date) AS INTEGER) AS month_number, platform, status, payment_method,
       CASE WHEN payment_method = 'Cash on delivery' THEN 'Cash on delivery' ELSE 'Prepaid' END AS payment_type,
       COALESCE(sale_event, 'No sale') AS sale_event, is_first_order, ship_city, ship_state, ship_region,
       warehouse_code, warehouse_name, warehouse_manager_email, lifetime_tier, sku, product_name, brand_name,
       CASE WHEN is_own_label THEN 'Own label' ELSE 'Partner brand' END AS label_type,
       category_group, category_name, category_head, category_head_email, quantity, mrp, unit_price,
       discount_pct, line_amount, line_cost, gross_margin, CASE WHEN is_returned THEN 1 ELSE 0 END AS returned
FROM order_lines
WHERE status <> 'Cancelled'""",
        [
            ("gmv", "GMV", "SUM([line_amount])", CUR),
            ("orders", "Orders", "DISTINCTCOUNT([order_id])", NUM),
            ("units", "Units", "SUM([quantity])", NUM),
            ("aov", "Average order value", "SUM([line_amount]) / NULLIF(DISTINCTCOUNT([order_id]), 0)", CUR),
            ("margin", "Gross margin", "SUM([gross_margin])", CUR),
            ("margin_pct", "Gross margin %", "SUM([gross_margin]) / NULLIF(SUM([line_amount]), 0)", PCT),
            ("return_rate", "Items returned", "AVG([returned] * 1.0)", PCT),
            ("avg_discount", "Average discount", "AVG([discount_pct])", PCT),
        ],
        {},
    ),
    "Orders": (
        "Zoya Mirza",
        "2025-02-11 17:05",
        SHOP,
        "Every order since January 2025, cancelled ones included: how it was paid, where it went, which "
        "warehouse shipped it, and whether it was delivered, returned to origin (RTO) or cancelled.",
        """SELECT o.order_id, o.order_number, o.order_ts, o.order_date,
       CAST(EXTRACT(HOUR FROM o.order_ts) AS INTEGER) AS order_hour, o.platform, o.status, o.payment_method,
       CASE WHEN o.payment_method = 'Cash on delivery' THEN 'Cash on delivery' ELSE 'Prepaid' END AS payment_type,
       CASE WHEN o.payment_method = 'Cash on delivery' THEN 1 ELSE 0 END AS is_cod,
       CASE WHEN o.is_first_order THEN 'New customer' ELSE 'Returning customer' END AS customer_kind,
       CASE WHEN o.is_first_order THEN 1 ELSE 0 END AS is_new,
       COALESCE(o.sale_event, 'No sale') AS sale_event, o.coupon_code, o.items_count, o.mrp_total, o.items_total,
       o.coupon_discount, o.shipping_fee, o.net_amount, o.ship_city, o.ship_state, o.ship_region,
       w.warehouse_code, w.warehouse_name, w.manager_email AS warehouse_manager_email,
       c.customer_code, c.full_name AS customer_name, c.email AS customer_email, c.phone AS customer_phone,
       c.lifetime_tier,
       CASE WHEN o.status = 'RTO' THEN 1 ELSE 0 END AS rto,
       CASE WHEN o.status = 'Cancelled' THEN 1 ELSE 0 END AS cancelled
FROM orders o
JOIN warehouses w ON w.warehouse_id = o.warehouse_id
JOIN customers c ON c.customer_id = o.customer_id""",
        [
            ("order_count", "Orders", "COUNT(*)", NUM),
            ("order_value", "Order value", "SUM([net_amount])", CUR),
            ("avg_order_value", "Average order value", "SUM([net_amount]) / NULLIF(COUNT(*), 0)", CUR),
            ("cod_share", "COD share", "SUM([is_cod]) * 1.0 / NULLIF(COUNT(*), 0)", PCT),
            ("rto_rate", "RTO rate", "SUM([rto]) * 1.0 / NULLIF(COUNT(*) - SUM([cancelled]), 0)", PCT),
            ("cancel_rate", "Cancelled", "SUM([cancelled]) * 1.0 / NULLIF(COUNT(*), 0)", PCT),
            ("new_share", "New customers", "SUM([is_new]) * 1.0 / NULLIF(COUNT(*), 0)", PCT),
        ],
        {},
    ),
    "Payments": (
        "Neeraj Goyal",
        "2025-03-04 11:20",
        SHOP,
        "One payment per order: method and provider, what it cost to collect (gateway fee or the courier's COD "
        "fee), refunds, and what Thread & Teak finally received.",
        """SELECT p.payment_id, o.order_number, o.order_date, CAST(DATE_TRUNC('month', o.order_date) AS DATE) AS order_month,
       o.platform, p.method AS payment_method, p.provider, p.status AS payment_status, o.status AS order_status,
       p.amount, CASE WHEN p.status IN ('Captured', 'Refunded', 'Collected on delivery') THEN p.amount ELSE 0 END
         AS collected_amount,
       p.gateway_fee, p.cod_handling_fee, p.gateway_fee + p.cod_handling_fee AS collection_cost, p.refund_amount,
       CASE WHEN p.status IN ('Captured', 'Refunded', 'Collected on delivery') THEN p.amount ELSE 0 END
         - p.refund_amount - p.gateway_fee - p.cod_handling_fee AS net_received
FROM payments p
JOIN orders o ON o.order_id = p.order_id""",  # noqa: E501 - kept character for character as the dataset was saved
        [
            ("collected", "Collected", "SUM([collected_amount])", CUR),
            ("collection_cost_total", "Cost to collect", "SUM([collection_cost])", CUR),
            ("cod_fees", "COD fees", "SUM([cod_handling_fee])", CUR),
            ("refunds", "Refunds", "SUM([refund_amount])", CUR),
            ("net_received_total", "Net received", "SUM([net_received])", CUR),
            ("cost_per_1000", "Cost per ₹1,000 collected",
             "SUM([collection_cost]) * 1000.0 / NULLIF(SUM([collected_amount]), 0)", "$,.1f"),
        ],
        {},
    ),
    "Shipments": (
        "Zoya Mirza",
        "2025-03-12 15:30",
        SHOP,
        "Every shipment from the five fulfilment centres: courier, zone, promised and actual delivery, attempts, "
        "and whether it came back as RTO. On time means delivered on or before the promised date.",
        """SELECT s.shipment_id, o.order_number, s.courier, s.zone, s.ship_city, s.ship_state, s.ship_region,
       w.warehouse_code, w.warehouse_name, w.manager_email AS warehouse_manager_email, s.dispatched_at,
       CAST(s.dispatched_at AS DATE) AS dispatch_date, s.promised_date, s.delivered_at, s.status,
       o.payment_method,
       CASE WHEN o.payment_method = 'Cash on delivery' THEN 'Cash on delivery' ELSE 'Prepaid' END AS payment_type,
       s.delivery_attempts, s.shipping_cost, CASE WHEN s.is_rto THEN 1 ELSE 0 END AS rto,
       CASE WHEN s.delivered_at IS NULL THEN NULL
            WHEN CAST(s.delivered_at AS DATE) <= s.promised_date THEN 1 ELSE 0 END AS on_time,
       ROUND(CAST(EXTRACT(EPOCH FROM s.delivered_at - s.dispatched_at) / 86400 AS NUMERIC), 2) AS delivery_days,
       CASE WHEN s.is_rto THEN s.shipping_cost * 2 ELSE 0 END AS rto_cost
FROM shipments s
JOIN orders o ON o.order_id = s.order_id
JOIN warehouses w ON w.warehouse_id = s.warehouse_id""",
        [
            ("shipment_count", "Shipments", "COUNT(*)", NUM),
            ("on_time_rate", "On-time rate", "AVG([on_time] * 1.0)", PCT),
            ("rto_rate", "RTO rate", "AVG([rto] * 1.0)", PCT),
            ("avg_delivery_days", "Days to deliver", "AVG([delivery_days])", ",.1f days"),
            ("shipping_cost_total", "Shipping cost", "SUM([shipping_cost])", CUR),
            ("rto_cost_total", "RTO cost", "SUM([rto_cost])", CUR),
        ],
        {},
    ),
    "Returns": (
        "Zoya Mirza",
        "2025-05-13 12:10",
        SHOP,
        "Items customers sent back after delivery: why, the refund or exchange, and the product, category and "
        "warehouse it came from.",
        """SELECT r.return_id, o.order_number, r.requested_at, CAST(r.requested_at AS DATE) AS return_date, r.reason,
       r.status, r.refund_amount, COALESCE(r.refund_mode, 'No refund') AS refund_mode, p.sku, p.product_name,
       p.brand_name, CASE WHEN p.is_own_label THEN 'Own label' ELSE 'Partner brand' END AS label_type,
       c.category_group, c.category_name, c.category_head_email, oi.line_amount AS item_value, w.warehouse_code,
       w.manager_email AS warehouse_manager_email, o.ship_region, o.platform, o.payment_method,
       ROUND(CAST(EXTRACT(EPOCH FROM r.picked_up_at - r.requested_at) / 3600 AS NUMERIC), 1) AS pickup_hours
FROM returns r
JOIN orders o ON o.order_id = r.order_id
JOIN order_items oi ON oi.order_item_id = r.order_item_id
JOIN products p ON p.product_id = r.product_id
JOIN categories c ON c.category_id = p.category_id
JOIN warehouses w ON w.warehouse_id = o.warehouse_id""",
        [
            ("return_count", "Returns", "COUNT(*)", NUM),
            ("refunds", "Refunded", "SUM([refund_amount])", CUR),
            ("returned_value", "Value returned", "SUM([item_value])", CUR),
            ("avg_pickup_hours", "Hours to pick up", "AVG([pickup_hours])", ",.1f h"),
        ],
        {},
    ),
    "Customers": (
        "Zoya Mirza",
        "2025-02-20 11:45",
        SHOP,
        "Every customer with where they live, how they found us, their Teak Club tier and what they have "
        "ordered since January 2025. Contact details are hidden from most roles.",
        """SELECT c.customer_id, c.customer_code, c.full_name AS customer_name, c.email AS customer_email,
       c.phone AS customer_phone, c.gender, c.city, c.state, c.region, c.latitude, c.longitude, c.signup_date,
       c.signup_platform, c.acquisition_source, c.lifetime_tier, COALESCE(s.orders, 0) AS orders,
       COALESCE(s.spend, 0) AS lifetime_spend, s.first_order, s.last_order
FROM customers c
LEFT JOIN (
  SELECT customer_id, COUNT(*) AS orders, SUM(net_amount) AS spend, MIN(order_date) AS first_order,
         MAX(order_date) AS last_order
  FROM orders WHERE status <> 'Cancelled' GROUP BY customer_id
) s ON s.customer_id = c.customer_id""",
        [
            ("customer_count", "Customers", "COUNT(*)", NUM),
            ("customer_spend", "Spend", "SUM([lifetime_spend])", CUR),
            ("avg_orders", "Orders per customer", "AVG([orders])", ",.1f"),
        ],
        {},
    ),
    "Customer cohorts": (
        "Varun Saxena",
        "2025-04-22 16:20",
        SHOP,
        "Customers who signed up from January 2025, by the month of their first order, and how many ordered "
        "again in each month after.",
        """WITH firsts AS (
  SELECT o.customer_id, DATE_TRUNC('month', MIN(o.order_date)) AS cohort
  FROM orders o JOIN customers c ON c.customer_id = o.customer_id
  WHERE o.status <> 'Cancelled' AND c.signup_date >= DATE '2025-01-01'
  GROUP BY o.customer_id
), active AS (
  SELECT DISTINCT customer_id, DATE_TRUNC('month', order_date) AS month
  FROM orders WHERE status <> 'Cancelled'
)
SELECT CAST(f.cohort AS DATE) AS cohort_month,
       CAST((EXTRACT(YEAR FROM a.month) - EXTRACT(YEAR FROM f.cohort)) * 12
            + EXTRACT(MONTH FROM a.month) - EXTRACT(MONTH FROM f.cohort) AS INTEGER) AS months_since_first,
       COUNT(*) AS customers
FROM firsts f JOIN active a ON a.customer_id = f.customer_id
GROUP BY 1, 2""",
        [("active_customers", "Customers ordering", "SUM([customers])", NUM)],
        {},
    ),
    "Stock by warehouse": (
        "Prakash Iyengar",
        "2025-03-13 12:30",
        SHOP,
        "Stock on hand every Monday at each fulfilment centre and subcategory: units, value at cost, days of "
        "cover and products out of stock.",
        """SELECT i.snapshot_date, w.warehouse_code, w.warehouse_name, w.manager_email AS warehouse_manager_email,
       c.category_group, c.category_name, c.category_head_email, i.units_on_hand, i.stock_value, i.days_of_cover,
       i.stockout_skus
FROM inventory_snapshots i
JOIN warehouses w ON w.warehouse_id = i.warehouse_id
JOIN categories c ON c.category_id = i.category_id""",
        [
            ("stock_value_total", "Stock value", "SUM([stock_value])", CUR),
            ("stock_units", "Units on hand", "SUM([units_on_hand])", NUM),
            ("stockouts", "Products out of stock", "SUM([stockout_skus])", NUM),
            ("avg_cover", "Days of cover", "AVG([days_of_cover])", ",.1f days"),
        ],
        {},
    ),
    "Coupon redemptions": (
        "Varun Saxena",
        "2025-04-24 12:40",
        SHOP,
        "Each order that used a coupon: the code, its campaign, the discount it gave and the order it was on.",
        """SELECT r.redemption_id, r.redeemed_at, CAST(r.redeemed_at AS DATE) AS redeemed_on, cp.coupon_code,
       cp.campaign, cp.discount_type, cp.channel AS coupon_channel, r.discount_amount, o.net_amount AS order_value,
       o.platform, o.payment_method,
       CASE WHEN o.is_first_order THEN 'New customer' ELSE 'Returning customer' END AS customer_kind
FROM coupon_redemptions r
JOIN coupons cp ON cp.coupon_id = r.coupon_id
JOIN orders o ON o.order_id = r.order_id""",
        [
            ("redemptions", "Coupon orders", "COUNT(*)", NUM),
            ("discount_given", "Discount given", "SUM([discount_amount])", CUR),
            ("coupon_order_value", "Order value", "SUM([order_value])", CUR),
        ],
        {},
    ),
    "Products": (
        "Zoya Mirza",
        "2025-02-20 12:20",
        SHOP,
        "The catalogue: every product with its brand, category, MRP, usual discount and unit cost.",
        "table:products",
        [
            ("product_count", "Products", "COUNT(*)", NUM),
            ("avg_mrp", "Average MRP", "AVG([mrp])", CUR),
        ],
        {},
    ),
    "Sales by city": (
        "Varun Saxena",
        "2025-04-23 15:10",
        SHOP,
        "GMV, orders, customers and cash-on-delivery share for each city we deliver to, by year, with the "
        "city's place on the map.",
        """SELECT CAST(EXTRACT(YEAR FROM o.order_date) AS INTEGER) AS order_year, o.ship_city AS city,
       o.ship_state AS state, o.ship_region AS region, AVG(c.latitude) AS latitude, AVG(c.longitude) AS longitude,
       COUNT(*) AS orders, SUM(o.net_amount) AS revenue, COUNT(DISTINCT o.customer_id) AS customers,
       AVG(CASE WHEN o.payment_method = 'Cash on delivery' THEN 1.0 ELSE 0 END) AS cod_share
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
WHERE o.status <> 'Cancelled'
GROUP BY 1, 2, 3, 4""",
        [("city_revenue", "Revenue", "SUM([revenue])", CUR)],
        {},
    ),
    "Delivery lanes": (
        "Prakash Iyengar",
        "2025-03-18 14:50",
        SHOP,
        "Each warehouse-to-city lane in 2026: shipments, on-time rate and shipping cost, with both ends on the map.",
        """SELECT w.warehouse_code, w.warehouse_name, w.manager_email AS warehouse_manager_email,
       w.latitude AS from_latitude, w.longitude AS from_longitude, s.ship_city, s.ship_region,
       AVG(c.latitude) AS to_latitude, AVG(c.longitude) AS to_longitude, COUNT(*) AS shipments,
       AVG(CASE WHEN s.delivered_at IS NULL THEN NULL
                WHEN CAST(s.delivered_at AS DATE) <= s.promised_date THEN 1.0 ELSE 0 END) AS on_time_rate,
       SUM(s.shipping_cost) AS shipping_cost
FROM shipments s
JOIN warehouses w ON w.warehouse_id = s.warehouse_id
JOIN orders o ON o.order_id = s.order_id
JOIN customers c ON c.customer_id = o.customer_id
WHERE s.dispatched_at >= TIMESTAMP '2026-01-01'
GROUP BY 1, 2, 3, 4, 5, 6, 7""",
        [("lane_shipments", "Shipments", "SUM([shipments])", NUM)],
        {},
    ),
    "Category monthly scorecard": (
        "Zoya Mirza",
        "2025-06-11 12:00",
        SHOP,
        "Each subcategory, month by month: GMV, margin, units, orders, returns and discount, with the same month "
        "last year next to it. Imported and refreshed every morning at 6:30.",
        """WITH m AS (
  SELECT CAST(DATE_TRUNC('month', order_date) AS DATE) AS month, category_group, category_name,
         category_head_email, SUM(line_amount) AS gmv, SUM(gross_margin) AS gross_margin, SUM(quantity) AS units,
         COUNT(DISTINCT order_id) AS orders, AVG(CASE WHEN is_returned THEN 1.0 ELSE 0 END) AS return_rate,
         AVG(discount_pct) AS avg_discount
  FROM order_lines WHERE status <> 'Cancelled'
  GROUP BY 1, 2, 3, 4
)
SELECT m.*, ly.gmv AS gmv_last_year
FROM m
LEFT JOIN m ly ON ly.category_name = m.category_name AND ly.month = CAST(m.month - INTERVAL '1 year' AS DATE)""",
        [
            ("gmv_total", "GMV", "SUM([gmv])", CUR),
            ("margin_total", "Gross margin", "SUM([gross_margin])", CUR),
            ("scorecard_margin_pct", "Gross margin %", "SUM([gross_margin]) / NULLIF(SUM([gmv]), 0)", PCT),
            ("growth", "Growth on last year", "SUM([gmv]) / NULLIF(SUM([gmv_last_year]), 0) - 1", PCT),
        ],
        {
            "query_mode": "import",
            "refresh_schedule": "daily",
            "schedule": {"type": "daily", "time": "06:30", "timezone": "Asia/Kolkata"},
        },
    ),
    "App sessions": (
        "Varun Saxena",
        "2025-08-07 14:30",
        APP,
        "One row per visit to the Android or iOS app or the website, in India time, with how far the visitor got: "
        "looked at a product, added to the cart, reached checkout, placed the order. A sample of all visits.",
        """SELECT session_id, started_at + INTERVAL 330 MINUTE AS started_at,
       CAST(started_at + INTERVAL 330 MINUTE AS DATE) AS session_date, platform, app_version,
       CASE WHEN platform = 'Web' THEN 'Website'
            WHEN app_version LIKE '5.%' THEN 'App 5' ELSE 'App 4' END AS app_generation,
       device_model, device_os_version AS os_version, traffic_source, city, region, screens_viewed,
       duration_seconds, CASE WHEN customer_id IS NULL THEN 'Guest' ELSE 'Signed in' END AS visitor,
       COALESCE(sale_event, 'No sale') AS sale_event, 1 AS opened,
       CASE WHEN funnel_viewed_product THEN 1 ELSE 0 END AS viewed_product,
       CASE WHEN funnel_added_to_cart THEN 1 ELSE 0 END AS added_to_cart,
       CASE WHEN funnel_reached_checkout THEN 1 ELSE 0 END AS reached_checkout,
       CASE WHEN funnel_placed_order THEN 1 ELSE 0 END AS placed_order
FROM {coll:App analytics:app_sessions}""",
        [
            ("sessions", "Sessions", "COUNT(*)", NUM),
            ("app_orders", "Orders placed", "SUM([placed_order])", NUM),
            ("conversion", "Conversion", "SUM([placed_order]) * 1.0 / NULLIF(COUNT(*), 0)", ".2%"),
            ("cart_rate", "Added to cart", "SUM([added_to_cart]) * 1.0 / NULLIF(COUNT(*), 0)", PCT),
            ("avg_minutes", "Minutes per visit", "AVG([duration_seconds]) / 60.0", ",.1f min"),
        ],
        {},
    ),
    "Product reviews": (
        "Varun Saxena",
        "2025-08-12 11:10",
        APP,
        "Reviews customers wrote in the apps, 1 to 5 stars, with what they said about the fit.",
        """SELECT review_id, sku, product_name, brand AS brand_name,
       CASE WHEN own_label THEN 'Own label' ELSE 'Partner brand' END AS label_type, category_group,
       category AS category_name,
       CASE WHEN category_group IN ('Women''s fashion', 'Kids') THEN 'ira.bhattacharya@threadteak.example'
            WHEN category_group IN ('Men''s fashion', 'Footwear') THEN 'kunal.ahuja@threadteak.example'
            ELSE 'divya.nair@threadteak.example' END AS category_head_email,
       rating, CAST(rating AS VARCHAR) || CASE WHEN rating = 1 THEN ' star' ELSE ' stars' END AS stars, title,
       size_feedback, platform, helpful_votes, created_at + INTERVAL 330 MINUTE AS created_at,
       CAST(created_at + INTERVAL 330 MINUTE AS DATE) AS review_date
FROM {coll:App analytics:product_reviews}""",
        [
            ("reviews", "Reviews", "COUNT(*)", NUM),
            ("avg_rating", "Average rating", "AVG([rating])", ",.2f"),
            ("runs_small", "Says it runs small",
             "SUM(CASE WHEN [size_feedback] = 'Runs small' THEN 1 ELSE 0 END) * 1.0 / NULLIF(COUNT(*), 0)", PCT),
        ],
        {},
    ),
    "Support tickets": (
        "Zoya Mirza",
        "2025-05-07 14:20",
        DESK,
        "Every support ticket since January 2025: how it came in, what it was about, the agent, how fast it was "
        "answered and solved, and the score the customer gave (1 to 5) when they gave one.",
        """SELECT t.ticket_number, CAST(t.created_at AS TIMESTAMP) AS created_at,
       CAST(CAST(t.created_at AS TIMESTAMP) AS DATE) AS created_on, t.channel, t.category, t.priority, t.status,
       t.order_number, t.city, t.region, t.warehouse_code, a.agent_name, a.team AS agent_team, a.shift,
       t.first_response_minutes, t.resolution_hours, t.csat, t.reopened,
       CASE WHEN t.resolution_hours IS NULL THEN NULL
            WHEN t.resolution_hours <= 24 THEN '1 day or less' WHEN t.resolution_hours <= 48 THEN '2 days'
            WHEN t.resolution_hours <= 72 THEN '3 days' WHEN t.resolution_hours <= 96 THEN '4 days'
            ELSE '5 days or more' END AS solved_within
FROM tickets t
LEFT JOIN agents a ON a.agent_id = t.agent_id""",
        [
            ("tickets", "Tickets", "COUNT(*)", NUM),
            ("avg_csat", "Average CSAT", "AVG([csat])", ",.2f"),
            ("avg_resolution_hours", "Hours to resolve", "AVG([resolution_hours])", ",.1f h"),
            ("avg_first_response", "Minutes to first reply", "AVG([first_response_minutes])", ",.0f min"),
        ],
        {},
    ),
    "Marketing spend": (
        "Varun Saxena",
        "2025-04-16 11:30",
        SPEND,
        "Spend by month from the growth team's tracker: paid media by channel, influencers by tier and offline "
        "by medium, with the installs, orders and revenue the channel reports.",
        """SELECT CAST(DATE_TRUNC('month', CAST(date AS DATE)) AS DATE) AS month, 'Paid media' AS spend_type,
       channel, SUM(spend_inr) AS spend_inr, SUM(impressions) AS impressions, SUM(clicks) AS clicks,
       SUM(app_installs) AS app_installs, SUM(attributed_orders) AS attributed_orders,
       SUM(attributed_revenue_inr) AS attributed_revenue_inr
FROM {sheet:Marketing spend tracker:Paid media}
GROUP BY 1, 2, 3
UNION ALL
SELECT CAST(month AS DATE), 'Influencers', 'Influencers - ' || tier, SUM(spend_inr), SUM(reach), NULL, NULL,
       SUM(attributed_orders), SUM(attributed_revenue_inr)
FROM {sheet:Marketing spend tracker:Influencers}
GROUP BY 1, 2, 3
UNION ALL
SELECT CAST(month AS DATE), 'Offline', medium, SUM(spend_inr), SUM(estimated_reach), NULL, NULL, NULL, NULL
FROM {sheet:Marketing spend tracker:Offline}
GROUP BY 1, 2, 3""",
        [
            ("spend", "Spend", "SUM([spend_inr])", CUR),
            ("attributed_revenue", "Attributed revenue", "SUM([attributed_revenue_inr])", CUR),
            ("roas", "Return on ad spend", "SUM([attributed_revenue_inr]) / NULLIF(SUM([spend_inr]), 0)", ",.2f"),
            ("cost_per_install", "Cost per install", "SUM([spend_inr]) / NULLIF(SUM([app_installs]), 0)", CUR),
        ],
        {},
    ),
    "Influencer campaigns": (
        "Varun Saxena",
        "2026-01-14 15:00",
        CREATORS,
        "Each creator campaign: platform, tier, followers, fee, the coupon code it ran on and the orders and "
        "revenue that code brought.",
        """SELECT campaign_id, creator_handle, platform, tier, followers, category_group, sale_event, content_type,
       CAST(start_date AS DATE) AS start_date, CAST(end_date AS DATE) AS end_date, fee_inr, coupon_code,
       link_clicks, orders, revenue_inr
FROM {table:Influencer campaigns}""",
        [
            ("campaigns", "Campaigns", "COUNT(*)", NUM),
            ("fees", "Creator fees", "SUM([fee_inr])", CUR),
            ("creator_revenue", "Revenue", "SUM([revenue_inr])", CUR),
            ("creator_roas", "Revenue per rupee", "SUM([revenue_inr]) / NULLIF(SUM([fee_inr]), 0)", ",.2f"),
        ],
        {},
    ),
    "Sale calendar": (
        "Zoya Mirza",
        "2025-03-05 12:30",
        CALENDAR,
        "Every sale since January 2025 with its dates, offer, the growth team's GMV plan and the GMV it made.",
        """SELECT event_id, name AS sale_name, kind, CAST(start_date AS DATE) AS start_date,
       CAST(end_date AS DATE) AS end_date, days, headline_offer, categories, planned_gmv_inr, actual_gmv_inr,
       actual_gmv_inr * 1.0 / NULLIF(planned_gmv_inr, 0) - 1 AS against_plan
FROM {table:Sale calendar}""",
        [
            ("planned", "Plan", "SUM([planned_gmv_inr])", CUR),
            ("actual", "Actual", "SUM([actual_gmv_inr])", CUR),
        ],
        {},
    ),
}  # fmt: skip

# Readable names for columns whose names don't read well with the underscores taken out.
COLUMN_LABELS = {
    "aov": "Average order value",
    "city": "City",
    "customer_kind": "New or returning",
    "gmv": "GMV",
    "gmv_last_year": "GMV same month last year",
    "is_cod": "Cash on delivery",
    "is_first_order": "First order",
    "is_new": "New customer",
    "is_own_label": "Own label",
    "label_type": "Own label or partner",
    "lifetime_tier": "Teak Club tier",
    "months_since_first": "Months since first order",
    "on_time": "On time",
    "on_time_rate": "On-time rate",
    "order_ts": "Order time",
    "rto": "RTO",
    "rto_cost": "RTO cost",
    "ship_city": "City",
    "ship_region": "Region",
    "ship_state": "State",
    "warehouse_code": "Warehouse",
    "warehouse_manager_email": "Warehouse manager email",
    "category_head_email": "Category head email",
    "unit_cost": "Unit cost",
    "brand_id": "Brand ID",
    "category_id": "Category ID",
    "against_plan": "Against plan",
    "sale_name": "Sale",
    "device_model": "Phone or browser",
    "app_generation": "App",
    "opened": "Opened",
    "csat": "CSAT",
    "reopened": "Reopened",
}
WORDS = {"id": "ID", "inr": "(₹)", "mrp": "MRP", "sku": "SKU", "pct": "%", "avg": "Average", "os": "OS"}


def column_label(name: str) -> str:
    if name in COLUMN_LABELS:
        return COLUMN_LABELS[name]
    words = [WORDS.get(word, word) for word in name.split("_")]
    text = " ".join(words)
    return text[:1].upper() + text[1:]
