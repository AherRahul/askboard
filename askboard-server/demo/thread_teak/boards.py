"""Thread & Teak's charts and boards: who made each one and when (2026, "MM-DD HH:MM" India time).

Chart filters use fixed dates rather than "this year" or "last 30 days", so the boards still show the story after
the sample data's last day (25 December 2026).
"""

from __future__ import annotations

from typing import Any

# --- Chart config helpers ------------------------------------------------------------------------------------------


def by(column: str, grain: str) -> dict[str, Any]:
    return {"x": column, "timeGrains": {column: grain}}


def m(*keys: str) -> dict[str, Any]:
    """Dataset metrics: each carries its own formula and format."""
    return {"y": list(keys)}


def sums(*columns: str) -> dict[str, Any]:
    return {"y": list(columns), "metricAggregations": dict.fromkeys(columns, "sum")}


def between(column: str, start: str, end: str) -> dict[str, Any]:
    return {"filters": [{"column": column, "op": "date_range", "value": {"start": start, "end": end}}]}


def only(column: str, *values: Any) -> dict[str, Any]:
    return {"filters": [{"column": column, "op": "in", "value": list(values)}]}


def cfg(*parts: dict[str, Any]) -> dict[str, Any]:
    """Merge config pieces; filters, aggregations and time grains add up."""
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


def top(n: int) -> dict[str, Any]:
    return {"topN": n}


def desc(column: str) -> dict[str, Any]:
    return {"sort": {"column": column, "dir": "desc"}}


def asc(column: str) -> dict[str, Any]:
    return {"sort": {"column": column, "dir": "asc"}}


Y2026 = ("2026-01-01", "2026-12-31")
FY = ("2026-04-01", "2027-03-31")  # the financial year starts in April
LAST_30 = ("2026-11-26", "2026-12-25")
LAST_90 = ("2026-09-27", "2026-12-25")
FESTIVE = "Big Festive Sale 2026"

# --- Charts -----------------------------------------------------------------------------------------------------------

