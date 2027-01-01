"""What the 7 example dashboards are made of (plan 05 section 3.37): per example its file connection, SQL
datasets with their metrics, one chart per tile, the layout and the filters.

Layouts follow the plan's `key x,y w×h type "Title"` lines. Charts use the config keys the chart registry
(app/charts/registry.py) and the web renderers read; where the plan asks for something no key covers yet,
the closest key is used and the comment says so. Every tile's chart is named after the tile's title.

Each connection is named after the one table it holds, so the datasets' SQL reads `FROM <connection name>`.
"""

# The datasets' SQL is put together from this file's own table names, never from input.
# ruff: noqa: S608

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.core.slug import slugify
from app.examples import generate
from app.examples.generate import Table

Config = dict[str, Any]


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    expression: str  # the dataset formula language (app/datasets/formula.py)
    format_pattern: str | None = None


@dataclass(frozen=True)
class DatasetDef:
    name: str
    sql: str
    description: str
    metrics: tuple[Metric, ...] = ()


@dataclass(frozen=True)
class Tile:
    key: str
    box: tuple[int, int, int, int]  # x, y, w, h on the 12-column grid
    chart_type: str
    title: str  # the chart's name
    dataset: str
    config: Config


@dataclass(frozen=True)
class Filter:
    key: str
    name: str
    column: str
    dataset: str
    kind: str = "multi_value"


@dataclass(frozen=True)
class Example:
    name: str  # the dashboard's name; " (sample)" at the end makes the slug the public token points at
    description: str
    connection: str
    make: Callable[[date, float], Table]
    datasets: tuple[DatasetDef, ...]
    tiles: tuple[Tile, ...]
    filters: tuple[Filter, ...] = field(default_factory=tuple)

    @property
    def slug(self) -> str:
        return slugify(self.name)

    @property
    def file_name(self) -> str:
        return f"{self.connection}.csv"


# --- Config pieces ------------------------------------------------------------------------------------------------


def cfg(*parts: Config) -> Config:
    """Config pieces merged left to right; `metricAggregations` and `timeGrains` are merged, not replaced."""
    out: Config = {}
    for part in parts:
        for key, value in part.items():
            if key in ("metricAggregations", "timeGrains") and key in out:
                out[key] = {**out[key], **value}
            else:
                out[key] = value
    return out


def agg(column: str, how: str = "sum") -> Config:
    """One measure: `how` (sum, avg, count, count_distinct, ...) of a column."""
    return {"y": [column], "metricAggregations": {column: how}}


def sums(*columns: str) -> Config:
    return {"y": list(columns), "metricAggregations": dict.fromkeys(columns, "sum")}


def metric(key: str) -> Config:
    """A dataset metric: it carries its own aggregation."""
    return {"y": [key]}


def by_month(column: str) -> Config:
    """The X axis (a Big Number's trend) by calendar month."""
    return {"x": column, "timeGrains": {column: "month"}}


def money(code: str, decimals: int | None = None) -> Config:
    out: Config = {"yFormat": "currency", "currencyCode": code}
    if decimals is not None:
        out["yDecimals"] = decimals
    return out


def desc(column: str) -> Config:
    return {"sort": {"column": column, "dir": "desc"}}


def asc(column: str) -> Config:
    return {"sort": {"column": column, "dir": "asc"}}


def series(column: str, order: Sequence[str] | None = None) -> Config:
    out: Config = {"series": column}
    if order:
        out["seriesOrder"] = list(order)
    return out


def suffix(text: str, decimals: int) -> Config:
    """A Big Number's plain number with a suffix and fixed decimals ("12 min", "4.32 / 5")."""
    return {"yFormat": "number", "bigNumberSuffix": text, "bigNumberDecimals": decimals}


def raw_table(columns: Sequence[str]) -> Config:
    # No row limit key exists for raw tables: 25 rows per page, sorted, shows the plan's "25 rows".
    return {"queryMode": "raw", "rawColumns": list(columns), "tablePageSize": 25}


