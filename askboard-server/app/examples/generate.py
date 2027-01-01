"""Made-up data for the 7 example dashboards (plan 05 sections 3.37 and 4.13).

One generator per example returns its rows as one table, written out as the CSV file the example's file
connection holds. Every generator draws from its own `random.Random` with a fixed seed, so every install
gets the same numbers for the same month, and changing one example never shifts another's numbers.

Dates are laid out backwards from `end_month`, the last full month: the seed passes the month before
today, so the newest month on every dashboard is complete and "vs the month before" comparisons read
whole months. When the month rolls over, the next refresh writes the same story one month later.

`scale` multiplies how many deals, customers, orders and tickets are made (tests use a small one). The
budget, campaign and stock grids keep their fixed shapes, since their size comes from the grid itself.

Every name here (companies, people, products, campaigns, suppliers) is made up for these examples.
"""

from __future__ import annotations

import csv
import io
import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

SEED = 20_260_405  # any fixed number; changing it changes every example's numbers
MONTHS = 24
WEEKS = 104


# --- Tables and CSV ---------------------------------------------------------------------------------------------


@dataclass
class Table:
    """The rows of one example, in column order."""

    columns: tuple[str, ...]
    rows: list[tuple[Any, ...]] = field(default_factory=list)

    def csv_bytes(self) -> bytes:
        """UTF-8 CSV with a header row; dates as ISO text, missing values as empty cells."""
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(self.columns)
        for row in self.rows:
            writer.writerow(["" if value is None else _text(value) for value in row])
        return out.getvalue().encode("utf-8")


def _text(value: Any) -> str:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".") if value != int(value) else str(int(value))
    return str(value)


# --- Calendar helpers -------------------------------------------------------------------------------------------


def add_months(day: date, months: int) -> date:
    """The first day of the month `months` after `day`'s month."""
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def last_full_month(today: date) -> date:
    """The first day of the month before `today`'s: the newest month the examples show."""
    return add_months(today.replace(day=1), -1)


def month_starts(end_month: date, count: int = MONTHS) -> list[date]:
    """`count` month starts, oldest first, ending with `end_month`."""
    return [add_months(end_month, i - count + 1) for i in range(count)]


def month_end(month: date) -> date:
    return add_months(month, 1) - timedelta(days=1)


def days_in(month: date) -> int:
    return (add_months(month, 1) - month).days


