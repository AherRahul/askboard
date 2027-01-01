"""Paylark Finance demo data: a made-up Indian digital lender and UPI payments app, 2025-01-01 to 2026-12-25.

Deterministic (one seeded generator), so every run makes the same company. Writes Parquet for the database tables
and the finished files, all under OUT:

  lending/   -> PostgreSQL paylark_lending  (zones, cities, borrowers, loan_applications, loans, emi_schedule,
                                             collection_actions, dpd_snapshots, vintage_curves, roll_rates)
  payments/  -> MySQL paylark_payments      (merchants, upi_transactions, settlements, disputes)
  app/       -> MongoDB paylark_app         (onboarding_events) as JSON lines
  files/     -> paylark_plan_fy.xlsx (disbursal targets, collections targets, opex budget, profit and loss),
                bnpl_partner_merchants.csv, fraud_rules.json

Stories built in, so the charts have something to say:
  - every March the financial-year-end push lifts personal and MSME loan disbursals;
  - Buy Now Pay Later spikes around Diwali (October 2025, November 2026);
  - Scorecard v4, a stricter underwriting model, goes live on 2026-04-01: approval rates fall, but the loans it
    approves go 30+ days past due far less often;
  - floods in the East zone in July and August 2026 push 30+ DPD up there; collections recover it by October;
  - Paylark Pay (merchant QR payments) launches on 2025-02-15 and grows; on 2026-06-14 the sponsor bank's UPI
    switch is down for three hours and the success rate falls for the day;
  - a fraud ring (shared phones, three partner shops in Thane, Surat and Mumbai, and 22 new QR merchants) runs
    from August 2026 until rule FR-031 stops it on 2026-09-18;
  - MSME loans are the winner: fastest growth, lowest delinquency; personal-loan rates slowly compress.

Usage: python generate.py [OUT]   (default /tmp/paylark)
"""

from __future__ import annotations

import calendar
import json
import math
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/paylark")
START = date(2025, 1, 1)
END = date(2026, 12, 25)  # the as-of day: nothing happens after it
PAY_LAUNCH = date(2025, 2, 15)  # Paylark Pay goes live
NEW_MODEL = date(2026, 4, 1)  # Scorecard v4, the stricter underwriting model
FLOOD_MONTHS = {(2026, 7), (2026, 8)}  # East zone floods
# East zone, by month: how much likelier an EMI is missed, and how much likelier a late borrower catches up. The
# floods stop payments in July and August; September is slow; relief camps bring the money back in October.
EAST_MISS = {(2026, 7): 6.0, (2026, 8): 6.0, (2026, 9): 1.8}
EAST_CURE = {(2026, 7): 0.35, (2026, 8): 0.35, (2026, 9): 0.8, (2026, 10): 2.8, (2026, 11): 1.6}
OUTAGE_DAY = date(2026, 6, 14)  # the sponsor bank's UPI switch is down 10:40 to 13:55
RING_START, FRAUD_RULE_DAY, RING_END = date(2026, 8, 4), date(2026, 9, 18), date(2026, 9, 30)
SCHEDULE_UNTIL = date(2027, 3, 31)  # the EMI schedule shows the next three months too
rng = np.random.default_rng(20261227)


def pick(seq, p=None, size=None):
    idx = rng.choice(len(seq), p=p, size=size)
    return [seq[i] for i in idx] if size is not None else seq[idx]


def norm(w):
    w = np.asarray(w, dtype=float)
    return w / w.sum()


def mdate(dt: datetime) -> dict[str, str]:
    """A MongoDB extended-JSON date. The app's times are India time; Mongo keeps UTC, so 5:30 comes off."""
    return {"$date": (dt - timedelta(hours=5, minutes=30)).strftime("%Y-%m-%dT%H:%M:%S.000Z")}


def month_start(d: date) -> date:
    return d.replace(day=1)


def add_months(d: date, n: int, day: int | None = None) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    year, month = d.year + y, m + 1
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(day or d.day, last))