def tree_table(levels: Sequence[str], measures: Config) -> Config:
    """A table grouped by two or more columns, which draws as a tree (plan 05 4.6)."""
    return cfg({"queryMode": "aggregate", "dimensions": list(levels)}, measures)


def headings(**names: str) -> Config:
    return {"columnAliases": names}


def cells(**specs: Config) -> Config:
    """Per-column number formats of a table: style, decimals, currencyCode, suffix."""
    return {"tableColumnFormats": {column: {"spec": spec} for column, spec in specs.items()}}


USD = money("USD")
INR = money("INR")
PERCENT: Config = {"yFormat": "percent"}
POSITIVE_IS_BAD: Config = {"bigNumberPositiveIsGood": False}
PTS: Config = {"bigNumberDeltaFormat": "absolute"}
STACKED: Config = {"stackMode": "stacked", "stacked": True}
GROUPED: Config = {"stackMode": "grouped", "stacked": False}
HORIZONTAL: Config = {"horizontal": True}
LABELS: Config = {"showDataLabels": True}
RATE: Config = {"style": "percent", "decimals": 1}


def money_cell(code: str, decimals: int = 0) -> Config:
    return {"style": "currency", "currencyCode": code, "decimals": decimals}


def number_cell(decimals: int) -> Config:
    return {"style": "number", "decimals": decimals}


def kpi(key: str, x: int, title: str, dataset: str, config: Config) -> Tile:
    """One of the four 3×3 Big Numbers along the top row."""
    return Tile(key, (x, 0, 3, 3), "big_number", title, dataset, config)


# The definitions below are laid out by hand, one tile per line where it fits, so the formatter leaves them be.
# fmt: off

# --- 3.37.1 Sales pipeline ----------------------------------------------------------------------------------------

DEALS = "pipeline_deals"
SALES_PIPELINE = Example(
    name="Sales pipeline (sample)",
    description="Deals of a business software seller: bookings, win rate, the open pipeline and which reps sell "
    "what in which regions. Made-up deals in US dollars.",
    connection=DEALS,
    make=generate.sales_pipeline,
    datasets=(
        DatasetDef("Won deals", f"SELECT * FROM {DEALS} WHERE stage = 'Won'", "Deals that were won, one row each."),
        DatasetDef(
            "Closed deals",
            f"SELECT * FROM {DEALS} WHERE stage IN ('Won', 'Lost')",
            "Deals that were won or lost, for the win rate.",
            (Metric("win_rate", "Win rate", "AVG(CASE WHEN [stage] = 'Won' THEN 1.0 ELSE 0 END)", ".1%"),),
        ),
        DatasetDef(
            "Open deals", f"SELECT * FROM {DEALS} WHERE stage NOT IN ('Won', 'Lost')", "Deals still in the pipeline."
        ),
    ),
    tiles=(
        kpi("bookings", 0, "Bookings", "Won deals", cfg(agg("amount"), by_month("close_month"), USD)),
        kpi("win_rate", 3, "Win rate", "Closed deals", cfg(metric("win_rate"), by_month("close_month"), PERCENT, PTS)),
        kpi("deal_size", 6, "Average deal size", "Won deals", cfg(agg("amount", "avg"), by_month("close_month"), USD)),
        # No time column and no change line: a single large centred value.
        kpi("pipeline", 9, "Open pipeline", "Open deals", cfg(agg("amount"), USD, {
            "bigNumberShowDelta": False, "bigNumberShowSparkline": False, "bigNumberComparisonMode": "none",
            "bigNumberLayout": "hero", "bigNumberAlignment": "center",
        })),
        Tile("trend", (0, 3, 8, 6), "line", "Bookings by month", "Won deals",
             cfg(by_month("close_month"), agg("amount"), USD, asc("close_month"), {"trendLineEnabled": True})),
        # Funnel order: no key sorts by a column that isn't drawn, so the bars are sorted by amount, largest
        # first; the generator puts the most open deals at the top of the funnel, so the order matches.
        Tile("stages", (8, 3, 4, 6), "bar", "Open pipeline by stage", "Open deals",
             cfg({"x": "stage"}, agg("amount"), USD, desc("amount"))),
        Tile("reps", (0, 9, 4, 6), "bar", "Bookings by sales rep", "Won deals",
             cfg({"x": "owner"}, agg("amount"), USD, HORIZONTAL, desc("amount"))),
        Tile("sources", (4, 9, 4, 6), "bar", "Win rate by lead source", "Closed deals",
             cfg({"x": "source"}, metric("win_rate"), PERCENT, LABELS, desc("win_rate"))),
        Tile("regions", (8, 9, 4, 6), "bar", "Bookings by region and industry", "Won deals",
             cfg({"x": "region"}, agg("amount"), series("industry", generate.INDUSTRIES), STACKED, USD)),
        Tile("deals", (0, 15, 12, 7), "table", "Largest open deals", "Open deals", cfg(
            raw_table(["account", "owner", "stage", "industry", "expected_close_date", "amount"]),
            desc("amount"),
            headings(account="Account", owner="Sales rep", stage="Stage", industry="Industry",
                     expected_close_date="Expected close", amount="Amount"),
            cells(expected_close_date={"style": "date"}, amount=money_cell("USD")),
        )),
    ),
    filters=(
        Filter("region", "Region", "region", "Won deals"),
        Filter("owner", "Sales rep", "owner", "Won deals"),
        Filter("industry", "Industry", "industry", "Won deals"),
    ),
)


