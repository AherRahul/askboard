"""Quillstack demo data: a B2B invoicing, GST billing and payment-reminder software company, 2025-01-01 to 2026-12-25.

Quillstack sells to small and mid-sized businesses in India and South-East Asia from its Pune head office. Its own
plans are Starter, Growth, Scale and Enterprise. One seeded generator makes the same company on every run. It writes
Parquet for the database tables, JSON lines for MongoDB and the finished upload files, all under OUT:

  billing/  -> PostgreSQL quillstack_billing  (plans, customer_success_managers, accounts, subscriptions,
                                               mrr_monthly, mrr_movements, invoices, payments, account_health)
  crm/      -> MySQL quillstack_crm           (territories, sales_reps, leads, opportunities, activities, quotas)
  product/  -> MongoDB quillstack_product     (usage_monthly, usage_daily, feature_events) as JSON lines
  files/    -> support_tickets.csv, fy27_plan.xlsx (three sheets), nps_responses.json,
               marketing_attribution.sqlite

The stories built in, so the charts have something to say:
  - Auto-reminders 2.0 launches on 2026-02-10: accounts that turn it on send far more reminders and churn less.
  - South-East Asia opens on 2025-06-01 and grows fast.
  - Starter churns a lot and slowly shrinks; Scale wins through seat growth and upgrades from Growth.
  - A billing outage on 2026-08-19 fails card and UPI charges for two days, floods support and pulls CSAT down.
  - Deals rush in every March before the Indian financial year closes; Diwali weeks are quiet in the pipeline.
  - List prices rise on 2026-04-01: revenue per account steps up, with a small churn bump in April and May.

Usage: python generate.py [OUT]   (default /tmp/quillstack)
"""

from __future__ import annotations

import json
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/quillstack")
START = date(2025, 1, 1)
END = date(2026, 12, 25)
SEA_OPEN = date(2025, 6, 1)
REMINDERS_V2 = date(2026, 2, 10)
PRICE_RISE = date(2026, 4, 1)
OUTAGE = date(2026, 8, 19)
DIWALI_WEEKS = [(date(2025, 10, 17), date(2025, 10, 26)), (date(2026, 11, 5), date(2026, 11, 14))]
DIWALI_MONTHS = {(2025, 10), (2026, 11)}
rng = np.random.default_rng(202643)


def month_list(first: date, last: date) -> list[date]:
    out, d = [], date(first.year, first.month, 1)
    while d <= last:
        out.append(d)
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return out


MONTHS = month_list(START, END)  # 2025-01 .. 2026-12
BASELINE = date(2024, 12, 1)


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def month_end(m: date) -> date:
    return add_months(m, 1) - timedelta(days=1)


def pick(seq, p=None):
    return seq[int(rng.choice(len(seq), p=p))]


def norm(w):
    w = np.asarray(w, dtype=float)
    return w / w.sum()


def day_in(m: date, earliest: date | None = None) -> date:
    """A random day in month m, not before `earliest` and not after END."""
    lo = max(m, earliest) if earliest else m
    hi = min(month_end(m), END)
    if lo > hi:
        return hi
    return lo + timedelta(days=int(rng.integers(0, (hi - lo).days + 1)))