# name -> (who, when, type, dataset, description, config)
CHARTS: dict[str, tuple[str, str, str, str, str, dict[str, Any]]] = {
    # Executive overview (Zoya builds it for Harish)
    "GMV this month": (
        "Zoya Mirza", "2025-02-24 11:00", "big_number", "Order lines",
        "GMV so far this month, against last month.",
        cfg(m("gmv"), by("order_date", "month")),
    ),
    "Orders this month": (
        "Zoya Mirza", "2025-02-24 11:10", "big_number", "Orders",
        "Orders placed so far this month (cancelled ones included), against last month.",
        cfg(m("order_count"), by("order_date", "month")),
    ),
    "GMV by month": (
        "Zoya Mirza", "2025-02-24 11:40", "line", "Order lines",
        "Every month since January 2025. The Big Festive Sale lifts October each year; October 2026 is our "
        "biggest month ever.",
        cfg(by("order_date", "month"), m("gmv"), {"areaFill": True, "highlightMinMax": True}),
    ),
    "GMV share by category group, 2026": (
        "Zoya Mirza", "2025-02-24 12:05", "pie", "Order lines",
        "Each category group's share of GMV this year. Home & living keeps taking share.",
        cfg({"x": "category_group"}, m("gmv"), between("order_date", *Y2026)),
    ),
    "Cash on delivery share of orders": (
        "Zoya Mirza", "2025-02-25 10:30", "line", "Orders",
        "COD's share of orders, month by month: down from about 37% in early 2025 to about 20% as UPI takes over.",
        cfg(by("order_date", "month"), m("cod_share"), {"highlightMinMax": True}),
    ),
    "Sales by city, 2026": (
        "Varun Saxena", "2025-04-24 11:00", "geo_bubble", "Sales by city",
        "Every city we delivered to this year, sized by revenue.",
        cfg({"x": "latitude", "series": "longitude", "y": ["revenue"], "geoBubbleLabelColumn": "city"},
            only("order_year", 2026)),
    ),
    "Orders by platform, 2026": (
        "Zoya Mirza", "2025-02-25 11:20", "pie_3d", "Orders",
        "Where this year's orders were placed: the Android app, the iOS app or the website.",
        cfg({"x": "platform"}, m("order_count"), between("order_date", *Y2026)),
    ),
    # Growth & marketing
    "Spend by channel, this financial year": (
        "Varun Saxena", "2025-04-28 10:40", "bar", "Marketing spend",
        "Marketing spend since April by channel: paid media, influencer tiers and offline.",
        cfg({"x": "channel", "horizontal": True}, m("spend"), between("month", *FY), desc("spend")),
    ),
    "Return on ad spend by paid channel": (
        "Siddharth Rao", "2025-04-29 12:10", "bar", "Marketing spend",
        "Revenue the channel reports for each rupee spent, paid media only, this financial year.",
        cfg({"x": "channel", "showDataLabels": True}, m("roas"), only("spend_type", "Paid media"),
            between("month", *FY), desc("roas")),
    ),
    "Paid media funnel, this financial year": (
        "Varun Saxena", "2025-04-28 11:30", "funnel", "Marketing spend",
        "From people who saw an ad to installs and orders, paid media since April.",
        cfg(sums("impressions", "clicks", "app_installs", "attributed_orders"), only("spend_type", "Paid media"),
            between("month", *FY)),
    ),
    "Creators: fee against revenue": (
        "Siddharth Rao", "2026-01-21 15:00", "scatter", "Influencer campaigns",
        "Each dot is a creator: what we paid them against the revenue their coupon code brought, by tier.",
        cfg({"scatterPointColumn": "creator_handle", "x": "fee_inr", "y": "revenue_inr", "series": "tier",
             "metricAggregations": {"fee_inr": "sum", "revenue_inr": "sum"}}),
    ),
    "New customers by how they found us, 2026": (
        "Varun Saxena", "2025-04-29 16:00", "waffle", "Customers",
        "Customers who signed up this year by where they came from: each square is one per cent of them.",
        cfg({"x": "acquisition_source"}, m("customer_count"), between("signup_date", *Y2026)),
    ),
    "Where our customers live": (
        "Varun Saxena", "2025-04-29 16:20", "geo_density", "Customers",
        "Where our customers are, weighted by what they have spent with us.",
        cfg({"x": "latitude", "series": "longitude", "y": ["lifetime_spend"]}),
    ),
    # App & funnel
    "App conversion this month": (
        "Varun Saxena", "2025-08-19 10:50", "big_number", "App sessions",
        "Share of app and website visits this month that ended in an order, against last month.",
        cfg(m("conversion"), by("session_date", "month")),
    ),
    "Visits this month": (
        "Aniket Deshpande", "2025-08-19 10:30", "big_number", "App sessions",
        "Visits to the apps and the website so far this month (a sample of all visits), against last month.",
        cfg(m("sessions"), by("session_date", "month")),
    ),
    "Added to cart this month": (
        "Aniket Deshpande", "2025-08-19 10:40", "big_number", "App sessions",
        "Share of this month's visits that put something in the cart, against last month.",
        cfg(m("cart_rate"), by("session_date", "month")),
    ),
    "Conversion by platform, app 4 and app 5": (
        "Aniket Deshpande", "2026-03-27 10:15", "bar", "App sessions",
        "Share of visits that ended in an order on each platform, on app 4 and on app 5. App 5.0 came out on 12 "
        "March 2026 with new search, one-tap UPI, saved sizes and a two-step checkout; 5.3 (24 November) adds "
        "wishlists that remember sizes. The website has no app version.",
        cfg({"x": "platform", "series": "app_generation", "showDataLabels": True}, m("conversion")),
    ),
    "Shopping funnel, last 90 days": (
        "Aniket Deshpande", "2025-08-18 11:00", "funnel", "App sessions",
        "How far visits get, from opening the app to placing the order, over the last 90 days of data.",
        cfg(sums("opened", "viewed_product", "added_to_cart", "reached_checkout", "placed_order"),
            between("session_date", *LAST_90)),
    ),
    "Conversion: app 4 against app 5": (
        "Aniket Deshpande", "2026-03-20 11:30", "line", "App sessions",
        "Share of visits that end in an order, month by month. App 5.0 (March 2026) lifted conversion; the "
        "website stays lower.",
        cfg(by("session_date", "month"), m("conversion"), {"series": "app_generation"}),
    ),
    "App visits, day by day": (
        "Varun Saxena", "2025-08-15 11:00", "calendar_heatmap", "App sessions",
        "Visits each day this year: sale days glow, the Big Festive Sale most of all.",
        cfg({"x": "session_date"}, m("sessions"), between("session_date", *Y2026)),
    ),
    "How long a visit lasts, by platform": (
        "Aniket Deshpande", "2025-08-19 14:00", "ridgeline", "App sessions",
        "The spread of visit length in seconds on Android, iOS and the website.",
        cfg({"x": "platform", "y": ["duration_seconds"]}),
    ),
    "Customers ordering again, by first month": (
        "Varun Saxena", "2025-08-15 15:30", "cohort", "Customer cohorts",
        "Of the customers whose first order was in a month, the share ordering again in each month after.",
        cfg({"x": "cohort_month", "series": "months_since_first", "timeGrains": {"cohort_month": "month"}},
            m("active_customers")),
    ),
    # Category performance
    "Category group mix: own label and partner brands": (
        "Shreya Banerjee", "2025-10-06 11:00", "marimekko", "Order lines",
        "Column width is each category group's share of 2026 GMV; the blocks show own labels against partner "
        "brands.",
        cfg({"x": "category_group", "series": "label_type"}, m("gmv"), between("order_date", *Y2026)),
    ),
    "Category group growth, 2025 to 2026": (
        "Shreya Banerjee", "2026-01-14 11:40", "slope", "Order lines",
        "GMV in January to November, 2025 against 2026: Home & living grows fastest, Kids shrinks.",
        cfg(by("order_date", "year"), m("gmv"), {"series": "category_group"},
            {"filters": [{"column": "month_number", "op": "<=", "value": 11}]}),
    ),
    "Category group ranking by month": (
        "Shreya Banerjee", "2025-10-06 12:20", "bump", "Order lines",
        "Where each category group ranked on GMV each month this year.",
        cfg(by("order_date", "month"), m("gmv"), {"series": "category_group"}, between("order_date", *Y2026)),
    ),
    "Category groups and their subcategories": (
        "Shreya Banerjee", "2025-10-07 10:30", "circle_pack", "Order lines",
        "Category groups and the subcategories inside them, sized by 2026 GMV.",
        cfg({"x": "category_group", "series": "category_name"}, m("gmv"), between("order_date", *Y2026)),
    ),
    "Subcategory scorecard by quarter": (
        "Zoya Mirza", "2025-10-07 12:00", "pivot", "Category monthly scorecard",
        "Each subcategory's GMV and growth on last year, quarter by quarter in 2026.",
        # no totals: the pivot adds totals up in the browser, which is wrong for a growth rate
        cfg({"pivotRows": ["category_name"], "pivotColumns": ["month"], "timeGrains": {"month": "quarter"},
             "pivotShowRowTotals": False, "pivotShowColumnTotals": False, "pivotShowSubtotals": False,
             "pivotShowGrandTotal": False}, m("gmv_total", "growth"), between("month", *Y2026)),
    ),
    "Category group, label and year": (
        "Shreya Banerjee", "2025-10-07 15:00", "pivot_3d", "Order lines",
        "GMV by category group and own label or partner brand, for each year.",
        cfg({"pivotRows": ["category_group", "label_type"], "pivotColumns": ["order_date"],
             "timeGrains": {"order_date": "year"}}, m("gmv")),
    ),
    "Top 15 products, 2026": (
        "Shreya Banerjee", "2025-10-07 15:40", "table", "Order lines",
        "The 15 products with the most GMV this year, with units and the share returned.",
        cfg({"queryMode": "aggregate", "dimensions": ["product_name", "brand_name", "category_name"],
             "y": ["gmv", "units", "return_rate"],
             # a share returned does not add up: marked as a percent, the totals row leaves it blank
             "tableColumnFormats": {"return_rate": {"spec": {"style": "percent", "decimals": 1}}}},
            desc("gmv"), top(15), between("order_date", *Y2026)),
    ),
    "Own-label products: GMV, margin and units": (
        "Zoya Mirza", "2025-10-08 11:00", "bubble", "Order lines",
        "Each bubble is one of our own-label products this year: GMV across, margin up, units as size.",
        cfg({"scatterPointColumn": "product_name", "x": "gmv", "y": "margin_pct", "size": "units",
             "series": "category_group"}, only("label_type", "Own label"), between("order_date", *Y2026)),
    ),
    "Rivet & Row jeans: share returned": (
        "Kunal Ahuja", "2026-06-04 12:30", "line", "Order lines",
        "Share of Rivet & Row jeans sent back, month by month. The first lot of the Slim Fit Stretch jeans came in "
        "May 2026 a waist size small; it was pulled on 20 June, the size chart was fixed and the new lot has "
        "normal returns.",
        cfg(by("order_date", "month"), m("return_rate"), only("brand_name", "Rivet & Row"),
            only("category_name", "Jeans"), between("order_date", "2025-04-01", "2026-12-31"),
            {"highlightMinMax": True}),
    ),
    # Supply chain & delivery
    "On-time delivery, last 30 days": (
        "Zoya Mirza", "2025-03-18 10:20", "gauge", "Shipments",
        "Deliveries in the last 30 days of data that arrived on or before the promised date. Target: 90%.",
        cfg(m("on_time_rate"), between("dispatch_date", *LAST_30), {"gaugeMax": 1, "gaugeTarget": 0.9}),
    ),
    "On-time rate, day by day": (
        "Zoya Mirza", "2025-03-18 10:50", "control", "Shipments",
        "The daily on-time rate against its normal range: the Kolkata floods in July and August, then the "
        "festive peak in October and November.",
        cfg(by("dispatch_date", "day"), m("on_time_rate"), between("dispatch_date", "2026-06-01", "2026-12-20")),
    ),
    "On-time rate by warehouse, month by month": (
        "Manoj Yadav", "2025-03-18 15:00", "line", "Shipments",
        "Each fulfilment centre's on-time rate in 2026. Kolkata's dip is the floods; Gurugram's is winter fog.",
        cfg(by("dispatch_date", "month"), m("on_time_rate"), {"series": "warehouse_code"},
            between("dispatch_date", *Y2026)),
    ),
    "Delivery lanes, 2026": (
        "Prakash Iyengar", "2025-03-18 16:00", "geo_flow", "Delivery lanes",
        "Warehouse-to-city lanes this year, thicker where more shipments go.",
        cfg({"x": "from_latitude", "series": "from_longitude", "geoFlowToLatColumn": "to_latitude",
             "geoFlowToLonColumn": "to_longitude", "y": ["shipments"]}),
    ),
    "RTO rate: cash on delivery against prepaid": (
        "Manoj Yadav", "2025-03-21 11:00", "line", "Shipments",
        "Share of shipments that came back undelivered, by how the order was paid. COD runs five times higher.",
        cfg(by("dispatch_date", "month"), m("rto_rate"), {"series": "payment_type"}),
    ),
    "Stock value by warehouse and category group": (
        "Prakash Iyengar", "2025-03-21 12:00", "bar", "Stock by warehouse",
        "Stock on hand at cost on the latest Monday count (21 December).",
        cfg({"x": "warehouse_name", "series": "category_group", "stackMode": "stacked"}, m("stock_value_total"),
            between("snapshot_date", "2026-12-21", "2026-12-21")),
    ),
    "Shipping cost against days to deliver": (
        "Prakash Iyengar", "2025-03-22 10:30", "hexbin", "Shipments",
        "Shipments in the last 90 days of data by days to deliver and shipping cost: remote zones cost more and "
        "take longer.",
        cfg({"x": "delivery_days", "y": "shipping_cost"}, between("dispatch_date", *LAST_90)),
    ),
    "Days to deliver by zone, last 90 days": (
        "Manoj Yadav", "2025-04-03 11:00", "bar", "Shipments",
        "Average days from dispatch to delivery by zone over the last 90 days of data. The promise at checkout is "
        "1 to 2 days for local, 2 to 3 for regional and 5 to 7 for remote; on time means delivered on or before "
        "the promised date.",
        cfg({"x": "zone", "showDataLabels": True}, m("avg_delivery_days"), between("dispatch_date", *LAST_90),
            asc("avg_delivery_days")),
    ),
    # Returns & customer experience
    "Open tickets": (
        "Zoya Mirza", "2025-05-16 11:00", "big_number", "Support tickets",
        "Tickets still open, being worked on or waiting on the customer.",
        cfg(m("tickets"), only("status", "Open", "In progress", "Waiting on customer")),
    ),
    "Average CSAT this month": (
        "Zoya Mirza", "2025-05-16 11:10", "big_number", "Support tickets",
        "The average score (1 to 5) customers gave on tickets this month, against last month. The bar shows how "
        "close it is to the 2027 target of 4.2.",
        cfg(m("avg_csat"), by("created_on", "month"), {"bigNumberShowProgress": True, "bigNumberTarget": 4.2}),
    ),
    "First reply this month": (
        "Rekha Venkatesh", "2026-12-08 10:30", "big_number", "Support tickets",
        "Average minutes from a new ticket to our first reply, on tickets opened this month. The 2027 target is "
        "an hour or less.",
        cfg(m("avg_first_response"), by("created_on", "month"),
            {"bigNumberComparisonMode": "target", "bigNumberTarget": 60, "bigNumberPositiveIsGood": False,
             "bigNumberDeltaFormat": "absolute"}),
    ),
    "Hours to solve this month": (
        "Rekha Venkatesh", "2026-12-08 10:45", "big_number", "Support tickets",
        "Average hours from a new ticket to solved, on tickets opened this month. The 2027 target is two days (48 "
        "hours) or less.",
        cfg(m("avg_resolution_hours"), by("created_on", "month"),
            {"bigNumberComparisonMode": "target", "bigNumberTarget": 48, "bigNumberPositiveIsGood": False,
             "bigNumberDeltaFormat": "absolute"}),
    ),
    "Tickets by reason, month by month": (
        "Rekha Venkatesh", "2025-05-19 12:00", "stream", "Support tickets",
        "What customers write in about. Where is my order swells in every sale and in the Kolkata floods.",
        cfg(by("created_on", "month"), {"series": "category"}, m("tickets")),
    ),
    "CSAT by time to solve": (
        "Rekha Venkatesh", "2025-05-19 12:30", "bar", "Support tickets",
        "Average score (1 to 5) by how long the ticket took to solve: the longer the wait, the lower the score.",
        cfg({"x": "solved_within", "showDataLabels": True}, m("avg_csat"), asc("solved_within"),
            {"filters": [{"column": "solved_within", "op": "is_not_null"}]}),
    ),
    "Why customers returned items, May and June 2026": (
        "Imran Shaikh", "2026-07-06 15:00", "bar", "Returns",
        "Return reasons in May and June 2026, own labels against partner brands: size too small jumps with the "
        "Rivet & Row denim fault.",
        cfg({"x": "reason", "horizontal": True, "series": "label_type", "stackMode": "stacked"},
            m("return_count"), between("return_date", "2026-05-01", "2026-06-30"), desc("return_count")),
    ),
    "Tickets by channel and priority (3D)": (
        "Imran Shaikh", "2026-02-24 15:30", "bar_3d", "Support tickets",
        "This year's tickets by how they came in and how urgent they were.",
        cfg({"x": "channel", "series": "priority"}, m("tickets"), between("created_on", *Y2026)),
    ),
    # Diwali 2026 sale war room
    "Big Festive Sale 2026: GMV": (
        "Zoya Mirza", "2026-10-13 16:00", "big_number", "Order lines",
        "GMV from orders placed during the Big Festive Sale 2026 (16 October to 6 November), against the growth "
        "team's plan of 1.63 crore.",
        cfg(m("gmv"), only("sale_event", FESTIVE),
            {"bigNumberComparisonMode": "target", "bigNumberTarget": 16300000, "bigNumberShowProgress": True}),
    ),
    "Big Festive Sale 2026: orders": (
        "Zoya Mirza", "2026-10-13 16:10", "big_number", "Orders",
        "Orders placed during the sale, cancelled ones included, against the 2025 sale (26 September to 19 "
        "October 2025).",
        cfg(m("order_count"), by("order_date", "year"), only("sale_event", "Big Festive Sale 2025", FESTIVE),
            {"bigNumberComparisonMode": "first", "bigNumberComparisonLabel": "vs the 2025 sale",
             "bigNumberShowSparkline": False}),
    ),
    "COD share in the sale": (
        "Zoya Mirza", "2026-10-13 16:30", "big_number", "Orders",
        "Share of the sale's orders paid by cash on delivery, against the 2025 sale. The UPI nudge at checkout "
        "kept it down.",
        cfg(m("cod_share"), by("order_date", "year"), only("sale_event", "Big Festive Sale 2025", FESTIVE),
            {"bigNumberComparisonMode": "first", "bigNumberComparisonLabel": "vs the 2025 sale",
             "bigNumberPositiveIsGood": False, "bigNumberShowSparkline": False}),
    ),
    "On-time delivery in the sale": (
        "Manoj Yadav", "2026-10-14 11:00", "gauge", "Shipments",
        "Parcels dispatched in the sale (16 October to 6 November) that arrived on or before the promised date. We "
        "planned for 75% in the peak weeks, against 90% the rest of the year.",
        cfg(m("on_time_rate"), between("dispatch_date", "2026-10-16", "2026-11-06"),
            {"gaugeMax": 1, "gaugeTarget": 0.75}),
    ),
    "Festive season GMV, day by day": (
        "Zoya Mirza", "2026-10-13 16:20", "line", "Order lines",
        "GMV each day from a week before the sale to a week after Diwali.",
        cfg(by("order_date", "day"), m("gmv"), between("order_date", "2026-10-09", "2026-11-15"),
            {"highlightMinMax": True}),
    ),
    "Every 2026 sale against its plan": (
        "Tanya Fernandes", "2026-11-07 10:30", "bullet", "Sale calendar",
        "Each finished sale this year: the GMV it made against the growth team's plan.",
        cfg({"x": "sale_name", "y": ["actual", "planned"]}, between("start_date", "2026-01-01", "2026-11-30")),
    ),
    # Finance
    "Collected and net received by month": (
        "Neeraj Goyal", "2025-03-12 11:00", "line", "Payments",
        "What customers paid us each month, and what was left after refunds and the cost of collecting it.",
        cfg(by("order_month", "month"), m("collected", "net_received_total")),
    ),
    "Cost to collect ₹1,000, by payment method": (
        "Neeraj Goyal", "2025-03-12 11:40", "bar", "Payments",
        "Gateway or COD fees for every ₹1,000 collected this year. UPI costs nothing; pay later and cash on "
        "delivery cost the most, before counting RTO.",
        cfg({"x": "payment_method", "showDataLabels": True}, m("cost_per_1000"), desc("cost_per_1000"),
            between("order_date", *Y2026)),
    ),
    "GMV this financial year, month by month": (
        "Neeraj Goyal", "2025-03-13 10:30", "waterfall", "Order lines",
        "How this financial year's GMV built up, month by month since April.",
        cfg(by("order_date", "month"), m("gmv"), between("order_date", *FY)),
    ),
    "Growth on last year by category group": (
        "Neeraj Goyal", "2026-01-12 11:30", "tornado", "Category monthly scorecard",
        "GMV growth on the same months last year, April to November: Home & living leads, Kids falls.",
        cfg({"x": "category_group"}, m("growth"), between("month", "2026-04-01", "2026-11-30"), desc("growth")),
    ),
    "Next year's GMV at the growth you pick": (
        "Neeraj Goyal", "2025-03-14 15:00", "line", "Order lines",
        "This year's GMV by month, and what next year looks like at the growth set on the Finance board.",
        cfg(by("order_date", "month"), {"y": ["gmv", "gmv_next_year"]},
            {"calculatedFields": [{"name": "gmv_next_year",
                                   "formula": "SUM([line_amount]) * (1 + {{param.growth}})"}],
             "columnAliases": {"gmv": "GMV 2026", "gmv_next_year": "GMV 2027 at the chosen growth"}},
            between("order_date", *Y2026)),
    ),
    "COD fees if more orders move to UPI": (
        "Neeraj Goyal", "2025-03-14 15:40", "bar", "Payments",
        "COD handling fees each month this year, and what they would be if the share you pick moved to UPI.",
        cfg(by("order_month", "month"), {"y": ["cod_fees", "cod_fees_after_shift"]},
            {"calculatedFields": [{"name": "cod_fees_after_shift",
                                   "formula": "SUM([cod_handling_fee]) * (1 - {{param.cod_shift}})"}],
             "columnAliases": {"cod_fees_after_shift": "COD fees after the move to UPI"}},
            between("order_date", *Y2026)),
    ),
}  # fmt: skip