# --- 3.37.2 SaaS metrics ------------------------------------------------------------------------------------------

SUBSCRIPTIONS = "saas_customer_months"
SAAS_METRICS = Example(
    name="SaaS metrics (sample)",
    description="Subscriptions of a software-as-a-service business: monthly recurring revenue, customer count, "
    "the MRR movements of every month and how well each signup cohort stays. Made-up subscriptions in US dollars.",
    connection=SUBSCRIPTIONS,
    make=generate.saas_metrics,
    datasets=(
        DatasetDef("Customer months", f"SELECT * FROM {SUBSCRIPTIONS}", "One row per customer and month."),
        DatasetDef(
            "MRR movements",
            f'SELECT "month", plan, country, movement, SUM(mrr_change) AS mrr_change, COUNT(*) AS customers\n'
            f"FROM {SUBSCRIPTIONS}\nWHERE movement <> 'Retained'\nGROUP BY \"month\", plan, country, movement",
            "New, expansion, contraction and churned MRR by month, plan and country.",
        ),
        DatasetDef(
            "Latest month",
            f'SELECT * FROM {SUBSCRIPTIONS}\nWHERE active = 1 AND "month" = (SELECT MAX("month") FROM {SUBSCRIPTIONS})',
            "Active customers in the last full month, for the map.",
        ),
        DatasetDef(
            "Cohorts",
            f"SELECT customer_id, plan, country, signup_month, months_since_signup\nFROM {SUBSCRIPTIONS}\n"
            f'WHERE active = 1 AND signup_month >= (SELECT MIN("month") FROM {SUBSCRIPTIONS})',
            "One row per customer and month since signup, for customers who signed up in the window.",
        ),
    ),
    tiles=(
        kpi("mrr", 0, "MRR", "Customer months", cfg(agg("mrr"), by_month("month"), USD)),
        kpi("customers", 3, "Active customers", "Customer months", cfg(agg("active"), by_month("month"))),
        kpi("net_new", 6, "Net new MRR", "Customer months", cfg(agg("mrr_change"), by_month("month"), USD, PTS)),
        kpi("lost", 9, "Customers lost", "Customer months", cfg(agg("churned"), by_month("month"), POSITIVE_IS_BAD)),
        Tile("by_plan", (0, 3, 7, 6), "bar", "MRR by plan", "Customer months",
             cfg(by_month("month"), agg("mrr"), series("plan", ["Scale", "Growth", "Starter"]), STACKED, USD)),
        # Contraction and churn are negative in the data, so they draw below zero.
        Tile("movements", (7, 3, 5, 6), "bar", "Where MRR moved each month", "MRR movements",
             cfg(by_month("month"), agg("mrr_change"),
                 series("movement", ["New", "Expansion", "Contraction", "Churned"]), STACKED, USD)),
        Tile("cohorts", (0, 9, 7, 8), "cohort", "Customers retained by signup month", "Cohorts", cfg(
            {"x": "signup_month", "series": "months_since_signup", "timeGrains": {"signup_month": "month"}},
            agg("customer_id", "count_distinct"),
            {"cohortMode": "rate", "cohortTriangle": True, "cohortShowAverages": True},
        )),
        Tile("countries", (7, 9, 5, 8), "geo", "MRR by country", "Latest month",
             cfg({"x": "country", "geoMap": "world"}, agg("mrr"), USD)),
    ),
    filters=(
        Filter("plan", "Plan", "plan", "Customer months"),
        Filter("country", "Country", "country", "Customer months"),
    ),
)