def months_between(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month


def quarter_label(day: date) -> str:
    return f"Q{(day.month - 1) // 3 + 1} {day.year}"


# --- Random helpers ---------------------------------------------------------------------------------------------


class Picker[T]:
    """Weighted choice with the cumulative weights worked out once."""

    def __init__(self, items: Sequence[tuple[T, float]]) -> None:
        self.values = [value for value, _ in items]
        total = 0.0
        self.cumulative: list[float] = []
        for _, weight in items:
            total += weight
            self.cumulative.append(total)

    def __call__(self, rng: random.Random) -> T:
        return rng.choices(self.values, cum_weights=self.cumulative)[0]


def spread(rng: random.Random, total: int, weights: Sequence[float]) -> list[int]:
    """`total` split across buckets in proportion to `weights` (whole numbers that add up to `total`)."""
    whole = sum(weights)
    raw = [total * w / whole for w in weights]
    counts = [math.floor(r) for r in raw]
    # Hand out the remainder to the largest fractions, ties broken by the generator (still deterministic).
    order = sorted(range(len(raw)), key=lambda i: (raw[i] - counts[i], rng.random()), reverse=True)
    for i in order[: total - sum(counts)]:
        counts[i] += 1
    return counts


def lognormal(rng: random.Random, median: float, sigma: float) -> float:
    return median * math.exp(rng.gauss(0.0, sigma))


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def scaled(count: int, scale: float) -> int:
    return max(1, round(count * scale))


def random_day(rng: random.Random, month: date) -> date:
    return month + timedelta(days=rng.randrange(days_in(month)))


# --- 3.37.1 Sales pipeline --------------------------------------------------------------------------------------

DEAL_COLUMNS = (
    "deal_id", "account", "stage", "amount", "owner", "region", "industry", "source", "created_date",
    "close_month", "expected_close_date",
)  # fmt: skip

INDUSTRIES = ("Financial services", "Healthcare", "Logistics", "Manufacturing", "Retail", "Education")
ACCOUNTS: dict[str, tuple[str, ...]] = {
    "Financial services": (
        "Silverline Capital", "Harbourview Finance", "Copperleaf Credit", "Granite Ridge Bank",
        "Lotus Bay Insurance", "Tidewater Payments", "Ashgrove Securities", "Quillstone Wealth",
    ),
    "Healthcare": (
        "Bluepeak Health", "Cedar Point Clinics", "Willowmere Care", "Larchfield Diagnostics",
        "Mistral Bay Pharma", "Hollowell Hospitals", "Clearbrook Labs", "Saltwind Medical",
    ),
    "Logistics": (
        "Northwind Logistics", "Ironbridge Freight", "Swiftmere Couriers", "Saltmarsh Shipping",
        "Redwood Lane Transport", "Crossdock Express", "Fennwick Haulage", "Pinecrest Cargo",
    ),
    "Manufacturing": (
        "Amberfield Industries", "Foxglove Components", "Stonebrook Steel", "Driftwood Plastics",
        "Ravenmoor Motors", "Larkspur Textiles", "Coldspring Packaging", "Thornbury Machining",
    ),
    "Retail": (
        "Kestrel Foods", "Marigold Markets", "Juniper Home Stores", "Sandpiper Fashion",
        "Hazelwick Grocers", "Bluebell Pharmacies", "Fernhill Outfitters", "Wrenfield Electronics",
    ),
    "Education": (
        "Elmstead Academy", "Lanternhill Schools", "Brightwater College", "Quayside Learning",
        "Rowanmere University", "Tallowood Institute", "Inkwell Tutors", "Orchard Gate Schools",
    ),
}  # fmt: skip
# Deal size by industry: banks buy bigger, schools smaller.
INDUSTRY_SIZE = {
    "Financial services": 1.35, "Healthcare": 1.15, "Logistics": 1.0, "Manufacturing": 1.1, "Retail": 0.85,
    "Education": 0.7,
}  # fmt: skip
REGIONS = Picker(
    [("North America", 0.32), ("Europe", 0.24), ("India", 0.2), ("Asia Pacific", 0.14), ("Middle East", 0.1)]
)
# Who sells where: each region has its own reps, and Arjun helps out in Asia Pacific and the Middle East.
REPS_BY_REGION: dict[str, Picker[str]] = {
    "North America": Picker([("Sara Lopez", 0.55), ("Daniel Brooks", 0.45)]),
    "Europe": Picker([("Lena Fischer", 0.55), ("Tom Becker", 0.45)]),
    "India": Picker([("Priya Nair", 0.6), ("Arjun Mehta", 0.4)]),
    "Asia Pacific": Picker([("Kavya Iyer", 0.8), ("Arjun Mehta", 0.2)]),
    "Middle East": Picker([("Omar Haddad", 0.85), ("Arjun Mehta", 0.15)]),
}
SOURCES = Picker([("Referral", 0.14), ("Partner", 0.14), ("Inbound", 0.32), ("Events", 0.15), ("Outbound", 0.25)])
# Chance a closed deal was won, by lead source (about 28% overall; referrals and partners win more).
WIN_RATE = {"Referral": 0.42, "Partner": 0.37, "Inbound": 0.27, "Events": 0.24, "Outbound": 0.17}
# Open deals by stage, most at the top of the funnel, so the open pipeline sums fall stage by stage.
OPEN_STAGES = Picker([("Prospecting", 0.38), ("Qualified", 0.28), ("Proposal", 0.21), ("Negotiation", 0.13)])


def sales_pipeline(end_month: date, scale: float = 1.0) -> Table:
    """About 1,900 B2B software deals: 70% closed (won or lost) over 24 months, 30% still open."""
    rng = random.Random(SEED + 1)  # noqa: S311 - made-up sample data, not security
    months = month_starts(end_month)
    window_end = month_end(end_month)
    # Closing grows through the two years, with a push at each quarter's end.
    close_weights = [(1 + 0.02 * i) * (1.25 if m.month % 3 == 0 else 1.0) for i, m in enumerate(months)]
    close_months = Picker(list(zip(months, close_weights, strict=True)))
    accounts = [(name, industry, REGIONS(rng)) for industry in INDUSTRIES for name in ACCOUNTS[industry]]

    deals: list[tuple[Any, ...]] = []
    for _ in range(scaled(1900, scale)):
        account, industry, region = rng.choice(accounts)
        owner = REPS_BY_REGION[region](rng)
        source = SOURCES(rng)
        amount = clamp(lognormal(rng, 16_500, 0.85) * INDUSTRY_SIZE[industry], 4_000, 180_000)
        amount = int(round(amount / 100) * 100)
        if rng.random() < 0.30:
            stage = OPEN_STAGES(rng)
            created = window_end - timedelta(days=rng.randint(3, 210))
            expected = window_end + timedelta(days=rng.randint(5, 150))
            closed_in: date | None = None
        else:
            closed_in = close_months(rng)
            closed_on = random_day(rng, closed_in)
            created = closed_on - timedelta(days=rng.randint(20, 160))
            expected = closed_on + timedelta(days=rng.randint(-25, 10))
            stage = "Won" if rng.random() < WIN_RATE[source] else "Lost"
        deals.append((account, stage, amount, owner, region, industry, source, created, closed_in, expected))

    deals.sort(key=lambda d: (d[7], d[0]))  # ids in the order the deals were created
    table = Table(DEAL_COLUMNS)
    for index, (account, stage, amount, owner, region, industry, source, created, closed_in, expected) in enumerate(
        deals
    ):
        table.rows.append(
            (f"D-{10_001 + index}", account, stage, amount, owner, region, industry, source, created, closed_in,
             expected)
        )  # fmt: skip
    return table


# --- 3.37.2 SaaS metrics ----------------------------------------------------------------------------------------

SAAS_COLUMNS = (
    "month", "customer_id", "plan", "country", "mrr", "active", "churned", "movement", "mrr_change",
    "signup_month", "months_since_signup",
)  # fmt: skip

PLANS = Picker([("Starter", 0.55), ("Growth", 0.33), ("Scale", 0.12)])
PLAN_PRICES: dict[str, tuple[int, ...]] = {
    "Starter": (49, 79, 99, 129, 149),
    "Growth": tuple(range(249, 600, 25)),
    "Scale": tuple(range(900, 2_401, 50)),
}
PLAN_CHURN = {"Starter": 0.034, "Growth": 0.021, "Scale": 0.011}  # monthly, about 2 to 3% overall
EXPANSION = 0.04
CONTRACTION = 0.015
COUNTRIES = Picker(
    [
        ("United States", 0.24), ("India", 0.14), ("United Kingdom", 0.09), ("Germany", 0.07), ("Canada", 0.06),
        ("Australia", 0.05), ("Singapore", 0.04), ("UAE", 0.04), ("France", 0.04), ("Netherlands", 0.035),
        ("Sweden", 0.02), ("Spain", 0.018), ("Ireland", 0.017), ("Japan", 0.017), ("Brazil", 0.016),
        ("South Africa", 0.015), ("Mexico", 0.015), ("New Zealand", 0.014), ("Switzerland", 0.014),
        ("Italy", 0.014),
    ]
)  # fmt: skip


@dataclass
class _Customer:
    plan: str
    country: str
    mrr: int
    signup: date
    number: int = 0
    active: bool = True


def saas_metrics(end_month: date, scale: float = 1.0) -> Table:
    """About 2,200 customers and 25,000 customer-month rows: a base from before the window, new signups
    every month, churn of about 2 to 3% a month, expansion about 4% and some contraction."""
    rng = random.Random(SEED + 2)  # noqa: S311 - made-up sample data, not security
    months = month_starts(end_month)

    def new_customer(signup: date) -> _Customer:
        plan = PLANS(rng)
        return _Customer(plan, COUNTRIES(rng), rng.choice(PLAN_PRICES[plan]), signup)

    customers = [new_customer(add_months(months[0], -rng.randint(1, 30))) for _ in range(scaled(480, scale))]
    rows: list[tuple[Any, ...]] = []
    for index, month in enumerate(months):
        joined = scaled(round((52 + 1.4 * index) * rng.uniform(0.88, 1.12)), scale)
        for customer in [c for c in customers if c.active]:
            churn = PLAN_CHURN[customer.plan]
            draw = rng.random()
            before = customer.mrr
            if draw < churn:
                customer.active = False
                rows.append((month, customer, 0, 0, 1, "Churned", -before))
                continue
            if draw < churn + EXPANSION:
                customer.mrr = round(before * rng.uniform(1.1, 1.45))
                movement = "Expansion"
            elif draw < churn + EXPANSION + CONTRACTION:
                customer.mrr = max(PLAN_PRICES[customer.plan][0], round(before * rng.uniform(0.65, 0.9)))
                movement = "Contraction" if customer.mrr < before else "Retained"
            else:
                movement = "Retained"
            rows.append((month, customer, customer.mrr, 1, 0, movement, customer.mrr - before))
        for _ in range(joined):
            customer = new_customer(month)
            customers.append(customer)
            rows.append((month, customer, customer.mrr, 1, 0, "New", customer.mrr))

    # Customer ids in signup order, so the oldest customers have the lowest numbers.
    for number, customer in enumerate(sorted(customers, key=lambda c: (c.signup, c.plan, c.mrr)), start=10_001):
        customer.number = number
    table = Table(SAAS_COLUMNS)
    for month, customer, mrr, active, churned, movement, change in rows:
        table.rows.append(
            (month, f"C-{customer.number}", customer.plan, customer.country, mrr, active, churned, movement, change,
             customer.signup, months_between(customer.signup, month))
        )  # fmt: skip
    table.rows.sort(key=lambda r: (r[0], r[1]))
    return table


# --- 3.37.3 Online store ----------------------------------------------------------------------------------------

ORDER_COLUMNS = (
    "order_id", "order_date", "order_month", "state", "traffic_source", "product", "category", "payment_method",
    "customer_type", "revenue", "quantity", "returned",
)  # fmt: skip

# (product, category, price in rupees, how often it sells)
PRODUCTS: tuple[tuple[str, str, int, float], ...] = (
    ("Saffron glow serum", "Skincare", 899, 1.3),
    ("Neem clarifying face wash", "Skincare", 349, 1.6),
    ("Aloe night gel", "Skincare", 549, 1.0),
    ("Sandalwood day cream", "Skincare", 699, 1.1),
    ("Bhringraj hair oil", "Haircare", 449, 1.5),
    ("Hibiscus shampoo", "Haircare", 399, 1.3),
    ("Amla conditioner", "Haircare", 429, 0.9),
    ("Coconut body butter", "Bath & body", 599, 1.0),
    ("Ubtan body wash", "Bath & body", 379, 1.1),
    ("Monsoon eau de parfum", "Fragrance", 1_499, 0.6),
    ("Jasmine roll-on", "Fragrance", 699, 0.7),
    ("Festive gift box", "Gift sets", 2_499, 0.3),
    ("Travel kit", "Gift sets", 999, 0.4),
    ("Bridal care set", "Gift sets", 3_499, 0.22),
)
STATES = Picker(
    [
        ("Maharashtra", 0.17), ("Karnataka", 0.12), ("Delhi", 0.1), ("Tamil Nadu", 0.09), ("Uttar Pradesh", 0.08),
        ("Telangana", 0.07), ("Gujarat", 0.07), ("West Bengal", 0.06), ("Kerala", 0.05), ("Rajasthan", 0.04),
        ("Haryana", 0.04), ("Punjab", 0.03), ("Madhya Pradesh", 0.03), ("Andhra Pradesh", 0.025),
        ("Odisha", 0.015), ("Bihar", 0.015), ("Assam", 0.01),
    ]
)  # fmt: skip
TRAFFIC = Picker(
    [
        ("Google search", 0.22), ("Instagram", 0.2), ("Google Ads", 0.16), ("Direct", 0.13), ("Marketplace", 0.12),
        ("Email & WhatsApp", 0.1), ("Influencers", 0.07),
    ]
)  # fmt: skip
PAYMENTS = Picker([("UPI", 0.5), ("Cash on delivery", 0.18), ("Card", 0.16), ("Wallet", 0.09), ("Net banking", 0.07)])
# Orders by calendar month: the festive season (October and November) is the peak.
STORE_SEASON = {1: 0.85, 2: 0.9, 3: 1.0, 4: 0.9, 5: 0.9, 6: 0.85, 7: 0.9, 8: 1.05, 9: 1.0, 10: 1.5, 11: 1.65, 12: 1.1}
FESTIVE = (10, 11)
WEDDING_SEASON = (11, 12, 1, 2)


def online_store(end_month: date, scale: float = 1.0) -> Table:
    """About 12,800 orders of an Indian beauty and personal care brand over 24 months, in rupees."""
    rng = random.Random(SEED + 3)  # noqa: S311 - made-up sample data, not security
    months = month_starts(end_month)
    per_month = spread(rng, scaled(12_800, scale), [(1 + 0.04 * i) * STORE_SEASON[m.month] for i, m in
                                                    enumerate(months)])  # fmt: skip
    table = Table(ORDER_COLUMNS)
    number = 100_001
    for index, (month, count) in enumerate(zip(months, per_month, strict=True)):
        weights = []
        for name, _, _, weight in PRODUCTS:
            if name == "Festive gift box" and month.month in FESTIVE:
                weight *= 5
            if name == "Bridal care set" and month.month in WEDDING_SEASON:
                weight *= 1.6
            weights.append(weight)
        product_pick = Picker(list(zip(PRODUCTS, weights, strict=True)))
        returning_share = 0.3 + 0.25 * index / (len(months) - 1)  # returning customers grow over time
        orders = []
        for _ in range(count):
            name, category, price, _ = product_pick(rng)
            quantity = 1 if category == "Gift sets" else rng.choices((1, 2, 3), (0.75, 0.2, 0.05))[0]
            discount = rng.choices((0.0, 0.1, 0.2), (0.45, 0.35, 0.2) if month.month in FESTIVE else (0.65, 0.3, 0.05))
            payment = PAYMENTS(rng)
            return_chance = 0.1 if payment == "Cash on delivery" else 0.08 if category == "Fragrance" else 0.045
            orders.append(
                (random_day(rng, month), STATES(rng), TRAFFIC(rng), name, category, payment,
                 "Returning" if rng.random() < returning_share else "New",
                 round(price * quantity * (1 - discount[0])), quantity, 1 if rng.random() < return_chance else 0)
            )  # fmt: skip
        orders.sort(key=lambda o: o[0])
        for day, state, traffic, name, category, payment, customer_type, revenue, quantity, returned in orders:
            table.rows.append(
                (f"OS-{number}", day, month, state, traffic, name, category, payment, customer_type, revenue,
                 quantity, returned)
            )  # fmt: skip
            number += 1
    return table


# --- 3.37.4 Budget vs actual ------------------------------------------------------------------------------------

BUDGET_COLUMNS = ("month_start", "month", "quarter", "department", "category", "budget", "actual", "variance")

# Monthly budget in US dollars at the start of the window, per department and category (27 pairs; every
# department has Payroll and Software). About 150 people, most of them in Engineering and Sales.
BUDGETS: dict[str, dict[str, int]] = {
    "Engineering": {"Payroll": 540_000, "Software": 38_000, "Cloud hosting": 62_000, "Contractors": 45_000,
                    "Equipment": 15_000},
    "Sales": {"Payroll": 225_000, "Software": 14_000, "Travel": 28_000, "Events": 22_000, "Training": 6_000},
    "Marketing": {"Payroll": 105_000, "Software": 12_000, "Advertising": 85_000, "Events": 30_000,
                  "Contractors": 18_000},
    "Customer success": {"Payroll": 110_000, "Software": 8_000, "Training": 5_000, "Travel": 9_000},
    "Operations": {"Payroll": 60_000, "Software": 6_000, "Office rent": 48_000, "Utilities": 7_000},
    "Finance & admin": {"Payroll": 85_000, "Software": 7_000, "Legal & accounting": 16_000, "Recruiting": 14_000},
}  # fmt: skip
OVERSPENDERS = ("Marketing", "Engineering")  # 2 to 8% over budget; the others come in under
SPIKY = ("Events", "Travel", "Advertising", "Contractors", "Recruiting", "Equipment")
EVENT_MONTHS = (3, 9, 10)


def budget_vs_actual(end_month: date, scale: float = 1.0) -> Table:
    """648 rows: 27 department-category pairs over 24 months, budget and actual in US dollars."""
    del scale  # a fixed grid
    rng = random.Random(SEED + 4)  # noqa: S311 - made-up sample data, not security
    months = month_starts(end_month)
    table = Table(BUDGET_COLUMNS)
    for index, month in enumerate(months):
        years = sum(1 for m in months[1 : index + 1] if m.month == 1)  # budgets step up each January
        for department, categories in BUDGETS.items():
            for category, base in categories.items():
                budget = base * (1.08**years)
                if category == "Payroll":
                    budget *= 1 + 0.01 * (index // 3)  # hiring, quarter by quarter
                if category == "Events":
                    budget *= 1.8 if month.month in EVENT_MONTHS else 0.75
                budget = round(budget / 100) * 100
                noise = rng.uniform(-0.06, 0.06) if category in SPIKY else rng.uniform(-0.015, 0.015)
                bias = rng.uniform(0.02, 0.08) if department in OVERSPENDERS else rng.uniform(-0.06, -0.005)
                actual = round(budget * (1 + bias + noise))
                table.rows.append(
                    (month, month, quarter_label(month), department, category, budget, actual, actual - budget)
                )
    return table


# --- 3.37.5 Marketing campaigns ---------------------------------------------------------------------------------

CAMPAIGN_COLUMNS = (
    "week_start", "month", "channel", "campaign", "spend", "impressions", "clicks", "leads", "customers", "revenue",
)  # fmt: skip


@dataclass(frozen=True)
class _Channel:
    spend: tuple[float, float]  # weekly spend range per campaign, US dollars
    cost_per_click: float
    click_rate: float  # clicks per impression
    lead_rate: float  # leads per click
    customer_rate: float  # customers per lead
    first_year_revenue: float  # per customer


CHANNELS: dict[str, _Channel] = {
    "Google Ads": _Channel((2_600, 4_200), 2.8, 0.045, 0.065, 0.08, 5_500),
    "Meta Ads": _Channel((1_600, 2_800), 1.1, 0.012, 0.03, 0.04, 3_200),
    "LinkedIn Ads": _Channel((2_400, 3_800), 7.5, 0.006, 0.06, 0.12, 17_000),
    "Email": _Channel((120, 260), 0.25, 0.035, 0.06, 0.05, 4_200),
    "Webinars": _Channel((700, 1_400), 4.0, 0.02, 0.25, 0.1, 8_800),
    "Content & SEO": _Channel((350, 800), 0.25, 0.03, 0.02, 0.05, 4_800),
}


def _always(week: int, start: date) -> bool:
    return True


# (campaign, channel, which weeks it runs: week number 0 to 103 and the week's start)
CAMPAIGNS: tuple[tuple[str, str, Callable[[int, date], bool]], ...] = (
    ("Brand search", "Google Ads", _always),
    ("Competitor search", "Google Ads", lambda week, start: not 40 <= week < 48),
    ("Spring retargeting", "Meta Ads", lambda week, start: start.month in (2, 3, 4, 5)),
    ("Lookalike trial push", "Meta Ads", lambda week, start: week >= 30),
    ("CFO sponsored posts", "LinkedIn Ads", lambda week, start: not 60 <= week < 66),
    ("Ops leaders sponsored posts", "LinkedIn Ads", lambda week, start: week >= 20),
    ("Monthly product digest", "Email", _always),
    ("Onboarding nurture", "Email", _always),
    ("Quarterly roadmap webinar", "Webinars", lambda week, start: start.month in (1, 4, 7, 10)),
    ("Data team office hours", "Webinars", lambda week, start: week >= 10),
    ("Comparison pages", "Content & SEO", _always),
    ("Templates library", "Content & SEO", lambda week, start: week >= 15),
    ("How-to guides", "Content & SEO", _always),
)


def week_starts(end_month: date, count: int = WEEKS) -> list[date]:
    """`count` Mondays, oldest first; the last week ends on or before the last day of `end_month`."""
    last_day = month_end(end_month)
    last_sunday = last_day - timedelta(days=(last_day.weekday() + 1) % 7)
    last_monday = last_sunday - timedelta(days=6)
    return [last_monday - timedelta(weeks=count - 1 - i) for i in range(count)]


def marketing_campaigns(end_month: date, scale: float = 1.0) -> Table:
    """13 campaigns on 6 channels, week by week for 104 weeks; campaigns start and stop."""
    del scale  # a fixed grid
    rng = random.Random(SEED + 5)  # noqa: S311 - made-up sample data, not security
    table = Table(CAMPAIGN_COLUMNS)
    for week, start in enumerate(week_starts(end_month)):
        growth = 1 + 0.004 * week
        for campaign, channel, runs in CAMPAIGNS:
            if not runs(week, start):
                continue
            c = CHANNELS[channel]
            spend = round(rng.uniform(*c.spend) * growth, 2)
            clicks = max(1, round(spend / c.cost_per_click * rng.uniform(0.8, 1.2)))
            impressions = round(clicks / c.click_rate * rng.uniform(0.85, 1.15))
            leads = max(0, round(clicks * c.lead_rate * rng.uniform(0.7, 1.3)))
            customers = max(0, round(leads * c.customer_rate * rng.uniform(0.5, 1.5)))
            revenue = round(customers * c.first_year_revenue * rng.uniform(0.7, 1.3), 2)
            table.rows.append(
                (start, start.replace(day=1), channel, campaign, spend, impressions, clicks, leads, customers, revenue)
            )
    return table


# --- 3.37.6 Customer support ------------------------------------------------------------------------------------

TICKET_COLUMNS = (
    "ticket_id", "created_date", "created_month", "channel", "priority", "category", "agent", "team",
    "first_response_minutes", "resolution_hours", "met_sla", "csat",
)  # fmt: skip

TEAMS: dict[str, tuple[str, ...]] = {
    "Frontline": ("Ananya Rao", "Rohan Das", "Mia Turner", "Karan Shah"),
    "Specialists": ("Fatima Ali", "Leo Martin", "Sneha Pillai", "Victor Hale"),
}
# How fast each agent replies (below 1 is faster) and how happy their customers are (added to the score).
AGENT_PACE = {
    "Ananya Rao": (0.85, 0.15), "Rohan Das": (1.1, -0.1), "Mia Turner": (0.95, 0.05), "Karan Shah": (1.2, -0.2),
    "Fatima Ali": (0.9, 0.2), "Leo Martin": (1.05, 0.0), "Sneha Pillai": (0.8, 0.1), "Victor Hale": (1.15, -0.15),
}  # fmt: skip
PRIORITIES = Picker([("Urgent", 0.07), ("High", 0.2), ("Normal", 0.5), ("Low", 0.23)])
TARGET_MINUTES = {"Urgent": 30, "High": 60, "Normal": 120, "Low": 240}
PRIORITY_PACE = {"Urgent": 0.5, "High": 0.7, "Normal": 1.0, "Low": 1.4}
TICKET_CATEGORIES = Picker(
    [("Billing", 0.18), ("Bug report", 0.2), ("How-to", 0.25), ("Account access", 0.15), ("Integrations", 0.12),
     ("Feature request", 0.1)]
)  # fmt: skip
FIRST_REPLY_MEDIAN = {"Chat": 4.0, "WhatsApp": 9.0, "Phone": 2.0, "Email": 95.0}  # minutes
# Chats, messages and calls that come in after hours wait for the next shift (email is slow anyway).
AFTER_HOURS = {"Chat": 0.06, "WhatsApp": 0.09, "Phone": 0.04, "Email": 0.0}
RESOLUTION_MEDIAN = {
    "Billing": 5.0, "Bug report": 30.0, "How-to": 2.5, "Account access": 3.0, "Integrations": 20.0,
    "Feature request": 48.0,
}  # fmt: skip


def customer_support(end_month: date, scale: float = 1.0) -> Table:
    """About 14,000 tickets over 24 months; WhatsApp grows and email shrinks; 8 agents in 2 teams."""
    rng = random.Random(SEED + 6)  # noqa: S311 - made-up sample data, not security
    months = month_starts(end_month)
    per_month = spread(rng, scaled(14_000, scale), [(1 + 0.025 * i) * (1.1 if m.month in (1, 4, 7, 10) else 1.0)
                                                    for i, m in enumerate(months)])  # fmt: skip
    table = Table(TICKET_COLUMNS)
    number = 100_001
    for index, (month, count) in enumerate(zip(months, per_month, strict=True)):
        share = index / (len(months) - 1)
        channels = Picker(
            [("WhatsApp", 0.18 + 0.2 * share), ("Chat", 0.3), ("Phone", 0.17), ("Email", 0.35 - 0.2 * share)]
        )
        tickets = []
        for _ in range(count):
            created = random_day(rng, month)
            channel = channels(rng)
            priority = PRIORITIES(rng)
            category = TICKET_CATEGORIES(rng)
            hard = priority in ("Urgent", "High") or category in ("Bug report", "Integrations")
            team = ("Specialists" if rng.random() < 0.75 else "Frontline") if hard else (
                "Frontline" if rng.random() < 0.85 else "Specialists")  # fmt: skip
            agent = rng.choice(TEAMS[team])
            pace, mood = AGENT_PACE[agent]
            minutes = lognormal(rng, FIRST_REPLY_MEDIAN[channel] * PRIORITY_PACE[priority] * pace, 0.9)
            if rng.random() < AFTER_HOURS[channel]:
                minutes += rng.uniform(45, 720)
            first_reply = max(1, round(minutes))
            met = 1 if first_reply <= TARGET_MINUTES[priority] else 0
            hours = round(max(0.2, lognormal(rng, RESOLUTION_MEDIAN[category], 0.8)), 1)
            csat = None
            if rng.random() < 0.4:  # most customers never answer the survey
                score = 4.45 + mood - (0.9 if not met else 0) - (0.35 if hours > 48 else 0)
                csat = int(clamp(round(rng.gauss(score, 0.75)), 1, 5))
            tickets.append((created, channel, priority, category, agent, team, first_reply, hours, met, csat))
        tickets.sort(key=lambda t: t[0])
        for created, channel, priority, category, agent, team, first_reply, hours, met, csat in tickets:
            table.rows.append(
                (f"T-{number}", created, month, channel, priority, category, agent, team, first_reply, hours, met,
                 csat)
            )  # fmt: skip
            number += 1
    return table


# --- 3.37.7 Inventory and stock ---------------------------------------------------------------------------------

STOCK_COLUMNS = (
    "month", "product", "category", "warehouse", "supplier", "opening_units", "received_units", "sold_units",
    "returned_units", "written_off_units", "closing_units", "on_order_units", "reorder_level", "lead_time_days",
    "unit_cost", "unit_price", "stock_value", "sales_value", "lost_sales_value", "below_reorder", "days_of_cover",
)  # fmt: skip


@dataclass(frozen=True)
class _Item:
    product: str
    category: str
    supplier: str
    unit_cost: int  # rupees
    unit_price: int
    lead_time_days: int
    demand: int  # units a month in an average warehouse
    hold: float = 1.5  # months of sales it keeps in stock after the month's sales: low runs out, high ties up cash


ITEMS: tuple[_Item, ...] = (
    _Item("Tri-ply kadai 24 cm", "Cookware", "Ashvi Metalcraft", 1_450, 2_299, 21, 120),
    _Item("Cast iron tawa 28 cm", "Cookware", "Ashvi Metalcraft", 680, 1_199, 21, 160),
    _Item("Non-stick fry pan 26 cm", "Cookware", "Ashvi Metalcraft", 720, 1_299, 18, 190),
    _Item("Pressure cooker 5 L", "Cookware", "Ashvi Metalcraft", 1_350, 2_199, 25, 140),
    _Item("Stainless steel stockpot 8 L", "Cookware", "Ashvi Metalcraft", 1_100, 1_799, 25, 70, 2.6),
    _Item("Glass lunch box set", "Storage", "Lumen Glassworks", 520, 899, 14, 220),
    _Item("Airtight jar set of 6", "Storage", "Ketaki Polymers", 380, 699, 12, 260),
    _Item("Steel masala box", "Storage", "Ashvi Metalcraft", 410, 749, 21, 180),
    _Item("Stackable fridge bins", "Storage", "Ketaki Polymers", 290, 549, 12, 200),
    _Item("Insulated bottle 1 L", "Storage", "Ketaki Polymers", 450, 849, 30, 240, 0.7),
    _Item("Stoneware dinner plates", "Tableware", "Rangoli Ceramics", 980, 1_699, 35, 110, 2.9),
    _Item("Glass tumbler set", "Tableware", "Lumen Glassworks", 340, 649, 14, 210),
    _Item("Porcelain mug set", "Tableware", "Rangoli Ceramics", 420, 799, 35, 170, 2.4),
    _Item("Steel thali set", "Tableware", "Ashvi Metalcraft", 760, 1_299, 21, 90),
    _Item("Melamine serving bowls", "Tableware", "Ketaki Polymers", 260, 499, 12, 150),
    _Item("Hand blender 400 W", "Appliances", "Pranay Appliances", 1_150, 1_899, 28, 130),
    _Item("Mixer grinder 750 W", "Appliances", "Pranay Appliances", 2_600, 3_999, 40, 95, 0.8),
    _Item("Electric kettle 1.5 L", "Appliances", "Pranay Appliances", 780, 1_299, 28, 210),
    _Item("Air fryer 4 L", "Appliances", "Pranay Appliances", 3_400, 5_499, 45, 85, 0.6),
    _Item("Induction cooktop 2000 W", "Appliances", "Pranay Appliances", 1_900, 2_999, 40, 75),
    _Item("Microfibre mop", "Cleaning", "Tidyhome Supplies", 310, 599, 10, 280),
    _Item("Spin mop with bucket", "Cleaning", "Tidyhome Supplies", 880, 1_499, 14, 160),
    _Item("Dish drying rack", "Cleaning", "Tidyhome Supplies", 540, 949, 14, 120),
    _Item("Scrub pad pack of 12", "Cleaning", "Tidyhome Supplies", 95, 199, 7, 420, 0.8),
    _Item("Kitchen towel roll set", "Cleaning", "Tidyhome Supplies", 150, 299, 7, 380),
)
WAREHOUSES = {"Mumbai": 1.15, "Bengaluru": 0.9, "Delhi": 1.0}
# Diwali (October and November) lifts cookware, tableware and appliances; homes are cleaned before it.
STOCK_SEASON: dict[str, dict[int, float]] = {
    "Cookware": {10: 1.5, 11: 1.4},
    "Tableware": {10: 1.5, 11: 1.45},
    "Appliances": {10: 1.45, 11: 1.35},
    "Cleaning": {9: 1.15, 10: 1.3},
    "Storage": {},
}
FORECAST_SEASON = 0.7  # the buyers plan for 70% of the festival lift, so a busy October can empty shelves
LATE = {"Pranay Appliances": 0.15, "Lumen Glassworks": 0.06}  # chance a delivery slips by a month
SURGE = 0.05  # chance a product's month brings far more orders than usual


def _planned(item: _Item, size: float, first: date, index: int) -> float:
    """The sales a buyer plans for in month `index` of the window (it may lie past the last month)."""
    lift = STOCK_SEASON[item.category].get(add_months(first, index).month, 1.0)
    return item.demand * size * (1 + 0.01 * index) * (1 + (lift - 1) * FORECAST_SEASON)


def inventory_and_stock(end_month: date, scale: float = 1.0) -> Table:
    """1,800 rows: 25 products in 3 warehouses over 24 months.

    Each month-end the buyer orders enough to cover the sales expected until the order arrives (the supplier's
    lead time, in whole months) plus the product's `hold` months after that. Most products sit near 45 days
    of cover; a few are kept lean (and run out when a delivery is late or the festival beats the forecast)
    and a few are overstocked. Sales that find an empty shelf are lost, valued at the selling price. The
    reorder level is half a month of sales plus half the lead time's, so "below reorder level" flags the
    products whose stock on hand dropped under it.
    """
    del scale  # a fixed grid
    rng = random.Random(SEED + 7)  # noqa: S311 - made-up sample data, not security
    months = month_starts(end_month)
    first = months[0]
    table = Table(STOCK_COLUMNS)
    for item in ITEMS:
        season = STOCK_SEASON[item.category]
        lead_months = max(1, math.ceil(item.lead_time_days / 30))
        for warehouse, size in WAREHOUSES.items():
            hold = item.hold * rng.uniform(0.85, 1.15)  # each warehouse's buyer is a little different
            # Orders placed before the first month: the next months' sales are already on their way.
            arriving: dict[int, int] = {i: round(_planned(item, size, first, i)) for i in range(lead_months)}
            closing = round(_planned(item, size, first, 0) * hold)
            for index, month in enumerate(months):
                opening = closing
                # Now and then a product takes off (a bulk order, a viral video): lean stock runs out then.
                surge = rng.uniform(1.6, 2.6) if rng.random() < SURGE else 1.0
                demand = round(item.demand * size * (1 + 0.01 * index) * season.get(month.month, 1.0)
                               * rng.uniform(0.85, 1.15) * surge)  # fmt: skip
                received = arriving.pop(index, 0)
                available = opening + received
                sold = min(demand, available)
                returned = round(sold * rng.uniform(0.01, 0.03))
                written_off = round(opening * rng.uniform(0.0, 0.008))
                closing = max(0, available - sold + returned - written_off)
                written_off = available - sold + returned - closing  # keeps the stock movement adding up
                # Order up to the planned sales until it arrives plus `hold` months; some deliveries run late.
                due = index + lead_months
                target = sum(_planned(item, size, first, i) for i in range(index + 1, due + 1))
                target += hold * _planned(item, size, first, due)
                quantity = round(target - closing - sum(arriving.values()))
                if quantity > 0:
                    lands = due + (1 if rng.random() < LATE.get(item.supplier, 0.0) else 0)
                    arriving[lands] = arriving.get(lands, 0) + quantity
                on_order = sum(arriving.values())
                reorder_level = round(_planned(item, size, first, index) * (0.5 + item.lead_time_days / 60))
                cover = round(closing / sold * 30, 1) if sold else None
                table.rows.append(
                    (month, item.product, item.category, warehouse, item.supplier, opening, received, sold, returned,
                     written_off, closing, on_order, reorder_level, item.lead_time_days, item.unit_cost,
                     item.unit_price, closing * item.unit_cost, sold * item.unit_price,
                     (demand - sold) * item.unit_price, 1 if closing < reorder_level else 0, cover)
                )  # fmt: skip
    table.rows.sort(key=lambda r: (r[0], r[2], r[1], r[3]))
    return table