def month_end(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def fy_label(d: date) -> str:
    """The Indian financial year a day falls in, as 'FY 2025-26'."""
    start = d.year if d.month >= 4 else d.year - 1
    return f"FY {start}-{str(start + 1)[2:]}"


# ── Geography ────────────────────────────────────────────────────────────────────────────────────────────────────────
# zone id, zone, zone business head, collections manager (the people whose email the row rules read)
ZONES = [
    (1, "North", "Amrita Saxena", "Manoj Pandey"),
    (2, "South", "Karthik Subramanian", "Sreeja Nair"),
    (3, "East", "Abhijit Das", "Debjani Ghosh"),
    (4, "West", "Sunil Rathore", "Sreeja Nair"),
    (5, "Central", "Alok Tiwari", "Manoj Pandey"),
]


def email_of(name: str) -> str:
    return name.lower().replace(" ", ".") + "@paylark.example"


# city, state, zone, latitude, longitude, retail weight, MSME weight
CITIES = [
    ("Delhi", "Delhi", "North", 28.61, 77.21, 10, 6),
    ("Gurugram", "Haryana", "North", 28.46, 77.03, 4, 2),
    ("Noida", "Uttar Pradesh", "North", 28.54, 77.39, 4, 3),
    ("Jaipur", "Rajasthan", "North", 26.91, 75.79, 5, 4),
    ("Lucknow", "Uttar Pradesh", "North", 26.85, 80.95, 5, 3),
    ("Chandigarh", "Chandigarh", "North", 30.73, 76.78, 3, 2),
    ("Ludhiana", "Punjab", "North", 30.90, 75.86, 3, 6),
    ("Kanpur", "Uttar Pradesh", "North", 26.45, 80.33, 3, 4),
    ("Dehradun", "Uttarakhand", "North", 30.32, 78.03, 2, 1),
    ("Agra", "Uttar Pradesh", "North", 27.18, 78.01, 2, 2),
    ("Bengaluru", "Karnataka", "South", 12.97, 77.59, 10, 6),
    ("Chennai", "Tamil Nadu", "South", 13.08, 80.27, 8, 5),
    ("Hyderabad", "Telangana", "South", 17.39, 78.49, 9, 5),
    ("Coimbatore", "Tamil Nadu", "South", 11.02, 76.96, 3, 5),
    ("Tiruppur", "Tamil Nadu", "South", 11.11, 77.34, 1, 4),
    ("Kochi", "Kerala", "South", 9.93, 76.27, 3, 2),
    ("Madurai", "Tamil Nadu", "South", 9.93, 78.12, 2, 2),
    ("Visakhapatnam", "Andhra Pradesh", "South", 17.69, 83.22, 3, 2),
    ("Vijayawada", "Andhra Pradesh", "South", 16.51, 80.65, 2, 2),
    ("Mysuru", "Karnataka", "South", 12.30, 76.64, 2, 1),
    ("Kolkata", "West Bengal", "East", 22.57, 88.36, 8, 4),
    ("Patna", "Bihar", "East", 25.59, 85.14, 4, 2),
    ("Bhubaneswar", "Odisha", "East", 20.30, 85.82, 3, 2),
    ("Guwahati", "Assam", "East", 26.14, 91.74, 3, 2),
    ("Ranchi", "Jharkhand", "East", 23.34, 85.31, 2, 1),
    ("Siliguri", "West Bengal", "East", 26.73, 88.40, 2, 1),
    ("Cuttack", "Odisha", "East", 20.46, 85.88, 2, 1),
    ("Mumbai", "Maharashtra", "West", 19.08, 72.88, 10, 6),
    ("Pune", "Maharashtra", "West", 18.52, 73.86, 7, 4),
    ("Thane", "Maharashtra", "West", 19.22, 72.98, 5, 3),
    ("Ahmedabad", "Gujarat", "West", 23.02, 72.57, 6, 7),
    ("Surat", "Gujarat", "West", 21.17, 72.83, 5, 7),
    ("Vadodara", "Gujarat", "West", 22.31, 73.18, 3, 3),
    ("Rajkot", "Gujarat", "West", 22.30, 70.80, 2, 4),
    ("Nashik", "Maharashtra", "West", 20.00, 73.79, 2, 2),
    ("Indore", "Madhya Pradesh", "Central", 22.72, 75.86, 4, 4),
    ("Bhopal", "Madhya Pradesh", "Central", 23.26, 77.41, 3, 2),
    ("Nagpur", "Maharashtra", "Central", 21.15, 79.09, 4, 3),
    ("Raipur", "Chhattisgarh", "Central", 21.25, 81.63, 2, 2),
    ("Jabalpur", "Madhya Pradesh", "Central", 23.18, 79.99, 2, 1),
]
CITY = {c[0]: c for c in CITIES}
RETAIL_W = norm([c[5] for c in CITIES])
MSME_W = norm([c[6] for c in CITIES])

# ── Partners (Buy Now Pay Later partner shops) ───────────────────────────────────────────────────────────────────────
PARTNER_KINDS = [
    ("Mobiles & electronics", ["Mobiles", "Mobile World", "Electronics", "Digital Hub", "Gadget Store"]),
    ("Home appliances", ["Appliances", "Home Needs", "Cool Corner"]),
    ("Furniture", ["Furniture", "Furnishings"]),
    ("Fashion & footwear", ["Fashion", "Footwear", "Trends"]),
    ("Education", ["Coaching Centre", "Skill Academy"]),
    ("Healthcare", ["Dental Care", "Eye Clinic"]),
    ("Two-wheeler accessories", ["Auto Accessories"]),
]
PARTNER_PREFIX = ["Shree", "New", "Royal", "City", "Sai", "Lucky", "Prime", "Annapurna", "Ganesh", "Laxmi",
                  "Krishna", "Balaji", "Om", "Jai Hind", "Modern", "Classic", "Vijay", "Apna"]  # fmt: skip
RING_PARTNERS = [  # the three shops the fraud ring worked through (August-September 2026)
    ("Galaxy Mobile Point", "Mobiles & electronics", "Thane"),
    ("Metro Gadgets Hub", "Mobiles & electronics", "Surat"),
    ("Star Phones and More", "Mobiles & electronics", "Mumbai"),
]


def make_partners() -> pd.DataFrame:
    rows, seen = [], set()
    kind_w = norm([30, 18, 10, 14, 8, 6, 4])
    while len(rows) < 45:
        k = rng.choice(len(PARTNER_KINDS), p=kind_w)
        category, words = PARTNER_KINDS[k]
        name = f"{pick(PARTNER_PREFIX)} {pick(words)}"
        city = CITIES[rng.choice(len(CITIES), p=RETAIL_W)]
        if name in seen:
            continue
        seen.add(name)
        # the first fourteen shops signed up in the second half of 2024, before the data starts
        joined = (
            date(2024, 6, 1) + timedelta(days=int(rng.integers(0, 200)))
            if len(rows) < 14
            else (date(2025, 1, 1) + timedelta(days=int(rng.integers(0, 520))))
        )
        rows.append((name, category, city[0], joined))
    rows = sorted(rows, key=lambda r: r[3])
    for name, category, city in RING_PARTNERS:
        rows.append((name, category, city, date(2026, 6, 8) + timedelta(days=int(rng.integers(0, 30)))))
    out = []
    for i, (name, category, city, onboarded) in enumerate(rows):
        c = CITY[city]
        ring = name in {r[0] for r in RING_PARTNERS}
        out.append(
            {
                "partner_id": f"PRT-{i + 1:03d}",
                "partner_name": name,
                "category": category,
                "city": city,
                "state": c[1],
                "zone_name": c[2],
                "onboarded_on": onboarded.isoformat(),
                "commission_pct": round(float(rng.choice([1.5, 2.0, 2.5, 3.0])), 1),
                "subvention_pct": round(float(rng.choice([0.0, 1.0, 2.0, 3.5])), 1),
                "monthly_gmv_target_inr": int(round(rng.lognormal(math.log(1_200_000), 0.6), -4)),
                "status": "Suspended" if ring else ("Paused" if rng.random() < 0.06 else "Live"),
                "latitude": round(c[3] + rng.normal(0, 0.03), 4),
                "longitude": round(c[4] + rng.normal(0, 0.03), 4),
            }
        )
    return pd.DataFrame(out)


# ── People: borrowers ────────────────────────────────────────────────────────────────────────────────────────────────
OCCUPATIONS = ["Salaried - private", "Salaried - government", "Self-employed professional", "Business owner",
               "Gig worker"]  # fmt: skip
BANDS = ["750+", "700-749", "650-699", "Below 650", "New to credit"]
GRADE_OF_BAND = {"750+": "A", "700-749": "B", "650-699": "C", "Below 650": "D", "New to credit": "E"}


def bureau_band(score: float | None) -> str:
    if score is None or np.isnan(score):
        return "New to credit"
    return "750+" if score >= 750 else "700-749" if score >= 700 else "650-699" if score >= 650 else "Below 650"


def income_band(income: float) -> str:
    if income < 25_000:
        return "Under ₹25k"
    if income < 50_000:
        return "₹25k-50k"
    if income < 100_000:
        return "₹50k-1L"
    return "Above ₹1L"


def pan_masked() -> str:
    return f"XXXXX{int(rng.integers(1000, 9999))}{chr(int(rng.integers(65, 91)))}"


def phone_masked() -> str:
    """The fictional +91 90000 0xxxx range, with two more digits hidden."""
    return f"+91 90000 0XX{int(rng.integers(10, 99))}"


# ── Daily volumes ────────────────────────────────────────────────────────────────────────────────────────────────────
DAYS = pd.date_range(START, END, freq="D")
T = np.arange(len(DAYS)) / (len(DAYS) - 1)
DOW = DAYS.day_of_week.to_numpy()
MONTH = DAYS.month.to_numpy()
DAY = DAYS.day.to_numpy()
WEEKDAY = np.array([1.0, 1.04, 1.04, 1.02, 1.0, 0.86, 0.62])[DOW]
DIWALI = [pd.Timestamp("2025-10-20"), pd.Timestamp("2026-11-08")]


def festive(amplitude: float, sigma_days: float = 13) -> np.ndarray:
    out = np.ones(len(DAYS))
    for peak in DIWALI:
        gap = (DAYS - peak).days.to_numpy()
        out += amplitude * np.exp(-0.5 * (gap / sigma_days) ** 2)
    return out


MARCH_PUSH = np.where(MONTH == 3, 1.28 + 0.45 * (DAY >= 20), 1.0)  # the financial-year-end push
MONSOON = np.where(np.isin(MONTH, [7, 8]), 0.93, 1.0)
DEC_LULL = np.where((MONTH == 12) & (DAY >= 22), 0.8, 1.0)
DAILY = {
    "Personal loan": 19.0 * (1 + 0.45 * T) * WEEKDAY * MARCH_PUSH * festive(0.25) * MONSOON * DEC_LULL,
    "BNPL": 15.0 * (1 + 0.7 * T) * WEEKDAY * festive(1.6) * DEC_LULL * np.where(MONTH == 3, 1.05, 1.0),
    "MSME loan": 3.1 * (1 + 1.6 * T) * WEEKDAY * MARCH_PUSH * MONSOON,
}

# approval chance by bureau band: Scorecard v3 (to March 2026) and v4 (from April 2026)
APPROVE = {
    "v3": {"750+": 0.86, "700-749": 0.7, "650-699": 0.46, "Below 650": 0.16, "New to credit": 0.36},
    "v4": {"750+": 0.83, "700-749": 0.58, "650-699": 0.24, "Below 650": 0.05, "New to credit": 0.2},
}
PRODUCT_APPROVE = {"Personal loan": 0.0, "BNPL": 0.1, "MSME loan": -0.12}
DECLINE_REASONS = {
    "750+": (["High FOIR", "Income not verified", "Bank statement mismatch", "Negative area"], [4, 3, 2, 1]),
    "700-749": (["High FOIR", "Income not verified", "Bank statement mismatch", "Recent enquiries"], [4, 3, 2, 2]),
    "650-699": (["Low bureau score", "High FOIR", "Recent enquiries", "Income not verified"], [5, 3, 2, 2]),
    "Below 650": (["Low bureau score", "Recent defaults", "High FOIR"], [6, 3, 1]),
    "New to credit": (["Thin credit file", "Income not verified", "Bank statement mismatch"], [5, 3, 2]),
}
CHANNELS = {
    "Personal loan": (["Paylark app", "Website", "DSA partner", "Paylark Pay cross-sell"], [52, 14, 20, 14]),
    "BNPL": (["Partner shop", "Paylark app", "Paylark Pay cross-sell"], [70, 18, 12]),
    "MSME loan": (["Field sales", "DSA partner", "Paylark Pay cross-sell", "Website"], [45, 30, 17, 8]),
}


def amount_for(product: str, day: date) -> float:
    if product == "Personal loan":
        return float(np.clip(round(rng.lognormal(math.log(150_000), 0.55), -3), 25_000, 1_000_000))
    if product == "BNPL":
        boost = 1.35 if day.month in (10, 11) else 1.0
        return float(np.clip(round(rng.lognormal(math.log(8_500 * boost), 0.6), -2), 1_500, 60_000))
    return float(np.clip(round(rng.lognormal(math.log(700_000), 0.55), -4), 200_000, 2_500_000))


def tenure_for(product: str) -> int:
    if product == "Personal loan":
        return int(pick([6, 12, 18, 24, 36], p=[0.08, 0.32, 0.24, 0.24, 0.12]))
    if product == "BNPL":
        return int(pick([3, 6], p=[0.62, 0.38]))
    return int(pick([12, 18, 24, 36], p=[0.22, 0.3, 0.33, 0.15]))


def rate_for(product: str, band: str, day: date, tenure: int) -> float:
    if product == "BNPL":
        return 0.0 if tenure == 3 else 18.0  # three months are free (the shop pays a subvention)
    if product == "Personal loan":
        t = (day - START).days / (END - START).days
        base = 24.0 - 3.5 * t  # competition slowly pushes personal-loan rates down
        premium = {"750+": -2.0, "700-749": 0.0, "650-699": 2.5, "Below 650": 4.0, "New to credit": 3.0}[band]
        return round(float(np.clip(base + premium + rng.normal(0, 0.6), 13.5, 30.0)), 2)
    premium = {"750+": -1.0, "700-749": 0.0, "650-699": 1.5, "Below 650": 2.5, "New to credit": 2.0}[band]
    return round(float(np.clip(19.0 + premium + rng.normal(0, 0.5), 15.0, 24.0)), 2)


def emi_of(principal: float, annual_rate: float, months: int) -> float:
    r = annual_rate / 1200
    if r == 0:
        return principal / months
    return principal * r * (1 + r) ** months / ((1 + r) ** months - 1)


def make_lending():
    """Applications, borrowers, loans, the EMI schedule, collections and the portfolio tables."""
    ring_devices = [f"DV-{int(rng.integers(10**7, 10**8 - 1)):08d}" for _ in range(38)]
    apps, borrowers = [], []
    by_zone_borrowers: dict[str, list[int]] = defaultdict(list)
    for i, day_ts in enumerate(DAYS):
        day = day_ts.date()
        model = "Scorecard v4" if day >= NEW_MODEL else "Scorecard v3"
        for product, lam in DAILY.items():
            n = int(rng.poisson(lam[i]))
            ring_n = 0
            if product == "BNPL" and RING_START <= day <= RING_END:
                ring_n = int(rng.poisson(3.0 if day < FRAUD_RULE_DAY else 2.5))

            for k in range(n + ring_n):
                ring = k >= n
                apps.append(_application(day, product, model, ring, ring_devices, borrowers, by_zone_borrowers))
    apps_df = pd.DataFrame(apps)
    apps_df.insert(0, "application_id", np.arange(1, len(apps_df) + 1))
    apps_df.insert(1, "application_ref", [f"APP-{d:%y%m}-{i:06d}" for d, i in zip(apps_df.applied_on,
                                                                                    apps_df.application_id,
                                                                                    strict=False)])  # fmt: skip
    borrowers_df = pd.DataFrame(borrowers)
    return apps_df, borrowers_df


def _new_borrower(day: date, product: str, ring: bool, borrowers: list, by_zone: dict) -> dict:
    if ring:
        city = CITY[pick([r[2] for r in RING_PARTNERS])]
    else:
        weights = MSME_W if product == "MSME loan" else RETAIL_W
        city = CITIES[rng.choice(len(CITIES), p=weights)]
    if product == "MSME loan":
        occupation = pick(["Business owner", "Self-employed professional"], p=[0.8, 0.2])
        income = float(round(rng.lognormal(math.log(140_000), 0.5), -3))
    else:
        occupation = pick(OCCUPATIONS, p=[0.46, 0.12, 0.12, 0.14, 0.16])
        income = float(round(rng.lognormal(math.log(46_000), 0.5), -3))
    score = float("nan") if (ring or rng.random() < 0.12) else float(np.clip(rng.normal(718, 52), 520, 880))
    row = {
        "borrower_id": len(borrowers) + 1,
        "customer_ref": f"PLC-{1_000_000 + len(borrowers) + 1}",
        "first_seen_on": day,
        "gender": pick(["Male", "Female"], p=[0.71, 0.29]),
        "age": int(np.clip(rng.normal(33 if product != "MSME loan" else 41, 7), 21, 62)),
        "occupation": occupation,
        "city": city[0],
        "state": city[1],
        "zone_name": city[2],
        "monthly_income": income,
        "income_band": income_band(income),
        "bureau_score": None if np.isnan(score) else round(score),
        "bureau_band": bureau_band(score),
        "pan_masked": pan_masked(),
        "phone_masked": phone_masked(),
        "kyc_mode": pick(["Aadhaar eKYC", "Video KYC", "DigiLocker", "In-person"], p=[0.46, 0.22, 0.24, 0.08]),
        "acquisition_channel": None,
    }
    borrowers.append(row)
    by_zone[row["zone_name"]].append(row["borrower_id"])
    return row


def _application(day, product, model, ring, ring_devices, borrowers, by_zone) -> dict:
    channel = "Partner shop" if ring else pick(CHANNELS[product][0], p=norm(CHANNELS[product][1]))
    if not ring and borrowers and rng.random() < 0.13:  # a returning customer
        b = borrowers[int(rng.integers(0, len(borrowers)))]
    else:
        b = _new_borrower(day, product, ring, borrowers, by_zone)
        b["acquisition_channel"] = channel
    band = b["bureau_band"]
    amount = amount_for(product, day)
    if ring:
        amount = float(round(rng.uniform(18_000, 35_000), -2))
    tenure = tenure_for(product)
    partner = None
    if product == "BNPL":
        partner = pick([r[0] for r in RING_PARTNERS]) if ring else None
    hour = int(pick(list(range(7, 24)), p=norm([1, 3, 5, 7, 8, 8, 7, 7, 7, 7, 7, 8, 9, 9, 7, 4, 2])))
    applied_at = datetime(day.year, day.month, day.day, hour, int(rng.integers(0, 60)), int(rng.integers(0, 60)))
    v = "v4" if model == "Scorecard v4" else "v3"
    p_ok = np.clip(APPROVE[v][band] + PRODUCT_APPROVE[product], 0.02, 0.97)
    auto_share = {"Personal loan": 0.55, "BNPL": 0.88, "MSME loan": 0.12}[product] + (0.17 if v == "v4" else 0)
    auto = rng.random() < auto_share
    if ring:
        caught = day >= FRAUD_RULE_DAY
        approved = (not caught) and rng.random() < 0.72
        auto = True
    else:
        caught = False
        approved = rng.random() < p_ok
    withdrawn = (not approved) and (not caught) and rng.random() < 0.07
    if caught:
        decision, reason = "Declined", "Fraud rule hit"
    elif withdrawn:
        decision, reason = "Withdrawn", "Applicant stopped at documents"
    elif approved:
        decision, reason = "Approved", "Auto-approved" if auto else "Approved after manual review"
    else:
        names, weights = DECLINE_REASONS[band]
        decision, reason = "Declined", pick(names, p=norm(weights))
        if rng.random() < 0.025:
            reason = "Fraud rule hit"
    if auto:
        hours = float(rng.uniform(0.02, 0.4))
    elif product == "MSME loan":
        hours = float(rng.gamma(3.0, 22.0)) * (0.8 if v == "v4" else 1.0)
    else:
        hours = float(rng.gamma(2.2, 9.0)) * (0.85 if v == "v4" else 1.0)
    if decision == "Withdrawn":
        hours = float(rng.uniform(12, 120))
    decided_at = applied_at + timedelta(hours=hours)
    status = {"Approved": "Disbursed", "Declined": "Declined", "Withdrawn": "Withdrawn"}[decision]
    take_up = {"Personal loan": 0.86, "BNPL": 0.93, "MSME loan": 0.85}[product]
    if decision == "Approved" and not ring and rng.random() > take_up:
        status = "Approved - not taken"
    if decided_at.date() > END:  # still being looked at on the as-of day
        decision, reason, status, decided_at, hours = "Pending", None, "In review", None, None
    return {
        "applied_at": applied_at,
        "applied_on": day,
        "borrower_id": b["borrower_id"],
        "product": product,
        "channel": channel,
        "partner_name": partner,
        "zone_name": b["zone_name"],
        "city": b["city"],
        "state": b["state"],
        "requested_amount": amount,
        "tenure_months": tenure,
        "bureau_score": b["bureau_score"],
        "bureau_band": band,
        "income_band": b["income_band"],
        "underwriting_model": model,
        "risk_grade": GRADE_OF_BAND[band],
        "auto_decision": bool(auto) if decision != "Pending" else None,
        "decision": decision,
        "decision_reason": reason,
        "decided_at": decided_at,
        "turnaround_hours": round(hours, 2) if hours is not None else None,
        "status": status,
        "device_id": pick(ring_devices) if ring else f"DV-{int(rng.integers(10**7, 10**8 - 1)):08d}",
        "fraud_ring": ring,
    }


def assign_partners(apps: pd.DataFrame, partners: pd.DataFrame) -> None:
    """BNPL applications not from the ring go through a live partner shop in their zone that had joined by then."""
    live = partners[~partners.partner_name.isin([r[0] for r in RING_PARTNERS])]
    weights = norm(rng.lognormal(0, 0.7, len(live)))
    by_zone = {z: live[live.zone_name == z] for z in live.zone_name.unique()}
    names = apps.partner_name.to_numpy(dtype=object)
    for idx in np.flatnonzero((apps["product"] == "BNPL").to_numpy() & pd.isna(apps.partner_name).to_numpy()):
        if apps.at[idx, "channel"] != "Partner shop":
            continue
        day = apps.at[idx, "applied_on"].isoformat()
        pool = by_zone.get(apps.at[idx, "zone_name"], live)
        pool = pool[pool.onboarded_on <= day]
        if pool.empty:
            pool = live[live.onboarded_on <= day]
        w = norm(weights[[live.index.get_loc(j) for j in pool.index]])
        names[idx] = pool.partner_name.iloc[rng.choice(len(pool), p=w)]
    apps["partner_name"] = names


LOAN_PREFIX = {"Personal loan": "PL", "BNPL": "BN", "MSME loan": "MS"}
AGENCIES = {"North": "Sarthi Recovery Services", "South": "Kaveri Collections", "East": "Brahmaputra Recoveries",
            "West": "Sahyadri Collections", "Central": "Narmada Recovery Agency"}  # fmt: skip


def make_loans(apps: pd.DataFrame, borrowers: pd.DataFrame):
    """Turn disbursed applications into loans and play each loan forward month by month."""
    disbursed = apps[apps.status == "Disbursed"].reset_index(drop=True)
    band_risk = {"750+": 0.007, "700-749": 0.015, "650-699": 0.028, "Below 650": 0.048, "New to credit": 0.033}
    product_risk = {"Personal loan": 1.0, "BNPL": 1.35, "MSME loan": 0.55}
    loans, emis, actions, states = [], [], [], []
    for row in disbursed.itertuples():
        loan_id = len(loans) + 1
        day = row.decided_at.date() + timedelta(days=int(rng.integers(0, 3)))
        day = min(day, END)
        product = row.product
        amount = float(row.requested_amount)
        if product != "BNPL" and rng.random() < 0.3:  # the offer is often lower than asked
            amount = float(round(amount * rng.uniform(0.6, 0.95), -3))
        tenure = int(row.tenure_months)
        rate = rate_for(product, row.bureau_band, day, tenure)
        emi = round(emi_of(amount, rate, tenure), 2)
        emi_day = int(pick([5, 10, 15], p=[0.5, 0.3, 0.2]))
        first_due = add_months(day, 1 if day.day <= 20 else 2, emi_day)
        fee = 199.0 if product == "BNPL" else round(amount * (0.02 if product == "Personal loan" else 0.015), 2)
        miss = band_risk[row.bureau_band] * product_risk[product] * (0.5 if day >= NEW_MODEL else 1.0)
        miss *= float(rng.lognormal(0, 0.45))
        ring = bool(row.fraud_ring)
        balance = amount
        r = rate / 1200
        arrears: list[int] = []  # installment numbers due and unpaid
        status, closed_on, written_off = "Active", None, 0.0
        loan_emis = []
        n = 0
        for n in range(1, tenure + 1):
            due = add_months(first_due, n - 1, emi_day)
            if due > SCHEDULE_UNTIL:
                break
            interest = round(balance * r, 2)
            principal = round(emi - interest, 2) if n < tenure else round(balance, 2)
            balance = max(0.0, round(balance - principal, 2))
            e = {
                "loan_id": loan_id,
                "installment_no": n,
                "due_date": due,
                "emi_amount": round(principal + interest, 2),
                "principal_component": principal,
                "interest_component": interest,
                "amount_paid": 0.0,
                "paid_on": None,
                "payment_mode": None,
                "days_late": None,
                "emi_status": "Due",
            }
            loan_emis.append(e)
            if due > END:
                continue
            k = len(arrears)
            east = row.zone_name == "East"
            p_miss = miss * (EAST_MISS.get((due.year, due.month), 1.0) if east else 1.0)
            if ring:
                p_miss = 0.9
            if k == 0:
                if rng.random() < p_miss:
                    arrears.append(n)
                else:
                    _pay(e, due, late=rng.random() < 0.06)
            else:
                cure = {1: 0.5, 2: 0.33, 3: 0.18}.get(k, 0.06)
                cure *= EAST_CURE.get((due.year, due.month), 1.0) if east else 1.0
                if ring:
                    cure = 0.0
                if rng.random() < cure:
                    paid_on = min(due + timedelta(days=int(rng.integers(0, 12))), END)
                    for old in arrears:
                        _pay(loan_emis[old - 1], paid_on, mode=pick(["UPI", "Payment link", "Cash - field collection"],
                                                                    p=[0.5, 0.3, 0.2]))  # fmt: skip
                    _pay(e, paid_on, mode="UPI")
                    arrears = []
                else:
                    arrears.append(n)
            # foreclosure: a few personal and MSME borrowers pay the whole loan off early
            if not arrears and product != "BNPL" and n < tenure - 1 and rng.random() < 0.011:
                status, closed_on = "Foreclosed", e["paid_on"] or due
                e["amount_paid"] = round(e["amount_paid"] + balance, 2)
                balance = 0.0
                break
            if len(arrears) >= 6:
                status = "Written off"
                written_off = balance + sum(loan_emis[a - 1]["principal_component"] for a in arrears)
                closed_on = min(due + timedelta(days=int(rng.integers(5, 20))), END)
                break
        # after the last instalment, a loan still behind keeps ageing each month until it pays up or is written off
        if status == "Active" and arrears and len(loan_emis) == tenure and loan_emis[-1]["due_date"] <= END:
            when = loan_emis[-1]["due_date"]
            while True:
                when = add_months(when, 1, emi_day)
                if when > END:
                    break
                dpd = (when - loan_emis[arrears[0] - 1]["due_date"]).days
                if dpd >= 180:
                    status, closed_on = "Written off", when
                    written_off = sum(loan_emis[a - 1]["principal_component"] for a in arrears)
                    break
                cure = 0.33 if dpd <= 60 else 0.18 if dpd <= 90 else 0.06
                if row.zone_name == "East":
                    key = (when.year, when.month)
                    cure *= EAST_CURE.get(key, 1.0)

                if not ring and rng.random() < cure:
                    paid_on = min(when + timedelta(days=int(rng.integers(0, 12))), END)
                    for old in arrears:
                        _pay(loan_emis[old - 1], paid_on, mode=pick(["UPI", "Payment link", "Cash - field collection"],
                                                                    p=[0.5, 0.3, 0.2]))  # fmt: skip
                    arrears = []
                    break
        # month-end states for the portfolio tables, from the month of disbursal to the as-of month
        paid_by: dict[int, date | None] = {x["installment_no"]: x["paid_on"] for x in loan_emis}
        m = month_start(day)
        while m <= month_start(END):
            cut = min(month_end(m), END)
            if closed_on and closed_on <= cut and status != "Active":
                states.append((loan_id, m, "Closed" if status == "Foreclosed" else "Written off", 0.0, 0))
                break
            due_list = [x for x in loan_emis if x["due_date"] <= cut]
            unpaid = [x for x in due_list if paid_by[x["installment_no"]] is None or paid_by[x["installment_no"]] > cut]
            outstanding = amount - sum(x["principal_component"] for x in due_list if x not in unpaid)
            if due_list and not unpaid and len(due_list) == tenure:
                states.append((loan_id, m, "Closed", 0.0, 0))
                break
            dpd = (cut - unpaid[0]["due_date"]).days if unpaid else 0
            states.append((loan_id, m, dpd_bucket(dpd), round(max(outstanding, 0.0), 2), dpd))
            m = add_months(m, 1, 1)
        # what the loan looks like on the as-of day
        due_now = [x for x in loan_emis if x["due_date"] <= END]
        unpaid_now = [x for x in due_now if x["paid_on"] is None]
        for x in unpaid_now:
            x["emi_status"] = "Overdue"
            x["days_late"] = (END - x["due_date"]).days
        if status == "Active" and due_now and len(due_now) == tenure and not unpaid_now:
            status, closed_on = "Closed", max(x["paid_on"] for x in due_now)
        dpd_now = (END - unpaid_now[0]["due_date"]).days if unpaid_now and status == "Active" else 0
        if status == "Written off":
            outstanding_now = 0.0
            for x in loan_emis:
                if x["emi_status"] == "Overdue":
                    x["emi_status"] = "Written off"
            loan_emis = [x for x in loan_emis if x["due_date"] <= closed_on]
        elif status in ("Closed", "Foreclosed"):
            outstanding_now = 0.0
            loan_emis = [x for x in loan_emis if x["paid_on"] is not None or x["due_date"] <= (closed_on or END)]
            loan_emis = [x for x in loan_emis if x["emi_status"] != "Due"]
        else:
            outstanding_now = amount - sum(x["principal_component"] for x in due_now if x["paid_on"] is not None)
        emis.extend(loan_emis)
        actions.extend(_collections(loan_id, row, loan_emis))
        loans.append(
            {
                "loan_id": loan_id,
                "loan_ref": f"{LOAN_PREFIX[product]}-{day:%y%m}-{loan_id:05d}",
                "application_id": int(row.application_id),
                "borrower_id": int(row.borrower_id),
                "product": product,
                "channel": row.channel,
                "partner_name": row.partner_name,
                "zone_name": row.zone_name,
                "city": row.city,
                "state": row.state,
                "disbursed_on": day,
                "vintage_month": month_start(day),
                "amount": amount,
                "tenure_months": tenure,
                "interest_rate": rate,
                "processing_fee": fee,
                "emi_amount": emi,
                "emi_day": emi_day,
                "risk_grade": row.risk_grade,
                "bureau_band": row.bureau_band,
                "underwriting_model": row.underwriting_model,
                "status": status,
                "closed_on": closed_on,
                "principal_outstanding": round(max(outstanding_now, 0.0), 2),
                "current_dpd": dpd_now,
                "dpd_bucket": "Closed"
                if status in ("Closed", "Foreclosed")
                else ("Written off" if status == "Written off" else dpd_bucket(dpd_now)),
                "is_npa": status == "Active" and dpd_now > 90,
                "written_off_amount": round(written_off, 2),
            }
        )
    loans_df = pd.DataFrame(loans)
    emi_df = pd.DataFrame(emis)
    emi_df.insert(0, "emi_id", np.arange(1, len(emi_df) + 1))
    act_df = pd.DataFrame(actions).sort_values(["action_date", "loan_id"]).reset_index(drop=True)
    act_df.insert(0, "action_id", np.arange(1, len(act_df) + 1))
    states_df = pd.DataFrame(states, columns=["loan_id", "month", "bucket", "outstanding", "dpd"])
    return loans_df, emi_df, act_df, states_df


def _pay(e: dict, on: date, late: bool = False, mode: str | None = None) -> None:
    if late:
        on = min(on + timedelta(days=int(rng.integers(1, 9))), END)
    e["amount_paid"] = e["emi_amount"]
    e["paid_on"] = on
    e["days_late"] = (on - e["due_date"]).days
    e["payment_mode"] = mode or pick(["NACH", "UPI Autopay", "UPI", "Net banking"], p=[0.52, 0.32, 0.11, 0.05])
    e["emi_status"] = "Paid on time" if e["days_late"] <= 0 else "Paid late"


def dpd_bucket(dpd: int) -> str:
    if dpd <= 0:
        return "Current"
    if dpd <= 30:
        return "1-30"
    if dpd <= 60:
        return "31-60"
    if dpd <= 90:
        return "61-90"
    return "90+"


def _collections(loan_id: int, row, loan_emis: list[dict]) -> list[dict]:
    """Calls, field visits and notices for each month a loan was behind, and what came of them."""
    out = []
    zone, city = row.zone_name, row.city
    for e in loan_emis:
        if e["due_date"] > END:
            break
        late_days = (e["paid_on"] - e["due_date"]).days if e["paid_on"] else (END - e["due_date"]).days
        if late_days < 3:
            continue
        cured_on = e["paid_on"]
        flood = zone == "East" and (e["due_date"].year, e["due_date"].month) in FLOOD_MONTHS
        dpd_guess = late_days
        n_calls = int(rng.integers(1, 4))
        for c in range(n_calls):
            when = e["due_date"] + timedelta(days=3 + 4 * c + int(rng.integers(0, 3)))
            if when > END or (cured_on and when >= cured_on):
                break
            if flood and rng.random() < 0.45:
                outcome = "Could not reach - flooding"
            else:
                outcome = pick(["No answer", "Promise to pay", "Refused", "Wrong number", "Call back later"],
                               p=[0.36, 0.3, 0.1, 0.06, 0.18])  # fmt: skip
            promise = outcome == "Promise to pay"
            promise_date = when + timedelta(days=int(rng.integers(2, 9))) if promise else None
            kept = bool(promise and cured_on is not None and cured_on <= promise_date + timedelta(days=3))
            out.append(_action(loan_id, zone, city, when, "Call", "Tele-calling, Mumbai hub",
                               min(dpd_guess, (when - e["due_date"]).days), outcome,
                               e["emi_amount"] if promise else None, promise_date, kept if promise else None,
                               0.0))  # fmt: skip
        if late_days > 25:
            when = e["due_date"] + timedelta(days=int(rng.integers(18, 28)))
            if when <= END and not (cured_on and when >= cured_on):
                outcome = "Could not reach - flooding" if flood and rng.random() < 0.6 else pick(
                    ["Met borrower", "Promise to pay", "Door locked", "Part paid", "Refused"],
                    p=[0.25, 0.32, 0.18, 0.15, 0.1])  # fmt: skip
                part = round(e["emi_amount"] * rng.uniform(0.3, 0.7), 0) if outcome == "Part paid" else 0.0
                team = AGENCIES[zone] if rng.random() < 0.4 else f"Field team, {zone}"
                out.append(_action(loan_id, zone, city, when, "Field visit", team, (when - e["due_date"]).days,
                                   outcome, None, None, None, part))  # fmt: skip
        if late_days > 95 and rng.random() < 0.35:
            when = e["due_date"] + timedelta(days=int(rng.integers(95, 110)))
            if when <= END:
                out.append(_action(loan_id, zone, city, when, "Legal notice", "Legal, Mumbai",
                                   (when - e["due_date"]).days, "Notice sent", None, None, None, 0.0))  # fmt: skip
        if cured_on and cured_on <= END and late_days >= 3:
            out.append(_action(loan_id, zone, city, cured_on, "Payment received",
                               "Field team, " + zone if e["payment_mode"] == "Cash - field collection"
                               else "Tele-calling, Mumbai hub",
                               late_days, "Paid", None, None, None, e["emi_amount"]))  # fmt: skip
    return out


def _action(loan_id, zone, city, when, kind, team, dpd, outcome, promised, promise_date, kept, recovered):
    return {
        "loan_id": loan_id,
        "zone_name": zone,
        "city": city,
        "action_date": when,
        "action_type": kind,
        "agent_team": team,
        "dpd_at_action": int(max(dpd, 0)),
        "outcome": outcome,
        "promised_amount": promised,
        "promise_date": promise_date,
        "promise_kept": kept,
        "amount_recovered": float(recovered or 0.0),
    }


BUCKET_ORDER = {"Current": 1, "1-30": 2, "31-60": 3, "61-90": 4, "90+": 5, "Closed": 6, "Written off": 7}


def portfolio_tables(loans: pd.DataFrame, states: pd.DataFrame):
    """The month-end DPD snapshot, vintage curves and roll rates, all from the loans' month-end states."""
    info = loans.set_index("loan_id")[["product", "zone_name", "vintage_month", "amount"]]
    st = states.join(info, on="loan_id")
    open_ = st[~st.bucket.isin(["Closed", "Written off"])]
    snap = (
        open_.groupby(["month", "zone_name", "product", "bucket"])
        .agg(loans=("loan_id", "count"), principal_outstanding=("outstanding", "sum"))
        .reset_index()
        .rename(columns={"month": "snapshot_month", "bucket": "dpd_bucket"})
    )
    snap["bucket_order"] = snap.dpd_bucket.map(BUCKET_ORDER)
    snap["principal_outstanding"] = snap.principal_outstanding.round(2)
    # vintage curves: of the loans disbursed in a month, how many had been 30+ days late by each month on book
    st = st.sort_values(["loan_id", "month"])
    st["mob"] = st.groupby("loan_id").cumcount()
    st["hit"] = (st.dpd > 30).astype(int)
    st["ever"] = st.groupby("loan_id").hit.cummax()
    rows = []
    max_mob = {}
    for vm in sorted(loans.vintage_month.unique()):
        span = (END.year - vm.year) * 12 + END.month - vm.month
        max_mob[vm] = span
    # carry each loan's last state forward (a closed or written-off loan stays as it was)
    ever_by = st.pivot_table(index="loan_id", columns="mob", values="ever", aggfunc="max")
    ever_by = ever_by.reindex(columns=range(0, 24)).ffill(axis=1).fillna(0)
    ever_by = ever_by.join(info)
    for (vm, product, zone), grp in ever_by.groupby(["vintage_month", "product", "zone_name"]):
        for mob in range(1, max_mob[vm] + 1):
            hit = grp[mob] > 0
            rows.append(
                {
                    "vintage_month": vm,
                    "product": product,
                    "zone_name": zone,
                    "months_on_book": mob,
                    "loans_disbursed": len(grp),
                    "amount_disbursed": round(float(grp.amount.sum()), 2),
                    "loans_30_plus": int(hit.sum()),
                    "amount_30_plus": round(float(grp.amount[hit].sum()), 2),
                }
            )
    vintage = pd.DataFrame(rows)
    # roll rates: where each loan's bucket at one month-end went by the next
    st["prev_bucket"] = st.groupby("loan_id").bucket.shift(1)
    rolls = st.dropna(subset=["prev_bucket"])
    rolls = rolls[~rolls.prev_bucket.isin(["Closed", "Written off"])]
    roll = (
        rolls.groupby(["month", "product", "zone_name", "prev_bucket", "bucket"])
        .agg(loans=("loan_id", "count"), principal_outstanding=("outstanding", "sum"))
        .reset_index()
        .rename(columns={"month": "snapshot_month", "prev_bucket": "from_bucket", "bucket": "to_bucket"})
    )
    roll["principal_outstanding"] = roll.principal_outstanding.round(2)
    return snap, vintage, roll


# ── Paylark Pay ──────────────────────────────────────────────────────────────────────────────────────────────────────
MERCHANT_CATS = {
    # category: (share of merchants, median ticket in rupees, ticket spread)
    "Grocery & kirana": (0.27, 260, 0.7),
    "Restaurants & cafes": (0.15, 420, 0.6),
    "Pharmacy": (0.09, 380, 0.6),
    "Fuel": (0.05, 650, 0.5),
    "Mobiles & electronics": (0.07, 2_400, 0.9),
    "Fashion & footwear": (0.1, 1_150, 0.7),
    "Education": (0.04, 3_200, 0.8),
    "Healthcare": (0.05, 850, 0.7),
    "Bill payments & recharge": (0.08, 520, 0.6),
    "Travel & transport": (0.05, 1_400, 0.8),
    "Sweets & bakery": (0.05, 340, 0.6),
}
SHOP_WORDS = {
    "Grocery & kirana": ["General Store", "Kirana", "Provision Store", "Supermart", "Daily Needs"],
    "Restaurants & cafes": ["Cafe", "Bhojanalaya", "Restaurant", "Dhaba", "Tiffin Centre"],
    "Pharmacy": ["Medicals", "Pharmacy", "Chemists"],
    "Fuel": ["Fuel Station", "Petroleum"],
    "Mobiles & electronics": ["Mobiles", "Electronics", "Mobile Care"],
    "Fashion & footwear": ["Fashions", "Footwear", "Saree Centre", "Garments"],
    "Education": ["Tuition Classes", "Academy", "Coaching"],
    "Healthcare": ["Clinic", "Diagnostics", "Dental Care"],
    "Bill payments & recharge": ["Recharge Point", "Seva Kendra", "Online Services"],
    "Travel & transport": ["Tours & Travels", "Travels"],
    "Sweets & bakery": ["Sweets", "Bakery", "Mithai Bhandar"],
}
SHOP_PREFIX = ["Sharma", "Gupta", "Patel", "Reddy", "Iyengar", "Agarwal", "Singh", "Jain", "Shah", "Naidu", "Rao",
               "Yadav", "Mishra", "Banerjee", "Das", "Pillai", "Menon", "Kamath", "Bhat", "Joshi", "Thakur", "Sethi",
               "Shree Ganesh", "Sai Krupa", "Annapurna", "Maa Durga", "Balaji", "Om Sai", "New India", "Hari Om",
               "Jai Mata Di", "Royal", "Classic", "Taj", "Krishna", "Mahalaxmi", "Vinayak", "Ambika",
               "Gurukripa"]  # fmt: skip
BANKS = ["State Bank of India", "HDFC Bank", "ICICI Bank", "Axis Bank", "Kotak Mahindra Bank", "Bank of Baroda",
         "Punjab National Bank", "Canara Bank", "Union Bank of India", "IDFC FIRST Bank", "IndusInd Bank",
         "Yes Bank", "Other banks"]  # fmt: skip
BANK_W = norm([26, 14, 11, 8, 6, 7, 7, 5, 5, 3, 3, 3, 2])
BANK_TECH_FAIL = np.array([1.0, 0.7, 0.75, 0.8, 0.8, 1.1, 1.15, 1.1, 1.05, 0.85, 0.9, 1.0, 1.3])
APPS = ["Paylark Pay", "PhonePe", "Google Pay", "Paytm", "BHIM", "Other UPI apps"]
FAIL_REASONS = (["Insufficient funds", "Wrong UPI PIN", "Bank server busy", "Timed out", "Daily limit exceeded",
                 "Risk declined"], [30, 22, 20, 14, 8, 6])  # fmt: skip
N_TXN = 136_000


def make_payments(partners: pd.DataFrame):
    pay_days = pd.date_range(PAY_LAUNCH, END, freq="D")
    t = np.arange(len(pay_days))
    # an S-shaped climb from launch, a weekly rhythm, salary days and Diwali
    trend = 1 / (1 + np.exp(-(t - 300) / 95))
    dow = np.array([0.97, 0.95, 0.96, 0.98, 1.04, 1.12, 1.0])[pay_days.day_of_week.to_numpy()]
    salary = np.where(pay_days.day.to_numpy() <= 5, 1.12, 1.0)
    fest = np.ones(len(pay_days))
    for peak in DIWALI:
        gap = (pay_days - peak).days.to_numpy()
        fest += 0.55 * np.exp(-0.5 * (gap / 10) ** 2)
    lam = (0.04 + trend) * dow * salary * fest
    counts = rng.poisson(lam / lam.sum() * N_TXN)

    # merchants: onboarding grows with the app; the 22 ring merchants join in June and July 2026
    n_merchants = 2_150
    onboard_day = np.sort(rng.choice(len(pay_days), size=n_merchants, p=norm((0.08 + trend) ** 0.8)))
    cats = list(MERCHANT_CATS)
    cat_idx = rng.choice(len(cats), size=n_merchants, p=norm([MERCHANT_CATS[c][0] for c in cats]))
    city_idx = rng.choice(len(CITIES), size=n_merchants, p=RETAIL_W)
    merchants = []
    names_seen: set[str] = set()
    for i in range(n_merchants):
        cat = cats[cat_idx[i]]
        city = CITIES[city_idx[i]]
        for _ in range(20):
            name = f"{pick(SHOP_PREFIX)} {pick(SHOP_WORDS[cat])}"
            if f"{name}|{city[0]}" not in names_seen:
                break
            name = f"{name} {pick(['No. 2', 'Junction', 'Corner', 'Plaza', 'Market'])}"
        names_seen.add(f"{name}|{city[0]}")
        merchants.append((name, cat, city, pay_days[onboard_day[i]].date(), False))
    ring_cities = ["Thane", "Surat", "Mumbai"]
    for j in range(22):
        day = date(2026, 6, 15) + timedelta(days=int(rng.integers(0, 45)))
        city = CITY[ring_cities[j % 3]]
        name = f"{pick(['Sky', 'Nova', 'Zen', 'Apex', 'Fusion', 'Mega', 'Ultra'])} " \
               f"{pick(['Mobile', 'Gadget', 'Tech'])} " \
               f"{pick(['World', 'Zone', 'Point', 'Bazaar', 'Hub'])}"  # fmt: skip
        merchants.append((name, "Mobiles & electronics", city, day, True))
    m_rows = []
    for i, (name, cat, city, day, ring) in enumerate(merchants):
        tier = "Large" if (not ring and rng.random() < 0.06) else "Small"
        m_rows.append(
            {
                "merchant_id": i + 1,
                "merchant_code": f"PLM{100000 + i + 1}",
                "merchant_name": name,
                "category": cat,
                "city": city[0],
                "state": city[1],
                "zone_name": city[2],
                "latitude": round(city[3] + rng.normal(0, 0.04), 4),
                "longitude": round(city[4] + rng.normal(0, 0.04), 4),
                "onboarded_on": day,
                "qr_type": pick(["Static QR", "Soundbox", "Dynamic QR"], p=[0.5, 0.38, 0.12]),
                "merchant_tier": tier,
                "mdr_pct": 0.3 if tier == "Large" else 0.0,
                "kyc_status": "Full KYC" if tier == "Large" or rng.random() < 0.55 else "Small merchant KYC",
                "risk_tier": "High" if ring else pick(["Low", "Medium", "High"], p=[0.74, 0.22, 0.04]),
                "status": "Blocked" if ring else pick(["Active", "Dormant"], p=[0.88, 0.12]),
                "fraud_ring": ring,
            }
        )
    mer = pd.DataFrame(m_rows)
    activity = rng.lognormal(0, 1.0, len(mer)) * np.where(mer.merchant_tier == "Large", 6.0, 1.0)
    activity = activity * np.where(mer.status == "Dormant", 0.25, 1.0)
    onboard = pd.to_datetime(mer.onboarded_on).to_numpy()
    ring_mask = mer.fraud_ring.to_numpy()
    median = np.array([MERCHANT_CATS[c][1] for c in mer.category])
    spread = np.array([MERCHANT_CATS[c][2] for c in mer.category])
    ring_ids = np.flatnonzero(ring_mask)
    ring_payers = [f"DV-{int(rng.integers(10**7, 10**8 - 1)):08d}" for _ in range(40)]

    txns = []
    hours_w = norm([1, 0.5, 0.3, 0.2, 0.3, 0.8, 2, 4, 6, 7, 8, 9, 9, 8, 7, 7, 7, 8, 9, 10, 10, 8, 5, 2])
    app_share = np.array([0.24, 0.3, 0.27, 0.11, 0.04, 0.04])
    for d_i, day_ts in enumerate(pay_days):
        day = day_ts.date()
        n = int(counts[d_i])
        eligible = np.flatnonzero((onboard <= day_ts.to_datetime64()) & ~ring_mask)
        if n == 0 or len(eligible) == 0:
            continue
        chosen = eligible[rng.choice(len(eligible), size=n, p=norm(activity[eligible]))]
        if RING_START <= day < FRAUD_RULE_DAY:  # the ring's own payments, high value, from a few phones
            extra = ring_ids[onboard[ring_ids] <= day_ts.to_datetime64()]
            k = int(rng.poisson(16))
            if len(extra):
                chosen = np.concatenate([chosen, rng.choice(extra, size=k)])
        hours = rng.choice(24, size=len(chosen), p=hours_w)
        secs = rng.integers(0, 3600, size=len(chosen))
        amounts = np.round(rng.lognormal(np.log(median[chosen]), spread[chosen]), 0).clip(10, 100_000)
        banks = rng.choice(len(BANKS), size=len(chosen), p=BANK_W)
        # Paylark Pay's own share of payers grows as the app catches on
        share = app_share.copy()
        share[0] = 0.18 + 0.22 * d_i / len(pay_days)
        apps = rng.choice(len(APPS), size=len(chosen), p=norm(share))
        base_fail = 0.034 - 0.009 * d_i / len(pay_days)
        for j, m in enumerate(chosen):
            ts = datetime(day.year, day.month, day.day, int(hours[j])) + timedelta(seconds=int(secs[j]))
            ring = bool(ring_mask[m])
            amount = float(amounts[j])
            if ring:
                amount = float(round(rng.uniform(8_000, 45_000), -1))
            fail_p = base_fail * BANK_TECH_FAIL[banks[j]]
            outage = day == OUTAGE_DAY and (10 * 60 + 40) <= ts.hour * 60 + ts.minute <= (13 * 60 + 55)
            if outage:
                fail_p = 0.64
            failed = rng.random() < fail_p
            reason = None
            code = "00"
            if failed:
                if outage and rng.random() < 0.92:
                    reason = "Sponsor bank switch down"
                else:
                    reason = pick(FAIL_REASONS[0], p=norm(FAIL_REASONS[1]))
                code = {"Insufficient funds": "Z9", "Wrong UPI PIN": "ZM", "Bank server busy": "U30",
                        "Timed out": "U68", "Daily limit exceeded": "Z8", "Risk declined": "U16",
                        "Sponsor bank switch down": "U31"}[reason]  # fmt: skip
            status = "Failed" if failed else ("Reversed" if rng.random() < 0.002 else "Success")
            txns.append(
                (
                    ts,
                    int(m) + 1,
                    BANKS[banks[j]],
                    APPS[apps[j]],
                    amount,
                    status,
                    reason,
                    code,
                    pick(ring_payers) if ring else None,
                )
            )
    tx = pd.DataFrame(
        txns,
        columns=[
            "txn_ts",
            "merchant_id",
            "payer_bank",
            "payer_app",
            "amount",
            "status",
            "failure_reason",
            "response_code",
            "ring_device_id",
        ],
    )
    tx = tx.sort_values("txn_ts").reset_index(drop=True)
    tx.insert(0, "txn_id", np.arange(1, len(tx) + 1))
    tx.insert(1, "txn_ref", [f"{int(x):012d}" for x in rng.integers(10**11, 10**12 - 1, size=len(tx))])
    tx["txn_date"] = tx.txn_ts.dt.date
    tx["payer_device_os"] = rng.choice(["Android", "iOS"], size=len(tx), p=[0.86, 0.14])
    tx["is_fraud_ring"] = tx.ring_device_id.notna()
    tx = tx.drop(columns="ring_device_id")

    # settlements: each merchant is paid weekly (Monday) for the week's successful payments, less MDR and GST on it
    ok = tx[tx.status == "Success"].join(mer.set_index("merchant_id")[["mdr_pct", "fraud_ring"]], on="merchant_id")
    ok = ok.assign(week=pd.to_datetime(ok.txn_date).dt.to_period("W-SUN"))
    wk = ok.groupby(["merchant_id", "week"]).agg(
        txn_count=("txn_id", "count"),
        gross_amount=("amount", "sum"),
        mdr_pct=("mdr_pct", "first"),
        ring=("fraud_ring", "first"),
    )
    wk = wk.reset_index()
    wk["period_start"] = wk.week.dt.start_time.dt.date
    wk["period_end"] = wk.week.dt.end_time.dt.date
    wk["mdr_fee"] = (wk.gross_amount * wk.mdr_pct / 100).round(2)
    wk["gst_on_fee"] = (wk.mdr_fee * 0.18).round(2)
    wk["net_settled"] = (wk.gross_amount - wk.mdr_fee - wk.gst_on_fee).round(2)
    delay = np.where((wk.period_start <= OUTAGE_DAY) & (wk.period_end >= OUTAGE_DAY), 1, 0)
    delay = delay + np.where(rng.random(len(wk)) < 0.015, rng.integers(1, 4, len(wk)), 0)
    hold = wk.ring & (wk.period_end >= date(2026, 8, 24))
    wk["status"] = np.where(hold, "Held - fraud review", np.where(delay > 0, "Settled late", "Settled"))
    wk["settled_on"] = [pe + timedelta(days=1 + int(dl)) if not h else None
                        for pe, dl, h in zip(wk.period_end, delay, hold, strict=False)]  # fmt: skip
    wk["delay_days"] = pd.array(np.where(hold.to_numpy(), -1, delay), dtype="Int64")
    wk.loc[hold.to_numpy(), "delay_days"] = pd.NA
    wk = wk[wk.period_end < END].sort_values(["period_start", "merchant_id"]).reset_index(drop=True)
    wk.insert(0, "settlement_id", np.arange(1, len(wk) + 1))
    wk.insert(
        1, "settlement_ref", [f"STL-{p:%y%m%d}-{m:05d}" for p, m in zip(wk.period_end, wk.merchant_id, strict=False)]
    )
    settlements = wk.drop(columns=["week", "mdr_pct", "ring"])

    # disputes: a few customers complain; the ring's payments come back as fraud chargebacks
    success = tx[tx.status == "Success"]
    normal = success[~success.is_fraud_ring]
    picked = normal.sample(n=int(len(normal) * 0.0072), random_state=7)
    ring_tx = success[success.is_fraud_ring].sample(frac=0.7, random_state=8)
    rows = []
    for t_ in pd.concat([picked, ring_tx]).itertuples():
        ring = bool(t_.is_fraud_ring)
        raised = t_.txn_ts + timedelta(days=int(rng.integers(5, 26) if ring else rng.integers(0, 15)),
                                       hours=int(rng.integers(1, 9)))  # fmt: skip
        if raised.date() > END:
            continue
        kind = "Fraudulent transaction" if ring else pick(
            ["Amount debited, not credited", "Goods or service not received", "Duplicate payment",
             "Wrong amount charged", "Fraudulent transaction"], p=[0.38, 0.22, 0.16, 0.14, 0.1])  # fmt: skip
        tat = int(rng.gamma(2.0, 3.5)) + 1
        resolved = raised + timedelta(days=tat)
        if resolved.date() > END:
            status, resolved_on, tat = "Open", None, None
        elif ring:
            status, resolved_on = "Chargeback accepted", resolved.date()
        else:
            status = pick(["Refunded to customer", "Resolved for merchant", "Chargeback accepted"],
                          p=[0.55, 0.3, 0.15])  # fmt: skip
            resolved_on = resolved.date()
        rows.append(
            {
                "txn_id": int(t_.txn_id),
                "merchant_id": int(t_.merchant_id),
                "raised_at": raised.to_pydatetime(),
                "raised_on": raised.date(),
                "dispute_type": kind,
                "amount": float(t_.amount),
                "status": status,
                "resolved_on": resolved_on,
                "tat_days": tat,
                "fraud_ring": ring,
            }
        )
    disputes = pd.DataFrame(rows).sort_values("raised_at").reset_index(drop=True)
    disputes["tat_days"] = disputes.tat_days.astype("Int64")
    disputes.insert(0, "dispute_id", np.arange(1, len(disputes) + 1))
    disputes.insert(1, "dispute_ref", [f"DSP-{d:%y%m}-{i:05d}" for d, i in zip(disputes.raised_on,
                                                                               disputes.dispute_id,
                                                                               strict=False)])  # fmt: skip
    return mer, tx, settlements, disputes


# ── The app's onboarding events (MongoDB) ────────────────────────────────────────────────────────────────────────────
FUNNEL = ["app_install", "signup", "kyc_started", "kyc_completed", "bureau_pulled", "offer_shown", "offer_accepted"]
PHONES = {
    "Android": ["Redmi Note 13", "Samsung Galaxy M34", "Vivo Y28", "Realme Narzo 70", "OnePlus Nord CE4", "Oppo A79",
                "Poco X6", "Moto G54", "Samsung Galaxy A15", "iQOO Z9"],
    "iOS": ["iPhone 13", "iPhone 14", "iPhone 15", "iPhone 12"],
}  # fmt: skip


def app_version(day: date) -> str:
    """Releases: 3.8 at the start, 4.0 in July 2025 (new home), 4.2 in May 2026 (DigiLocker and video KYC)."""
    if day < date(2025, 4, 1):
        return "3.8.2"
    if day < date(2025, 7, 10):
        return "3.9.1"
    if day < date(2025, 12, 1):
        return "4.0.3"
    if day < date(2026, 5, 6):
        return "4.1.5"
    if day < date(2026, 10, 2):
        return "4.2.2"
    return "4.3.0"


def make_events() -> list[dict]:
    n_days = len(DAYS)
    lam = 30.0 * (1 + 0.6 * T) * WEEKDAY * festive(0.45) * DEC_LULL
    rows = []
    ring_devices = [f"DV-{int(rng.integers(10**7, 10**8 - 1)):08d}" for _ in range(38)]
    for i in range(n_days):
        day = DAYS[i].date()
        n = int(rng.poisson(lam[i]))
        ring_n = int(rng.poisson(3)) if RING_START <= day <= RING_END else 0

        for k in range(n + ring_n):
            ring = k >= n
            jid = f"J{day:%y%m%d}{k:04d}"
            os_ = "Android" if rng.random() < 0.88 else "iOS"
            city = CITIES[rng.choice(len(CITIES), p=RETAIL_W)] if not ring else CITY[pick(["Thane", "Surat", "Mumbai"])]
            ver = app_version(day)
            product = pick(["Personal loan", "BNPL", "MSME loan"], p=[0.5, 0.4, 0.1])
            channel = pick(["Organic", "Partner shop QR", "Referral", "Social ads", "Paylark Pay cross-sell"],
                           p=[0.32, 0.22, 0.14, 0.18, 0.14])  # fmt: skip
            # the 4.2 release (DigiLocker and video KYC) lifts KYC completion
            keep = [0.86, 0.78, 0.7 if ver < "4.2" else 0.83, 0.95, 0.62, 0.52]
            if ring:
                keep = [1, 1, 1, 1, 1, 0.8 if day < FRAUD_RULE_DAY else 0.0]
            t0 = datetime(day.year, day.month, day.day, int(rng.integers(8, 23)), int(rng.integers(0, 60)))
            device = {"os": os_, "model": pick(PHONES[os_]), "app_version": ver,
                      "device_id": pick(ring_devices) if ring
                      else f"DV-{int(rng.integers(10**7, 10**8 - 1)):08d}"}  # fmt: skip
            offer = None
            for step, event in enumerate(FUNNEL):
                ts = t0 + timedelta(minutes=int(step * rng.gamma(2, 3)) + step)
                doc = {
                    "journey_id": jid,
                    "event": event,
                    "step": step + 1,
                    "ts": mdate(ts),
                    "product_interest": product if not ring else "BNPL",
                    "channel": "Partner shop QR" if ring else channel,
                    "device": device,
                    "location": {"city": city[0], "state": city[1], "zone": city[2]},
                }
                if event == "kyc_completed":
                    doc["kyc_mode"] = pick(["Aadhaar eKYC", "DigiLocker", "Video KYC"],
                                           p=[0.7, 0.18, 0.12] if ver < "4.2" else [0.45, 0.33, 0.22])  # fmt: skip
                if event == "bureau_pulled":
                    doc["bureau_band"] = "New to credit" if ring else pick(BANDS, p=[0.3, 0.32, 0.18, 0.08, 0.12])
                if event == "offer_shown":
                    offer = {"amount": int(round(rng.lognormal(math.log(60_000), 0.9), -3)),
                             "rate_pct": round(float(rng.uniform(14, 28)), 1)}  # fmt: skip
                    doc["offer"] = offer
                if event == "offer_accepted" and offer:
                    doc["offer"] = offer
                if ring and event == "offer_accepted":
                    doc["risk_flags"] = ["shared_device", "new_to_credit"]
                rows.append(doc)
                if step < len(keep) and rng.random() > keep[step]:
                    break
    return rows


# ── Finance workbook, partner list and fraud rules ───────────────────────────────────────────────────────────────────
DEPARTMENTS = {
    "Technology": ["Cloud and hosting", "Software licences", "Engineering contractors"],
    "Collections": ["Tele-calling", "Field agencies", "Legal and recovery"],
    "Sales and partnerships": ["DSA commissions", "Partner incentives", "Field sales travel"],
    "Risk and credit": ["Bureau pulls", "KYC and verification", "Fraud tools"],
    "Marketing": ["Performance marketing", "Brand campaigns"],
    "Operations": ["Customer support", "Payments processing"],
    "People and admin": ["Office rent", "Training"],
    "Compliance and legal": ["Audit fees", "Legal counsel"],
}


def make_workbook(loans, emis, settlements, mer, snap):
    months = [add_months(date(2025, 4, 1), i, 1) for i in range(24)]  # FY 2025-26 and FY 2026-27
    last_actual = date(2026, 11, 1)  # December is not closed yet
    loans = loans.assign(month=pd.to_datetime(loans.disbursed_on).dt.to_period("M").dt.start_time.dt.date)
    actual = loans.groupby(["month", "zone_name", "product"]).amount.sum()
    targets = []
    for m in months:
        for zone in [z[1] for z in ZONES]:
            for product in ["Personal loan", "BNPL", "MSME loan"]:
                a = float(actual.get((m, zone, product), 0.0))
                # the plan was set before Scorecard v4 cut approvals, so April to June 2026 miss it
                base = a if m <= last_actual else float(actual.get((add_months(m, -12, 1), zone, product), 0.0)) * 1.3
                miss = 1.18 if date(2026, 4, 1) <= m <= date(2026, 6, 1) else 1.0
                target = round(base * miss * rng.uniform(0.96, 1.1) / 1e5) * 1e5
                if m.month == 3:
                    target = round(target * 1.05 / 1e5) * 1e5
                targets.append(
                    {
                        "month": m.strftime("%Y-%m"),
                        "financial_year": fy_label(m),
                        "zone_name": zone,
                        "product": product,
                        "target_amount": target,
                        "actual_amount": round(a, 2) if m <= last_actual else None,
                    }
                )
    # collections: how much of each month's EMIs were paid by the month's end, counting at most the EMI itself
    # (a payment that also clears arrears doesn't lift a month above 100%)
    e = emis.join(loans.set_index("loan_id")["zone_name"], on="loan_id")
    e = e[e.due_date <= date(2026, 11, 30)]
    e = e.assign(month=pd.to_datetime(e.due_date).dt.to_period("M").dt.start_time.dt.date)
    paid_on = pd.to_datetime(e.paid_on)
    m_end = pd.to_datetime(e.month) + pd.offsets.MonthEnd(0)
    e["paid_in_month"] = np.where(paid_on.notna() & (paid_on <= m_end), np.minimum(e.amount_paid, e.emi_amount), 0.0)

    coll = e.groupby(["month", "zone_name"]).agg(due=("emi_amount", "sum"), paid=("paid_in_month", "sum"))
    ctarget = []
    for m in months:
        for zone in [z[1] for z in ZONES]:
            due = float(coll.due.get((m, zone), 0.0)) if (m, zone) in coll.index else None
            paid = float(coll.paid.get((m, zone), 0.0)) if (m, zone) in coll.index else None
            ctarget.append(
                {
                    "month": m.strftime("%Y-%m"),
                    "financial_year": fy_label(m),
                    "zone_name": zone,
                    "emi_due_amount": round(due, 2) if due is not None and m <= last_actual else None,
                    "target_efficiency": 0.95 if zone != "East" else 0.93,
                    "collected_amount": round(paid, 2) if paid is not None and m <= last_actual else None,
                }
            )
    # opex (costs other than salaries) against budget; collections overspend in the flood months, fraud tools
    # after September. Sized so losses narrow towards break-even by late 2026.
    opex = []
    scale = {m: 1.0 + 0.008 * i for i, m in enumerate(months)}
    for m in months:
        for dept, heads in DEPARTMENTS.items():
            for head in heads:
                budget = round(rng.uniform(1.5, 6.5) * 1e5 * scale[m], -4)

                actual_ = budget * rng.normal(1.01, 0.06)
                if dept == "Collections" and m in (date(2026, 7, 1), date(2026, 8, 1), date(2026, 9, 1)):
                    actual_ *= 1.32
                if head == "Fraud tools" and m >= date(2026, 9, 1):
                    actual_ *= 1.45
                if head == "Performance marketing" and m.month in (10, 11):
                    actual_ *= 1.25
                opex.append(
                    {
                        "month": m.strftime("%Y-%m"),
                        "financial_year": fy_label(m),
                        "department": dept,
                        "cost_head": head,
                        "budget_amount": budget,
                        "actual_amount": round(actual_, -3) if m <= last_actual else None,
                    }
                )
    opex_df = pd.DataFrame(opex)
    # profit and loss: interest and fees from the loan book, payments revenue from MDR, credit cost from write-offs
    paid = emis[emis.paid_on.notna()].assign(
        month=pd.to_datetime(emis.paid_on.dropna()).dt.to_period("M").dt.start_time.dt.date
    )
    interest = paid.groupby("month").interest_component.sum()
    fees = loans.groupby("month").processing_fee.sum()
    mdr = settlements.assign(month=pd.to_datetime(settlements.period_end).dt.to_period("M").dt.start_time.dt.date)
    mdr = mdr.groupby("month").mdr_fee.sum()
    soundboxes = mer[mer.qr_type == "Soundbox"]
    wo = loans[loans.status == "Written off"].assign(
        month=pd.to_datetime(loans.closed_on.dropna()).dt.to_period("M").dt.start_time.dt.date
    )
    wo = wo.groupby("month").written_off_amount.sum()
    pnl = []
    for m in months:
        if m > last_actual:
            break
        disbursed = loans[loans.month <= m]
        aum = float(snap[snap.snapshot_month == m].principal_outstanding.sum())
        boxes = int((pd.to_datetime(soundboxes.onboarded_on) <= pd.Timestamp(m)).sum())
        rev_int = float(interest.get(m, 0.0))
        rev_fee = float(fees.get(m, 0.0)) + float(disbursed[disbursed.month == m].amount.sum()) * 0.004
        rev_pay = float(mdr.get(m, 0.0)) + boxes * 99.0
        cof = aum * 0.105 / 12
        credit = float(wo.get(m, 0.0)) * 0.6 + rev_int * 0.12
        op = float(opex_df[opex_df.month == m.strftime("%Y-%m")].actual_amount.sum())
        pnl.append(
            {
                "month": m.strftime("%Y-%m"),
                "financial_year": fy_label(m),
                "interest_income": round(rev_int, 2),
                "fee_income": round(rev_fee, 2),
                "payments_revenue": round(rev_pay, 2),
                "cost_of_funds": round(cof, 2),
                "credit_cost": round(credit, 2),
                "operating_expenses": round(op, 2),
                "profit_before_tax": round(rev_int + rev_fee + rev_pay - cof - credit - op, 2),
            }
        )
    return pd.DataFrame(targets), pd.DataFrame(ctarget), opex_df, pd.DataFrame(pnl)


FRAUD_RULES = [
    # id, name, what it checks, product, action, severity, created, owner
    ("FR-001", "Velocity: 3+ applications a day", "More than three loan applications from one PAN in 24 hours.",
     "All lending", "Decline", "High", "2025-01-06", "Ayesha Khan"),
    ("FR-004", "Mismatched name on bank account", "The name on the bank account differs from the KYC name.",
     "All lending", "Manual review", "Medium", "2025-01-06", "Ayesha Khan"),
    ("FR-007", "Bureau score jumped 120+ points", "A score that rose sharply in the last 60 days.",
     "Personal loan", "Manual review", "Medium", "2025-02-11", "Varun Bhatia"),
    ("FR-009", "Disposable email domain", "Sign-up email from a throwaway email service.", "All lending",
     "Manual review", "Low", "2025-02-11", "Ayesha Khan"),
    ("FR-012", "Location far from KYC address", "Phone location more than 300 km from the KYC address.",
     "All lending", "Manual review", "Medium", "2025-03-20", "Ayesha Khan"),
    ("FR-014", "Rooted or emulated phone", "The app runs on a rooted phone or an emulator.", "All lending",
     "Decline", "High", "2025-04-02", "Omkar Deshpande"),
    ("FR-015", "QR merchant: refund storm", "A merchant refunds more than 30% of a day's payments.", "Paylark Pay",
     "Hold settlement", "High", "2025-04-28", "Nikhil Fernandes"),
    ("FR-017", "QR merchant: odd-hours spike", "Five times the usual payments between midnight and 5 am.",
     "Paylark Pay", "Manual review", "Medium", "2025-05-15", "Nikhil Fernandes"),
    ("FR-018", "Same bank account, several borrowers", "One bank account used for disbursal to two or more "
     "borrowers.", "All lending", "Decline", "High", "2025-06-03", "Ayesha Khan"),
    ("FR-021", "Salary credit missing", "Salaried applicant with no salary credit in three months of statements.",
     "Personal loan", "Manual review", "Low", "2025-07-14", "Prakash Hegde"),
    ("FR-022", "GST turnover mismatch", "Declared MSME turnover is twice the GST returns.", "MSME loan",
     "Manual review", "Medium", "2025-08-01", "Prakash Hegde"),
    ("FR-024", "BNPL: basket far above the shop's normal", "A BNPL basket five times the partner shop's median.",
     "BNPL", "Manual review", "Medium", "2025-09-09", "Ayesha Khan"),
    ("FR-026", "Known fraud phone number", "The phone number is on the shared fraud list.", "All lending",
     "Decline", "High", "2025-10-02", "Ayesha Khan"),
    ("FR-027", "QR merchant: collect requests to new payers", "Many collect requests to payers never seen before.",
     "Paylark Pay", "Manual review", "Medium", "2026-01-19", "Nikhil Fernandes"),
    ("FR-028", "First EMI bounce on NACH", "The first NACH presentation bounced: call within a day.", "All lending",
     "Alert collections", "Low", "2026-02-02", "Debjani Ghosh"),
    ("FR-029", "Address in a negative area", "The pin code is on the credit team's negative list.", "All lending",
     "Decline", "Medium", "2026-04-01", "Ishita Chawla"),
    ("FR-030", "Income document edited", "The salary slip PDF was edited after it was made.", "Personal loan",
     "Decline", "High", "2026-05-12", "Ishita Chawla"),
    ("FR-031", "Same phone, 3+ applications in 7 days", "Three or more BNPL or loan applications from one phone in "
     "seven days, under any PAN.", "BNPL", "Decline", "Critical", "2026-09-18", "Ayesha Khan"),
    ("FR-032", "QR merchant: high-value payments in first 60 days", "A new merchant takes payments above ₹8,000 "
     "from a handful of payers.", "Paylark Pay", "Hold settlement", "High", "2026-09-22", "Nikhil Fernandes"),
    ("FR-033", "Partner shop: approval rate jump", "A partner shop's BNPL approvals jump 3x week on week.", "BNPL",
     "Manual review", "High", "2026-10-06", "Zoya Sheikh"),
]  # fmt: skip


def make_fraud_rules(apps: pd.DataFrame) -> list[dict]:
    out = []
    caught = int(((apps.decision_reason == "Fraud rule hit") & apps.fraud_ring).sum())
    for rid, name, check, scope, action, severity, created, owner in FRAUD_RULES:
        age_days = (END - date.fromisoformat(created)).days
        hits = int(rng.integers(4, 30) * age_days / 30)
        if rid == "FR-031":
            hits = caught + int(rng.integers(30, 60))
        if rid == "FR-032":
            hits = 22 + int(rng.integers(5, 15))
        confirmed = int(hits * rng.uniform(0.08, 0.35)) if action != "Decline" else int(hits * rng.uniform(0.5, 0.85))
        if rid == "FR-031":
            confirmed = caught
        out.append(
            {
                "rule_id": rid,
                "rule_name": name,
                "description": check,
                "product_scope": scope,
                "action": action,
                "severity": severity,
                "created_on": created,
                "owner": owner,
                "status": "Live" if rid != "FR-009" else "Retired",
                "hits_total": hits,
                "hits_last_30_days": int(hits * min(1.0, 30 / max(age_days, 30)) * rng.uniform(0.6, 1.4)),
                "confirmed_fraud": confirmed,
                "precision_pct": round(100 * confirmed / max(hits, 1), 1),
                "amount_saved_inr": int(round(confirmed * rng.uniform(18_000, 60_000), -3)),
            }
        )
    return out


# ── Build everything ─────────────────────────────────────────────────────────────────────────────────────────────────
def main() -> None:
    for sub in ("lending", "payments", "app", "files"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)
    partners = make_partners()
    apps, borrowers = make_lending()
    assign_partners(apps, partners)
    print("applications", len(apps), "borrowers", len(borrowers))
    loans, emis, actions, states = make_loans(apps, borrowers)
    print("loans", len(loans), "emis", len(emis), "actions", len(actions), "states", len(states))
    snap, vintage, roll = portfolio_tables(loans, states)
    print("snapshots", len(snap), "vintage", len(vintage), "roll", len(roll))
    mer, tx, settlements, disputes = make_payments(partners)
    print("merchants", len(mer), "txns", len(tx), "settlements", len(settlements), "disputes", len(disputes))
    events = make_events()
    print("events", len(events))
    targets, ctargets, opex, pnl = make_workbook(loans, emis, settlements, mer, snap)
    rules = make_fraud_rules(apps)

    zones = pd.DataFrame(
        [
            {
                "zone_id": zid,
                "zone_name": name,
                "zone_head": head,
                "zone_head_email": email_of(head),
                "collections_manager": coll,
                "collections_manager_email": email_of(coll),
            }
            for zid, name, head, coll in ZONES
        ]
    )
    cities = pd.DataFrame(
        [{"city": c[0], "state": c[1], "zone_name": c[2], "latitude": c[3], "longitude": c[4]} for c in CITIES]
    )
    apps = apps.drop(columns=["fraud_ring"])
    borrowers["bureau_score"] = borrowers.bureau_score.astype("Int64")
    apps["bureau_score"] = apps.bureau_score.astype("Int64")
    lending = {
        "zones": zones,
        "cities": cities,
        "borrowers": borrowers,
        "loan_applications": apps,
        "loans": loans,
        "emi_schedule": emis,
        "collection_actions": actions,
        "dpd_snapshots": snap,
        "vintage_curves": vintage,
        "roll_rates": roll,
    }
    payments = {
        "merchants": mer.drop(columns="fraud_ring"),
        "upi_transactions": tx,
        "settlements": settlements,
        "disputes": disputes.drop(columns="fraud_ring"),
    }
    total = 0
    for group, tables in (("lending", lending), ("payments", payments)):
        for name, df in tables.items():
            df.to_parquet(OUT / group / f"{name}.parquet", index=False)
            total += len(df)
            print(group, name, len(df))
    with open(OUT / "app" / "onboarding_events.jsonl", "w", encoding="utf-8") as fh:
        for row in events:
            fh.write(json.dumps(row, default=str) + "\n")
    total += len(events)
    with pd.ExcelWriter(OUT / "files" / "paylark_plan_fy.xlsx", engine="openpyxl") as xw:
        targets.to_excel(xw, sheet_name="Disbursal targets", index=False)
        ctargets.to_excel(xw, sheet_name="Collections targets", index=False)
        opex.to_excel(xw, sheet_name="Opex budget", index=False)
        pnl.to_excel(xw, sheet_name="Profit and loss", index=False)
    partners.to_csv(OUT / "files" / "bnpl_partner_merchants.csv", index=False)
    (OUT / "files" / "fraud_rules.json").write_text(json.dumps(rules, indent=1), encoding="utf-8")
    total += len(targets) + len(ctargets) + len(opex) + len(pnl) + len(partners) + len(rules)
    print("rows in all", total)
    print("done", OUT)


if __name__ == "__main__":
    main()