# --- 3.37.3 Online store ------------------------------------------------------------------------------------------

ORDERS = "store_orders"
BOUNDARY_NOTE = "Boundaries are indicative and can differ from the official map of India."
ONLINE_STORE = Example(
    name="Online store (sample)",
    description="Online orders of an Indian beauty and personal care brand: revenue, returns, where buyers live, "
    "how they found the shop and how they paid. Made-up orders in rupees.",
    connection=ORDERS,
    make=generate.online_store,
    datasets=(
        DatasetDef(
            "Orders",
            f"SELECT * FROM {ORDERS}",
            "One row per order.",
            (
                Metric("aov", "Average order value", "SUM([revenue]) / COUNT(DISTINCT [order_id])", ",.0f"),
                Metric("return_rate", "Return rate", "SUM([returned]) / COUNT(*)", ".1%"),
            ),
        ),
    ),
    tiles=(
        kpi("revenue", 0, "Revenue", "Orders", cfg(agg("revenue"), by_month("order_month"), INR)),
        kpi("orders", 3, "Orders", "Orders", cfg(agg("order_id", "count_distinct"), by_month("order_month"))),
        kpi("aov", 6, "Average order value", "Orders", cfg(metric("aov"), by_month("order_month"), INR)),
        kpi("returns", 9, "Return rate", "Orders",
            cfg(metric("return_rate"), by_month("order_month"), PERCENT, PTS, POSITIVE_IS_BAD)),
        Tile("trend", (0, 3, 8, 6), "bar", "Revenue by month, new and returning customers", "Orders",
             cfg(by_month("order_month"), agg("revenue"), series("customer_type", ["Returning", "New"]), STACKED,
                 INR)),
        # The boundary note has no key of its own: it is the map's subtitle. "No data" grey and the min to max
        # legend are the map's defaults.
        Tile("states", (8, 3, 4, 9), "geo", "Revenue by state", "Orders", cfg(
            {"x": "state", "geoMap": "india_states", "geoColorScheme": "teal", "geoShowLegend": True,
             "geoZoomControls": True, "subtitle": BOUNDARY_NOTE},
            agg("revenue"), INR,
        )),
        Tile("sources", (0, 9, 4, 6), "bar", "Revenue by traffic source", "Orders",
             cfg({"x": "traffic_source"}, agg("revenue"), INR, HORIZONTAL, desc("revenue"))),
        Tile("payments", (4, 9, 4, 6), "pie", "Orders by payment method", "Orders",
             cfg({"x": "payment_method"}, agg("order_id", "count_distinct"),
                 {"pieLabelMode": "name_percent", "pieMinLabelPercent": 6})),
        Tile("products", (0, 15, 12, 7), "table", "Products", "Orders", cfg(
            tree_table(["product", "category"], cfg(sums("quantity", "revenue"), {"y": ["quantity", "revenue",
                                                                                         "return_rate"]})),
            desc("revenue"),
            headings(product="Product", category="Category", quantity="Units", revenue="Revenue",
                     return_rate="Return rate"),
            cells(revenue=money_cell("INR"), return_rate=RATE),
        )),
    ),
    filters=(
        Filter("category", "Category", "category", "Orders"),
        Filter("traffic_source", "Traffic source", "traffic_source", "Orders"),
        Filter("order_date", "Order date", "order_date", "Orders", "date_range"),
    ),
)


