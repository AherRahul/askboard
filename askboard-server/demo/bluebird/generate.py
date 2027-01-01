"""Bluebird Traders demo data: an Indian FMCG wholesale distributor, 2025-01-01 to 2026-12-25.

Deterministic (one seeded generator), so every run makes the same company. Writes Parquet for the database
tables and the finished files, all under OUT:

  sales/   -> PostgreSQL bluebird_sales   (regions, cities, sales_reps, customers, products, orders,
                                           order_items, payments, returns, sales_targets)
  ops/     -> MySQL bluebird_ops          (warehouses, suppliers, purchase_orders, po_lines,
                                           inventory_snapshots, stock_levels, shipments)
  engage/  -> MongoDB bluebird_engage     (support_tickets, app_events, product_reviews) as JSON lines
  files/   -> bluebird_hr.sqlite, marketing_spend_daily.csv, finance_budget_vs_actual.xlsx,
              product_catalog.json

Stories built in, so the charts have something to say: Diwali peaks (Oct/Nov), summer beverages, a monsoon
dip; ~18% growth a year; the ordering app launched 2025-03-15 and grows to about a third of orders; the
North-East (Guwahati warehouse) opens 2025-07-01; floods slow eastern deliveries in Jul-Aug 2026; supplier
Konkan Agro runs late in Aug 2026; a Crispo snack recall in May 2026 drives returns and tickets.

Usage: python generate.py [OUT]   (default /tmp/bluebird)
"""

from __future__ import annotations

import json
import math
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/bluebird")
START = date(2025, 1, 1)
END = date(2026, 12, 25)
DAYS = (END - START).days + 1
APP_LAUNCH = date(2025, 3, 15)
NE_OPEN = date(2025, 7, 1)
rng = np.random.default_rng(20261226)


def pick(seq, p=None, size=None):
    idx = rng.choice(len(seq), p=p, size=size)
    return [seq[i] for i in idx] if size is not None else seq[idx]


def norm(w):
    w = np.asarray(w, dtype=float)
    return w / w.sum()