def work_time(d: date) -> datetime:
    """A time in office hours (IST, stored as local time) on day d."""
    minutes = int(rng.normal(14.5 * 60, 2.2 * 60))
    minutes = min(max(minutes, 9 * 60 + 15), 19 * 60 + 40)
    return datetime(d.year, d.month, d.day, minutes // 60, minutes % 60, int(rng.integers(0, 60)))


def mdate(dt) -> dict:
    """MongoDB extended JSON for a date or datetime, as UTC."""
    if isinstance(dt, date) and not isinstance(dt, datetime):
        dt = datetime(dt.year, dt.month, dt.day)
    return {"$date": dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")}


def phone() -> str:
    """A number in the fictional +91 90000 0xxxx range."""
    return f"+91 90000 0{int(rng.integers(0, 10000)):04d}"


# ── Geography ──────────────────────────────────────────────────────────────────────────────────────────────────────
TERRITORIES = [
    (1, "India North", "India", "Amandeep Arora", date(2019, 4, 1)),
    (2, "India South", "India", "Shalini Venkatesh", date(2019, 4, 1)),
    (3, "India West", "India", "Rohan Deshmukh", date(2018, 6, 1)),
    (4, "SEA", "South-East Asia", "Farhan Merchant", SEA_OPEN),
]
# city, country, territory, latitude, longitude, weight
CITIES = [
    ("Delhi", "India", "India North", 28.61, 77.21, 10),
    ("Gurugram", "India", "India North", 28.46, 77.03, 5),
    ("Noida", "India", "India North", 28.54, 77.39, 4),
    ("Jaipur", "India", "India North", 26.91, 75.79, 4),
    ("Lucknow", "India", "India North", 26.85, 80.95, 3),
    ("Chandigarh", "India", "India North", 30.73, 76.78, 3),
    ("Ludhiana", "India", "India North", 30.90, 75.86, 2),
    ("Bengaluru", "India", "India South", 12.97, 77.59, 10),
    ("Chennai", "India", "India South", 13.08, 80.27, 7),
    ("Hyderabad", "India", "India South", 17.39, 78.49, 7),
    ("Kochi", "India", "India South", 9.93, 76.27, 3),
    ("Coimbatore", "India", "India South", 11.02, 76.96, 3),
    ("Mysuru", "India", "India South", 12.30, 76.64, 1),
    ("Pune", "India", "India West", 18.52, 73.86, 9),
    ("Mumbai", "India", "India West", 19.08, 72.88, 10),
    ("Ahmedabad", "India", "India West", 23.02, 72.57, 6),
    ("Surat", "India", "India West", 21.17, 72.83, 4),
    ("Nagpur", "India", "India West", 21.15, 79.09, 2),
    ("Indore", "India", "India West", 22.72, 75.86, 3),
    ("Goa", "India", "India West", 15.50, 73.83, 1),
    ("Singapore", "Singapore", "SEA", 1.35, 103.82, 8),
    ("Kuala Lumpur", "Malaysia", "SEA", 3.14, 101.69, 6),
    ("Penang", "Malaysia", "SEA", 5.41, 100.33, 1),
    ("Jakarta", "Indonesia", "SEA", -6.21, 106.85, 5),
    ("Manila", "Philippines", "SEA", 14.60, 120.98, 4),
    ("Ho Chi Minh City", "Vietnam", "SEA", 10.82, 106.63, 3),
    ("Bangkok", "Thailand", "SEA", 13.76, 100.50, 3),
]
CITY = {c[0]: c for c in CITIES}
CURRENCY = {
    "India": ("INR", 84.6, 0.18),
    "Singapore": ("SGD", 1.34, 0.09),
    "Malaysia": ("MYR", 4.42, 0.08),
    "Indonesia": ("IDR", 16050.0, 0.11),
    "Philippines": ("PHP", 57.4, 0.12),
    "Vietnam": ("VND", 25300.0, 0.10),
    "Thailand": ("THB", 34.6, 0.07),
}


def city_in(territory: str) -> tuple:
    rows = [c for c in CITIES if c[2] == territory]
    return pick(rows, p=norm([c[5] for c in rows]))


# ── People: Quillstack's own team (the names match the Askboard accounts in README.md) ─────────────────────────────
# Sales reps in the CRM: (name, role, territory, hired, left). Managers head a territory.
REPS = [
    ("Amandeep Arora", "Sales Manager", "India North", date(2020, 7, 1), None),
    ("Shalini Venkatesh", "Sales Manager", "India South", date(2020, 2, 3), None),
    ("Rohan Deshmukh", "Sales Manager", "India West", date(2019, 8, 12), None),
    ("Farhan Merchant", "Sales Manager", "SEA", date(2025, 4, 7), None),
    ("Gautam Bhatt", "Account Executive", "India North", date(2022, 1, 10), None),
    ("Simran Kohli", "Account Executive", "India North", date(2023, 6, 5), None),
    ("Yogesh Rawat", "Account Executive", "India North", date(2024, 9, 2), None),
    ("Priyanka Hegde", "Account Executive", "India South", date(2021, 11, 15), None),
    ("Arvind Ramaswamy", "Account Executive", "India South", date(2022, 8, 1), None),
    ("Keerthana Murali", "Account Executive", "India South", date(2024, 2, 19), None),
    ("Kunal Saxena", "Account Executive", "India West", date(2021, 3, 8), None),
    ("Snehal Patwardhan", "Account Executive", "India West", date(2022, 10, 3), None),
    ("Tejas Mody", "Account Executive", "India West", date(2024, 5, 13), None),
    ("Nikhil Fernandes", "Account Executive", "SEA", date(2025, 5, 19), None),
    ("Aparna Nair", "Account Executive", "SEA", date(2025, 9, 1), None),
    ("Bhavya Jain", "Sales Development Rep", "India North", date(2024, 1, 8), None),
    ("Omkar Salvi", "Sales Development Rep", "India West", date(2023, 7, 17), None),
    ("Varun Thakkar", "Sales Development Rep", "India West", date(2024, 6, 3), date(2026, 11, 13)),
    ("Ruchika Goel", "Sales Development Rep", "India South", date(2024, 3, 11), None),
    ("Imran Sheikh", "Sales Development Rep", "SEA", date(2025, 6, 2), None),
    ("Pallavi Rane", "Sales Development Rep", "India South", date(2025, 2, 10), None),
]
# Customer success managers: (name, territory they cover, plans they own). Starter accounts sit with a pooled team.
CSMS = [
    ("Tanuja Rao", "India West", ("Scale", "Enterprise")),
    ("Ameya Joglekar", "India West", ("Growth",)),
    ("Mohit Chhabra", "India North", ("Growth", "Scale", "Enterprise")),
    ("Lavanya Krishnamurthy", "India South", ("Growth", "Scale", "Enterprise")),
    ("Rhea D'Costa", "SEA", ("Growth", "Scale", "Enterprise")),
    ("Scaled CS pool", None, ("Starter",)),
]
SUPPORT_AGENTS = [
    "Jaya Menon",
    "Karthik Subramanian",
    "Nisha Thomas",
    "Sameer Kulkarni",
    "Ayesha Patel",
    "Ravi Teja",
    "Megha Sood",
    "Joel Dsouza",
    "Fatima Begum",
    "Ankit Tiwari",
]


def email_of(name: str) -> str:
    if name == "Scaled CS pool":
        return "cs-pool@quillstack.example"
    return name.lower().replace("'", "").replace(" ", ".") + "@quillstack.example"


def csm_for(territory: str, plan: str) -> str:
    if plan == "Starter":
        return "Scaled CS pool"
    for name, terr, plans in CSMS:
        if terr == territory and plan in plans:
            return name
    return "Scaled CS pool"


def aes_in(territory: str, on: date) -> list[str]:
    return [r[0] for r in REPS if r[1] == "Account Executive" and r[2] == territory and r[3] <= on]


def sdrs_in(territory: str, on: date) -> list[str]:
    rows = [r[0] for r in REPS if r[1] == "Sales Development Rep" and r[2] == territory and r[3] <= on]
    rows = [n for n in rows if not (n == "Varun Thakkar" and on > date(2026, 11, 13))]
    return rows or [r[0] for r in REPS if r[1] == "Sales Development Rep" and r[3] <= on][:1]


MANAGER = {t[1]: t[3] for t in TERRITORIES}

# ── Customers' names ───────────────────────────────────────────────────────────────────────────────────────────────
INDUSTRIES = {
    "Retail and distribution": (16, ["Traders", "Distributors", "Agencies", "Mart", "Wholesale"]),
    "Manufacturing": (14, ["Industries", "Polymers", "Engineering Works", "Fabricators", "Textiles", "Packaging"]),
    "Professional services": (13, ["Consultants", "Associates", "Advisory", "and Co"]),
    "Healthcare and pharmacy": (9, ["Pharma", "Diagnostics", "Medicals", "Healthcare"]),
    "Education": (6, ["Academy", "Tutorials", "Learning Centre", "Skills Institute"]),
    "Logistics": (8, ["Logistics", "Movers", "Freight Carriers", "Cargo"]),
    "Hospitality and food": (8, ["Caterers", "Hospitality", "Foods", "Kitchens"]),
    "IT services": (12, ["Infotech", "Softech", "Digital", "Systems"]),
    "Construction and real estate": (7, ["Builders", "Infra", "Constructions", "Interiors"]),
    "Wholesale trade": (7, ["Enterprises", "Impex", "Trading Co"]),
}
IN_PREFIX = [
    "Shree",
    "Sai",
    "Om",
    "Laxmi",
    "Ganesh",
    "Kaveri",
    "Narmada",
    "Sahyadri",
    "Lotus",
    "Pinnacle",
    "Evergreen",
    "Sunrise",
    "Orchid",
    "Vedant",
    "Trident",
    "Banyan",
    "Peacock",
    "Indus",
    "Saffron",
    "Nilgiri",
    "Konark",
    "Deccan",
    "Malabar",
    "Coromandel",
    "Vindhya",
    "Aravali",
    "Ganga",
    "Yamuna",
    "Tapti",
    "Prakash",
    "Navkar",
    "Siddhi",
    "Mahavir",
    "Balaji",
    "Annapurna",
    "Kalpataru",
    "Swastik",
    "Unity",
    "Bright",
    "Urban",
    "Metro",
    "Prime",
    "Apex",
    "Zenith",
    "Crescent",
    "Silverline",
    "Blueoak",
    "Greenfield",
    "Akshar",
    "Shivam",
    "Gokul",
    "Riddhi",
    "Tulsi",
    "Mangal",
    "Vishwa",
    "Amrut",
    "Neelkanth",
    "Sarathi",
    "Sparsh",
    "Udaan",
]
SEA_PREFIX = [
    "Harbour",
    "Straits",
    "Kampung",
    "Nusantara",
    "Sinar",
    "Mekong",
    "Saigon",
    "Siam",
    "Bayan",
    "Petaling",
    "Garuda",
    "Mabuhay",
    "Bahagia",
    "Jaya",
    "Harmoni",
    "Pacific",
    "Lotus",
    "Orchid",
    "Teak",
    "Coral",
    "Monsoon",
    "Equator",
    "Bamboo",
    "Lagoon",
    "Pearl",
    "Jade",
    "Sentosa",
    "Batik",
    "Rattan",
    "Tidal",
]
SEA_FORM = {
    "Singapore": ("", " Pte Ltd"),
    "Malaysia": ("", " Sdn Bhd"),
    "Indonesia": ("PT ", ""),
    "Philippines": ("", " Inc"),
    "Vietnam": ("", " Co Ltd"),
    "Thailand": ("", " Co Ltd"),
}
IN_FIRST = [
    "Aakash",
    "Abhinav",
    "Ajay",
    "Akshay",
    "Alok",
    "Amol",
    "Anand",
    "Anuj",
    "Ashwin",
    "Bharat",
    "Chetan",
    "Deepak",
    "Dinesh",
    "Ganesh",
    "Girish",
    "Hemant",
    "Jatin",
    "Kiran",
    "Lalit",
    "Mahesh",
    "Manoj",
    "Mukesh",
    "Naresh",
    "Nitin",
    "Paresh",
    "Prasad",
    "Rajeev",
    "Rakesh",
    "Sachin",
    "Sandeep",
    "Sanjiv",
    "Satish",
    "Shailesh",
    "Sudhir",
    "Suhas",
    "Sunil",
    "Tushar",
    "Umesh",
    "Vinod",
    "Yatin",
    "Aarti",
    "Anjali",
    "Archana",
    "Asha",
    "Bhavana",
    "Chitra",
    "Deepali",
    "Gauri",
    "Hema",
    "Jyoti",
    "Kavita",
    "Madhuri",
    "Manisha",
    "Neeta",
    "Nikita",
    "Pallavi",
    "Prachi",
    "Rashmi",
    "Rupali",
    "Seema",
    "Shilpa",
    "Smita",
    "Sonal",
    "Sunita",
    "Swati",
    "Vaishali",
]
IN_LAST = [
    "Agarwal",
    "Bhosale",
    "Chaudhari",
    "Dalvi",
    "Desai",
    "Gadgil",
    "Ghatge",
    "Gupta",
    "Iyengar",
    "Jadhav",
    "Kamath",
    "Kapadia",
    "Khanna",
    "Kothari",
    "Lad",
    "Mahajan",
    "Mane",
    "Mehra",
    "Mistry",
    "Nadkarni",
    "Naik",
    "Oza",
    "Pande",
    "Parikh",
    "Phadke",
    "Raval",
    "Reddy",
    "Sabnis",
    "Sawant",
    "Shetty",
    "Shinde",
    "Soni",
    "Talwar",
    "Thakur",
    "Trivedi",
    "Vaidya",
    "Varma",
    "Wagle",
    "Zaveri",
    "Bajaj",
    "Chopra",
    "Dutta",
    "Ganguly",
    "Hegde",
    "Joshi",
    "Kale",
    "Menon",
    "Rao",
    "Shah",
]
SEA_NAMES = {
    # country: (first names, family names)
    "Singapore": (["Wei Ming", "Jia Hui", "Kelvin", "Rachel", "Marcus", "Shu Fen", "Daniel", "Priya"],
                  ["Tan", "Lim", "Ng", "Ong", "Goh", "Chua", "Pillai"]),
    "Malaysia": (["Nurul", "Ahmad", "Siti", "Faizal", "Mei Ling", "Hafiz", "Aishah", "Ravi"],
                 ["Ismail", "Abdullah", "Lee", "Wong", "Rahman", "Krishnan"]),
    "Indonesia": (["Budi", "Siti", "Agus", "Dewi", "Rizky", "Putri", "Andi", "Wulan"],
                  ["Santoso", "Wijaya", "Hidayat", "Saputra", "Kusuma", "Pratama"]),
    "Philippines": (["Maria", "Jose", "Angelica", "Mark", "Kristine", "Paolo", "Joy", "Ramon"],
                    ["Santos", "Reyes", "Cruz", "Bautista", "Garcia", "Mendoza"]),
    "Vietnam": (["Lan", "Minh", "Huong", "Tuan", "Thao", "Duc", "Linh", "Quang"],
                ["Nguyen", "Tran", "Le", "Pham", "Hoang", "Vu"]),
    "Thailand": (["Somchai", "Nattaya", "Anan", "Kanya", "Prasert", "Suda", "Wichai", "Ploy"],
                 ["Saetang", "Chaiyaporn", "Srisuk", "Wongsa", "Boonmee", "Thongdee"]),
}  # fmt: skip
USED_NAMES: set[str] = set()


def business_name(country: str, industry: str, city: str) -> str:
    word = pick(INDUSTRIES[industry][1])
    for _ in range(30):
        if country == "India":
            form = pick(["", " Pvt Ltd", " Pvt Ltd", " LLP"])
            name = f"{pick(IN_PREFIX)} {word}{form}"
        else:
            pre, post = SEA_FORM[country]
            name = f"{pre}{pick(SEA_PREFIX)} {word}{post}"
        if name not in USED_NAMES:
            break
    else:
        name = f"{name.split(' Pvt')[0]} {city}"
    USED_NAMES.add(name)
    return name


def contact(country: str, company: str) -> tuple[str, str]:
    if country == "India":
        first, last = pick(IN_FIRST), pick(IN_LAST)
    else:
        firsts, lasts = SEA_NAMES[country]
        first, last = pick(firsts), pick(lasts)
    domain = "".join(ch for ch in company.lower().replace("pvt ltd", "").replace("sdn bhd", "") if ch.isalnum())[:18]
    handle = f"{first}.{last}".lower().replace(" ", "")
    return f"{first} {last}", f"{handle}@{domain}.example"


# ── Quillstack's plans and prices (USD a month) ────────────────────────────────────────────────────────────────────
PLANS = {
    "Starter": {"base": 19.0, "seat": 9.0, "seats": (1, 3), "typical": 2, "rise": 1.15, "tier": 1},
    "Growth": {"base": 49.0, "seat": 15.0, "seats": (3, 12), "typical": 6, "rise": 1.09, "tier": 2},
    "Scale": {"base": 99.0, "seat": 19.0, "seats": (8, 40), "typical": 18, "rise": 1.08, "tier": 3},
    "Enterprise": {"base": 400.0, "seat": 18.0, "seats": (25, 120), "typical": 55, "rise": 1.06, "tier": 4},
}
PLAN_ORDER = ["Starter", "Growth", "Scale", "Enterprise"]


def list_price(plan: str, seats: int, risen: bool) -> float:
    p = PLANS[plan]
    return (p["base"] + p["seat"] * seats) * (p["rise"] if risen else 1.0)


def new_seats(plan: str) -> int:
    lo, hi = PLANS[plan]["seats"]
    return int(min(hi, lo + rng.gamma(1.6, (PLANS[plan]["typical"] - lo + 1) / 1.6)))


SEGMENT_OF = {
    "Starter": "Small business",
    "Growth": "Small business",
    "Scale": "Mid-market",
    "Enterprise": "Enterprise",
}
CHURN_REASONS = {
    "Moved to a competitor": 18,
    "Price too high": 14,
    "Business closed or paused": 16,
    "Moved to accounting software's own invoicing": 14,
    "Missing a feature we needed": 12,
    "Too hard to set up": 9,
    "Payment kept failing": 8,
    "Poor support experience": 6,
}


def churn_reason(plan: str, m: date) -> str:
    names = list(CHURN_REASONS)
    w = np.array([CHURN_REASONS[n] for n in names], dtype=float)
    if plan == "Starter":
        w[names.index("Business closed or paused")] *= 1.8
        w[names.index("Too hard to set up")] *= 1.5
    if m in (date(2026, 4, 1), date(2026, 5, 1)):
        w[names.index("Price too high")] *= 3.5
    if m == date(2026, 9, 1):
        w[names.index("Payment kept failing")] *= 3.0
        w[names.index("Poor support experience")] *= 2.0
    return pick(names, p=norm(w))


# ── The subscription book, month by month ──────────────────────────────────────────────────────────────────────────
accounts: list[dict] = []
subs: list[dict] = []
mrr_rows: list[dict] = []
events: dict[tuple[int, date], str] = {}  # (account, month) -> what changed, for the movement reason


def open_sub(a: dict, start: date) -> None:
    sub = {
        "subscription_id": len(subs) + 1,
        "account_id": a["account_id"],
        "plan": a["plan"],
        "seats": a["seats"],
        "billing_cycle": a["billing_cycle"],
        "start_date": start,
        "end_date": None,
        "status": "Active",
        "churn_reason": None,
        "mrr_usd": 0.0,
    }
    subs.append(sub)
    a["sub"] = sub


def close_sub(a: dict, end: date, status: str, reason: str | None = None) -> None:
    sub = a["sub"]
    sub["end_date"] = end
    sub["status"] = status
    sub["churn_reason"] = reason


def make_account(m: date, territory: str, plan: str, signup: date, channel: str) -> dict:
    industry = pick(list(INDUSTRIES), p=norm([v[0] for v in INDUSTRIES.values()]))
    city = city_in(territory)
    country = city[1]
    name = business_name(country, industry, city[0])
    person, mail = contact(country, name)
    cycle_p = {"Starter": 0.04, "Growth": 0.12, "Scale": 0.45, "Enterprise": 0.85}[plan]
    cycle = "Annual" if rng.random() < cycle_p else "Monthly"
    if country == "India":
        method = pick(
            ["UPI AutoPay", "Card", "NACH mandate", "Bank transfer"],
            p=[0.36, 0.30, 0.20, 0.14] if cycle == "Monthly" else [0.05, 0.2, 0.2, 0.55],
        )
    else:
        method = pick(["Card", "Bank transfer"], p=[0.62, 0.38] if cycle == "Monthly" else [0.3, 0.7])
    owner = None
    if channel == "Sales-led":
        aes = aes_in(territory, signup) or aes_in(territory, date(2026, 12, 1))
        owner = pick(aes)
    a = {
        "account_id": len(accounts) + 1001,
        "account_name": name,
        "industry": industry,
        "country": country,
        "city": city[0],
        "territory": territory,
        "segment": SEGMENT_OF[plan],
        "employees": int({"Starter": 6, "Growth": 28, "Scale": 140, "Enterprise": 900}[plan] * rng.lognormal(0, 0.45)),
        "signup_date": signup,
        "acquisition_channel": channel,
        "account_owner": owner,
        "csm_name": csm_for(territory, plan),
        "contact_name": person,
        "contact_email": mail,
        "contact_phone": phone(),
        "tax_id_masked": f"XXXXX{int(rng.integers(1000, 9999))}X"
        if country == "India"
        else f"XXXX-{int(rng.integers(1000, 9999))}",
        "billing_cycle": cycle,
        "billing_day": min(signup.day, 28),
        "payment_method": method,
        "currency": CURRENCY[country][0],
        "plan": plan,
        "seats": new_seats(plan),
        "discount": round(
            float(rng.choice([0, 0, 0.05, 0.1, 0.15, 0.2])) if plan in ("Scale", "Enterprise") else 0.0, 2
        ),
        "active": True,
        "first_month": m,
        "churned_month": None,
        "churn_count": 0,
        "v2_since": None,
        "risen_from": None,
    }
    # The April 2026 price rise reaches monthly accounts at once and annual accounts at their next renewal.
    if a["billing_cycle"] == "Monthly":
        a["risen_from"] = PRICE_RISE
    else:
        renew = date(2026, signup.month, 1)
        a["risen_from"] = renew if renew >= PRICE_RISE else date(2027, signup.month, 1)
    if signup >= PRICE_RISE:
        a["risen_from"] = date(2000, 1, 1)  # signed up at the new prices
    accounts.append(a)
    open_sub(a, signup)
    return a


def mrr_of(a: dict, m: date) -> float:
    if not a["active"]:
        return 0.0
    risen = m >= a["risen_from"]
    return round(list_price(a["plan"], a["seats"], risen) * (1 - a["discount"]), 2)


INDIA_SPLIT = {"India North": 0.31, "India South": 0.33, "India West": 0.36}


def india_territory() -> str:
    return pick(list(INDIA_SPLIT), p=list(INDIA_SPLIT.values()))


# The book Quillstack starts 2025 with (all in India).
for plan, count in (("Starter", 1180), ("Growth", 905), ("Scale", 430), ("Enterprise", 84)):
    for _ in range(count):
        span = (date(2024, 12, 20) - date(2019, 4, 1)).days
        signup = date(2019, 4, 1) + timedelta(days=int(span * rng.beta(2.2, 1.2)))
        channel = "Self-serve" if plan == "Starter" or (plan == "Growth" and rng.random() < 0.55) else "Sales-led"
        if channel == "Self-serve" and rng.random() < 0.12:
            channel = "Partner"
        a = make_account(BASELINE, india_territory(), plan, signup, channel)
        a["first_month"] = date(signup.year, signup.month, 1)
        if rng.random() < 0.3:  # some have moved up since they joined
            a["seats"] = min(PLANS[plan]["seats"][1], a["seats"] + int(rng.integers(1, 4)))
prev_mrr = {a["account_id"]: mrr_of(a, BASELINE) for a in accounts}
baseline_book = {a["account_id"]: (prev_mrr[a["account_id"]], a["plan"]) for a in accounts}
for a in accounts:
    a["sub"]["mrr_usd"] = prev_mrr[a["account_id"]]


def season(m: date, sales_led: bool) -> float:
    f = 1.0
    if m.month == 3 and sales_led:
        f *= 2.1  # the financial-year-end rush
    elif m.month == 2 and sales_led:
        f *= 1.1
    elif m.month == 4 and sales_led:
        f *= 0.8
    if (m.year, m.month) in DIWALI_MONTHS:
        f *= 0.78
    if m.month == 12:
        f *= 0.9
    return f


def churn_p(a: dict, m: date, t: int) -> float:
    plan = a["plan"]
    p = {"Starter": 0.031, "Growth": 0.0145, "Scale": 0.0068, "Enterprise": 0.0035}[plan]
    if plan == "Starter":
        p *= 1 + 0.3 * t / 23  # Starter churn creeps up
    if a["v2_since"] and a["v2_since"] < m:
        p *= 0.52
    if m in (date(2026, 4, 1), date(2026, 5, 1)) and plan in ("Starter", "Growth"):
        p *= 1.75
    if m == date(2026, 9, 1):
        p *= 1.25
    if a["territory"] == "SEA" and (m - a["signup_date"]).days < 180:
        p *= 1.25
    if (m - a["signup_date"]).days < 90:
        p *= 1.3
    return p


for t, m in enumerate(MONTHS):
    month_mrr: dict[int, float] = {}
    # 1. Changes to the existing book.
    for a in accounts:
        aid = a["account_id"]
        if a["first_month"] > m and a["first_month"] != BASELINE:
            continue
        if not a["active"]:
            # churned accounts sometimes come back within a year
            if a["churned_month"] and (m - a["churned_month"]).days < 365 and rng.random() < 0.0075:
                a["active"] = True
                a["plan"] = a["plan"] if rng.random() < 0.7 else "Growth"
                a["seats"] = new_seats(a["plan"])
                a["churned_month"] = None
                events[(aid, m)] = "Came back"
                open_sub(a, day_in(m))
            continue
        # Auto-reminders 2.0 adoption, from the launch on 10 February 2026
        if m >= date(2026, 2, 1) and a["v2_since"] is None:
            ramp = {date(2026, 2, 1): 0.11, date(2026, 3, 1): 0.14, date(2026, 4, 1): 0.11}.get(m, 0.08)
            factor = {"Starter": 0.55, "Growth": 1.0, "Scale": 1.35, "Enterprise": 1.15}[a["plan"]]
            if rng.random() < ramp * factor:
                a["v2_since"] = day_in(m, REMINDERS_V2)
        if rng.random() < churn_p(a, m, t):
            a["active"] = False
            a["churned_month"] = m
            a["churn_count"] += 1
            reason = churn_reason(a["plan"], m)
            close_sub(a, day_in(m) - timedelta(days=int(rng.integers(0, 6))), "Cancelled", reason)
            a["sub"]["mrr_usd"] = prev_mrr.get(aid, 0.0)
            events[(aid, m)] = reason
            continue
        plan, r = a["plan"], rng.random()
        up = {"Starter": 0.010, "Growth": 0.009, "Scale": 0.002, "Enterprise": 0.0}[plan]
        down = {"Starter": 0.0, "Growth": 0.0035, "Scale": 0.003, "Enterprise": 0.002}[plan]
        if r < up:
            new_plan = PLAN_ORDER[PLAN_ORDER.index(plan) + 1]
            eff = day_in(m)
            close_sub(a, eff - timedelta(days=1), "Changed plan")
            a["sub"]["mrr_usd"] = prev_mrr.get(aid, 0.0)
            a["plan"], a["segment"] = new_plan, SEGMENT_OF[new_plan]
            a["seats"] = max(a["seats"] + int(rng.integers(0, 4)), PLANS[new_plan]["seats"][0])
            if new_plan in ("Scale", "Enterprise") and a["discount"] == 0:
                a["discount"] = float(rng.choice([0, 0.05, 0.1]))
            a["csm_name"] = csm_for(a["territory"], new_plan)
            open_sub(a, eff)
            events[(aid, m)] = "Plan upgrade"
        elif r < up + down:
            new_plan = PLAN_ORDER[PLAN_ORDER.index(plan) - 1]
            eff = day_in(m)
            close_sub(a, eff - timedelta(days=1), "Changed plan")
            a["sub"]["mrr_usd"] = prev_mrr.get(aid, 0.0)
            a["plan"], a["segment"] = new_plan, SEGMENT_OF[new_plan]
            a["seats"] = min(a["seats"], PLANS[new_plan]["seats"][1])
            a["csm_name"] = csm_for(a["territory"], new_plan)
            open_sub(a, eff)
            events[(aid, m)] = "Plan downgrade"
        else:
            grow = {"Starter": 0.02, "Growth": 0.032, "Scale": 0.068, "Enterprise": 0.03}[plan]
            shrink = {"Starter": 0.004, "Growth": 0.012, "Scale": 0.011, "Enterprise": 0.012}[plan]
            if a["v2_since"] and a["v2_since"] < m:
                grow *= 1.2
            r2 = rng.random()
            lo, hi = PLANS[plan]["seats"]
            if r2 < grow and a["seats"] < hi:
                step = {
                    "Starter": 1,
                    "Growth": int(rng.integers(1, 4)),
                    "Scale": int(rng.integers(2, 7)),
                    "Enterprise": int(rng.integers(4, 16)),
                }[plan]
                a["seats"] = min(hi + (40 if plan == "Scale" else 0), a["seats"] + step)
                events[(aid, m)] = "Seats added"
            elif r2 < grow + shrink and a["seats"] > lo:
                a["seats"] = max(lo, a["seats"] - int(rng.integers(1, 4)))
                events[(aid, m)] = "Seats removed"
    # 2. New accounts this month.
    starter_new = 33 - 0.4 * t
    growth_new = 22 + 0.25 * t
    scale_new = 5.5 + 0.12 * t
    ent_new = 1.0 + 0.03 * t
    plan_counts = {
        "Starter": rng.poisson(starter_new * season(m, False)),
        "Growth": rng.poisson(growth_new * season(m, True)),
        "Scale": rng.poisson(scale_new * season(m, True)),
        "Enterprise": rng.poisson(ent_new * season(m, True)),
    }
    for plan, n in plan_counts.items():
        for _ in range(n):
            self_serve = plan == "Starter" or (plan == "Growth" and rng.random() < 0.55)
            channel = ("Partner" if rng.random() < 0.15 else "Self-serve") if self_serve else "Sales-led"
            make_account(m, india_territory(), plan, day_in(m), channel)
    if m >= SEA_OPEN:
        k = (m.year - 2025) * 12 + m.month - 6
        sea_n = rng.poisson(min(32, 4 + 1.6 * k) * season(m, True))
        for _ in range(sea_n):
            plan = pick(PLAN_ORDER, p=[0.22, 0.46, 0.27, 0.05])
            channel = "Self-serve" if plan == "Starter" or (plan == "Growth" and rng.random() < 0.4) else "Sales-led"
            make_account(m, "SEA", plan, day_in(m), channel)
    # 3. This month's MRR for every live account.
    for a in accounts:
        if a["first_month"] > m and a["first_month"] != BASELINE:
            continue
        aid = a["account_id"]
        value = mrr_of(a, m)
        if value <= 0 and prev_mrr.get(aid, 0) <= 0:
            continue
        before = prev_mrr.get(aid, 0.0)
        if value > 0:
            mrr_rows.append(
                {
                    "month": m,
                    "account_id": aid,
                    "plan": a["plan"],
                    "seats": a["seats"],
                    "mrr_usd": value,
                    "auto_reminders_v2": bool(a["v2_since"] and a["v2_since"] < month_end(m)),
                }
            )
            a["sub"]["mrr_usd"] = value
            a["sub"]["seats"] = a["seats"]
        if before > 0 and value > 0 and abs(value - before) > 0.005 and (aid, m) not in events:
            events[(aid, m)] = "Price change"
        prev_mrr[aid] = value

# ── MRR movements: each month's change per account, against the month before ───────────────────────────────────────
mrr = pd.DataFrame(mrr_rows)
acct_df = pd.DataFrame(accounts)
# value and plan per (account, month); the opening book also has its December 2024 value, which has no row of its own
value_at = {(r["account_id"], r["month"]): (r["mrr_usd"], r["plan"]) for r in mrr_rows}
for aid, (value, plan) in baseline_book.items():
    value_at[(aid, BASELINE)] = (value, plan)
movements = []
for a in accounts:
    aid = a["account_id"]
    seen_before = (aid, BASELINE) in value_at
    for m in MONTHS:
        before, plan_before = value_at.get((aid, add_months(m, -1)), (0.0, None))
        after, plan_after = value_at.get((aid, m), (0.0, None))
        if before <= 0 and after > 0:
            movements.append((m, aid, "Reactivation" if seen_before else "New", 0.0, after, None, plan_after))
        elif before > 0 and after <= 0:
            movements.append((m, aid, "Churn", before, 0.0, plan_before, None))
        elif before > 0 and after > 0 and abs(after - before) > 0.005:
            kind = "Expansion" if after > before else "Contraction"
            movements.append((m, aid, kind, before, after, plan_before, plan_after))
        seen_before = seen_before or after > 0
mv = pd.DataFrame(
    movements, columns=["month", "account_id", "movement_type", "mrr_before", "mrr_after", "plan_before", "plan_after"]
)
mv["mrr_change"] = (mv["mrr_after"] - mv["mrr_before"]).round(2)


def reason_of(row) -> str:
    ev = events.get((row.account_id, row.month))
    if row.movement_type == "New":
        return "New account"
    if row.movement_type == "Reactivation":
        return "Came back"
    if row.movement_type == "Churn":
        return ev if ev and ev in CHURN_REASONS else churn_reason(row.plan_before or "Growth", row.month)
    if ev in ("Plan upgrade", "Plan downgrade", "Seats added", "Seats removed", "Price change"):
        return ev
    return "Price change" if row.movement_type == "Expansion" else "Seats removed"


mv["reason"] = [reason_of(r) for r in mv.itertuples()]
v2_by = {a["account_id"]: a["v2_since"] for a in accounts}
mv["auto_reminders_v2"] = [bool(v2_by[r.account_id] and v2_by[r.account_id] < r.month) for r in mv.itertuples()]
mv = mv[(mv["month"] >= START) & (mv["month"] <= MONTHS[-1])].sort_values(["month", "account_id"])
mv.insert(0, "movement_id", range(1, len(mv) + 1))
mv["plan"] = mv["plan_after"].where(mv["movement_type"] != "Churn", mv["plan_before"])
mv["plan"] = mv["plan"].fillna(mv["plan_before"])

# ── Invoices and payments ──────────────────────────────────────────────────────────────────────────────────────────
invoices, payments = [], []
mrr_by_am = {(r.account_id, r.month): r for r in mrr.itertuples()}
acct_by_id = {a["account_id"]: a for a in accounts}
FAIL_P = {"Card": 0.085, "UPI AutoPay": 0.06, "NACH mandate": 0.05}
FAIL_WHY = {
    "Card": (["Insufficient funds", "Card expired", "Authentication failed", "Bank declined"], [0.35, 0.3, 0.2, 0.15]),
    "UPI AutoPay": (["Insufficient funds", "Mandate paused by customer", "Bank declined"], [0.5, 0.3, 0.2]),
    "NACH mandate": (["Insufficient funds", "Mandate not registered", "Account closed"], [0.6, 0.3, 0.1]),
}
inv_no = 0
for (aid, m), row in sorted(mrr_by_am.items(), key=lambda kv: (kv[0][1], kv[0][0])):
    a = acct_by_id[aid]
    cycle = a["billing_cycle"]
    first = (aid, add_months(m, -1)) not in value_at  # its first month, or the month it came back
    if cycle == "Annual" and not first and m.month != a["signup_date"].month:
        continue
    if first and a["signup_date"] >= m:
        inv_date = a["signup_date"]
    else:
        inv_date = date(m.year, m.month, min(a["billing_day"], 28))
        if first:
            inv_date = day_in(m)
    if inv_date > END:
        continue
    months = 12 if cycle == "Annual" else 1
    amount = round(row.mrr_usd * months, 2)
    currency, fx, tax_rate = CURRENCY[a["country"]]
    tax = round(amount * tax_rate, 2)
    total = round(amount + tax, 2)
    inv_no += 1
    method = a["payment_method"]
    due = inv_date + timedelta(days=0 if method != "Bank transfer" else (30 if cycle == "Annual" else 15))
    paid_on, status, attempts = None, None, []
    if method == "Bank transfer":
        lag = int(rng.gamma(2.2, 7.5 if a["country"] == "India" else 6.0))
        if inv_date.month == 3:
            lag += int(rng.integers(0, 8))  # the March close slows bank transfers
        pay_day = inv_date + timedelta(days=lag)
        if rng.random() < 0.025:
            pay_day = None  # never paid
        if pay_day and pay_day <= END:
            paid_on = pay_day
            attempts.append((pay_day, "Succeeded", None, "None"))
    else:
        when, stage = inv_date, "None"
        for k, wait in enumerate((0, 3, 7, 14)):
            when = inv_date + timedelta(days=wait)
            if when > END:
                break
            outage = OUTAGE <= when <= OUTAGE + timedelta(days=1) and method in ("Card", "UPI AutoPay")
            fail_p = 0.9 if outage else FAIL_P[method] * (1 if k == 0 else 4.8)
            if k > 0 and attempts and attempts[-1][2] == "Gateway timeout":
                fail_p = 0.12  # the retry after the outage mostly goes through
            if a["v2_since"] and a["v2_since"] < inv_date:
                fail_p *= 0.95
            if rng.random() < fail_p:
                if outage:
                    why = "Gateway timeout"
                else:
                    names, w = FAIL_WHY[method]
                    why = pick(names, p=w)
                attempts.append((when, "Failed", why, stage))
                stage = ["Retry 1", "Retry 2", "Final notice"][min(k, 2)]
                if outage and k == 0:
                    # the team re-ran the outage charges by hand two days later
                    inv_retry = OUTAGE + timedelta(days=2)
                    if rng.random() < 0.88:
                        attempts.append((max(inv_retry, when + timedelta(days=1)), "Succeeded", None, "Retry 1"))
                        paid_on = attempts[-1][0]
                        break
            else:
                attempts.append((when, "Succeeded", None, stage))
                paid_on = when
                break
    if paid_on:
        status = "Paid"
    elif due >= END:
        status = "Open"
    elif (END - due).days > 75:
        status = "Written off"
    else:
        status = "Overdue"
    invoices.append(
        {
            "invoice_id": inv_no,
            "invoice_number": f"QS-{inv_date.year}-{inv_no:06d}",
            "account_id": aid,
            "invoice_date": inv_date,
            "due_date": due,
            "period_start": inv_date,
            "period_end": (add_months(date(inv_date.year, inv_date.month, 1), months) - timedelta(days=1)),
            "billing_cycle": cycle,
            "plan": row.plan,
            "seats": row.seats,
            "amount_usd": amount,
            "tax_rate": tax_rate,
            "tax_usd": tax,
            "total_usd": total,
            "currency": currency,
            "total_local": round(total * fx, 0 if currency in ("IDR", "VND") else 2),
            "payment_method": method,
            "status": status,
            "paid_date": paid_on,
            "days_to_pay": (paid_on - inv_date).days if paid_on else None,
        }
    )
    for k, (when, result, why, stage) in enumerate(attempts, start=1):
        # automatic charges run at 06:xx in the morning; a bank transfer lands in office hours
        at = (
            work_time(when)
            if method == "Bank transfer"
            else datetime(when.year, when.month, when.day, 6, int(rng.integers(0, 59)), int(rng.integers(0, 59)))
        )
        payments.append(
            {
                "payment_id": len(payments) + 1,
                "invoice_id": inv_no,
                "account_id": aid,
                "attempted_at": at,
                "attempt_no": k,
                "amount_usd": total,
                "method": method,
                "status": result,
                "failure_reason": why,
                "dunning_stage": stage,
            }
        )

inv_df = pd.DataFrame(invoices)
pay_df = pd.DataFrame(payments)

# ── Product usage (MongoDB) ────────────────────────────────────────────────────────────────────────────────────────
churn_months = {}
for r in mv[mv["movement_type"] == "Churn"].itertuples():
    churn_months.setdefault(r.account_id, []).append(r.month)
INV_BASE = {"Starter": 24, "Growth": 90, "Scale": 360, "Enterprise": 1500}


def inv_season(m: date) -> float:
    return {3: 1.28, 10: 1.08, 11: 1.06, 6: 0.94, 12: 0.97}.get(m.month, 1.0) * (
        1.12 if (m.year, m.month) in DIWALI_MONTHS else 1
    )


usage_docs, feature_docs = [], []
usage_frame = []
FEATURES_ALL = [
    "Create invoice",
    "GST e-invoice",
    "Payment link",
    "Recurring invoice",
    "Auto-reminders (classic)",
    "Auto-reminders 2.0",
    "WhatsApp reminder",
    "Bank reconciliation",
    "Expense capture",
    "Accounting export",
    "Reports",
    "Customer portal",
]
for r in mrr.itertuples():
    a = acct_by_id[r.account_id]
    m = r.month
    if m > date(2026, 12, 1):
        continue
    days_in = (min(month_end(m), END) - m).days + 1
    part = days_in / ((month_end(m) - m).days + 1)
    health = 1.0
    for cm in churn_months.get(r.account_id, []):
        gap = (cm.year - m.year) * 12 + cm.month - m.month
        if 1 <= gap <= 2:
            health *= 0.55 if gap == 1 else 0.72
    v2 = bool(a["v2_since"] and a["v2_since"] <= month_end(m))
    seats = r.seats
    inv_n = INV_BASE[r.plan] * (seats / PLANS[r.plan]["typical"]) ** 0.6 * inv_season(m) * rng.lognormal(0, 0.28)
    inv_n *= health * (1.08 if v2 else 1.0) * part
    if a["territory"] == "SEA":
        inv_n *= 0.85
    reminders = inv_n * (rng.uniform(0.85, 1.05) if v2 else rng.uniform(0.28, 0.42))
    active_users = max(1, round(seats * rng.uniform(0.5, 0.95) * min(1.0, health + 0.15)))
    doc = {
        "account": {
            "id": r.account_id,
            "name": a["account_name"],
            "plan": r.plan,
            "territory": a["territory"],
            "country": a["country"],
            "csm_email": email_of(a["csm_name"]),
        },
        "month": mdate(m),
        "signup_month": mdate(date(a["signup_date"].year, a["signup_date"].month, 1)),
        "seats": int(seats),
        "active_users": int(active_users),
        "logins": int(active_users * rng.uniform(11, 23) * part * health),
        "invoices_created": int(inv_n),
        "reminders_sent": int(reminders),
        "whatsapp_reminders": int(reminders * rng.uniform(0.3, 0.5)) if v2 else 0,
        "payment_links_sent": int(inv_n * rng.uniform(0.2, 0.4)),
        "einvoices_generated": int(inv_n * rng.uniform(0.5, 0.8))
        if a["country"] == "India" and r.plan != "Starter"
        else 0,
        "auto_reminders_v2": v2,
    }
    usage_docs.append(doc)
    usage_frame.append((m, r.plan, a["territory"], doc["invoices_created"], doc["reminders_sent"], doc["logins"]))
    # feature events: a sample of what people did in the product this month
    lam = {"Starter": 0.7, "Growth": 1.1, "Scale": 1.7, "Enterprise": 2.0}[r.plan] * health * part
    for _ in range(rng.poisson(lam)):
        w = np.array([30, 9, 12, 7, 10, 0, 0, 6, 5, 6, 8, 4], dtype=float)
        if a["country"] != "India":
            w[1] = 0
        if v2:
            w[4], w[5], w[6] = 1.0, 16.0, 8.0
        elif m >= date(2026, 2, 1):
            w[4] = 12.0
        feature = pick(FEATURES_ALL, p=norm(w))
        d = day_in(m, a["signup_date"] if a["signup_date"] > m else None)
        if feature in ("Auto-reminders 2.0", "WhatsApp reminder") and a["v2_since"]:
            d = max(d, a["v2_since"])
            if d > END:
                continue
        ts = work_time(d)
        feature_docs.append(
            {
                "event_id": f"fe_{len(feature_docs) + 1:06d}",
                "ts": mdate(ts),
                "account": {"id": r.account_id, "plan": r.plan, "territory": a["territory"], "country": a["country"]},
                "feature": feature,
                "user_role": pick(["Owner", "Accountant", "Sales staff", "Admin"], p=[0.3, 0.42, 0.18, 0.1]),
                "device": {
                    "platform": pick(["Web", "Android", "iOS"], p=[0.62, 0.3, 0.08]),
                    "app_version": "5.4" if d < REMINDERS_V2 else ("6.0" if d < date(2026, 8, 1) else "6.2"),
                },
            }
        )

# daily usage per plan and territory, spread from the monthly totals with a weekday and month-end pattern
uf = pd.DataFrame(usage_frame, columns=["month", "plan", "territory", "invoices", "reminders", "logins"])
monthly_tot = uf.groupby(["month", "plan", "territory"]).sum().reset_index()
active_counts = (
    mrr.merge(acct_df[["account_id", "territory"]], on="account_id").groupby(["month", "plan", "territory"]).size()
)
daily_docs = []
for row in monthly_tot.itertuples():
    m = row.month
    days = [m + timedelta(days=k) for k in range((min(month_end(m), END) - m).days + 1)]
    weights = []
    for d in days:
        w = {5: 0.45, 6: 0.15}.get(d.weekday(), 1.0)
        if d.day >= month_end(m).day - 2:
            w *= 1.7  # month-end invoicing
        if d.day <= 2:
            w *= 1.3
        if any(lo <= d <= hi for lo, hi in DIWALI_WEEKS) and d.weekday() < 5:
            w *= 0.7
        weights.append(w * rng.uniform(0.85, 1.15))
    weights = norm(weights)
    n_active = int(active_counts.get((m, row.plan, row.territory), 0))
    for d, w in zip(days, weights, strict=True):
        outage = d in (OUTAGE, OUTAGE + timedelta(days=1))
        daily_docs.append(
            {
                "date": mdate(d),
                "plan": row.plan,
                "territory": row.territory,
                "invoices_created": int(row.invoices * w * (0.62 if d == OUTAGE else 1)),
                "reminders_sent": int(row.reminders * w),
                "logins": int(row.logins * w),
                "active_accounts": int(n_active * min(1.0, w * len(days) * rng.uniform(0.55, 0.7))),
                "payment_sync_errors": int(rng.poisson(3 * w * len(days)) + (rng.integers(180, 260) if outage else 0)),
            }
        )

# ── CRM (MySQL): leads, opportunities, activities, quotas ──────────────────────────────────────────────────────────
SOURCES = {
    "Website trial": (30, 0.55),
    "Google search": (16, 0.4),
    "CA partner referral": (9, 0.62),
    "Webinar": (8, 0.45),
    "LinkedIn Ads": (9, 0.3),
    "Outbound": (12, 0.22),
    "Events and trade shows": (5, 0.35),
    "Customer referral": (5, 0.65),
    "Content and SEO": (6, 0.38),
}
leads, opps, activities = [], [], []


def lead_row(
    created: date,
    territory: str,
    country: str,
    company: str,
    segment: str,
    source: str,
    status: str,
    sdr: str | None,
    person: tuple[str, str] | None = None,
) -> dict:
    name, mail = person or contact(country, company)
    row = {
        "lead_id": len(leads) + 50001,
        "created_at": work_time(created),
        "company_name": company,
        "contact_name": name,
        "contact_email": mail,
        "contact_phone": phone(),
        "source": source,
        "territory": territory,
        "territory_manager_email": email_of(MANAGER[territory]),
        "country": country,
        "segment": segment,
        "status": status,
        "sdr_name": sdr,
        "mql_date": None,
        "sql_date": None,
        "converted_date": None,
        "opportunity_id": None,
    }
    leads.append(row)
    return row


def opp_row(
    lead: dict,
    created: date,
    close: date,
    stage: str,
    plan: str,
    seats: int,
    amount: float,
    owner: str,
    discount: float,
    kind: str,
    reason: str | None,
) -> dict:
    prob = {"Discovery": 0.1, "Demo": 0.25, "Proposal": 0.5, "Negotiation": 0.7, "Closed won": 1.0, "Closed lost": 0.0}
    forecast = {
        "Discovery": "Pipeline",
        "Demo": "Pipeline",
        "Proposal": "Best case",
        "Negotiation": "Commit",
        "Closed won": "Closed",
        "Closed lost": "Omitted",
    }
    territory = lead["territory"]
    row = {
        "opportunity_id": len(opps) + 7001,
        "opportunity_name": f"{lead['company_name']} - {plan} {'expansion' if kind == 'Expansion' else 'new'}",
        "company_name": lead["company_name"],
        "type": kind,
        "created_date": created,
        "close_date": close,
        "stage": stage,
        "probability": prob[stage],
        "forecast_category": forecast[stage],
        "plan": plan,
        "seats": seats,
        "amount_arr_usd": round(amount, 2),
        "discount_pct": discount,
        "owner_name": owner,
        "owner_email": email_of(owner),
        "territory": territory,
        "territory_manager_email": email_of(MANAGER[territory]),
        "lead_source": lead["source"],
        "contact_name": lead["contact_name"],
        "contact_email": lead["contact_email"],
        "contact_phone": lead["contact_phone"],
        "won_reason": reason if stage == "Closed won" else None,
        "lost_reason": reason if stage == "Closed lost" else None,
    }
    opps.append(row)
    return row


WON_REASONS = [
    "GST e-invoicing built in",
    "Auto-reminders cut collection time",
    "Price and value",
    "Fast onboarding",
    "WhatsApp reminders",
    "Partner recommendation",
    "Multi-currency for SEA",
]
LOST_REASONS = {
    "Chose a competitor": 30,
    "No budget this year": 18,
    "Went quiet": 22,
    "Stayed on spreadsheets": 14,
    "Missing integration": 10,
    "Price": 12,
}


def source_for(channel: str, plan: str) -> str:
    if channel == "Partner":
        return "CA partner referral"
    if channel == "Self-serve":
        return pick(
            ["Website trial", "Google search", "Content and SEO", "Customer referral"], p=[0.6, 0.2, 0.12, 0.08]
        )
    names = [s for s in SOURCES if s != "Website trial"]
    return pick(names, p=norm([SOURCES[s][0] for s in names]))


# Every account that signed up from 2025 came in as a lead; sales-led ones went through a won opportunity.
first_sub: dict[int, dict] = {}
for s in subs:
    first_sub.setdefault(s["account_id"], s)
for a in accounts:
    if a["signup_date"] < START:
        continue
    signup = a["signup_date"]
    first_plan = first_sub[a["account_id"]]["plan"]
    source = source_for(a["acquisition_channel"], first_plan)
    lead_day = signup - timedelta(
        days=int(rng.integers(3, 25) if a["acquisition_channel"] != "Sales-led" else rng.integers(25, 95))
    )
    lead = lead_row(
        lead_day,
        a["territory"],
        a["country"],
        a["account_name"],
        a["segment"],
        source,
        "Converted",
        pick(sdrs_in(a["territory"], lead_day)) if a["acquisition_channel"] == "Sales-led" else None,
        (a["contact_name"], a["contact_email"]),
    )
    lead["contact_phone"] = a["contact_phone"]
    lead["mql_date"] = lead_day + timedelta(days=int(rng.integers(0, 6)))
    lead["converted_date"] = signup
    if a["acquisition_channel"] == "Sales-led":
        lead["sql_date"] = lead["mql_date"] + timedelta(days=int(rng.integers(2, 12)))
        first_mrr = mrr_by_am.get((a["account_id"], date(signup.year, signup.month, 1)))
        amount = (first_mrr.mrr_usd if first_mrr else 300.0) * 12
        disc = a["discount"] if a["discount"] else float(rng.choice([0, 0.05, 0.08, 0.1]))
        if signup.month == 3:
            disc = round(min(0.3, disc + float(rng.choice([0.05, 0.08, 0.1]))), 2)  # March deals buy the quarter
        owner = a["account_owner"] or pick(aes_in(a["territory"], signup))
        seats = int(first_sub[a["account_id"]]["seats"])
        o = opp_row(
            lead,
            lead["sql_date"],
            signup,
            "Closed won",
            first_plan,
            seats,
            amount,
            owner,
            disc,
            "New business",
            pick(WON_REASONS),
        )
        lead["opportunity_id"] = o["opportunity_id"]
        lead["converted_date"] = lead["sql_date"]

# Opportunities that were lost, and the open pipeline for the quarter to March 2027.
for m in MONTHS:
    for territory in ("India North", "India South", "India West", "SEA"):
        if territory == "SEA" and m < date(2025, 5, 1):
            continue
        n_lost = rng.poisson(
            (42 if territory != "SEA" else 10 + 1.2 * max(0, (m.year - 2025) * 12 + m.month - 6)) * season(m, True)
        )
        for _ in range(n_lost):
            created = day_in(m)
            close = created + timedelta(days=int(rng.integers(20, 110)))
            open_deal = close > END
            plan = pick(["Growth", "Scale", "Enterprise"], p=[0.45, 0.43, 0.12])
            seats = new_seats(plan)
            amount = list_price(plan, seats, close >= PRICE_RISE) * 12 * rng.uniform(0.85, 1.0)
            city = city_in(territory)
            company = business_name(city[1], pick(list(INDUSTRIES)), city[0])
            source = source_for("Sales-led", plan)
            lead_day = created - timedelta(days=int(rng.integers(5, 40)))
            lead = lead_row(
                lead_day,
                territory,
                city[1],
                company,
                SEGMENT_OF[plan],
                source,
                "Converted",
                pick(sdrs_in(territory, lead_day)),
            )
            lead["mql_date"] = lead_day + timedelta(days=int(rng.integers(0, 6)))
            lead["sql_date"] = created
            owner = pick(aes_in(territory, created) or aes_in(territory, END))
            disc = float(rng.choice([0, 0.05, 0.1, 0.15]))
            if open_deal:
                stage = pick(["Discovery", "Demo", "Proposal", "Negotiation"], p=[0.3, 0.3, 0.25, 0.15])
                o = opp_row(lead, created, close, stage, plan, seats, amount, owner, disc, "New business", None)
            else:
                why = pick(list(LOST_REASONS), p=norm(list(LOST_REASONS.values())))
                o = opp_row(lead, created, close, "Closed lost", plan, seats, amount, owner, disc, "New business", why)
            # "Converted" on a lead means it became an opportunity (or, self-serve, a customer)
            lead["converted_date"] = created
            lead["opportunity_id"] = o["opportunity_id"]

# Expansion deals: upgrades to Scale and Enterprise, and big seat additions, went through the account's AE.
for r in mv[(mv["movement_type"] == "Expansion")].itertuples():
    ev = events.get((r.account_id, r.month))
    if (ev == "Plan upgrade" and r.plan_after in ("Scale", "Enterprise")) or (
        ev == "Seats added" and r.mrr_change > 90
    ):
        a = acct_by_id[r.account_id]
        owner = a["account_owner"] or pick(aes_in(a["territory"], r.month) or aes_in(a["territory"], END))
        lead = {
            "company_name": a["account_name"],
            "territory": a["territory"],
            "source": "Customer success",
            "contact_name": a["contact_name"],
            "contact_email": a["contact_email"],
            "contact_phone": a["contact_phone"],
        }
        close = day_in(r.month)
        opp_row(
            lead,
            close - timedelta(days=int(rng.integers(10, 45))),
            close,
            "Closed won",
            r.plan_after,
            int(mrr_by_am[(r.account_id, r.month)].seats),
            r.mrr_change * 12,
            owner,
            0.0,
            "Expansion",
            "Expansion: " + ("plan upgrade" if ev == "Plan upgrade" else "more seats"),
        )

# Leads that never became deals (most of them), so the funnel has a wide top.
for m in MONTHS:
    for territory in ("India North", "India South", "India West", "SEA"):
        if territory == "SEA" and m < date(2025, 5, 1):
            continue
        base = 250 if territory != "SEA" else 40 + 9 * max(0, (m.year - 2025) * 12 + m.month - 5)
        for _ in range(rng.poisson(base * (0.8 if (m.year, m.month) in DIWALI_MONTHS else 1.0))):
            created = day_in(m)
            if any(lo <= created <= hi for lo, hi in DIWALI_WEEKS) and rng.random() < 0.55:
                continue
            city = city_in(territory)
            plan = pick(PLAN_ORDER, p=[0.45, 0.35, 0.16, 0.04])
            source = pick(list(SOURCES), p=norm([v[0] for v in SOURCES.values()]))
            company = business_name(city[1], pick(list(INDUSTRIES)), city[0])
            mql = rng.random() < SOURCES[source][1] * 0.55
            status = "MQL" if mql else pick(["New", "Working", "Disqualified"], p=[0.15, 0.25, 0.6])
            if created < date(2026, 11, 1) and status in ("New", "Working"):
                status = "Disqualified"
            if mql and created < date(2026, 10, 1):
                status = pick(["Disqualified", "Nurture"], p=[0.55, 0.45])
            lead = lead_row(
                created,
                territory,
                city[1],
                company,
                SEGMENT_OF[plan],
                source,
                status,
                pick(sdrs_in(territory, created)) if source != "Website trial" else None,
            )
            if mql:
                lead["mql_date"] = created + timedelta(days=int(rng.integers(0, 7)))

# Activities: calls, emails, demos and meetings on each deal, and SDR touches on marketing-qualified leads.
ACT_TYPES = ["Call", "Email", "Demo", "Meeting", "LinkedIn message"]


def add_activity(d: date, kind: str, rep: str, territory: str, opp_id: int | None, lead_id: int | None) -> None:
    if d > END or d < START:
        return
    if (d.weekday() == 6 and rng.random() < 0.9) or (d.weekday() == 5 and rng.random() < 0.6):
        return
    if any(lo <= d <= hi for lo, hi in DIWALI_WEEKS) and rng.random() < 0.7:
        return  # Diwali: most people are away
    activities.append(
        {
            "activity_id": len(activities) + 1,
            "activity_at": work_time(d),
            "activity_type": kind,
            "rep_name": rep,
            "rep_email": email_of(rep),
            "territory": territory,
            "territory_manager_email": email_of(MANAGER[territory]),
            "opportunity_id": opp_id,
            "lead_id": lead_id,
            "duration_minutes": int(
                {"Call": 12, "Email": 4, "Demo": 45, "Meeting": 35, "LinkedIn message": 3}[kind] * rng.uniform(0.5, 1.6)
            ),
            "outcome": pick(
                ["Connected", "No answer", "Follow-up booked", "Sent proposal", "Positive"],
                p=[0.3, 0.25, 0.2, 0.1, 0.15],
            ),
        }
    )


for o in opps:
    span = max(1, (o["close_date"] - o["created_date"]).days)
    n = rng.poisson(
        {"Closed won": 7.5, "Closed lost": 4.5}.get(o["stage"], 5.0) * (0.6 if o["type"] == "Expansion" else 1)
    )
    for _ in range(int(n)):
        d = o["created_date"] + timedelta(days=int(rng.integers(0, span + 1)))
        kind = pick(ACT_TYPES, p=[0.34, 0.33, 0.12, 0.11, 0.10])
        add_activity(d, kind, o["owner_name"], o["territory"], o["opportunity_id"], None)
for lead in leads:
    if lead["mql_date"] and lead["sdr_name"]:
        for _ in range(int(rng.poisson(1.6))):
            d = lead["mql_date"] + timedelta(days=int(rng.integers(0, 10)))
            add_activity(
                d,
                pick(["Call", "Email", "LinkedIn message"], p=[0.45, 0.4, 0.15]),
                lead["sdr_name"],
                lead["territory"],
                None,
                lead["lead_id"],
            )
activities.sort(key=lambda r: r["activity_at"])
for k, row in enumerate(activities, start=1):
    row["activity_id"] = k

# Quarterly quotas (new ARR) for every account executive, FY26 and FY27 (April to March).
quotas = []
for name, role, territory, hired, _left in REPS:
    if role != "Account Executive":
        continue
    for q in (
        date(2024, 10, 1),
        date(2025, 1, 1),
        date(2025, 4, 1),
        date(2025, 7, 1),
        date(2025, 10, 1),
        date(2026, 1, 1),
        date(2026, 4, 1),
        date(2026, 7, 1),
        date(2026, 10, 1),
    ):
        if q < date(hired.year, hired.month, 1) - timedelta(days=60):
            continue
        base = 72000 if territory != "SEA" else 42000
        if q >= date(2026, 4, 1):
            base *= 1.18
        if q.month == 1:
            base *= 1.35  # the January-March quarter carries the year-end rush
        ramp = min(1.0, max(0.4, (q - hired).days / 270))
        quotas.append(
            {
                "quota_id": len(quotas) + 1,
                "rep_name": name,
                "rep_email": email_of(name),
                "territory": territory,
                "territory_manager_email": email_of(MANAGER[territory]),
                "quarter_start": q,
                "fiscal_quarter": f"Q{((q.month - 4) % 12) // 3 + 1} FY{(q.year + (q.month >= 4)) % 100:02d}",
                "quota_arr_usd": round(base * ramp, -2),
            }
        )

# ── Support tickets (CSV) ──────────────────────────────────────────────────────────────────────────────────────────
CATEGORIES = {
    "Billing and payments": 16,
    "GST and e-invoicing": 15,
    "Reminders": 12,
    "Login and access": 10,
    "Integrations": 9,
    "Data import": 8,
    "Invoice templates": 10,
    "Bug report": 11,
    "Feature request": 9,
}
active_by_month = mrr.groupby("month").size()
# the accounts paying in each month, with the plan they were on then
live = {m: [(r.account_id, r.plan) for r in mrr[mrr["month"] == m].itertuples()] for m in MONTHS}


def live_account(m: date) -> dict:
    """A random account that was paying in month m, as it was then (its plan that month)."""
    aid, plan = live[m][int(rng.integers(0, len(live[m])))]
    return {**acct_by_id[aid], "plan": plan, "segment": SEGMENT_OF[plan]}


tickets = []


def ticket(d: date, category: str, priority: str, a: dict, outage: bool = False) -> None:
    created = (
        work_time(d)
        if rng.random() < 0.85
        else datetime(d.year, d.month, d.day, int(rng.integers(0, 24)), int(rng.integers(0, 60)))
    )
    first = {"Urgent": 14, "High": 40, "Normal": 110, "Low": 260}[priority] * rng.lognormal(0, 0.55)
    hours = {"Urgent": 5, "High": 14, "Normal": 30, "Low": 52}[priority] * rng.lognormal(0, 0.75)
    if outage:
        first *= 5.5
        hours = rng.uniform(26, 80)
    if category == "GST and e-invoicing" and d.month == 3:
        hours *= 1.4
    solved = created + timedelta(hours=float(hours))
    status = "Solved" if solved.date() <= END - timedelta(days=1) else pick(["Open", "Pending"], p=[0.6, 0.4])
    csat = None
    if status == "Solved" and rng.random() < 0.52:
        base = 4.65 if hours <= 4 else 4.3 if hours <= 24 else 3.7 if hours <= 72 else 2.8
        if outage:
            base -= 1.1
        if d.year == 2026 and d.month in (4, 5) and category == "Billing and payments":
            base -= 0.3
        csat = int(min(5, max(1, round(rng.normal(base, 0.8)))))
    agent = pick(
        SUPPORT_AGENTS[:9] if d < date(2026, 10, 1) else [s for s in SUPPORT_AGENTS if s != "Karthik Subramanian"]
    )
    sla_hours = {"Urgent": 0.5, "High": 1, "Normal": 4, "Low": 8}[priority]
    tickets.append(
        {
            "ticket_id": "",
            "created_at": created,
            "account_id": a["account_id"],
            "account_name": a["account_name"],
            "plan": a["plan"],
            "territory": a["territory"],
            "country": a["country"],
            "channel": pick(["Email", "Chat", "Phone", "WhatsApp"], p=[0.38, 0.35, 0.1, 0.17]),
            "category": category,
            "priority": priority,
            "status": status,
            "agent_name": agent,
            "first_response_minutes": round(float(first), 1),
            "resolution_hours": round(float(hours), 1) if status == "Solved" else None,
            "solved_at": solved if status == "Solved" else None,
            "csat_score": csat,
            "sla_breached": "Yes" if first / 60 > sla_hours else "No",
        }
    )


for m in MONTHS:
    ids = live[m]
    for d in (m + timedelta(days=k) for k in range((min(month_end(m), END) - m).days + 1)):
        lam = len(ids) * 0.22 / 30 * {5: 0.5, 6: 0.25}.get(d.weekday(), 1.12)
        weights = dict(CATEGORIES)
        if REMINDERS_V2 <= d < REMINDERS_V2 + timedelta(days=45):
            weights["Reminders"] *= 2.2  # questions after the launch
        elif d >= REMINDERS_V2 + timedelta(days=45):
            weights["Reminders"] *= 0.7
        if d.month == 3:
            weights["GST and e-invoicing"] *= 1.6
        if d.year == 2026 and d.month in (4, 5):
            weights["Billing and payments"] *= 1.5  # price questions
        names = list(weights)
        for _ in range(rng.poisson(lam)):
            cat = pick(names, p=norm(list(weights.values())))
            pr = pick(["Urgent", "High", "Normal", "Low"], p=[0.05, 0.2, 0.55, 0.2])
            ticket(d, cat, pr, live_account(m))
        if d in (OUTAGE, OUTAGE + timedelta(days=1), OUTAGE + timedelta(days=2)):
            for _ in range({0: 640, 1: 310, 2: 110}[(d - OUTAGE).days]):
                pr = pick(["Urgent", "High", "Normal"], p=[0.35, 0.45, 0.2])
                ticket(d, "Billing and payments", pr, live_account(m), outage=True)
tickets.sort(key=lambda r: r["created_at"])
for k, row in enumerate(tickets, start=1):
    row["ticket_id"] = f"QST-{100000 + k}"
tick_df = pd.DataFrame(tickets)

# ── Account health (PostgreSQL), July to December 2026, as RevOps scores it each month ─────────────────────────────
fails = pay_df[pay_df["status"] == "Failed"].copy()
fails["month"] = pd.to_datetime(fails["attempted_at"]).dt.to_period("M").dt.to_timestamp().dt.date
tick_df["month"] = pd.to_datetime(tick_df["created_at"]).dt.to_period("M").dt.to_timestamp().dt.date
health_rows = []
use = pd.DataFrame(
    [
        (u["account"]["id"], date.fromisoformat(u["month"]["$date"][:10]), u["logins"], u["active_users"], u["seats"])
        for u in usage_docs
    ],
    columns=["account_id", "month", "logins", "active_users", "seats"],
)
use_map = {(r.account_id, r.month): r for r in use.itertuples()}
fail_map = fails.groupby(["account_id", "month"]).size().to_dict()
tick_map = tick_df.groupby(["account_id", "month"]).size().to_dict()
for r in mrr[mrr["month"] >= date(2026, 7, 1)].itertuples():
    a = acct_by_id[r.account_id]
    u = use_map.get((r.account_id, r.month))
    seat_use = (u.active_users / max(1, u.seats)) if u else 0.5
    usage_score = int(min(100, max(5, seat_use * 105 + rng.normal(0, 6))))
    recent_fails = sum(fail_map.get((r.account_id, add_months(r.month, -k)), 0) for k in range(3))
    payment_score = int(max(10, 100 - 28 * recent_fails + rng.normal(0, 4)))
    recent_tickets = sum(tick_map.get((r.account_id, add_months(r.month, -k)), 0) for k in range(3))
    support_score = int(max(15, min(100, 100 - 9 * max(0, recent_tickets - 1) + rng.normal(0, 5))))
    adoption = 100 if r.auto_reminders_v2 else 55
    score = round(0.45 * usage_score + 0.2 * payment_score + 0.2 * support_score + 0.15 * adoption)
    health_rows.append(
        {
            "month": r.month,
            "account_id": r.account_id,
            "health_score": int(score),
            "usage_score": usage_score,
            "payment_score": payment_score,
            "support_score": support_score,
            "adoption_score": adoption,
            "risk_band": "Healthy" if score >= 75 else "Watch" if score >= 60 else "At risk",
            "csm_email": email_of(a["csm_name"]),
        }
    )

# ── NPS survey responses (JSON) ────────────────────────────────────────────────────────────────────────────────────
COMMENTS = {
    "Promoter": [
        ("Reminders", "Auto-reminders 2.0 has cut our collection time by almost two weeks."),
        ("Reminders", "WhatsApp reminders work far better than email for our dealers."),
        ("GST e-invoicing", "E-invoices go straight to the portal, my accountant is very happy."),
        ("Ease of use", "Very easy for my staff, we were running in one afternoon."),
        ("Support", "Support team solved our template issue in the same call."),
        ("Payments", "Payment links have made UPI collection simple."),
        ("Reports", "Month end is so much faster now."),
        ("Ease of use", "Clean and simple, does exactly what we need."),
    ],
    "Passive": [
        ("Pricing", "Good product, but the new price is a bit high for a small shop."),
        ("Mobile app", "The mobile app needs bulk actions."),
        ("Reports", "Would like more custom reports."),
        ("Integrations", "Please add more bank feeds for reconciliation."),
        ("Ease of use", "Works fine. Some screens are slow at month end."),
        ("Reminders", "Reminders are useful, wish we could set different tones per customer."),
    ],
    "Detractor": [
        ("Pricing", "Price went up again and we only use the basic features."),
        ("Payments", "Card payments failed in August and our customers were charged late."),
        ("Support", "Waited two days for an answer on a billing issue."),
        ("Integrations", "Accounting export keeps breaking our ledger mapping."),
        ("GST e-invoicing", "E-invoice errors at the March year end cost us a lot of time."),
        ("Mobile app", "App logs me out every day."),
    ],
}
nps = []
for m in MONTHS:
    days_ok = (min(month_end(m), END) - m).days + 1
    for _ in range(int(rng.poisson(190 * days_ok / 30))):
        a = live_account(m)
        d = m + timedelta(days=int(rng.integers(0, days_ok)))
        mean = {"Starter": 7.0, "Growth": 7.8, "Scale": 8.3, "Enterprise": 8.1}[a["plan"]]
        if a["v2_since"] and a["v2_since"] < d:
            mean += 0.7
        if date(2026, 4, 1) <= d < date(2026, 6, 1):
            mean -= 0.6
        if OUTAGE <= d < date(2026, 9, 15):
            mean -= 1.3
        score = int(min(10, max(0, round(rng.normal(mean, 1.9)))))
        band = "Promoter" if score >= 9 else "Passive" if score >= 7 else "Detractor"
        topic, text = pick(COMMENTS[band])
        if band == "Detractor" and OUTAGE <= d < date(2026, 9, 15) and rng.random() < 0.6:
            topic, text = COMMENTS["Detractor"][1]
        if band == "Promoter" and topic == "Reminders" and not (a["v2_since"] and a["v2_since"] < d):
            topic, text = COMMENTS["Promoter"][3]
        if rng.random() < 0.35:
            text = ""
        nps.append(
            {
                "response_id": f"NPS-{len(nps) + 1:05d}",
                "submitted_at": work_time(d).isoformat(),
                "account_id": a["account_id"],
                "plan": a["plan"],
                "segment": a["segment"],
                "territory": a["territory"],
                "country": a["country"],
                "respondent_role": pick(
                    ["Owner", "Finance head", "Accountant", "Sales staff"], p=[0.35, 0.25, 0.3, 0.1]
                ),
                "score": score,
                "category": band,
                "topic": topic if text else None,
                "comment": text or None,
            }
        )

# ── Marketing attribution (SQLite) ─────────────────────────────────────────────────────────────────────────────────
CHANNEL_OF_SOURCE = {
    "Google search": "Google search",
    "LinkedIn Ads": "LinkedIn Ads",
    "Webinar": "Webinars",
    "Events and trade shows": "Events",
    "Content and SEO": "Content and SEO",
    "CA partner referral": "Partner program",
    "Website trial": "Google search",
    "Customer referral": "Referral program",
    "Outbound": "Email nurture",
}
campaigns = []


def campaign(name, channel, territory, start, end, budget, objective):
    campaigns.append(
        {
            "campaign_id": len(campaigns) + 1,
            "campaign_name": name,
            "channel": channel,
            "territory": territory,
            "start_date": start,
            "end_date": end,
            "budget_usd": budget,
            "objective": objective,
        }
    )


for terr in ("India North", "India South", "India West", "SEA"):
    s = START if terr != "SEA" else SEA_OPEN
    campaign(f"Always-on search - {terr}", "Google search", terr, s, END, 0, "Trials")
    campaign(f"Content and SEO - {terr}", "Content and SEO", terr, s, END, 0, "Trials")
    campaign(f"Referral program - {terr}", "Referral program", terr, s, END, 0, "Referrals")
    campaign(f"Partner program - {terr}", "Partner program", terr, s, END, 0, "Partner deals")
    campaign(f"Nurture emails - {terr}", "Email nurture", terr, s, END, 0, "Pipeline")
for y in (2025, 2026):
    campaign(
        f"FY-end invoicing rush {y}", "LinkedIn Ads", "All India", date(y, 2, 1), date(y, 3, 31), 38000, "Pipeline"
    )
    campaign(
        f"GST e-invoicing explainer webinars {y}",
        "Webinars",
        "All India",
        date(y, 1, 10),
        date(y, 3, 20),
        9000,
        "Pipeline",
    )
    campaign(
        f"Diwali offer: two months free {y}",
        "Google search",
        "All India",
        DIWALI_WEEKS[y - 2025][0] - timedelta(days=21),
        DIWALI_WEEKS[y - 2025][1],
        26000,
        "Trials",
    )
    campaign(f"CA partner meetups {y}", "Events", "All India", date(y, 7, 1), date(y, 9, 30), 21000, "Partner deals")
campaign(
    "SEA launch - Singapore and Kuala Lumpur", "LinkedIn Ads", "SEA", SEA_OPEN, date(2025, 9, 30), 45000, "Pipeline"
)
campaign("SEA retail invoicing roadshow", "Events", "SEA", date(2026, 3, 1), date(2026, 5, 31), 30000, "Pipeline")
campaign("Auto-reminders 2.0 launch", "LinkedIn Ads", "All", REMINDERS_V2, date(2026, 4, 15), 52000, "Upsell")
campaign("Auto-reminders 2.0 launch webinar", "Webinars", "All", REMINDERS_V2, date(2026, 3, 10), 6000, "Upsell")
campaign("Switch from spreadsheets", "Google search", "All India", date(2025, 8, 1), date(2025, 9, 30), 18000, "Trials")
campaign("Year-end close checklist ebook", "Content and SEO", "All", date(2026, 11, 15), END, 5000, "Trials")
for c in campaigns:
    if c["budget_usd"] == 0:
        c["budget_usd"] = {
            "Google search": 9000,
            "Content and SEO": 2500,
            "Referral program": 1800,
            "Partner program": 3000,
            "Email nurture": 900,
        }[c["channel"]] * 24
spend_rows = []
for c in campaigns:
    days = (c["end_date"] - c["start_date"]).days + 1
    per_day = c["budget_usd"] / days
    for k in range(days):
        d = c["start_date"] + timedelta(days=k)
        if d > END:
            break
        spend = per_day * rng.uniform(0.7, 1.3) * (1.3 if d.month == 3 else 1)
        cpm = {
            "Google search": 6,
            "LinkedIn Ads": 22,
            "Webinars": 0,
            "Events": 0,
            "Content and SEO": 0,
            "Referral program": 0,
            "Partner program": 0,
            "Email nurture": 0,
        }[c["channel"]]
        imps = int(spend / cpm * 1000) if cpm else 0
        spend_rows.append(
            {
                "spend_date": d.isoformat(),
                "campaign_id": c["campaign_id"],
                "spend_usd": round(spend, 2),
                "impressions": imps,
                "clicks": int(imps * rng.uniform(0.012, 0.03)),
            }
        )
won_by_lead = {}
for o in opps:
    if o["type"] == "New business" and o["stage"] == "Closed won":
        won_by_lead[o["company_name"]] = o["amount_arr_usd"]
touches = []
camp_by_channel: dict[str, list[dict]] = {}
for c in campaigns:
    camp_by_channel.setdefault(c["channel"], []).append(c)
for lead in leads:
    created = lead["created_at"].date()
    channel = CHANNEL_OF_SOURCE.get(lead["source"], "Google search")
    pool = [
        c
        for chs in camp_by_channel.values()
        for c in chs
        if c["start_date"] <= created <= c["end_date"]
        and (
            c["territory"] in (lead["territory"], "All")
            or (c["territory"] == "All India" and lead["country"] == "India")
        )
    ]
    main = [c for c in pool if c["channel"] == channel] or pool
    if not main:
        continue
    n = 1 + int(rng.poisson(0.9))
    chosen = [pick(main)] + [pick(pool) for _ in range(n - 1)]
    won = won_by_lead.get(lead["company_name"], 0.0) if lead["status"] == "Converted" else 0.0
    for k, c in enumerate(chosen):
        when = lead["created_at"] - timedelta(days=int(rng.integers(0, 20)) * k)
        touches.append(
            {
                "touch_id": len(touches) + 1,
                "lead_id": lead["lead_id"],
                "campaign_id": c["campaign_id"],
                "touched_at": when.isoformat(sep=" "),
                "touch_type": "First touch" if k == n - 1 else "Last touch" if k == 0 else "Middle touch",
                "became_mql": int(bool(lead["mql_date"])),
                "became_sql": int(bool(lead["sql_date"])),
                "won_arr_usd": round(won / n, 2) if won else 0.0,
            }
        )

# ── FY27 plan workbook (Excel, three sheets) ───────────────────────────────────────────────────────────────────────
DEPTS = {
    "Sales": (34, 3.6),
    "Customer success": (18, 1.6),
    "Support": (21, 1.2),
    "Product and engineering": (62, 6.2),
    "Marketing": (14, 2.8),
    "Finance and admin": (12, 1.1),
    "RevOps and data": (8, 0.9),
    "People and HR": (5, 0.5),
}
headcount, budget, quota_plan = [], [], []
for dept, (hc, _) in DEPTS.items():
    for q, label in enumerate(["Q1 FY27", "Q2 FY27", "Q3 FY27", "Q4 FY27"]):
        plan_hc = round(hc * (1 + 0.035 * q))
        actual = None if q == 3 else plan_hc - int(rng.integers(0, 3))
        headcount.append(
            {
                "department": dept,
                "fiscal_quarter": label,
                "planned_headcount": plan_hc,
                "actual_headcount": actual,
                "open_roles": None if actual is None else plan_hc - actual,
            }
        )
HEADS = {
    "Salaries": 0.72,
    "Software and cloud": 0.08,
    "Travel": 0.04,
    "Marketing programs": 0.0,
    "Office and facilities": 0.06,
    "Training": 0.02,
}
for k in range(12):
    mth = add_months(date(2026, 4, 1), k)
    for dept, (_, monthly_k) in DEPTS.items():
        for head, share in HEADS.items():
            b = monthly_k * 1000 * (share if head != "Marketing programs" else (0.9 if dept == "Marketing" else 0)) * 30
            if b <= 0:
                continue
            b = round(b * (1 + 0.01 * k), -2)
            actual = None
            if mth <= date(2026, 11, 1):
                actual = round(b * rng.normal(1.01, 0.07), -2)
                if dept == "Support" and mth == date(2026, 8, 1):
                    actual = round(actual * 1.22, -2)  # overtime and contractors after the outage
            budget.append({"month": mth, "department": dept, "cost_head": head, "budget_usd": b, "actual_usd": actual})
for terr in ("India North", "India South", "India West", "SEA"):
    for q, label in enumerate(["Q1 FY27", "Q2 FY27", "Q3 FY27", "Q4 FY27"]):
        reps_n = len([r for r in REPS if r[1] == "Account Executive" and r[2] == terr])
        new_q = (240000 if terr != "SEA" else 110000) * (1 + 0.08 * q) * (1.35 if q == 3 else 1)
        quota_plan.append(
            {
                "territory": terr,
                "fiscal_quarter": label,
                "quarter_start": add_months(date(2026, 4, 1), 3 * q),
                "new_arr_quota_usd": round(new_q, -3),
                "expansion_arr_quota_usd": round(new_q * 0.45, -3),
                "ramped_reps": reps_n,
            }
        )


# ── Write it all ───────────────────────────────────────────────────────────────────────────────────────────────────
def main() -> None:
    for sub in ("billing", "crm", "product", "files"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)
    plans = pd.DataFrame(
        [
            {
                "plan_name": n,
                "plan_tier": p["tier"],
                "base_price_usd": p["base"],
                "seat_price_usd": p["seat"],
                "base_price_from_apr_2026_usd": round(p["base"] * p["rise"], 2),
                "seat_price_from_apr_2026_usd": round(p["seat"] * p["rise"], 2),
                "min_seats": p["seats"][0],
                "max_seats": p["seats"][1],
            }
            for n, p in PLANS.items()
        ]
    )
    csms = pd.DataFrame(
        [{"csm_name": n, "csm_email": email_of(n), "territory": t or "All", "plans": ", ".join(p)} for n, t, p in CSMS]
    )
    acc = pd.DataFrame(
        [
            {
                "account_id": a["account_id"],
                "account_name": a["account_name"],
                "industry": a["industry"],
                "segment": a["segment"],
                "employees": a["employees"],
                "country": a["country"],
                "city": a["city"],
                "latitude": CITY[a["city"]][3],
                "longitude": CITY[a["city"]][4],
                "territory": a["territory"],
                "signup_date": a["signup_date"],
                "acquisition_channel": a["acquisition_channel"],
                "account_owner": a["account_owner"],
                "account_owner_email": email_of(a["account_owner"]) if a["account_owner"] else None,
                "csm_name": a["csm_name"],
                "csm_email": email_of(a["csm_name"]),
                "territory_manager_email": email_of(MANAGER[a["territory"]]),
                "contact_name": a["contact_name"],
                "contact_email": a["contact_email"],
                "contact_phone": a["contact_phone"],
                "tax_id_masked": a["tax_id_masked"],
                "billing_cycle": a["billing_cycle"],
                "payment_method": a["payment_method"],
                "billing_currency": a["currency"],
                "current_plan": a["plan"],
                "current_seats": a["seats"],
                "status": "Active" if a["active"] else "Churned",
                "auto_reminders_v2_since": a["v2_since"],
            }
            for a in accounts
        ]
    )
    sub_df = pd.DataFrame(subs)
    sub_df["mrr_usd"] = sub_df["mrr_usd"].round(2)
    health = pd.DataFrame(health_rows)
    billing = {
        "plans": plans,
        "customer_success_managers": csms,
        "accounts": acc,
        "subscriptions": sub_df,
        "mrr_monthly": mrr,
        "mrr_movements": mv[["movement_id", "month", "account_id", "movement_type", "reason", "plan", "plan_before",
                             "plan_after", "mrr_before", "mrr_after", "mrr_change", "auto_reminders_v2"]],
        "invoices": inv_df,
        "payments": pay_df,
        "account_health": health,
    }  # fmt: skip
    territories = pd.DataFrame(
        [
            {
                "territory_id": tid,
                "territory_name": name,
                "region": region,
                "manager_name": mgr,
                "manager_email": email_of(mgr),
                "opened_on": opened,
            }
            for tid, name, region, mgr, opened in TERRITORIES
        ]
    )
    reps = pd.DataFrame(
        [
            {
                "rep_id": k,
                "rep_name": n,
                "rep_email": email_of(n),
                "role": role,
                "territory": terr,
                "territory_manager_email": email_of(MANAGER[terr]),
                "phone": f"+91 90000 0{1100 + k:04d}",
                "hired_on": hired,
                "left_on": left,
            }
            for k, (n, role, terr, hired, left) in enumerate(REPS, start=1)
        ]
    )
    crm = {
        "territories": territories,
        "sales_reps": reps,
        "leads": pd.DataFrame(leads),
        "opportunities": pd.DataFrame(opps),
        "activities": pd.DataFrame(activities),
        "quotas": pd.DataFrame(quotas),
    }
    for group, tables in (("billing", billing), ("crm", crm)):
        for name, df in tables.items():
            df.to_parquet(OUT / group / f"{name}.parquet", index=False)
            print(group, name, len(df))
    for name, rows in (("usage_monthly", usage_docs), ("usage_daily", daily_docs), ("feature_events", feature_docs)):
        with open(OUT / "product" / f"{name}.jsonl", "w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, default=str) + "\n")
        print("product", name, len(rows))
    t = tick_df.drop(columns=["month"])
    t.to_csv(OUT / "files" / "support_tickets.csv", index=False)
    print("files support_tickets", len(t))
    with pd.ExcelWriter(OUT / "files" / "fy27_plan.xlsx", engine="openpyxl") as xw:
        pd.DataFrame(budget).to_excel(xw, sheet_name="Budget", index=False)
        pd.DataFrame(headcount).to_excel(xw, sheet_name="Headcount", index=False)
        pd.DataFrame(quota_plan).to_excel(xw, sheet_name="Sales quota", index=False)
    print("files fy27_plan", len(budget), len(headcount), len(quota_plan))
    (OUT / "files" / "nps_responses.json").write_text(json.dumps(nps, indent=1), encoding="utf-8")
    print("files nps_responses", len(nps))
    path = OUT / "files" / "marketing_attribution.sqlite"
    path.unlink(missing_ok=True)
    with sqlite3.connect(path) as db:
        cam = pd.DataFrame(campaigns)
        cam["start_date"] = cam["start_date"].astype(str)
        cam["end_date"] = cam["end_date"].astype(str)
        cam.to_sql("campaigns", db, index=False)
        pd.DataFrame(spend_rows).to_sql("campaign_spend", db, index=False)
        pd.DataFrame(touches).to_sql("touches", db, index=False)
    print("files marketing_attribution", len(campaigns), len(spend_rows), len(touches))
    # a short summary, to check the stories
    end = mrr[mrr["month"] == date(2026, 12, 1)]
    start = mrr[mrr["month"] == START]
    print("accounts Jan 2025", len(start), "ARR", round(start["mrr_usd"].sum() * 12))
    print("accounts Dec 2026", len(end), "ARR", round(end["mrr_usd"].sum() * 12))
    print(end.groupby("plan")["mrr_usd"].agg(["count", "sum"]))
    print(start.groupby("plan")["mrr_usd"].agg(["count", "sum"]))
    total = sum(len(df) for df in billing.values()) + sum(len(df) for df in crm.values())
    total += len(usage_docs) + len(daily_docs) + len(feature_docs) + len(t) + len(nps) + len(touches) + len(spend_rows)
    print("rows in all", total)


if __name__ == "__main__":
    main()