# --- 3.37.4 Budget vs actual --------------------------------------------------------------------------------------

SPEND = "budget_spend"
BUDGET_VS_ACTUAL = Example(
    name="Budget vs actual (sample)",
    description="Monthly spend of a 150-person company, split by department and category and set against the "
    "budget. Made-up figures in US dollars.",
    connection=SPEND,
    make=generate.budget_vs_actual,
    datasets=(
        DatasetDef(
            "Monthly spend",
            f"SELECT * FROM {SPEND}",
            "Budget and actual spend per department, category and month.",
            (Metric("used", "Budget used", "DIVIDE(SUM([actual]), SUM([budget]))", ".1%"),),
        ),
        DatasetDef(
            "Complete quarters",
            f'SELECT * FROM {SPEND}\nWHERE "quarter" IN (\n  SELECT "quarter" FROM {SPEND} GROUP BY "quarter" '
            "HAVING COUNT(DISTINCT month_start) = 3\n)",
            "Complete quarters only (all three months present), for the pivot.",
        ),
    ),
    tiles=(
        kpi("actual", 0, "Actual spend", "Monthly spend", cfg(agg("actual"), by_month("month"), USD, POSITIVE_IS_BAD)),
        kpi("budget", 3, "Budget", "Monthly spend", cfg(agg("budget"), by_month("month"), USD)),
        kpi("variance", 6, "Over or under budget", "Monthly spend", cfg(
            agg("variance"), by_month("month"), USD, POSITIVE_IS_BAD, {"bigNumberLabel": "Over (+) / under (-)"})),
        kpi("used", 9, "Budget used", "Monthly spend", cfg(metric("used"), by_month("month"), PERCENT, PTS)),
        Tile("trend", (0, 3, 8, 6), "line", "Actual and budget by month", "Monthly spend",
             cfg(by_month("month"), sums("actual", "budget"), USD)),
        Tile("categories", (8, 3, 4, 6), "bar", "Top spend categories", "Monthly spend",
             cfg({"x": "category", "topN": 8}, agg("actual"), USD, HORIZONTAL, desc("actual"))),
        Tile("departments", (0, 9, 6, 6), "bar", "Actual and budget by department", "Monthly spend",
             cfg({"x": "department"}, sums("budget", "actual"), GROUPED, USD)),
        # Horizontal bars start at zero, so departments under budget (negative) point left.
        Tile("dept_variance", (6, 9, 6, 6), "bar", "Over or under budget by department", "Monthly spend",
             cfg({"x": "department"}, agg("variance"), USD, HORIZONTAL, LABELS, desc("variance"))),
        Tile("pivot", (0, 15, 12, 6), "pivot", "Actual spend by department and quarter", "Complete quarters", cfg(
            {"pivotRows": ["department"], "pivotColumns": ["quarter"], "pivotShowRowTotals": True,
             "pivotShowColumnTotals": True, "pivotShowGrandTotal": True},
            agg("actual"), money("USD", 0),
        )),
    ),
    filters=(
        Filter("department", "Department", "department", "Monthly spend"),
        Filter("category", "Category", "category", "Monthly spend"),
        Filter("month_start", "Month", "month_start", "Monthly spend", "date_range"),
    ),
)


# --- 3.37.5 Marketing campaigns -----------------------------------------------------------------------------------