def mdate(dt):
    """A MongoDB extended-JSON date, millisecond precision, UTC."""
    return {"$date": dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")}


def haversine(a_lat, a_lon, b_lat, b_lon):
    r = 6371.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


# ── Geography ──────────────────────────────────────────────────────────────────────────────────────
REGIONS = [
    (1, "North", "Rohit Malhotra"),
    (2, "South", "Kavya Iyer"),
    (3, "East", "Arindam Bose"),
    (4, "West", "Neha Kulkarni"),
    (5, "Central", "Vikram Choudhary"),
    (6, "North-East", "Pranjal Baruah"),
]
REGION_ID = {name: rid for rid, name, _ in REGIONS}

# city, state, region, lat, lon, population weight, warehouse code
CITIES = [
    ("Delhi", "Delhi", "North", 28.61, 77.21, 10, "DEL"),
    ("Gurugram", "Haryana", "North", 28.46, 77.03, 4, "DEL"),
    ("Noida", "Uttar Pradesh", "North", 28.54, 77.39, 4, "DEL"),
    ("Jaipur", "Rajasthan", "North", 26.91, 75.79, 5, "DEL"),
    ("Lucknow", "Uttar Pradesh", "North", 26.85, 80.95, 5, "DEL"),
    ("Chandigarh", "Chandigarh", "North", 30.73, 76.78, 3, "DEL"),
    ("Ludhiana", "Punjab", "North", 30.90, 75.86, 3, "DEL"),
    ("Dehradun", "Uttarakhand", "North", 30.32, 78.03, 2, "DEL"),
    ("Kanpur", "Uttar Pradesh", "North", 26.45, 80.33, 3, "DEL"),
    ("Bengaluru", "Karnataka", "South", 12.97, 77.59, 9, "BLR"),
    ("Mysuru", "Karnataka", "South", 12.30, 76.64, 2, "BLR"),
    ("Chennai", "Tamil Nadu", "South", 13.08, 80.27, 8, "MAA"),
    ("Coimbatore", "Tamil Nadu", "South", 11.02, 76.96, 3, "MAA"),
    ("Madurai", "Tamil Nadu", "South", 9.93, 78.12, 2, "MAA"),
    ("Kochi", "Kerala", "South", 9.93, 76.27, 3, "BLR"),
    ("Thiruvananthapuram", "Kerala", "South", 8.52, 76.94, 2, "MAA"),
    ("Hyderabad", "Telangana", "South", 17.39, 78.49, 8, "HYD"),
    ("Visakhapatnam", "Andhra Pradesh", "South", 17.69, 83.22, 3, "HYD"),
    ("Vijayawada", "Andhra Pradesh", "South", 16.51, 80.65, 2, "HYD"),
    ("Kolkata", "West Bengal", "East", 22.57, 88.36, 8, "CCU"),
    ("Bhubaneswar", "Odisha", "East", 20.30, 85.82, 3, "CCU"),
    ("Patna", "Bihar", "East", 25.59, 85.14, 4, "CCU"),
    ("Ranchi", "Jharkhand", "East", 23.34, 85.31, 2, "CCU"),
    ("Siliguri", "West Bengal", "East", 26.73, 88.40, 2, "CCU"),
    ("Mumbai", "Maharashtra", "West", 19.08, 72.88, 10, "BOM"),
    ("Pune", "Maharashtra", "West", 18.52, 73.86, 6, "BOM"),
    ("Thane", "Maharashtra", "West", 19.22, 72.98, 4, "BOM"),
    ("Nashik", "Maharashtra", "West", 20.00, 73.79, 2, "BOM"),
    ("Ahmedabad", "Gujarat", "West", 23.02, 72.57, 6, "AMD"),
    ("Surat", "Gujarat", "West", 21.17, 72.83, 4, "AMD"),
    ("Vadodara", "Gujarat", "West", 22.31, 73.18, 3, "AMD"),
    ("Goa", "Goa", "West", 15.50, 73.83, 2, "BOM"),
    ("Indore", "Madhya Pradesh", "Central", 22.72, 75.86, 4, "AMD"),
    ("Bhopal", "Madhya Pradesh", "Central", 23.26, 77.41, 3, "AMD"),
    ("Nagpur", "Maharashtra", "Central", 21.15, 79.09, 4, "BOM"),
    ("Raipur", "Chhattisgarh", "Central", 21.25, 81.63, 2, "HYD"),
    ("Guwahati", "Assam", "North-East", 26.14, 91.74, 4, "GAU"),
    ("Shillong", "Meghalaya", "North-East", 25.58, 91.89, 1, "GAU"),
    ("Agartala", "Tripura", "North-East", 23.83, 91.28, 1, "GAU"),
    ("Dibrugarh", "Assam", "North-East", 27.47, 94.91, 1, "GAU"),
]

WAREHOUSES = [
    (1, "BOM", "Bhiwandi DC", "Mumbai", "Maharashtra", 19.30, 73.06, 2025, 42000),
    (2, "DEL", "Gurugram DC", "Gurugram", "Haryana", 28.46, 77.03, 2025, 45000),
    (3, "BLR", "Hoskote DC", "Bengaluru", "Karnataka", 13.07, 77.80, 2025, 36000),
    (4, "MAA", "Sriperumbudur DC", "Chennai", "Tamil Nadu", 12.97, 79.95, 2025, 30000),
    (5, "CCU", "Dankuni DC", "Kolkata", "West Bengal", 22.68, 88.29, 2025, 30000),
    (6, "HYD", "Shamshabad DC", "Hyderabad", "Telangana", 17.24, 78.43, 2025, 32000),
    (7, "AMD", "Changodar DC", "Ahmedabad", "Gujarat", 22.93, 72.45, 2025, 28000),
    (8, "GAU", "Amingaon DC", "Guwahati", "Assam", 26.19, 91.68, 2025, 14000),
]
WH_BY_CODE = {w[1]: w for w in WAREHOUSES}

# ── People ─────────────────────────────────────────────────────────────────────────────────────────
FIRST_M = [
    "Aarav",
    "Vivaan",
    "Aditya",
    "Arjun",
    "Rohan",
    "Kabir",
    "Ishaan",
    "Siddharth",
    "Rahul",
    "Karan",
    "Nikhil",
    "Manish",
    "Suresh",
    "Ramesh",
    "Vikram",
    "Amit",
    "Sandeep",
    "Deepak",
    "Rajesh",
    "Anil",
    "Harish",
    "Gaurav",
    "Pranav",
    "Yash",
    "Tushar",
    "Varun",
    "Abhishek",
    "Sameer",
    "Imran",
    "Faisal",
    "Joseph",
    "Thomas",
    "Ravi",
    "Mohan",
    "Gopal",
    "Bhavesh",
    "Hitesh",
    "Debashish",
    "Subhash",
    "Lalit",
]
FIRST_F = [
    "Ananya",
    "Diya",
    "Aditi",
    "Priya",
    "Kavya",
    "Neha",
    "Pooja",
    "Sneha",
    "Riya",
    "Shreya",
    "Anjali",
    "Meera",
    "Lakshmi",
    "Divya",
    "Swati",
    "Nandini",
    "Ritika",
    "Isha",
    "Tanvi",
    "Pallavi",
    "Sunita",
    "Rekha",
    "Farah",
    "Sana",
    "Maria",
    "Deepa",
    "Geeta",
    "Bhavna",
    "Payal",
    "Ruchi",
]
LAST = [
    "Sharma",
    "Verma",
    "Gupta",
    "Agarwal",
    "Singh",
    "Patel",
    "Shah",
    "Mehta",
    "Iyer",
    "Nair",
    "Menon",
    "Reddy",
    "Rao",
    "Naidu",
    "Pillai",
    "Das",
    "Bose",
    "Ghosh",
    "Banerjee",
    "Mukherjee",
    "Kulkarni",
    "Deshpande",
    "Joshi",
    "Patil",
    "Chavan",
    "Yadav",
    "Mishra",
    "Tiwari",
    "Pandey",
    "Khan",
    "Qureshi",
    "Fernandes",
    "D'Souza",
    "Baruah",
    "Saikia",
    "Choudhary",
    "Malhotra",
    "Kapoor",
    "Bhatia",
    "Sethi",
    "Jain",
    "Bansal",
    "Mittal",
    "Chatterjee",
]


def person():
    female = rng.random() < 0.42
    first = pick(FIRST_F if female else FIRST_M)
    return f"{first} {pick(LAST)}", "Female" if female else "Male"


# ── Products ───────────────────────────────────────────────────────────────────────────────────────
# category: (brands, items [(name, pack, mrp)], season weights by month 1..12, gst %)
CATALOGUE = {
    "Beverages": (
        ["Tazza", "Nimbu Fresh", "Bluebird Select", "Chaiwala Co"],
        [
            ("Mango Drink", "1 L", 99),
            ("Lemon Soda", "600 ml", 40),
            ("Orange Juice", "1 L", 125),
            ("Masala Chai Premix", "500 g", 210),
            ("Instant Coffee", "200 g", 360),
            ("Green Tea", "100 bags", 299),
            ("Coconut Water", "1 L", 110),
            ("Rose Sharbat", "750 ml", 175),
            ("Energy Drink", "250 ml", 95),
            ("Buttermilk", "500 ml", 30),
        ],
        [0.8, 0.85, 1.05, 1.35, 1.55, 1.4, 0.95, 0.9, 0.95, 1.0, 0.95, 0.8],
        12,
    ),
    "Snacks": (
        ["Crispo", "Desi Crunch", "Bluebird Select"],
        [
            ("Masala Chips", "150 g", 50),
            ("Salted Peanuts", "200 g", 60),
            ("Bhujia", "400 g", 120),
            ("Cream Biscuits", "300 g", 70),
            ("Digestive Biscuits", "250 g", 85),
            ("Nachos", "150 g", 99),
            ("Roasted Makhana", "100 g", 150),
            ("Chocolate Cookies", "250 g", 110),
            ("Khakhra", "200 g", 90),
            ("Murukku", "250 g", 95),
        ],
        [0.9, 0.9, 0.95, 0.95, 0.95, 1.0, 1.05, 1.1, 1.15, 1.45, 1.4, 1.1],
        18,
    ),
    "Staples": (
        ["Kesariya", "Aamrit", "Bluebird Select"],
        [
            ("Basmati Rice", "5 kg", 650),
            ("Sona Masoori Rice", "10 kg", 720),
            ("Whole Wheat Atta", "10 kg", 480),
            ("Toor Dal", "1 kg", 165),
            ("Moong Dal", "1 kg", 150),
            ("Sugar", "5 kg", 245),
            ("Sunflower Oil", "5 L", 780),
            ("Mustard Oil", "1 L", 185),
            ("Besan", "1 kg", 110),
            ("Poha", "1 kg", 75),
        ],
        [1.0, 0.95, 1.05, 1.0, 0.95, 0.95, 0.9, 0.95, 1.0, 1.15, 1.15, 1.0],
        5,
    ),
    "Personal Care": (
        ["Glowa", "Pavitra", "Neelam"],
        [
            ("Herbal Shampoo", "340 ml", 245),
            ("Neem Face Wash", "150 ml", 160),
            ("Sandal Soap", "4 x 100 g", 180),
            ("Coconut Hair Oil", "500 ml", 210),
            ("Toothpaste", "200 g", 115),
            ("Body Lotion", "400 ml", 299),
            ("Talcum Powder", "300 g", 165),
            ("Hand Wash", "750 ml", 135),
            ("Sunscreen", "100 ml", 349),
            ("Shaving Cream", "100 g", 95),
        ],
        [1.15, 1.05, 1.0, 1.05, 1.15, 1.05, 0.95, 0.95, 0.95, 1.05, 1.1, 1.2],
        18,
    ),
    "Home Care": (
        ["Swachhi", "Neelam", "Bluebird Select"],
        [
            ("Detergent Powder", "4 kg", 520),
            ("Liquid Detergent", "2 L", 399),
            ("Dishwash Bar", "6 x 200 g", 120),
            ("Floor Cleaner", "1 L", 199),
            ("Toilet Cleaner", "1 L", 175),
            ("Glass Cleaner", "500 ml", 110),
            ("Garbage Bags", "30 pcs", 99),
            ("Mosquito Coil", "10 pcs", 65),
            ("Air Freshener", "240 ml", 225),
            ("Scrub Pads", "3 pcs", 45),
        ],
        [0.95, 0.95, 1.0, 1.0, 1.0, 1.1, 1.2, 1.15, 1.05, 1.25, 1.1, 0.95],
        18,
    ),
    "Dairy": (
        ["Dudhwala", "Aamrit"],
        [
            ("Ghee", "1 L", 640),
            ("Paneer", "200 g", 95),
            ("Butter", "500 g", 285),
            ("Curd", "400 g", 45),
            ("Cheese Slices", "200 g", 140),
            ("Milk Powder", "500 g", 260),
            ("Flavoured Milk", "200 ml", 35),
        ],
        [1.0, 0.95, 1.0, 1.05, 1.1, 1.05, 0.95, 0.95, 1.0, 1.2, 1.25, 1.05],
        5,
    ),
    "Spices": (
        ["Masala Mantra", "Kesariya"],
        [
            ("Garam Masala", "100 g", 85),
            ("Turmeric Powder", "200 g", 60),
            ("Red Chilli Powder", "200 g", 75),
            ("Coriander Powder", "200 g", 55),
            ("Kitchen King Masala", "100 g", 80),
            ("Biryani Masala", "50 g", 70),
            ("Cumin Seeds", "200 g", 110),
            ("Black Pepper", "100 g", 130),
        ],
        [1.0, 1.0, 1.05, 1.0, 0.95, 0.95, 0.95, 1.0, 1.05, 1.15, 1.15, 1.0],
        5,
    ),
}
CATEGORY_SHARE = {
    "Beverages": 0.15,
    "Snacks": 0.17,
    "Staples": 0.24,
    "Personal Care": 0.14,
    "Home Care": 0.13,
    "Dairy": 0.09,
    "Spices": 0.08,
}


def build_products():
    rows, pid = [], 0
    for cat, (brands, items, _, gst) in CATALOGUE.items():
        for brand in brands:
            for name, pack, mrp in items:
                if rng.random() < 0.18 and brand != "Bluebird Select":
                    continue  # not every brand makes every item
                pid += 1
                price = round(mrp * rng.uniform(0.76, 0.86), 2)  # trade price to the retailer
                if brand == "Bluebird Select":
                    price = round(price * 0.9, 2)
                margin = rng.uniform(0.12, 0.24) + (0.08 if brand == "Bluebird Select" else 0)
                launch = START - timedelta(days=int(rng.integers(200, 2000)))
                if rng.random() < 0.08:
                    launch = START + timedelta(days=int(rng.integers(60, DAYS - 90)))  # newer launches
                rows.append(
                    {
                        "product_id": pid,
                        "sku": f"BB-{cat[:3].upper()}-{pid:04d}",
                        "product_name": f"{brand} {name} {pack}",
                        "brand": brand,
                        "category": cat,
                        "pack_size": pack,
                        "mrp": float(mrp),
                        "unit_price": price,
                        "unit_cost": round(price * (1 - margin), 2),
                        "gst_rate": gst,
                        "launch_date": launch,
                        "is_private_label": brand == "Bluebird Select",
                        "is_active": True,
                    }
                )
    df = pd.DataFrame(rows)
    df["popularity"] = rng.pareto(1.6, len(df)) + 0.3
    return df


# ── Build everything ───────────────────────────────────────────────────────────────────────────────
def main() -> None:
    for sub in ("sales", "ops", "engage", "files"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)

    regions = pd.DataFrame(
        [
            {
                "region_id": r,
                "region_name": n,
                "region_head": h,
                "region_head_email": h.lower().replace(" ", ".") + "@bluebird.example",
            }
            for r, n, h in REGIONS
        ]
    )
    cities = pd.DataFrame(
        [
            {
                "city_id": i + 1,
                "city_name": c[0],
                "state": c[1],
                "region_id": REGION_ID[c[2]],
                "region_name": c[2],
                "latitude": c[3],
                "longitude": c[4],
                "warehouse_code": c[6],
            }
            for i, c in enumerate(CITIES)
        ]
    )
    city_weight = norm([c[5] for c in CITIES])

    warehouses = pd.DataFrame(
        [
            {
                "warehouse_id": w[0],
                "code": w[1],
                "warehouse_name": w[2],
                "city": w[3],
                "state": w[4],
                "latitude": w[5],
                "longitude": w[6],
                "capacity_pallets": w[8],
                "opened_on": NE_OPEN if w[1] == "GAU" else date(2019 + w[0] % 4, 4, 1),
            }
            for w in WAREHOUSES
        ]
    )

    # sales reps: 4-7 per region, one manager each
    reps = []
    for rid, rname, _head in REGIONS:
        n = 3 if rname == "North-East" else int(rng.integers(5, 8))
        for k in range(n):
            name, gender = person()
            joined = START - timedelta(days=int(rng.integers(90, 2500)))
            if rname == "North-East":
                joined = NE_OPEN - timedelta(days=int(rng.integers(5, 40)))
            reps.append(
                {
                    "rep_id": len(reps) + 1,
                    "rep_name": name,
                    "gender": gender,
                    "region_id": rid,
                    "region_name": rname,
                    "is_manager": k == 0,
                    "email": None,
                    "joined_on": joined,
                }
            )
    reps = pd.DataFrame(reps)
    reps["email"] = [n.lower().replace(" ", ".").replace("'", "") + "@bluebird.example" for n in reps["rep_name"]]

    products = build_products()

    # customers
    ctypes = ["Kirana store", "Supermarket", "Pharmacy", "HoReCa", "Online seller", "Sub-distributor"]
    ctype_p = [0.55, 0.15, 0.08, 0.10, 0.07, 0.05]
    shop_words = {
        "Kirana store": ["General Store", "Kirana", "Provision Store", "Traders", "Stores"],
        "Supermarket": ["Supermart", "Fresh Mart", "Bazaar", "Hypermart", "Daily Needs"],
        "Pharmacy": ["Medicals", "Pharmacy", "Chemists", "Wellness"],
        "HoReCa": ["Restaurant", "Caterers", "Hotel", "Cafe", "Bhojanalaya"],
        "Online seller": ["eStore", "Online Mart", "Quick Shop", "Cart"],
        "Sub-distributor": ["Distributors", "Agencies", "Enterprises", "Wholesale"],
    }
    prefixes = [
        "Shree",
        "Sai",
        "Lakshmi",
        "Ganesh",
        "Krishna",
        "Balaji",
        "Om",
        "Durga",
        "New",
        "Royal",
        "City",
        "Annapurna",
        "Jai Hind",
        "Mahalaxmi",
        "Sri Venkateswara",
        "Bharat",
        "Star",
        "Green",
        "Kaveri",
        "Ganga",
        "Patel",
        "Sharma",
        "Agarwal",
        "Reddy",
        "Nair",
        "Das",
        "Joshi",
        "Mehta",
        "Khan",
        "Fernandes",
    ]
    n_cust = 2600
    cust_city = rng.choice(len(CITIES), size=n_cust, p=city_weight)
    cust_type = rng.choice(len(ctypes), size=n_cust, p=ctype_p)
    custs = []
    for i in range(n_cust):
        c = CITIES[cust_city[i]]
        t = ctypes[cust_type[i]]
        signup = (
            START - timedelta(days=int(rng.integers(30, 1500)))
            if rng.random() < 0.62
            else START + timedelta(days=int(rng.integers(0, DAYS - 20)))
        )
        if c[2] == "North-East":
            signup = max(signup, NE_OPEN + timedelta(days=int(rng.integers(0, 120))))
        rep = int(rng.choice(reps.loc[reps["region_name"] == c[2], "rep_id"].to_numpy()))
        size = {
            "Kirana store": 1.0,
            "Supermarket": 3.2,
            "Pharmacy": 1.1,
            "HoReCa": 1.8,
            "Online seller": 2.2,
            "Sub-distributor": 7.5,
        }[t]
        custs.append(
            {
                "customer_id": i + 1,
                "customer_name": f"{pick(prefixes)} {pick(shop_words[t])}",
                "customer_type": t,
                "city_id": cust_city[i] + 1,
                "city_name": c[0],
                "state": c[1],
                "region_id": REGION_ID[c[2]],
                "region_name": c[2],
                "rep_id": rep,
                "signup_date": signup,
                "credit_days": int(pick([0, 7, 15, 30, 45], p=[0.3, 0.2, 0.25, 0.18, 0.07]))
                if t != "Sub-distributor"
                else 45,
                "credit_limit": int(round(size * rng.uniform(40000, 160000), -3)),
                "latitude": round(c[3] + float(rng.normal(0, 0.06)), 5),
                "longitude": round(c[4] + float(rng.normal(0, 0.06)), 5),
                "gstin_registered": bool(rng.random() < (0.55 if t == "Kirana store" else 0.95)),
                "size_factor": size * float(rng.lognormal(0, 0.55)),
            }
        )
    customers = pd.DataFrame(custs)
    customers["customer_name"] = customers["customer_name"] + ", " + customers["city_name"]
    customers.loc[customers.duplicated("customer_name", keep="first"), "customer_name"] += " (2)"

    # ── orders ─────────────────────────────────────────────────────────────────────────────────────
    cat_names = list(CATALOGUE)
    # per category, plain arrays, so the order loop never filters a DataFrame
    prod_by_cat = {}
    for cat in cat_names:
        part = products[products["category"] == cat]
        prod_by_cat[cat] = {
            "id": part["product_id"].to_numpy(),
            "price": part["unit_price"].to_numpy(),
            "cost": part["unit_cost"].to_numpy(),
            "pop": part["popularity"].to_numpy(),
            "launch": np.array([d.toordinal() for d in part["launch_date"]]),
            "crispo": (part["brand"] == "Crispo").to_numpy(),
        }
    gst_by_id = dict(zip(products["product_id"], products["gst_rate"], strict=True))
    recall_day0, recall_day1 = date(2026, 5, 6), date(2026, 5, 24)
    orders, items, payments, returns, shipments = [], [], [], [], []
    oid = 0
    item_id = 0
    cust_arr = customers.to_dict("records")
    for d in range(DAYS):
        day = START + timedelta(days=d)
        growth = 1 + 0.18 * d / 365
        month_f = [0.95, 0.92, 1.08, 0.98, 0.97, 0.94, 0.86, 0.9, 1.02, 1.3, 1.24, 1.0][day.month - 1]
        wd_f = [1.05, 1.0, 1.0, 1.05, 1.1, 1.15, 0.35][day.weekday()]
        n = rng.poisson(92 * growth * month_f * wd_f)
        active = [c for c in cust_arr if c["signup_date"] <= day]
        weights = norm([c["size_factor"] for c in active])
        chosen = rng.choice(len(active), size=n, p=weights)
        app_share = 0.0 if day < APP_LAUNCH else min(0.36, 0.03 + 0.33 * ((day - APP_LAUNCH).days / 520) ** 0.8)
        for ci in chosen:
            c = active[ci]
            oid += 1
            channel = (
                "Ordering app"
                if rng.random() < app_share
                else pick(["Field sales", "Phone", "WhatsApp", "Marketplace"], p=[0.58, 0.18, 0.14, 0.10])
            )
            if c["customer_type"] == "Online seller" and rng.random() < 0.5:
                channel = "Marketplace"
            ts = datetime(day.year, day.month, day.day, int(rng.integers(8, 21)), int(rng.integers(0, 60)))
            wh = WH_BY_CODE[CITIES[c["city_id"] - 1][6]]
            n_lines = int(min(9, 1 + rng.poisson(1.6 + 0.35 * math.log1p(c["size_factor"]))))
            cat_w = norm([CATEGORY_SHARE[k] * CATALOGUE[k][2][day.month - 1] for k in cat_names])
            total = 0.0
            has_crispo = False
            for cat in rng.choice(cat_names, size=n_lines, p=cat_w):
                pool = prod_by_cat[cat]
                live = np.flatnonzero(pool["launch"] <= day.toordinal())
                k = live[rng.choice(len(live), p=norm(pool["pop"][live]))]
                price, cost = float(pool["price"][k]), float(pool["cost"][k])
                has_crispo = has_crispo or bool(pool["crispo"][k])
                qty = max(1, int(rng.poisson(6 * c["size_factor"] ** 0.6)))
                disc = round(
                    float(
                        min(
                            0.18,
                            max(
                                0,
                                rng.normal(0.03, 0.025)
                                + (0.04 if c["customer_type"] == "Sub-distributor" else 0)
                                + (0.03 if day.month in (10, 11) else 0),
                            ),
                        )
                    ),
                    3,
                )
                line = round(qty * price * (1 - disc), 2)
                item_id += 1
                items.append(
                    {
                        "order_item_id": item_id,
                        "order_id": oid,
                        "product_id": int(pool["id"][k]),
                        "quantity": qty,
                        "unit_price": price,
                        "discount_pct": disc,
                        "line_total": line,
                        "line_cost": round(qty * cost, 2),
                    }
                )
                total += line
            days_old = (END - day).days
            status = "Delivered"
            r = rng.random()
            recall_hit = recall_day0 <= day <= recall_day1 and has_crispo
            if days_old <= 2:
                status = pick(["Processing", "Shipped"], p=[0.55, 0.45])
            elif days_old <= 6 and r < 0.35:
                status = "Shipped"
            elif r < 0.035:
                status = "Cancelled"
            elif r < 0.055 or (recall_hit and rng.random() < 0.45):
                status = "Returned"
            orders.append(
                {
                    "order_id": oid,
                    "order_number": f"SO-{day:%y%m}-{oid:06d}",
                    "customer_id": c["customer_id"],
                    "rep_id": c["rep_id"],
                    "order_ts": ts,
                    "order_date": day,
                    "channel": channel,
                    "status": status,
                    "warehouse_code": wh[1],
                    "payment_terms_days": c["credit_days"],
                    "gross_amount": round(total, 2),
                }
            )
            if status == "Cancelled":
                continue
            # shipment (ops)
            dist = haversine(wh[5], wh[6], CITIES[c["city_id"] - 1][3], CITIES[c["city_id"] - 1][4]) + rng.uniform(
                8, 40
            )
            sla = 1 if dist < 120 else 2 if dist < 600 else 4
            delay = max(0, int(rng.poisson(0.12)))
            east = CITIES[c["city_id"] - 1][2] in ("East", "North-East")
            if east and date(2026, 7, 1) <= day <= date(2026, 8, 31):
                delay += int(rng.poisson(2.2))  # floods
            if day.month in (10, 11):
                delay += int(rng.poisson(0.25))
            dispatch = ts + timedelta(hours=float(rng.uniform(4, 30)))
            delivered = (
                None
                if status in ("Processing", "Shipped")
                else dispatch + timedelta(days=sla + delay, hours=float(rng.uniform(-6, 6)))
            )
            shipments.append(
                {
                    "shipment_id": len(shipments) + 1,
                    "order_id": oid,
                    "order_number": orders[-1]["order_number"],
                    "warehouse_id": wh[0],
                    "warehouse_code": wh[1],
                    "destination_city": CITIES[c["city_id"] - 1][0],
                    "destination_state": CITIES[c["city_id"] - 1][1],
                    "region_name": CITIES[c["city_id"] - 1][2],
                    "dest_latitude": CITIES[c["city_id"] - 1][3],
                    "dest_longitude": CITIES[c["city_id"] - 1][4],
                    "carrier": pick(
                        ["Own fleet", "Swift Freight", "Blue Arrow Logistics", "Konkan Carriers"],
                        p=[0.45, 0.25, 0.2, 0.1],
                    ),
                    "distance_km": round(dist, 1),
                    "cartons": max(1, int(total // 1800) + 1),
                    "freight_cost": round(140 + dist * rng.uniform(0.9, 1.3) * (1 + total / 60000), 2),
                    "dispatched_at": dispatch,
                    "delivered_at": delivered,
                    "sla_days": sla,
                    "on_time": None if delivered is None else bool(delay == 0),
                }
            )
            # payment
            if status != "Returned":
                due = day + timedelta(days=c["credit_days"])
                late = max(0, int(rng.normal(3, 6))) if c["credit_days"] else 0
                paid_on = max(day, due + timedelta(days=late - int(rng.integers(0, 3))))
                tax = round(sum(it["line_total"] * gst_by_id[it["product_id"]] / 100 for it in items[-n_lines:]), 2)
                invoice_total = round(total + tax, 2)
                if paid_on > END or (days_old < 70 and rng.random() < 0.04):
                    paid_on, amount, method = None, 0.0, None
                else:
                    amount = invoice_total
                    method = pick(["UPI", "NEFT/RTGS", "Cheque", "Cash", "Card"], p=[0.38, 0.32, 0.14, 0.12, 0.04])
                payments.append(
                    {
                        "payment_id": len(payments) + 1,
                        "order_id": oid,
                        "invoice_number": f"INV-{oid:07d}",
                        "invoice_date": day,
                        "due_date": due,
                        "invoice_amount": invoice_total,
                        "tax_amount": tax,
                        "paid_date": paid_on,
                        "amount_paid": amount,
                        "method": method,
                        "days_to_pay": None if paid_on is None else (paid_on - day).days,
                    }
                )
            else:
                reason = (
                    "Product recall"
                    if recall_hit
                    else pick(
                        [
                            "Damaged in transit",
                            "Expired / near expiry",
                            "Wrong item",
                            "Excess stock",
                            "Quality complaint",
                        ],
                        p=[0.34, 0.22, 0.18, 0.14, 0.12],
                    )
                )
                returns.append(
                    {
                        "return_id": len(returns) + 1,
                        "order_id": oid,
                        "return_date": day + timedelta(days=int(rng.integers(2, 12))),
                        "reason": reason,
                        "refund_amount": round(total * rng.uniform(0.4, 1.0), 2),
                        "restocked": reason in ("Excess stock", "Wrong item"),
                    }
                )
    orders = pd.DataFrame(orders)
    items = pd.DataFrame(items)
    payments = pd.DataFrame(payments)
    returns = pd.DataFrame(returns)
    shipments = pd.DataFrame(shipments)
    orders["net_amount"] = orders["gross_amount"]
    print(
        "orders",
        len(orders),
        "items",
        len(items),
        "payments",
        len(payments),
        "returns",
        len(returns),
        "shipments",
        len(shipments),
    )

    # monthly sales targets per rep (actual pace x 0.95-1.15 so some beat it and some miss)
    od = orders[orders["status"] != "Cancelled"].copy()
    od["month"] = pd.to_datetime(od["order_date"]).dt.to_period("M").dt.to_timestamp()
    actual = od.groupby(["rep_id", "month"])["gross_amount"].sum().reset_index()
    targets = actual.copy()
    targets["target_amount"] = (targets["gross_amount"] * rng.uniform(0.92, 1.16, len(targets))).round(-3)
    targets = targets.drop(columns="gross_amount").rename(columns={"month": "target_month"})
    targets["target_month"] = targets["target_month"].dt.date
    targets.insert(0, "target_id", range(1, len(targets) + 1))

    # ── ops: suppliers, purchase orders, inventory ─────────────────────────────────────────────────
    sup_names = [
        "Konkan Agro",
        "Deccan Foods",
        "Sahyadri Oils",
        "Ganga Mills",
        "Malabar Spice House",
        "Kaveri Dairy Co-op",
        "Narmada Packaging",
        "Indus Beverages",
        "Coromandel Chemicals",
        "Satpura Snacks",
        "Vindhya Personal Care",
        "Thar Pulses",
        "Brahmaputra Tea Estates",
        "Nilgiri Naturals",
        "Aravalli Home Products",
        "Godavari Rice Mills",
        "Chambal Agro",
        "Kutch Salt Works",
        "Western Ghats Coffee",
        "Sundarbans Foods",
        "Mahanadi Mills",
        "Tapti Detergents",
        "Krishna Valley Dairy",
        "Himgiri Springs",
        "Bundelkhand Grains",
        "Saurashtra Oil Mills",
        "Cauvery Coconut",
        "Doaba Wheat Co",
        "Purvanchal Traders",
        "Rann Foods",
    ]
    sup_rows = []
    for i, name in enumerate(sup_names):
        cat = cat_names[i % len(cat_names)]
        c = CITIES[int(rng.integers(len(CITIES)))]
        sup_rows.append(
            {
                "supplier_id": i + 1,
                "supplier_name": name,
                "category": cat,
                "city": c[0],
                "state": c[1],
                "lead_time_days": int(rng.integers(3, 15)),
                "rating": round(float(rng.uniform(3.1, 4.9)), 1),
                "payment_terms_days": int(pick([15, 30, 45, 60])),
            }
        )
    suppliers = pd.DataFrame(sup_rows)
    po_rows, pol_rows = [], []
    for week in range(0, DAYS, 7):
        day = START + timedelta(days=week)
        for w in WAREHOUSES:
            if w[1] == "GAU" and day < NE_OPEN:
                continue
            for cat in cat_names:
                if rng.random() < 0.15:
                    continue
                sups = suppliers[suppliers["category"] == cat]
                s = sups.iloc[int(rng.integers(len(sups)))]
                po_id = len(po_rows) + 1
                expected = day + timedelta(days=int(s["lead_time_days"]))
                late = max(0, int(rng.normal(0.5, 1.5)))
                if s["supplier_name"] == "Konkan Agro" and date(2026, 8, 1) <= day <= date(2026, 9, 5):
                    late += int(rng.integers(6, 15))
                received = expected + timedelta(days=late)
                status = "Received" if received <= END else "Open"
                value = 0.0
                cat_products = products[products["category"] == cat]
                for _ in range(int(rng.integers(2, 6))):
                    p = cat_products.iloc[int(rng.integers(len(cat_products)))]
                    qty = int(rng.integers(40, 400)) * (2 if day.month in (9, 10) else 1)
                    rec = qty if status == "Received" and rng.random() > 0.06 else int(qty * rng.uniform(0.7, 0.98))
                    pol_rows.append(
                        {
                            "po_line_id": len(pol_rows) + 1,
                            "po_id": po_id,
                            "sku": p["sku"],
                            "product_name": p["product_name"],
                            "ordered_qty": qty,
                            "received_qty": rec if status == "Received" else 0,
                            "unit_cost": float(p["unit_cost"]),
                        }
                    )
                    value += qty * float(p["unit_cost"])
                po_rows.append(
                    {
                        "po_id": po_id,
                        "po_number": f"PO-{day:%y%m}-{po_id:05d}",
                        "supplier_id": int(s["supplier_id"]),
                        "warehouse_id": w[0],
                        "category": cat,
                        "order_date": day,
                        "expected_date": expected,
                        "received_date": received if status == "Received" else None,
                        "status": status,
                        "po_value": round(value, 2),
                        "days_late": late if status == "Received" else None,
                    }
                )
    purchase_orders = pd.DataFrame(po_rows)
    po_lines = pd.DataFrame(pol_rows)

    # daily inventory per warehouse and category
    inv = []
    for d in range(0, DAYS):
        day = START + timedelta(days=d)
        for w in WAREHOUSES:
            if w[1] == "GAU" and day < NE_OPEN:
                continue
            for cat in cat_names:
                base = CATEGORY_SHARE[cat] * w[8] * 9
                cover = rng.normal(24, 4) * (0.6 if cat == "Staples" and day.month == 8 and day.year == 2026 else 1)
                if day.month in (9, 10):
                    cover *= 1.25
                units = max(0, int(base * cover / 24 * rng.uniform(0.9, 1.1)))
                inv.append(
                    {
                        "snapshot_date": day,
                        "warehouse_id": w[0],
                        "warehouse_code": w[1],
                        "category": cat,
                        "units_on_hand": units,
                        "stock_value": round(units * rng.uniform(70, 140), 2),
                        "days_of_cover": round(max(0.5, cover), 1),
                        "stockouts": int(rng.poisson(0.2 if cover > 12 else 3)),
                    }
                )
    inventory = pd.DataFrame(inv)
    stock = []
    for w in WAREHOUSES:
        for p in products.itertuples():
            on_hand = int(max(0, rng.normal(220, 120) * p.popularity))
            stock.append(
                {
                    "warehouse_id": w[0],
                    "warehouse_code": w[1],
                    "sku": p.sku,
                    "product_name": p.product_name,
                    "category": p.category,
                    "on_hand": on_hand,
                    "reorder_point": int(60 * p.popularity + 20),
                    "last_counted": END - timedelta(days=int(rng.integers(0, 20))),
                }
            )
    stock_levels = pd.DataFrame(stock)

    # ── engage (MongoDB): support tickets, app events, reviews ─────────────────────────────────────
    agents = [person()[0] for _ in range(18)]
    t_rows = []
    sample_orders = orders.sample(
        13000,
        random_state=7,
        weights=np.where(
            (orders["status"] == "Returned") | (orders["order_date"].between(date(2026, 7, 1), date(2026, 8, 31))),
            6.0,
            1.0,
        ),
    )
    cust_index = customers.set_index("customer_id")
    for o in sample_orders.itertuples():
        c = cust_index.loc[o.customer_id]
        created = o.order_ts + timedelta(days=float(rng.uniform(1, 9)))
        if created.date() > END:
            continue
        cat = (
            "Returns and refunds"
            if o.status == "Returned"
            else pick(
                ["Delivery delay", "Damaged item", "Billing", "App issue", "Product quality", "Order change"],
                p=[
                    0.3,
                    0.16,
                    0.18,
                    0.12 if o.channel == "Ordering app" else 0.02,
                    0.12,
                    0.12 + (0.1 if o.channel != "Ordering app" else 0),
                ],
            )
        )
        prio = pick(["Low", "Medium", "High", "Urgent"], p=[0.3, 0.42, 0.22, 0.06])
        frt = int(rng.gamma(2.0, 35 if prio in ("Low", "Medium") else 12))
        hours = float(rng.gamma(2.2, {"Low": 30, "Medium": 18, "High": 9, "Urgent": 4}[prio]))
        resolved = created + timedelta(hours=hours)
        status = "Resolved" if resolved.date() <= END else pick(["Open", "In progress"])
        csat = None
        if status == "Resolved" and rng.random() < 0.62:
            csat = int(np.clip(round(rng.normal(4.3 - hours / 80, 0.8)), 1, 5))
        msgs = [
            {"at": created.isoformat(), "from": "customer", "text": f"{cat} on order {o.order_number}."},
            {
                "at": (created + timedelta(minutes=frt)).isoformat(),
                "from": "agent",
                "text": "Thanks, we are looking into it.",
            },
        ]
        if status == "Resolved":
            msgs.append({"at": resolved.isoformat(), "from": "agent", "text": "Sorted. Closing the ticket."})
        t_rows.append(
            {
                "ticket_no": f"TKT-{len(t_rows) + 100001}",
                "created_at": mdate(created),
                "resolved_at": mdate(resolved) if status == "Resolved" else None,
                "status": status,
                "priority": prio,
                "category": cat,
                "channel": pick(["Phone", "WhatsApp", "Email", "In-app chat"], p=[0.34, 0.36, 0.14, 0.16]),
                "customer": {
                    "id": int(o.customer_id),
                    "name": c["customer_name"],
                    "type": c["customer_type"],
                    "city": c["city_name"],
                    "region": c["region_name"],
                },
                "order_number": o.order_number,
                "assigned_to": pick(agents),
                "first_response_minutes": frt,
                "resolution_hours": round(hours, 1) if status == "Resolved" else None,
                "csat": csat,
                "tags": sorted(
                    set(
                        pick(
                            ["callback", "escalated", "repeat", "festive-rush", "gst", "refund", "replacement"],
                            size=int(rng.integers(0, 3)),
                        )
                    )
                ),
                "messages": msgs,
            }
        )
    # app events: sessions on the ordering app since launch
    ev_rows = []
    app_customers = customers.sample(1400, random_state=11)
    for d in range((APP_LAUNCH - START).days, DAYS):
        day = START + timedelta(days=d)
        ramp = min(1.0, 0.08 + (day - APP_LAUNCH).days / 420)
        n_sessions = rng.poisson(
            240 * ramp * (1.25 if day.month in (10, 11) else 1) * (0.45 if day.weekday() == 6 else 1)
        )
        for _ in range(n_sessions):
            c = app_customers.iloc[int(rng.integers(len(app_customers)))]
            sid = f"s{d:03d}{int(rng.integers(10**8)):08d}"
            os_ = pick(["Android", "iOS"], p=[0.86, 0.14])
            ver = pick(["2.4", "2.5", "2.6", "3.0", "3.1"]) if day.year == 2026 else pick(["1.0", "1.2", "1.4", "2.0"])
            t0 = datetime(day.year, day.month, day.day, int(rng.integers(7, 23)), int(rng.integers(0, 60)))
            steps = ["app_open", "search", "view_product", "add_to_cart", "checkout", "order_placed"]
            keep = [0.62, 0.78, 0.6, 0.72, 0.83]
            for k, ev in enumerate(steps):
                ev_rows.append(
                    {
                        "event": ev,
                        "ts": mdate(t0 + timedelta(seconds=40 * k + int(rng.integers(5, 60)))),
                        "session_id": sid,
                        "customer_id": int(c["customer_id"]),
                        "city": c["city_name"],
                        "region": c["region_name"],
                        "device": {"os": os_, "app_version": ver},
                        "screen_ms": int(rng.gamma(2, 1500)),
                    }
                )
                if k < len(keep) and rng.random() > keep[k]:
                    break
    rv_rows = []
    sentiments = {
        5: ["Moves fast in our shop.", "Customers ask for it by name.", "Good margin and steady supply."],
        4: ["Good product, delivery sometimes late.", "Sells well, packaging could be better."],
        3: ["Average. Sells in festive season only.", "Price went up, customers noticed."],
        2: ["Several packs arrived damaged.", "Short expiry on the last lot."],
        1: ["Recalled batch, had to return everything.", "Quality dropped, stopped stocking it."],
    }
    for _ in range(5200):
        p = products.iloc[int(rng.choice(len(products), p=norm(products["popularity"])))]
        day = START + timedelta(days=int(rng.integers(30, DAYS)))
        base = (
            4.1
            + (0.3 if p["brand"] == "Bluebird Select" else 0)
            - (1.6 if p["brand"] == "Crispo" and recall_day0 <= day <= date(2026, 6, 30) else 0)
        )
        rating = int(np.clip(round(rng.normal(base, 0.9)), 1, 5))
        c = customers.iloc[int(rng.integers(len(customers)))]
        rv_rows.append(
            {
                "sku": p["sku"],
                "product_name": p["product_name"],
                "brand": p["brand"],
                "category": p["category"],
                "rating": rating,
                "review": pick(sentiments[rating]),
                "created_at": mdate(datetime(day.year, day.month, day.day, 12)),
                "customer_type": c["customer_type"],
                "region": c["region_name"],
                "verified_purchase": bool(rng.random() < 0.85),
            }
        )
    print("tickets", len(t_rows), "app events", len(ev_rows), "reviews", len(rv_rows))

    # ── HR (SQLite) ────────────────────────────────────────────────────────────────────────────────
    depts = {
        "Sales": 0,
        "Warehouse": 62,
        "Finance": 9,
        "Customer Support": 18,
        "Procurement": 8,
        "Marketing": 7,
        "Technology": 11,
        "HR and Admin": 6,
        "Leadership": 5,
    }
    emp = []
    for r in reps.itertuples():
        emp.append(
            {
                "employee_id": f"E{len(emp) + 1001}",
                "full_name": r.rep_name,
                "gender": r.gender,
                "department": "Sales",
                "job_title": "Regional Sales Manager" if r.is_manager else "Sales Executive",
                "location": r.region_name,
                "join_date": r.joined_on.isoformat(),
                "exit_date": None,
                "band": "M2" if r.is_manager else pick(["E1", "E2", "E3"]),
                "monthly_ctc": int((r.is_manager and 145000) or rng.integers(38000, 72000)),
                "performance_rating": pick(["Exceeds", "Meets", "Meets", "Below"]),
            }
        )
    titles = {
        "Warehouse": ["Picker", "Loader", "Shift Supervisor", "Inventory Controller", "Warehouse Manager"],
        "Finance": ["Accounts Executive", "Credit Controller", "Finance Manager"],
        "Customer Support": ["Support Agent", "Senior Support Agent", "Support Lead"],
        "Procurement": ["Buyer", "Senior Buyer", "Procurement Manager"],
        "Marketing": ["Trade Marketing Executive", "Brand Manager", "Digital Marketing Lead"],
        "Technology": ["Software Engineer", "Data Analyst", "Product Manager", "IT Support"],
        "HR and Admin": ["HR Executive", "Office Administrator", "HR Manager"],
        "Leadership": [
            "Chief Executive Officer",
            "Chief Financial Officer",
            "Head of Operations",
            "Head of Sales",
            "Head of Analytics",
        ],
    }
    for dept, n in depts.items():
        for k in range(n):
            name, gender = person()
            joined = (
                START - timedelta(days=int(rng.integers(30, 3200)))
                if rng.random() < 0.8
                else START + timedelta(days=int(rng.integers(0, DAYS - 30)))
            )
            exit_ = None
            if rng.random() < (0.22 if dept in ("Warehouse", "Customer Support") else 0.08):
                exit_ = max(joined, START) + timedelta(days=int(rng.integers(60, 600)))
                exit_ = exit_.isoformat() if exit_ <= END else None
            title = (
                titles[dept][k]
                if dept == "Leadership"
                else pick(titles[dept], p=norm([6, 4, 2, 1, 0.5][: len(titles[dept])]))
            )
            emp.append(
                {
                    "employee_id": f"E{len(emp) + 1001}",
                    "full_name": name,
                    "gender": gender,
                    "department": dept,
                    "job_title": title,
                    "location": pick(["Mumbai HQ"] + [w[3] for w in WAREHOUSES])
                    if dept != "Warehouse"
                    else pick([w[3] for w in WAREHOUSES]),
                    "join_date": joined.isoformat(),
                    "exit_date": exit_,
                    "band": pick(["E1", "E2", "E3", "M1", "M2", "L1"], p=[0.35, 0.28, 0.17, 0.1, 0.07, 0.03]),
                    "monthly_ctc": int(
                        rng.integers(18000, 60000)
                        if dept == "Warehouse"
                        else rng.integers(35000, 260000 if dept == "Leadership" else 150000)
                    ),
                    "performance_rating": pick(["Exceeds", "Meets", "Meets", "Meets", "Below"]),
                }
            )
    employees = pd.DataFrame(emp)
    att = []
    for m in pd.period_range("2025-01", "2026-12", freq="M"):
        mstart = m.to_timestamp().date()
        for e in emp:
            if date.fromisoformat(e["join_date"]) > mstart or (
                e["exit_date"] and date.fromisoformat(e["exit_date"]) < mstart
            ):
                continue
            work = 26 if e["department"] == "Warehouse" else 22
            leave = int(min(work, rng.poisson(1.6)))
            att.append(
                {
                    "employee_id": e["employee_id"],
                    "month": mstart.isoformat(),
                    "working_days": work,
                    "days_present": work - leave,
                    "leave_days": leave,
                    "overtime_hours": int(
                        rng.poisson(14 if e["department"] == "Warehouse" and m.month in (9, 10, 11) else 3)
                    ),
                }
            )
    attendance = pd.DataFrame(att)

    # ── marketing CSV ──────────────────────────────────────────────────────────────────────────────
    mk = []
    # (daily spend, click rate, share of clicks that become a lead). A wholesaler's clicks seldom turn into
    # retailers, so marketing brings about a fifth of real orders: search returns about ₹5 for each rupee,
    # Meta about ₹3.5, WhatsApp (cheap, to retailers who already know Bluebird) about ₹12, trade spend ₹1.5.
    channels = {
        "Google Ads": (9000, 0.012, 0.0031),
        "Meta Ads": (7000, 0.009, 0.0029),
        "WhatsApp campaigns": (2500, 0.06, 0.0015),
        "Trade promotions": (16000, 0.0, 0.0),
        "Distributor schemes": (12000, 0.0, 0.0),
        "Retailer meets": (4000, 0.0, 0.0),
    }
    campaigns = {
        10: "Diwali Dhamaka",
        11: "Diwali Dhamaka",
        3: "Year-end Push",
        4: "Summer Coolers",
        5: "Summer Coolers",
        8: "Monsoon Saver",
    }
    for d in range(DAYS):
        day = START + timedelta(days=d)
        boost = 1.8 if day.month in (10, 11) else 1.25 if day.month in (3, 4, 5) else 1.0
        for ch, (spend0, ctr, cvr) in channels.items():
            if ch == "WhatsApp campaigns" and day < APP_LAUNCH:
                continue
            spend = round(spend0 * boost * rng.uniform(0.7, 1.3) * (1 + 0.15 * d / 365), 2)
            impressions = int(spend * rng.uniform(55, 90)) if ctr else 0
            clicks = int(impressions * ctr * rng.uniform(0.8, 1.2))
            leads = int(clicks * cvr * rng.uniform(0.7, 1.3)) if ctr else int(spend / rng.uniform(900, 1600))
            orders_n = int(leads * rng.uniform(0.18, 0.35))
            mk.append(
                {
                    "date": day.isoformat(),
                    "channel": ch,
                    "campaign": campaigns.get(day.month, "Always on"),
                    "spend_inr": spend,
                    "impressions": impressions,
                    "clicks": clicks,
                    "leads": leads,
                    "attributed_orders": orders_n,
                    "attributed_revenue_inr": round(orders_n * rng.uniform(4500, 9500), 2),
                }
            )
    marketing = pd.DataFrame(mk)

    # ── finance Excel ──────────────────────────────────────────────────────────────────────────────
    od["month_s"] = pd.to_datetime(od["order_date"]).dt.strftime("%Y-%m")
    rev = od.groupby("month_s")["gross_amount"].sum()
    cost_items = items.merge(orders[["order_id", "order_date", "status"]], on="order_id")
    cost_items = cost_items[cost_items["status"] != "Cancelled"]
    cogs = cost_items.groupby(pd.to_datetime(cost_items["order_date"]).dt.strftime("%Y-%m"))["line_cost"].sum()
    heads = {
        "Sales": ["Salaries", "Travel", "Incentives"],
        "Warehouse": ["Salaries", "Rent", "Utilities", "Freight"],
        "Marketing": ["Digital", "Trade promotions", "Events"],
        "Technology": ["Salaries", "Cloud and software"],
        "Finance": ["Salaries", "Audit and legal"],
        "Customer Support": ["Salaries", "Telephony"],
        "HR and Admin": ["Salaries", "Office"],
        "Procurement": ["Salaries", "Quality checks"],
    }
    bud, act, pnl = [], [], []
    for m in sorted(rev.index):
        opex = 0.0
        for dept, hs in heads.items():
            for h in hs:
                # 20 cost heads at 0.2-0.9% of the month's revenue each: running costs near 11% of revenue,
                # under the gross margin, so EBITDA is a thin profit (as for a wholesaler) that dips in slow months.
                b = round(float(rev[m]) * rng.uniform(0.002, 0.009), -2)
                a = round(b * rng.normal(1.02, 0.08), -2)
                if dept == "Warehouse" and h == "Freight" and m in ("2026-07", "2026-08"):
                    a = round(a * 1.35, -2)
                bud.append({"Month": m, "Department": dept, "Cost head": h, "Budget (INR)": b})
                act.append({"Month": m, "Department": dept, "Cost head": h, "Actual (INR)": a})
                opex += a
        r_, c_ = float(rev[m]), float(cogs.get(m, 0))
        pnl.append(
            {
                "Month": m,
                "Revenue (INR)": round(r_, 2),
                "COGS (INR)": round(c_, 2),
                "Gross margin (INR)": round(r_ - c_, 2),
                "Operating expenses (INR)": round(opex, 2),
                "EBITDA (INR)": round(r_ - c_ - opex, 2),
            }
        )
    with pd.ExcelWriter(OUT / "files" / "finance_budget_vs_actual.xlsx", engine="openpyxl") as xw:
        pd.DataFrame(bud).to_excel(xw, sheet_name="Budget", index=False)
        pd.DataFrame(act).to_excel(xw, sheet_name="Actuals", index=False)
        pd.DataFrame(pnl).to_excel(xw, sheet_name="Profit and loss", index=False)

    # ── product catalogue JSON ─────────────────────────────────────────────────────────────────────
    catalogue = []
    imports = {
        "Beverages": ["Sri Lanka", "Thailand", "Vietnam", "Kenya"],
        "Snacks": ["Thailand", "Malaysia", "Indonesia"],
        "Staples": ["Indonesia", "Malaysia", "Myanmar", "Australia"],
        "Personal Care": ["Thailand", "United Arab Emirates", "France"],
        "Home Care": ["China", "Malaysia"],
        "Dairy": ["New Zealand", "Australia"],
        "Spices": ["Sri Lanka", "Vietnam", "Indonesia"],
    }

    def origin(category):
        return "India" if rng.random() < 0.72 else pick(imports[category])

    for p in products.itertuples():
        size, unit = [*p.pack_size.split(" ", 1), ""][:2]
        # flat records: the app reads a JSON file as one table
        catalogue.append(
            {
                "sku": p.sku,
                "name": p.product_name,
                "brand": p.brand,
                "category": p.category,
                "pack_size": size,
                "pack_unit": unit,
                "mrp_inr": float(p.mrp),
                "gst_rate": int(p.gst_rate),
                "shelf_life_days": int(pick([90, 180, 270, 365, 540])),
                "private_label": bool(p.is_private_label),
                "vegetarian": p.category != "Personal Care",
                "organic": bool(rng.random() < 0.12),
                "country_of_origin": origin(p.category),
                "launched_on": p.launch_date.isoformat(),
            }
        )
    (OUT / "files" / "product_catalog.json").write_text(json.dumps(catalogue, indent=1), encoding="utf-8")

    # ── write ──────────────────────────────────────────────────────────────────────────────────────
    products = products.drop(columns="popularity")
    customers = customers.drop(columns="size_factor")
    sales = {
        "regions": regions,
        "cities": cities,
        "sales_reps": reps,
        "customers": customers,
        "products": products,
        "orders": orders,
        "order_items": items,
        "payments": payments,
        "returns": returns,
        "sales_targets": targets,
    }
    ops = {
        "warehouses": warehouses,
        "suppliers": suppliers,
        "purchase_orders": purchase_orders,
        "po_lines": po_lines,
        "inventory_snapshots": inventory,
        "stock_levels": stock_levels,
        "shipments": shipments,
    }
    for group, tables in (("sales", sales), ("ops", ops)):
        for name, df in tables.items():
            df.to_parquet(OUT / group / f"{name}.parquet", index=False)
    for name, rows in (("support_tickets", t_rows), ("app_events", ev_rows), ("product_reviews", rv_rows)):
        with open(OUT / "engage" / f"{name}.jsonl", "w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, default=str) + "\n")
    with sqlite3.connect(OUT / "files" / "bluebird_hr.sqlite") as db:
        employees.to_sql("employees", db, index=False, if_exists="replace")
        attendance.to_sql("monthly_attendance", db, index=False, if_exists="replace")
    marketing.to_csv(OUT / "files" / "marketing_spend_daily.csv", index=False)
    print("done", OUT)


if __name__ == "__main__":
    main()