# --- Boards -----------------------------------------------------------------------------------------------------------

# A tile: ("chart", chart name, x, y, w, h[, tab]) or ("text", markdown, ...) or ("header", (title, subtitle), ...).
# A board's first tab is always called "Board" in Askboard; the tabs listed after it are the extra tabs.
Tile = tuple[Any, ...]


def chart(name: str, x: int, y: int, w: int, h: int, tab: str | None = None) -> Tile:
    return ("chart", name, x, y, w, h, tab)


def text(markdown: str, x: int, y: int, w: int, h: int, tab: str | None = None) -> Tile:
    return ("text", markdown, x, y, w, h, tab)


def header(title: str, subtitle: str, y: int = 0, tab: str | None = None) -> Tile:
    return ("header", (title, subtitle), 0, y, 12, 2, tab)


# name -> dict(who, when, theme, description, tabs, tiles, filters [(label, dataset, column)], settings, editors)
BOARDS: dict[str, dict[str, Any]] = {
    "Executive overview": {
        "who": "Zoya Mirza",
        "when": "2025-02-25 15:00",
        "theme": "ledger-blue",
        "description": "Thread & Teak at a glance for the leadership team: this month's GMV, orders, app conversion "
        "and delivery, the two-year trend and where our customers order from.",
        "tiles": [
            header("Thread & Teak at a glance", "This month against last, and every month since January 2025"),
            chart("GMV this month", 0, 2, 3, 4),
            chart("Orders this month", 3, 2, 3, 4),
            chart("App conversion this month", 6, 2, 3, 4),
            chart("On-time delivery, last 30 days", 9, 2, 3, 4),
            chart("GMV by month", 0, 6, 8, 9),
            chart("GMV share by category group, 2026", 8, 6, 4, 9),
            chart("Cash on delivery share of orders", 0, 15, 6, 8),
            chart("Orders by platform, 2026", 6, 15, 6, 8),
            chart("Sales by city, 2026", 0, 23, 8, 10),
            text(
                "### How to read this board\n\n"
                "- **GMV** is what customers paid for items after the item discount, before coupons. "
                "Cancelled orders are left out.\n"
                "- **This month** is the month so far, so early in the month it will look low against last "
                "month.\n"
                "- Questions go to **#data-requests** in Team chat.\n\n"
                "_Owner: Zoya Mirza, data team_",
                8, 23, 4, 10,
            ),
        ],
        "filters": [("Category group", "Order lines", "category_group"), ("Region", "Order lines", "ship_region")],
    },
    "Growth & marketing": {
        "who": "Varun Saxena",
        "when": "2025-04-29 17:00",
        "theme": "lavender-studio",
        "description": "Where the marketing money goes and what it brings back: spend and return by channel, the "
        "paid funnel, creators and new customers.",
        "tiles": [
            header("Growth & marketing", "This financial year, April onwards, unless a chart says otherwise"),
            chart("Spend by channel, this financial year", 0, 2, 6, 9),
            chart("Return on ad spend by paid channel", 6, 2, 6, 9),
            chart("Paid media funnel, this financial year", 0, 11, 6, 9),
            chart("Creators: fee against revenue", 6, 11, 6, 9),
            chart("New customers by how they found us, 2026", 0, 20, 6, 9),
            chart("Where our customers live", 6, 20, 6, 9),
            text(
                "**Note from Siddharth:** return on ad spend is what each channel reports, so it overlaps between "
                "channels. Use it to compare channels, not to add up.",
                0, 29, 12, 2,
            ),
        ],
        "filters": [("Channel", "Marketing spend", "channel"), ("Spend type", "Marketing spend", "spend_type")],
    },
    "App & funnel": {
        "who": "Aniket Deshpande",
        "when": "2025-08-19 16:00",
        "theme": "skyline",
        "description": "How people use the Android and iOS apps and the website: conversion, the shopping funnel, "
        "daily visits, visit length and repeat customers.",
        "tiles": [
            chart("App conversion this month", 0, 0, 4, 5),
            chart("Visits this month", 4, 0, 4, 5),
            chart("Added to cart this month", 8, 0, 4, 5),
            chart("Shopping funnel, last 90 days", 0, 5, 5, 9),
            chart("Conversion: app 4 against app 5", 5, 5, 7, 9),
            chart("Conversion by platform, app 4 and app 5", 0, 14, 6, 9),
            chart("How long a visit lasts, by platform", 6, 14, 6, 9),
            chart("App visits, day by day", 0, 23, 12, 7),
            chart("Customers ordering again, by first month", 0, 30, 12, 10),
        ],
        "filters": [("Platform", "App sessions", "platform"), ("Traffic source", "App sessions", "traffic_source")],
    },
    "Category performance": {
        "who": "Shreya Banerjee",
        "when": "2025-10-08 17:00",
        "theme": "rose-editorial",
        "description": "How each category group and subcategory is doing: mix, growth, ranking, brands and "
        "products, and the returns and reviews that hurt. Category heads see only their own categories.",
        "tabs": [("overview", "Board"), ("products", "Brands and products"), ("quality", "Returns")],
        "tiles": [
            header("Category performance", "2026 unless a chart says otherwise", tab="overview"),
            chart("Category group mix: own label and partner brands", 0, 2, 6, 9, "overview"),
            chart("Category group growth, 2025 to 2026", 6, 2, 6, 9, "overview"),
            chart("Category group ranking by month", 0, 11, 12, 9, "overview"),
            chart("Subcategory scorecard by quarter", 0, 20, 12, 11, "overview"),
            chart("Category groups and their subcategories", 0, 0, 6, 10, "products"),
            chart("Category group, label and year", 6, 0, 6, 10, "products"),
            chart("Top 15 products, 2026", 0, 10, 12, 10, "products"),
            chart("Own-label products: GMV, margin and units", 0, 20, 12, 10, "products"),
            chart("Rivet & Row jeans: share returned", 0, 0, 12, 9, "quality"),
            chart("Why customers returned items, May and June 2026", 0, 9, 12, 9, "quality"),
        ],
        "filters": [("Category group", "Order lines", "category_group")],
    },
    "Supply chain & delivery": {
        "who": "Zoya Mirza",
        "when": "2025-03-21 17:30",
        "theme": "o2f-operations",
        "description": "Deliveries from the five fulfilment centres: on time or not, by warehouse and lane, RTO "
        "by payment type, stock and shipping cost. Warehouse managers see their own centre only.",
        "tiles": [
            chart("On-time delivery, last 30 days", 0, 0, 4, 8),
            chart("On-time rate, day by day", 4, 0, 8, 8),
            chart("On-time rate by warehouse, month by month", 0, 8, 6, 9),
            chart("RTO rate: cash on delivery against prepaid", 6, 8, 6, 9),
            chart("Delivery lanes, 2026", 0, 17, 6, 10),
            chart("Stock value by warehouse and category group", 6, 17, 6, 10),
            chart("Shipping cost against days to deliver", 0, 27, 6, 9),
            chart("Days to deliver by zone, last 90 days", 6, 27, 6, 9),
        ],
        "filters": [("Warehouse", "Shipments", "warehouse_code"), ("Courier", "Shipments", "courier")],
    },
    "Returns & customer experience": {
        "who": "Rekha Venkatesh",
        "when": "2025-05-20 17:00",
        "theme": "sage-garden",
        "description": "What customers contact us about, how fast we answer, how happy they are, and why they "
        "send items back.",
        "tiles": [
            chart("Open tickets", 0, 0, 3, 4),
            chart("First reply this month", 3, 0, 3, 4),
            chart("Hours to solve this month", 6, 0, 3, 4),
            chart("Average CSAT this month", 9, 0, 3, 4),
            chart("Tickets by reason, month by month", 0, 4, 12, 9),
            chart("CSAT by time to solve", 0, 13, 6, 8),
            chart("Tickets by channel and priority (3D)", 6, 13, 6, 8),
            chart("Why customers returned items, May and June 2026", 0, 21, 6, 9),
            chart("Rivet & Row jeans: share returned", 6, 21, 6, 9),
        ],
        "filters": [("Region", "Support tickets", "region"), ("Channel", "Support tickets", "channel")],
    },
    "Diwali 2026 sale war room": {
        "who": "Zoya Mirza",
        "when": "2026-10-14 18:00",
        "theme": "copper-briefing",
        "description": "The Big Festive Sale 2026 (16 October to 6 November) as it happened: GMV, delivery, RTO, "
        "spend and the funnel, and afterwards each sale against its plan. Shown on the office TV.",
        "tabs": [("live", "Board"), ("review", "After the sale")],
        "tiles": [
            header("Big Festive Sale 2026", "16 October to 6 November. Diwali is on 8 November.", tab="live"),
            chart("Big Festive Sale 2026: GMV", 0, 2, 3, 5, "live"),
            chart("Big Festive Sale 2026: orders", 3, 2, 3, 5, "live"),
            chart("On-time delivery in the sale", 6, 2, 3, 5, "live"),
            chart("COD share in the sale", 9, 2, 3, 5, "live"),
            chart("Festive season GMV, day by day", 0, 7, 12, 9, "live"),
            chart("On-time rate, day by day", 0, 16, 6, 9, "live"),
            chart("RTO rate: cash on delivery against prepaid", 6, 16, 6, 9, "live"),
            chart("Return on ad spend by paid channel", 0, 25, 6, 8, "live"),
            chart("Shopping funnel, last 90 days", 6, 25, 6, 8, "live"),
            chart("Every 2026 sale against its plan", 0, 0, 12, 9, "review"),
            chart("Category group growth, 2025 to 2026", 0, 9, 6, 9, "review"),
            chart("Cash on delivery share of orders", 6, 9, 6, 9, "review"),
        ],
        "filters": [("Category group", "Order lines", "category_group")],
        "story": {
            "cover": {"enabled": True, "subtitle": "Big Festive Sale 2026: what happened", "show_agenda": True},
            "slides": [
                ("bfs26a01", "Our biggest sale ever", "live",
                 "1.73 crore of GMV in 22 days, 6% over plan and 59% up on last year's sale. October 2026 became "
                 "our biggest month ever. Early access day, 16 October, was the single biggest day at 13.2 lakh."),
                ("bfs26a02", "Delivery held, just", "live",
                 "On-time delivery fell to about 70% for three weeks, below the 75% we planned for, and was back "
                 "above 94% a week after Diwali. RTO on cash on delivery stayed about five times prepaid."),
                ("bfs26a03", "Every sale against its plan", "review",
                 "Each 2026 sale's GMV against the plan the growth team set before it started."),
                ("bfs26a04", "What we change for 2027", "review",
                 "More Home & living days, a second courier in the North before the fog, and the UPI nudge on "
                 "every COD checkout from day one."),
            ],
        },
        "editors": [("Tanya Fernandes", "2026-11-07 11:15")],
    },
    "Finance": {
        "who": "Neeraj Goyal",
        "when": "2025-03-14 17:00",
        "theme": "mono-report",
        "description": "Money in and what it costs to collect it, how this financial year's GMV built up, growth by "
        "category group, and two what-if sliders for the 2027 plan.",
        "tiles": [
            text(
                "### Finance\n\nUse the two sliders at the top for the 2027 plan: **GMV growth next year** and "
                "**COD orders moving to UPI**. Figures are in rupees; the financial year starts in April.",
                0, 0, 12, 2,
            ),
            chart("Collected and net received by month", 0, 2, 8, 9),
            chart("Cost to collect ₹1,000, by payment method", 8, 2, 4, 9),
            chart("GMV this financial year, month by month", 0, 11, 6, 9),
            chart("Growth on last year by category group", 6, 11, 6, 9),
            chart("Next year's GMV at the growth you pick", 0, 20, 6, 9),
            chart("COD fees if more orders move to UPI", 6, 20, 6, 9),
        ],
        "filters": [],
        "parameters": [
            {"key": "growth", "label": "GMV growth next year", "control": "slider", "type": "number",
             "default": 0.25, "min": 0, "max": 0.6, "step": 0.05},
            {"key": "cod_shift", "label": "COD orders moving to UPI", "control": "slider", "type": "number",
             "default": 0.2, "min": 0, "max": 0.5, "step": 0.05},
        ],
    },
}  # fmt: skip