CAMPAIGN_WEEKS = "campaign_weeks"
CHANNEL_ORDER = ["Google Ads", "Meta Ads", "LinkedIn Ads", "Email", "Webinars", "Content & SEO"]
MARKETING_CAMPAIGNS = Example(
    name="Marketing campaigns (sample)",
    description="Weekly campaign results of a software business: spend, leads, cost per lead and the first-year "
    "revenue earned by each channel. Made-up results in US dollars.",
    connection=CAMPAIGN_WEEKS,
    make=generate.marketing_campaigns,
    datasets=(
        DatasetDef(
            "Campaign weeks",
            f"SELECT * FROM {CAMPAIGN_WEEKS}",
            "One row per campaign and week it ran.",
            (
                Metric("cpl", "Cost per lead", "DIVIDE(SUM([spend]), SUM([leads]))", ",.2f"),
                Metric("roas", "Return on ad spend", "DIVIDE(SUM([revenue]), SUM([spend]))", ",.1f"),
            ),
        ),
    ),
    tiles=(
        kpi("spend", 0, "Spend", "Campaign weeks", cfg(agg("spend"), by_month("month"), USD)),
        kpi("leads", 3, "Leads", "Campaign weeks", cfg(agg("leads"), by_month("month"))),
        kpi("cpl", 6, "Cost per lead", "Campaign weeks",
            cfg(metric("cpl"), by_month("month"), money("USD", 2), POSITIVE_IS_BAD)),
        kpi("roas", 9, "Return on ad spend", "Campaign weeks", cfg(metric("roas"), by_month("month"), suffix("x", 1))),
        Tile("leads_trend", (0, 3, 8, 6), "bar", "Leads by month and channel", "Campaign weeks",
             cfg(by_month("month"), agg("leads"), series("channel", CHANNEL_ORDER), STACKED)),
        Tile("spend_mix", (8, 3, 4, 6), "pie", "Spend by channel", "Campaign weeks",
             cfg({"x": "channel"}, agg("spend"), USD)),
        Tile("cpl_channel", (0, 9, 6, 6), "bar", "Cost per lead by channel", "Campaign weeks",
             cfg({"x": "channel"}, metric("cpl"), money("USD", 2), asc("cpl"), LABELS)),
        Tile("value", (6, 9, 6, 6), "bar", "Spend and revenue by channel", "Campaign weeks",
             cfg({"x": "channel"}, sums("spend", "revenue"), GROUPED, USD)),
        Tile("campaigns", (0, 15, 12, 7), "table", "Campaign results", "Campaign weeks", cfg(
            tree_table(["campaign", "channel"], cfg(sums("spend", "leads", "customers", "revenue"),
                                                    {"y": ["spend", "leads", "cpl", "customers", "revenue",
                                                           "roas"]})),
            desc("spend"),
            headings(campaign="Campaign", channel="Channel", spend="Spend", leads="Leads", cpl="Cost per lead",
                     customers="Customers", revenue="Revenue", roas="ROAS"),
            cells(spend=money_cell("USD"), cpl=money_cell("USD", 2), revenue=money_cell("USD"),
                  roas={"style": "number", "decimals": 1, "suffix": "x"}),
        )),
    ),
    filters=(
        Filter("channel", "Channel", "channel", "Campaign weeks"),
        Filter("week_start", "Week", "week_start", "Campaign weeks", "date_range"),
    ),
)


# --- 3.37.6 Customer support --------------------------------------------------------------------------------------

TICKETS = "support_tickets"
CUSTOMER_SUPPORT = Example(
    name="Customer support (sample)",
    description="The help desk of a software business: tickets per channel, first-reply times against target, "
    "customer satisfaction and the performance of each agent. Made-up tickets.",
    connection=TICKETS,
    make=generate.customer_support,
    datasets=(
        DatasetDef(
            "Tickets",
            f"SELECT * FROM {TICKETS}",
            "One row per support ticket.",
            (Metric("sla", "Replied within target", "AVG([met_sla])", ".1%"),),
        ),
    ),
    tiles=(
        kpi("tickets", 0, "Tickets", "Tickets", cfg(agg("ticket_id", "count"), by_month("created_month"),
                                                     POSITIVE_IS_BAD)),
        kpi("first_reply", 3, "Average first reply", "Tickets", cfg(
            agg("first_response_minutes", "avg"), by_month("created_month"), suffix(" min", 0), POSITIVE_IS_BAD)),
        kpi("sla", 6, "Replied within target", "Tickets", cfg(metric("sla"), by_month("created_month"), PERCENT)),
        kpi("csat", 9, "Satisfaction", "Tickets",
            cfg(agg("csat", "avg"), by_month("created_month"), suffix(" / 5", 2))),
        Tile("volume", (0, 3, 8, 6), "bar", "Tickets by month and channel", "Tickets",
             cfg(by_month("created_month"), agg("ticket_id", "count"),
                 series("channel", ["WhatsApp", "Chat", "Phone", "Email"]), STACKED)),
        Tile("categories", (8, 3, 4, 6), "pie", "Tickets by category", "Tickets",
             cfg({"x": "category"}, agg("ticket_id", "count"))),
        Tile("reply_channel", (0, 9, 6, 6), "bar", "Replied within target, by channel", "Tickets",
             cfg({"x": "channel"}, metric("sla"), PERCENT, desc("sla"))),
        Tile("csat_agent", (6, 9, 6, 6), "bar", "Satisfaction by agent", "Tickets",
             cfg({"x": "agent"}, agg("csat", "avg"), HORIZONTAL,
                 {"yMin": 0, "yMax": 5, "yFormat": "number", "yDecimals": 2})),
        Tile("agents", (0, 15, 12, 7), "table", "Agent results", "Tickets", cfg(
            tree_table(["agent", "team"], cfg(
                agg("ticket_id", "count"), agg("first_response_minutes", "avg"), agg("resolution_hours", "avg"),
                agg("csat", "avg"),
                {"y": ["ticket_id", "first_response_minutes", "resolution_hours", "sla", "csat"]},
            )),
            desc("ticket_id"),
            headings(agent="Agent", team="Team", ticket_id="Tickets", first_response_minutes="First reply (minutes)",
                     resolution_hours="Time to resolve (hours)", sla="Replied within target",
                     csat="Satisfaction (1-5)"),
            cells(first_response_minutes=number_cell(0), resolution_hours=number_cell(1), sla=RATE,
                  csat=number_cell(2)),
        )),
    ),
    filters=(
        Filter("channel", "Channel", "channel", "Tickets"),
        Filter("priority", "Priority", "priority", "Tickets"),
        Filter("created_date", "Created", "created_date", "Tickets", "date_range"),
    ),
)


# --- 3.37.7 Inventory and stock -----------------------------------------------------------------------------------

STOCK = "inventory_stock"
LAST_MONTH = f'"month" = (SELECT MAX("month") FROM {STOCK})'
# The waterfall's steps, the last full month's stock moves valued at cost. Sold and written off take away.
MOVEMENT_SQL = "\nUNION ALL\n".join(
    f"SELECT {order} AS step_order, '{step}' AS step, warehouse, category, {sign}SUM({column} * unit_cost) AS value\n"
    f"FROM {STOCK} WHERE {LAST_MONTH} GROUP BY warehouse, category"
    for order, step, sign, column in (
        (1, "Opening stock", "", "opening_units"),
        (2, "Received", "", "received_units"),
        (3, "Sold", "-", "sold_units"),
        (4, "Returned", "", "returned_units"),
        (5, "Written off", "-", "written_off_units"),
        (6, "Closing stock", "", "closing_units"),
    )
)
COVER_DAYS = Metric("cover_days", "Days of cover", "DIVIDE(SUM([closing_units]), SUM([sold_units])) * 30", ",.0f")
# Bands and the target marker of the bullet: no bullet key draws them yet (Batch B), so they are kept in the
# Gauge's band shape under bullet names, ready for the renderer.
COVER_BANDS = [
    {"label": "Running out", "to": 15, "color": "#D64545"},
    {"label": "Low", "to": 30, "color": "#E39B2D"},
    {"label": "Healthy", "to": 60, "color": "#0D9488"},
    {"label": "Too much", "to": 90, "color": "#E39B2D"},
]
INVENTORY = Example(
    name="Inventory and stock (sample)",
    description="Three warehouses of a home and kitchenware wholesaler: stock value, days of cover, sales missed "
    "through stock-outs, what needs reordering and which products pay for their space. Made-up stock in rupees.",
    connection=STOCK,
    make=generate.inventory_and_stock,
    datasets=(
        DatasetDef("Stock by month", f"SELECT * FROM {STOCK}", "One row per product, warehouse and month.",
                   (COVER_DAYS,)),
        DatasetDef(
            "Latest month by product",
            f"SELECT * FROM {STOCK}\nWHERE {LAST_MONTH}",
            "Each product in each warehouse in the last full month.",
            (
                Metric("margin_pct", "Margin",
                       "DIVIDE(SUM([sales_value]) - SUM([sold_units] * [unit_cost]), SUM([sales_value]))", ".1%"),
                COVER_DAYS,
            ),
        ),
        DatasetDef("Stock movement", MOVEMENT_SQL,
                   "The last full month's stock moves as steps, from opening to closing stock, at cost."),
    ),
    tiles=(
        kpi("value", 0, "Stock value", "Stock by month", cfg(agg("stock_value"), by_month("month"), INR)),
        kpi("cover", 3, "Days of cover", "Stock by month",
            cfg(metric("cover_days"), by_month("month"), suffix(" days", 0), PTS)),
        kpi("lost", 6, "Sales lost to empty shelves", "Stock by month",
            cfg(agg("lost_sales_value"), by_month("month"), INR, POSITIVE_IS_BAD)),
        kpi("reorder", 9, "Products to reorder", "Stock by month",
            cfg(agg("below_reorder"), by_month("month"), POSITIVE_IS_BAD)),
        Tile("products", (0, 3, 7, 8), "bubble", "Products: sales, margin and stock tied up", "Latest month by product",
             cfg({
                 "scatterPointColumn": "product", "x": "sold_units", "y": ["margin_pct"], "size": "stock_value",
                 "series": "category", "metricAggregations": {"sold_units": "sum", "stock_value": "sum"},
                 "scatterColorMode": "group", "quadrantMode": "average", "quadrantTopLeft": "Profitable, slow",
                 "quadrantTopRight": "Best sellers", "quadrantBottomLeft": "Review",
                 "quadrantBottomRight": "Busy, thin margin", "scatterXFormat": "number",
             }, PERCENT)),
        Tile("cover_category", (7, 3, 5, 8), "bullet", "Days of cover by category", "Latest month by product",
             cfg({"x": "category"}, metric("cover_days"),
                 {"bulletBands": COVER_BANDS, "bulletTarget": 45, "yFormat": "number", "yDecimals": 0})),
        # Steps sort by name (no key sorts by step_order), which keeps "Opening stock" first. The closing row is
        # left out and drawn as the end total labelled "Closing stock", so the steps add up to it.
        Tile("movement", (0, 11, 6, 7), "waterfall", "Stock movement last month", "Stock movement", cfg(
            {"x": "step", "filters": [{"column": "step", "op": "!=", "value": "Closing stock"}],
             "waterfallFirstIsTotal": True, "waterfallShowTotal": True, "waterfallTotalLabel": "Closing stock"},
            agg("value"), INR,
        )),
        Tile("by_warehouse", (6, 11, 6, 7), "line", "Stock value by warehouse", "Stock by month",
             cfg(by_month("month"), agg("stock_value"), series("warehouse"), INR)),
        Tile("low", (0, 18, 12, 7), "table", "Lowest stock, by days of cover", "Latest month by product", cfg(
            raw_table(["product", "warehouse", "supplier", "closing_units", "on_order_units", "reorder_level",
                       "days_of_cover", "lead_time_days"]),
            asc("days_of_cover"),
            headings(product="Product", warehouse="Warehouse", supplier="Supplier", closing_units="In stock",
                     on_order_units="On order", reorder_level="Reorder level", days_of_cover="Days of cover",
                     lead_time_days="Supplier lead time (days)"),
            cells(days_of_cover=number_cell(1)),
        )),
    ),
    filters=(
        Filter("warehouse", "Warehouse", "warehouse", "Stock by month"),
        Filter("category", "Category", "category", "Stock by month"),
    ),
)


# fmt: on

# The website's order (plan 05 3.37).
EXAMPLES: tuple[Example, ...] = (
    SALES_PIPELINE,
    SAAS_METRICS,
    ONLINE_STORE,
    BUDGET_VS_ACTUAL,
    MARKETING_CAMPAIGNS,
    CUSTOMER_SUPPORT,
    INVENTORY,
)
