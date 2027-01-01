"""Thread & Teak demo data: a made-up Indian fashion and home shopping app, 2025-01-01 to 2026-12-25.

Deterministic (one seeded generator), so every run makes the same company. Writes everything under OUT:

  shop/   -> PostgreSQL threadteak_shop  (warehouses, categories, brands, products, customers, coupons, orders,
                                          order_items, payments, shipments, returns, coupon_redemptions,
                                          inventory_snapshots) as Parquet
  app/    -> MongoDB threadteak_app      (app_sessions, product_reviews, push_campaigns) as JSON lines
  files/  -> threadteak_support.sqlite (support tickets and agents), marketing_spend.xlsx (paid media,
             influencers and offline, one sheet each), influencer_campaigns.csv, sale_calendar.json

The stories built in (README.md has them in full): End of Season Sales in January and July; the Big Festive Sale
before Diwali, with October 2026 the biggest month ever; the app's v5.0 redesign on 12 March 2026 lifts conversion;
cash on delivery gives way to UPI, and parcels sent cash on delivery come back undelivered (RTO) far more often;
floods slow the Kolkata warehouse in July and August 2026; a sizing fault on Rivet & Row's slim fit denim drives
returns in May and June 2026; Home & living grows fastest; Kids wear slowly declines.

Usage: python generate.py [OUT]   (default /tmp/thread_teak)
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

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/thread_teak")
START = date(2025, 1, 1)
END = date(2026, 12, 25)
DAYS = (END - START).days + 1
TARGET_ORDERS = 88_000
APP_V5 = date(2026, 3, 12)  # the redesigned app, version 5.0
HYD_OPEN = date(2025, 6, 2)  # the Hyderabad warehouse takes Telangana and Andhra Pradesh from Bengaluru
DENIM_FAULT = (date(2026, 5, 4), date(2026, 6, 20))  # orders that got the mis-cut Rivet & Row denim batch
FLOODS = (date(2026, 7, 6), date(2026, 8, 28))  # Kolkata warehouse deliveries slow down
ADDRESS_CHECKS = date(2026, 4, 1)  # calls to confirm cash-on-delivery addresses start, RTO eases a little
IST = timedelta(hours=5, minutes=30)
rng = np.random.default_rng(20260412)


def pick(seq, p=None):
    return seq[int(rng.choice(len(seq), p=p))]


def norm(w):
    w = np.asarray(w, dtype=float)
    return w / w.sum()


def mdate(local: datetime) -> dict[str, str]:
    """A MongoDB extended-JSON date: India time turned into UTC, as MongoDB stores it."""
    return {"$date": (local - IST).strftime("%Y-%m-%dT%H:%M:%S.000Z")}


def price9(x: float) -> int:
    """Indian shop pricing: whole rupees ending in 9 (1,299, 849 ...)."""
    return max(99, round(x / 10.0) * 10 - 1)


def between(day: date, span: tuple[date, date]) -> bool:
    return span[0] <= day <= span[1]


# --- Places --------------------------------------------------------------------------------------------------------

# code, name, city, state, region, lat, lon, opened, capacity (units), manager
WAREHOUSES = [
    (1, "BHW", "Bhiwandi FC", "Bhiwandi", "Maharashtra", "West", 19.3, 73.06, date(2022, 8, 1), 420_000, "Sunil Patil"),
    (2, "GGN", "Gurugram FC", "Gurugram", "Haryana", "North", 28.43, 76.93, date(2023, 2, 1), 380_000, "Harpreet Gill"),
    (3, "BLR", "Bengaluru FC", "Hoskote", "Karnataka", "South", 13.07, 77.8, date(2022, 6, 1), 400_000, "Ramesh Gowda"),
    (4, "CCU", "Kolkata FC", "Dankuni", "West Bengal", "East", 22.68, 88.29, date(2023, 9, 1), 260_000, "Partha Dutta"),
    (5, "HYD", "Hyderabad FC", "Shamshabad", "Telangana", "South", 17.24, 78.43, HYD_OPEN, 240_000, "Farhan Ali"),
]
WH = {w[1]: w for w in WAREHOUSES}
LOCAL = {
    "BHW": {"Mumbai", "Thane", "Navi Mumbai"},
    "GGN": {"Delhi", "Gurugram", "Noida", "Faridabad", "Ghaziabad"},
    "BLR": {"Bengaluru"},
    "CCU": {"Kolkata", "Howrah"},
    "HYD": {"Hyderabad"},
}

# city, state, region, lat, lon, weight, metro?, pincode prefix, warehouse
CITIES = [
    ("Delhi", "Delhi", "North", 28.61, 77.21, 10, True, "110", "GGN"),
    ("Gurugram", "Haryana", "North", 28.46, 77.03, 5, True, "122", "GGN"),
    ("Noida", "Uttar Pradesh", "North", 28.54, 77.39, 5, True, "201", "GGN"),
    ("Faridabad", "Haryana", "North", 28.41, 77.31, 2, False, "121", "GGN"),
    ("Ghaziabad", "Uttar Pradesh", "North", 28.67, 77.45, 2, False, "201", "GGN"),
    ("Jaipur", "Rajasthan", "North", 26.91, 75.79, 4, False, "302", "GGN"),
    ("Lucknow", "Uttar Pradesh", "North", 26.85, 80.95, 4, False, "226", "GGN"),
    ("Chandigarh", "Chandigarh", "North", 30.73, 76.78, 3, False, "160", "GGN"),
    ("Ludhiana", "Punjab", "North", 30.90, 75.86, 2, False, "141", "GGN"),
    ("Dehradun", "Uttarakhand", "North", 30.32, 78.03, 2, False, "248", "GGN"),
    ("Kanpur", "Uttar Pradesh", "North", 26.45, 80.33, 2, False, "208", "GGN"),
    ("Amritsar", "Punjab", "North", 31.63, 74.87, 1.5, False, "143", "GGN"),
    ("Agra", "Uttar Pradesh", "North", 27.18, 78.01, 1.5, False, "282", "GGN"),
    ("Mumbai", "Maharashtra", "West", 19.08, 72.88, 10, True, "400", "BHW"),
    ("Thane", "Maharashtra", "West", 19.22, 72.98, 4, True, "400", "BHW"),
    ("Navi Mumbai", "Maharashtra", "West", 19.03, 73.03, 3, True, "400", "BHW"),
    ("Pune", "Maharashtra", "West", 18.52, 73.86, 7, True, "411", "BHW"),
    ("Ahmedabad", "Gujarat", "West", 23.02, 72.57, 6, True, "380", "BHW"),
    ("Surat", "Gujarat", "West", 21.17, 72.83, 4, False, "395", "BHW"),
    ("Vadodara", "Gujarat", "West", 22.31, 73.18, 2, False, "390", "BHW"),
    ("Nagpur", "Maharashtra", "West", 21.15, 79.09, 2, False, "440", "BHW"),
    ("Nashik", "Maharashtra", "West", 20.00, 73.79, 1.5, False, "422", "BHW"),
    ("Panaji", "Goa", "West", 15.49, 73.83, 1.5, False, "403", "BHW"),
    ("Indore", "Madhya Pradesh", "West", 22.72, 75.86, 3, False, "452", "BHW"),
    ("Bhopal", "Madhya Pradesh", "West", 23.26, 77.41, 2, False, "462", "BHW"),
    ("Bengaluru", "Karnataka", "South", 12.97, 77.59, 11, True, "560", "BLR"),
    ("Mysuru", "Karnataka", "South", 12.30, 76.64, 1.5, False, "570", "BLR"),
    ("Mangaluru", "Karnataka", "South", 12.91, 74.86, 1.5, False, "575", "BLR"),
    ("Chennai", "Tamil Nadu", "South", 13.08, 80.27, 8, True, "600", "BLR"),
    ("Coimbatore", "Tamil Nadu", "South", 11.02, 76.96, 2.5, False, "641", "BLR"),
    ("Madurai", "Tamil Nadu", "South", 9.93, 78.12, 1.5, False, "625", "BLR"),
    ("Kochi", "Kerala", "South", 9.93, 76.27, 3, False, "682", "BLR"),
    ("Thiruvananthapuram", "Kerala", "South", 8.52, 76.94, 2, False, "695", "BLR"),
    ("Hyderabad", "Telangana", "South", 17.39, 78.49, 8, True, "500", "HYD"),
    ("Visakhapatnam", "Andhra Pradesh", "South", 17.69, 83.22, 2, False, "530", "HYD"),
    ("Vijayawada", "Andhra Pradesh", "South", 16.51, 80.65, 1.5, False, "520", "HYD"),
    ("Warangal", "Telangana", "South", 17.97, 79.59, 1, False, "506", "HYD"),
    ("Kolkata", "West Bengal", "East", 22.57, 88.36, 7, True, "700", "CCU"),
    ("Howrah", "West Bengal", "East", 22.59, 88.31, 1.5, True, "711", "CCU"),
    ("Bhubaneswar", "Odisha", "East", 20.30, 85.82, 2, False, "751", "CCU"),
    ("Patna", "Bihar", "East", 25.59, 85.14, 2.5, False, "800", "CCU"),
    ("Ranchi", "Jharkhand", "East", 23.34, 85.31, 1.5, False, "834", "CCU"),
    ("Siliguri", "West Bengal", "East", 26.73, 88.40, 1, False, "734", "CCU"),
    ("Guwahati", "Assam", "North-East", 26.14, 91.74, 2, False, "781", "CCU"),
    ("Shillong", "Meghalaya", "North-East", 25.58, 91.89, 0.6, False, "793", "CCU"),
]
CITY_W = norm([c[5] for c in CITIES])


def warehouse_for(city_index: int, day: date) -> str:
    code = CITIES[city_index][8]
    return "BLR" if code == "HYD" and day < HYD_OPEN else code


def zone_of(city_index: int, code: str) -> str:
    city = CITIES[city_index]
    if city[0] in LOCAL[code]:
        return "Local"
    if city[2] == "North-East":
        return "Remote"
    return "Regional" if city[2] == WH[code][5] else "National"


PROMISE = {"Local": 2, "Regional": 3, "National": 5, "Remote": 7}
TRANSIT = {"Local": 0.9, "Regional": 1.7, "National": 3.0, "Remote": 4.6}

# --- The catalogue -------------------------------------------------------------------------------------------------

GROUP_HEAD = {
    "Women's fashion": "Ira Bhattacharya",
    "Kids": "Ira Bhattacharya",
    "Men's fashion": "Kunal Ahuja",
    "Footwear": "Kunal Ahuja",
    "Home & living": "Divya Nair",
    "Beauty": "Divya Nair",
}
# group -> subcategory -> (price low, price high, weight, return rate, season tag)
CATALOGUE: dict[str, dict[str, tuple[int, int, float, float, str]]] = {
    "Women's fashion": {
        "Kurtas & kurtis": (599, 2499, 1.6, 0.13, "ethnic"),
        "Sarees": (999, 6999, 0.9, 0.08, "ethnic"),
        "Ethnic sets": (1499, 4999, 1.0, 0.12, "ethnic"),
        "Dresses": (799, 2999, 1.1, 0.17, "summer"),
        "Tops & tees": (349, 1299, 1.3, 0.15, "summer"),
        "Jeans & trousers": (899, 2499, 0.9, 0.16, ""),
        "Nightwear & loungewear": (499, 1499, 0.6, 0.09, ""),
    },
    "Men's fashion": {
        "T-shirts & polos": (399, 1299, 1.4, 0.10, "summer"),
        "Shirts": (699, 1999, 1.2, 0.11, ""),
        "Jeans": (999, 2799, 1.0, 0.14, ""),
        "Trousers & chinos": (899, 2299, 0.7, 0.12, ""),
        "Ethnic wear": (1299, 4499, 0.6, 0.11, "ethnic"),
        "Jackets & sweatshirts": (1199, 3999, 0.6, 0.10, "winter"),
    },
    "Kids": {
        "Girls' clothing": (349, 1299, 1.0, 0.08, ""),
        "Boys' clothing": (349, 1199, 1.0, 0.08, ""),
        "Baby & infant": (299, 999, 0.7, 0.06, ""),
        "Kids' footwear": (499, 1599, 0.5, 0.10, ""),
    },
    "Footwear": {
        "Sneakers": (1499, 4999, 1.2, 0.13, ""),
        "Sandals & flats": (499, 1799, 1.0, 0.12, "summer"),
        "Heels": (999, 2999, 0.6, 0.15, "ethnic"),
        "Formal shoes": (1299, 3999, 0.5, 0.11, ""),
        "Sports shoes": (1799, 5499, 0.6, 0.12, ""),
    },
    "Beauty": {
        "Skincare": (249, 1499, 1.3, 0.03, ""),
        "Makeup": (199, 1299, 1.0, 0.03, ""),
        "Haircare": (199, 999, 0.8, 0.02, ""),
        "Fragrances": (499, 2499, 0.6, 0.04, "ethnic"),
    },
    "Home & living": {
        "Bedsheets & linen": (799, 2999, 1.3, 0.05, ""),
        "Cushions & covers": (299, 999, 0.9, 0.05, ""),
        "Curtains": (699, 2499, 0.7, 0.06, ""),
        "Kitchen & dining": (299, 2499, 1.0, 0.05, ""),
        "Decor & lighting": (399, 3999, 1.1, 0.05, "festive_decor"),
        "Bath & towels": (399, 1499, 0.7, 0.04, ""),
        "Teak furniture": (8999, 44999, 0.22, 0.04, ""),
    },
}
GROUPS = list(CATALOGUE)
SUBS = [(g, s) for g in GROUPS for s in CATALOGUE[g]]
SUB_ID = {s: i + 1 for i, (_, s) in enumerate(SUBS)}

# Each group's share of orders at the start and the end of the two years: Home & living wins, Kids slowly fades.
SHARE_START = {
    "Women's fashion": 0.34,
    "Men's fashion": 0.22,
    "Kids": 0.095,
    "Footwear": 0.13,
    "Beauty": 0.075,
    "Home & living": 0.14,
}
SHARE_END = {
    "Women's fashion": 0.305,
    "Men's fashion": 0.205,
    "Kids": 0.058,
    "Footwear": 0.12,
    "Beauty": 0.085,
    "Home & living": 0.227,
}

ITEM_WORDS = {
    "Kurtas & kurtis": (["Cotton Printed", "Rayon A-Line", "Chikankari", "Block Print", "Straight Fit"], "Kurta"),
    "Sarees": (["Banarasi Silk", "Cotton Handloom", "Georgette Printed", "Chanderi", "Linen Blend"], "Saree"),
    "Ethnic sets": (["Anarkali", "Kurta Palazzo", "Sharara", "Kurta Pant Dupatta", "Festive Embroidered"], "Set"),
    "Dresses": (["Floral Midi", "Wrap", "Tiered Maxi", "Shirt", "Fit and Flare"], "Dress"),
    "Tops & tees": (["Relaxed", "Crop", "Ribbed", "Peplum", "Oversized Graphic"], "Top"),
    "Jeans & trousers": (["High Rise Straight", "Wide Leg", "Mom Fit", "Pleated", "Bootcut"], "Jeans"),
    "Nightwear & loungewear": (["Cotton Pyjama", "Satin Night", "Lounge", "Printed Kaftan"], "Set"),
    "T-shirts & polos": (["Crew Neck", "Pique Polo", "Henley", "Oversized Printed", "Striped"], "T-shirt"),
    "Shirts": (["Oxford", "Linen Blend", "Checked Casual", "Slim Fit Formal", "Mandarin Collar"], "Shirt"),
    "Jeans": (["Slim Fit Stretch", "Straight Fit", "Tapered", "Relaxed Fit", "Distressed Skinny"], "Denim"),
    "Trousers & chinos": (["Slim Chino", "Pleated Trouser", "Cargo", "Formal Trouser"], "Trousers"),
    "Ethnic wear": (["Kurta Pyjama", "Nehru Jacket", "Silk Blend Kurta", "Sherwani", "Bandhgala"], "Set"),
    "Jackets & sweatshirts": (["Hooded", "Bomber", "Quilted", "Denim", "Fleece"], "Jacket"),
    "Girls' clothing": (["Frock", "Tee and Shorts", "Lehenga Choli", "Party Dress", "Pinafore"], "Set"),
    "Boys' clothing": (["Tee and Shorts", "Kurta Set", "Denim Shorts", "Printed Shirt", "Joggers"], "Set"),
    "Baby & infant": (["Organic Cotton Romper", "Onesie Pack", "Swaddle", "Bodysuit"], "Set"),
    "Kids' footwear": (["Light-Up", "Velcro Sneaker", "School", "Sandal"], "Shoes"),
    "Sneakers": (["Classic White", "Chunky", "Canvas Low-Top", "Retro Runner", "Slip-On"], "Sneakers"),
    "Sandals & flats": (["Kolhapuri", "Strappy", "Mojari", "Block Flat", "Slide"], "Sandals"),
    "Heels": (["Block", "Kitten", "Wedge", "Embellished", "Stiletto"], "Heels"),
    "Formal shoes": (["Oxford", "Derby", "Loafer", "Monk Strap"], "Shoes"),
    "Sports shoes": (["Running", "Training", "Walking", "Court"], "Shoes"),
    "Skincare": (["Vitamin C", "Niacinamide", "Sunscreen SPF 50", "Gel Moisturiser", "Clay"], "Serum"),
    "Makeup": (["Matte Liquid", "Kohl", "Tinted", "Long-Wear", "Cream"], "Lipstick"),
    "Haircare": (["Onion", "Argan", "Anti-Dandruff", "Keratin", "Hibiscus"], "Shampoo"),
    "Fragrances": (["Oud", "Sandalwood", "Citrus", "Jasmine", "Vetiver"], "Eau de Parfum"),
    "Bedsheets & linen": (["Percale Double", "Block Print King", "Cotton Fitted", "Jaipuri Queen"], "Bedsheet"),
    "Cushions & covers": (["Embroidered", "Velvet", "Ikat", "Jute Blend", "Mirror Work"], "Cushion Cover"),
    "Curtains": (["Blackout", "Sheer", "Linen Look", "Printed Cotton"], "Curtains"),
    "Kitchen & dining": (["Brass", "Stoneware", "Copper", "Glass", "Acacia Wood"], "Dinner Set"),
    "Decor & lighting": (["Brass Diya", "Hanging Lantern", "Fairy Light", "Terracotta", "Ceramic Vase"], "Decor"),
    "Bath & towels": (["Cotton Bath", "Waffle", "Turkish", "Bamboo"], "Towel Set"),
    "Teak furniture": (["Solid Teak", "Sheesham and Teak", "Carved Teak", "Mid-Century Teak"], "Coffee Table"),
}
ITEM_ALT = {  # a second noun for some subcategories, so names vary
    "Kitchen & dining": ["Serving Bowl", "Mug Set", "Tray", "Dinner Set"],
    "Decor & lighting": ["Table Lamp", "Wall Art", "Diya Set", "Vase"],
    "Teak furniture": ["Coffee Table", "Bookshelf", "Bedside Table", "Dining Bench", "Console Table"],
    "Skincare": ["Serum", "Face Wash", "Moisturiser", "Face Mask"],
    "Makeup": ["Lipstick", "Kajal", "Foundation", "Blush"],
    "Haircare": ["Shampoo", "Hair Oil", "Conditioner", "Hair Mask"],
}
COLOURS = ["Indigo", "Black", "White", "Maroon", "Mustard", "Olive", "Teal", "Rust", "Ivory", "Navy", "Blush", "Grey"]

# Thread & Teak's own labels: group, subcategories they make
OWN_LABELS = {
    "Saanjh": ("Women's fashion", ["Kurtas & kurtis", "Ethnic sets", "Sarees"]),
    "Kaapi Studio": ("Women's fashion", ["Dresses", "Tops & tees", "Jeans & trousers"]),
    "Rivet & Row": ("Men's fashion", ["Jeans", "Shirts", "T-shirts & polos", "Trousers & chinos"]),
    "Little Teak": ("Kids", ["Girls' clothing", "Boys' clothing", "Baby & infant"]),
    "Stride Lab": ("Footwear", ["Sneakers", "Sandals & flats"]),
    "Thread & Teak Home": ("Home & living", ["Bedsheets & linen", "Cushions & covers", "Curtains", "Bath & towels"]),
    "Teakwood Atelier": ("Home & living", ["Teak furniture", "Decor & lighting", "Kitchen & dining"]),
}
BRAND_ROOTS = [
    "Aaranya", "Baansuri", "Chaaya", "Dhaaga", "Elaichi", "Firozi", "Gulbahar", "Hastika", "Indraneel", "Jharokha",
    "Kesariya", "Laheriya", "Meghwal", "Neelgagan", "Ojaswi", "Pankhudi", "Rangoli Lane", "Saavan", "Tulsi Tree",
    "Umang", "Vanya", "Yamuna Mill", "Zarda", "Amaltas", "Bakul", "Champa", "Devdaar", "Ektara", "Gulmarg",
    "Hira Moti", "Ilaya", "Jugnu", "Kalpa", "Leheri", "Madhubani Co", "Nakshi", "Palash", "Qila", "Roshni",
    "Sitara", "Taana", "Urvi", "Vrinda", "Bandhan", "Chikoo", "Dhoop", "Kaveri Mills", "Nilgiri Rose", "Parijat",
    "Sahyadri", "Tarang", "Ambar", "Basant", "Chandni", "Dariya", "Gehna", "Haveli Road", "Kesar Lane",
    "Malhar", "Noor", "Pratha", "Riwaaz", "Shringar",
]  # fmt: skip
BRAND_SUFFIX = {
    "Women's fashion": ["Threads", "Label", "Weaves", "Studio", "Loom", "Attire"],
    "Men's fashion": ["Menswear", "Tailors", "Denim Co", "Clothing", "Outfitters"],
    "Kids": ["Kids", "Junior", "Tots", "Little Ones"],
    "Footwear": ["Footwear", "Soles", "Steps", "Walk Co"],
    "Beauty": ["Botanicals", "Naturals", "Skin Lab", "Beauty"],
    "Home & living": ["Living", "Home", "Decor", "Crafts", "Interiors"],
}
BRAND_GROUP_W = {
    "Women's fashion": 0.30,
    "Men's fashion": 0.20,
    "Kids": 0.09,
    "Footwear": 0.13,
    "Beauty": 0.12,
    "Home & living": 0.16,
}

# --- Sales on the calendar ------------------------------------------------------------------------------------------

# id, name, kind, start, end, demand multiplier, extra discount, headline, groups (empty = all)
SALES = [
    ("EOSS-W25", "End of Season Sale - Winter 2025", "End of season sale", date(2025, 1, 1), date(2025, 1, 19), 1.85,
     0.25, "Flat 40 to 70% off", []),
    ("RDAY-25", "Republic Day Sale", "Holiday sale", date(2025, 1, 24), date(2025, 1, 27), 1.5, 0.15,
     "Up to 60% off", []),
    ("VDAY-25", "Valentine's Gifting Week", "Theme sale", date(2025, 2, 7), date(2025, 2, 14), 1.15, 0.05,
     "Gifts under 999", ["Beauty", "Women's fashion"]),
    ("HOLI-25", "Holi Colour Fest", "Theme sale", date(2025, 3, 8), date(2025, 3, 13), 1.15, 0.08,
     "Whites and pastels from 399", ["Women's fashion", "Men's fashion"]),
    ("FYEND-25", "Year-End Clearance", "Clearance", date(2025, 3, 21), date(2025, 3, 31), 1.3, 0.15,
     "Last sizes, up to 70% off", []),
    ("SUMMER-25", "Summer Refresh", "Category sale", date(2025, 5, 9), date(2025, 5, 15), 1.15, 0.10,
     "Cottons and linens from 499", ["Women's fashion", "Men's fashion", "Home & living"]),
    ("EOSS-S25", "End of Season Sale - Summer 2025", "End of season sale", date(2025, 6, 27), date(2025, 7, 20), 1.8,
     0.25, "Flat 40 to 70% off", []),
    ("RAKHI-25", "Raksha Bandhan Gifting", "Theme sale", date(2025, 8, 4), date(2025, 8, 8), 1.15, 0.05,
     "Gift sets and hampers", ["Beauty", "Home & living"]),
    ("IDAY-25", "Freedom Sale", "Holiday sale", date(2025, 8, 13), date(2025, 8, 17), 1.5, 0.15,
     "Up to 60% off", []),
    ("BFS-25", "Big Festive Sale 2025", "Festive sale", date(2025, 9, 26), date(2025, 10, 19), 2.7, 0.22,
     "Diwali deals, up to 75% off", []),
    ("WED-25", "The Wedding Edit", "Category sale", date(2025, 11, 21), date(2025, 11, 30), 1.2, 0.08,
     "Wedding wear and gifting", ["Women's fashion", "Men's fashion", "Footwear"]),
    ("YEAREND-25", "Year-End Sale", "Holiday sale", date(2025, 12, 24), date(2025, 12, 31), 1.35, 0.15,
     "Up to 60% off", []),
    ("EOSS-W26", "End of Season Sale - Winter 2026", "End of season sale", date(2026, 1, 1), date(2026, 1, 18), 1.9,
     0.25, "Flat 40 to 70% off", []),
    ("RDAY-26", "Republic Day Sale", "Holiday sale", date(2026, 1, 23), date(2026, 1, 26), 1.5, 0.15,
     "Up to 60% off", []),
    ("HOLI-26", "Holi Colour Fest", "Theme sale", date(2026, 2, 26), date(2026, 3, 3), 1.15, 0.08,
     "Whites and pastels from 399", ["Women's fashion", "Men's fashion"]),
    ("APP5-26", "App 5.0 Launch Week", "Launch", date(2026, 3, 12), date(2026, 3, 18), 1.25, 0.10,
     "Extra 15% off on the new app", []),
    ("FYEND-26", "Year-End Clearance", "Clearance", date(2026, 3, 20), date(2026, 3, 31), 1.3, 0.15,
     "Last sizes, up to 70% off", []),
    ("HOME-26", "Home Refresh Week", "Category sale", date(2026, 4, 17), date(2026, 4, 23), 1.2, 0.12,
     "Home and living from 299", ["Home & living"]),
    ("EOSS-S26", "End of Season Sale - Summer 2026", "End of season sale", date(2026, 6, 26), date(2026, 7, 19), 1.85,
     0.25, "Flat 40 to 70% off", []),
    ("IDAY-26", "Freedom Sale", "Holiday sale", date(2026, 8, 13), date(2026, 8, 16), 1.5, 0.15,
     "Up to 60% off", []),
    ("RAKHI-26", "Raksha Bandhan Gifting", "Theme sale", date(2026, 8, 22), date(2026, 8, 27), 1.15, 0.05,
     "Gift sets and hampers", ["Beauty", "Home & living"]),
    ("BFS-26", "Big Festive Sale 2026", "Festive sale", date(2026, 10, 16), date(2026, 11, 6), 3.4, 0.24,
     "Diwali deals, up to 80% off", []),
    ("WED-26", "The Wedding Edit", "Category sale", date(2026, 11, 20), date(2026, 11, 30), 1.2, 0.08,
     "Wedding wear and gifting", ["Women's fashion", "Men's fashion", "Footwear"]),
    ("YEAREND-26", "Year-End Sale", "Holiday sale", date(2026, 12, 23), date(2026, 12, 31), 1.35, 0.15,
     "Up to 60% off", []),
]  # fmt: skip
DIWALI = {date(2025, 10, 20), date(2025, 10, 21), date(2026, 11, 8)}
# Each sale's name with its year, so the same sale in 2025 and 2026 stays apart in charts
SALE_NAME = {s[0]: s[1] if s[1][-4:].isdigit() else f"{s[1]} {s[3].year}" for s in SALES}


def sale_on(day: date):
    return next((s for s in SALES if s[3] <= day <= s[4]), None)


def sale_multiplier(day: date) -> float:
    sale = sale_on(day)
    mult = 1.0
    if sale is not None:
        mult = sale[5] if not sale[8] else 1 + (sale[5] - 1) * 0.6
        t = (day - sale[3]).days
        left = (sale[4] - day).days
        if sale[2] == "Festive sale":
            # early access and the opening weekend are the biggest days; a second wave in the last week
            mult *= [1.75, 1.45, 1.25, 1.1][t] if t < 4 else (1.2 if left <= 5 else 0.92)
        elif t == 0:
            mult *= 1.25
    if day in DIWALI:
        mult *= 0.55
    if day.month == 12 and day.day == 25:
        mult *= 0.8
    return mult


# --- Names ---------------------------------------------------------------------------------------------------------

FIRST_F = [
    "Aditi", "Aishwarya", "Akanksha", "Amrita", "Anjali", "Anusha", "Aparna", "Bhavya", "Chitra", "Deepa", "Diya",
    "Esha", "Gauri", "Gayatri", "Harini", "Ishita", "Jaya", "Juhi", "Kajal", "Kirti", "Komal", "Kritika", "Madhuri",
    "Mansi", "Megha", "Mitali", "Nandita", "Nikita", "Nisha", "Pallavi", "Poonam", "Prachi", "Pragya", "Priya",
    "Radhika", "Rashmi", "Riya", "Ruchi", "Sakshi", "Sanjana", "Shikha", "Shruti", "Simran", "Sneha", "Sonal",
    "Swati", "Trisha", "Vaishali", "Vidya", "Yamini", "Aarohi", "Ishani", "Keerthana", "Lavanya", "Mrunal",
    "Nivedita", "Payal", "Rupali", "Sayali", "Tanushree", "Upasana", "Vandana",
]  # fmt: skip
FIRST_M = [
    "Aakash", "Abhinav", "Ajay", "Akshay", "Amit", "Anand", "Ankit", "Ashwin", "Bharat", "Chetan", "Darshan",
    "Deepak", "Dhruv", "Gopal", "Harsh", "Hemant", "Jatin", "Karthik", "Kiran", "Lokesh", "Mayank", "Mohit",
    "Naveen", "Nitin", "Pankaj", "Pranav", "Prateek", "Rahul", "Rajat", "Rakesh", "Ravi", "Sachin", "Sameer",
    "Saurabh", "Shubham", "Sudeep", "Tarun", "Uday", "Vijay", "Vinay", "Yash", "Yogesh", "Arnav", "Devansh",
    "Girish", "Jayesh", "Mihir", "Omkar", "Pritam", "Sahil", "Tejas", "Vishal",
]  # fmt: skip
LAST = [
    "Agarwal", "Bhat", "Chatterjee", "Chauhan", "Das", "Desai", "Dixit", "Gupta", "Hegde", "Jain", "Kapadia",
    "Khanna", "Kumar", "Mehra", "Mishra", "Mukherjee", "Naidu", "Pandey", "Parekh", "Patel", "Prasad", "Raghunathan",
    "Rajput", "Reddy", "Sahu", "Sharma", "Shetty", "Singh", "Sinha", "Srinivasan", "Thakur", "Tiwari", "Trivedi",
    "Verma", "Bose", "Ghosh", "Kamat", "Kaur", "Krishnan", "Menon", "Nair", "Pillai", "Rao", "Sawant", "Shah",
    "Joshi", "Kulkarni", "Banerjee", "Chopra", "Dutta", "Gill", "Iyer", "Lal", "Mathur", "Saxena", "Varghese",
]  # fmt: skip
MAIL_DOMAINS = ["mail.example", "inbox.example", "post.example", "webmail.example"]


# --- Building it ---------------------------------------------------------------------------------------------------


def build_brands() -> pd.DataFrame:
    rows = []
    for name, (group, _) in OWN_LABELS.items():
        rows.append((name, group, True, date(2022, 5, 1) + timedelta(days=int(rng.integers(0, 400))), 0.0, "Own label"))
    roots = list(BRAND_ROOTS)
    seen = set()
    groups = list(BRAND_GROUP_W)
    while len(rows) < 607:
        group = pick(groups, p=norm(list(BRAND_GROUP_W.values())))
        name = f"{pick(roots)} {pick(BRAND_SUFFIX[group])}"
        if name in seen:
            continue
        seen.add(name)
        onboarded = date(2022, 4, 1) + timedelta(days=int(rng.integers(0, 1600)))
        tier = pick(["Premium", "Core", "Value"], p=[0.2, 0.55, 0.25])
        rows.append((name, group, False, onboarded, round(float(rng.uniform(18, 32)), 1), tier))
    return pd.DataFrame(
        [
            {
                "brand_id": i + 1,
                "brand_name": r[0],
                "primary_group": r[1],
                "is_own_label": r[2],
                "onboarded_on": r[3],
                "commission_pct": r[4] if not r[2] else None,
                "brand_tier": r[5],
            }
            for i, r in enumerate(rows)
        ]
    )


def build_products(brands: pd.DataFrame) -> pd.DataFrame:
    rows = []

    def add(brand_id, brand, own, group, sub, faulty=False, word=None, colour=None, popularity=None):
        low, high, *_ = CATALOGUE[group][sub]
        words, noun = ITEM_WORDS[sub]
        noun = pick(ITEM_ALT[sub]) if sub in ITEM_ALT else noun
        word = word or pick(words)
        colour = colour or pick(COLOURS)
        mrp = price9(math.exp(rng.uniform(math.log(low), math.log(high))) * (1.15 if own else 1.0))
        base_disc = float(rng.uniform(0.05, 0.3))
        cost_ratio = float(rng.uniform(0.29, 0.37) if own else rng.uniform(0.42, 0.5))
        launch = date(2024, 6, 1) + timedelta(days=int(rng.integers(0, 880)))
        if rng.random() < 0.55:
            launch = date(2023, 1, 1) + timedelta(days=int(rng.integers(0, 500)))
        rows.append(
            {
                "brand_id": brand_id,
                "brand_name": brand,
                "is_own_label": own,
                "category_id": SUB_ID[sub],
                "category_group": group,
                "category_name": sub,
                "product_name": f"{brand} {word} {noun}",
                "colour": colour,
                "mrp": float(mrp),
                "base_discount_pct": round(base_disc, 3),
                "unit_cost": float(round(mrp * cost_ratio, 2)),
                "launch_date": launch,
                "popularity": popularity if popularity is not None else float(rng.lognormal(0, 0.9)),
                "faulty_batch": faulty,
            }
        )

    by_name = dict(zip(brands["brand_name"], brands["brand_id"], strict=True))
    # own labels: about 600 products, more popular than the average partner product
    for brand, (group, subs) in OWN_LABELS.items():
        for sub in subs:
            for _ in range(int(rng.integers(18, 32))):
                add(by_name[brand], brand, True, group, sub, popularity=float(rng.lognormal(0.5, 0.8)))
    # the slim fit denim that was mis-cut in May 2026: five colours, launched in March, pushed by the summer campaign
    for colour in ["Indigo", "Black", "Grey", "Navy", "Olive"]:
        add(
            by_name["Rivet & Row"], "Rivet & Row", True, "Men's fashion", "Jeans", True, "Slim Fit Stretch", colour, 3.0
        )
        rows[-1]["launch_date"] = date(2026, 3, 2)
        rows[-1]["product_name"] = f"Rivet & Row Slim Fit Stretch Denim - {colour}"
    for row in brands[~brands["is_own_label"]].itertuples():
        subs = list(CATALOGUE[row.primary_group])
        for _ in range(int(rng.integers(2, 9))):
            add(row.brand_id, row.brand_name, False, row.primary_group, pick(subs))
    df = pd.DataFrame(rows)
    df.insert(0, "product_id", range(1, len(df) + 1))
    df.insert(
        1, "sku", [f"TT-{g[:2].upper()}-{i:05d}" for i, g in zip(df["product_id"], df["category_group"], strict=True)]
    )
    return df


def main() -> None:  # one long, plain recipe reads better here than many small pieces
    for sub in ("shop", "app", "files"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)

    warehouses = pd.DataFrame(
        [
            {
                "warehouse_id": w[0],
                "warehouse_code": w[1],
                "warehouse_name": w[2],
                "city": w[3],
                "state": w[4],
                "region": w[5],
                "latitude": w[6],
                "longitude": w[7],
                "opened_on": w[8],
                "capacity_units": w[9],
                "manager_name": w[10],
                "manager_email": w[10].lower().replace(" ", ".") + "@threadteak.example",
            }
            for w in WAREHOUSES
        ]
    )
    categories = pd.DataFrame(
        [
            {
                "category_id": SUB_ID[s],
                "category_group": g,
                "category_name": s,
                "category_head": GROUP_HEAD[g],
                "category_head_email": GROUP_HEAD[g].lower().replace(" ", ".") + "@threadteak.example",
                "price_band_low": CATALOGUE[g][s][0],
                "price_band_high": CATALOGUE[g][s][1],
            }
            for g, s in SUBS
        ]
    )
    brands = build_brands()
    products = build_products(brands)
    print("catalogue", len(brands), "brands", len(products), "products")

    # --- daily demand ------------------------------------------------------------------------------------------
    days = [START + timedelta(days=d) for d in range(DAYS)]
    month_f = [1.0, 0.9, 1.0, 0.94, 0.98, 0.84, 0.93, 0.98, 1.02, 1.08, 1.08, 1.05]
    week_f = [0.92, 0.95, 0.97, 0.98, 1.02, 1.1, 1.12]
    lam = np.array(
        [(1 + 0.4 * d / 365) * month_f[day.month - 1] * week_f[day.weekday()] * sale_multiplier(day) for d, day in
         enumerate(days)]
    )  # fmt: skip
    lam *= TARGET_ORDERS / lam.sum()

    # --- customers -------------------------------------------------------------------------------------------
    n_cust = 28_000
    pre = int(n_cust * 0.2)
    signup_days = np.concatenate(
        [
            -rng.integers(30, 1000, size=pre),  # before 2025 (the app opened in 2022)
            np.sort(rng.choice(DAYS, size=n_cust - pre, p=norm(lam**0.85))),
        ]
    )
    signup_days.sort()
    cust_city = rng.choice(len(CITIES), size=n_cust, p=CITY_W)
    female = rng.random(n_cust) < 0.63
    cust_rows = []
    for i in range(n_cust):
        first = pick(FIRST_F) if female[i] else pick(FIRST_M)
        last = pick(LAST)
        city = CITIES[cust_city[i]]
        signup = START + timedelta(days=int(signup_days[i]))
        cust_rows.append(
            {
                "customer_id": i + 1,
                "customer_code": f"C{100000 + i + 1}",
                "full_name": f"{first} {last}",
                "email": f"{first}.{last}{int(rng.integers(1, 99))}@{pick(MAIL_DOMAINS)}".lower(),
                "phone": f"+91 90000 0{(i * 7919 + 1234) % 10000:04d}",  # the fictional range only
                "gender": "Female" if female[i] else "Male",
                "city": city[0],
                "state": city[1],
                "region": city[2],
                "pincode": f"{city[7]}{int(rng.integers(1, 99)):03d}",
                "latitude": round(city[3] + float(rng.normal(0, 0.05)), 5),
                "longitude": round(city[4] + float(rng.normal(0, 0.05)), 5),
                "signup_date": signup,
                "signup_platform": pick(["Android", "iOS", "Web"], p=[0.6, 0.22, 0.18]),
                "acquisition_source": pick(
                    ["Organic search", "Paid social", "Search ads", "Influencer", "Referral", "Offline event"],
                    p=[0.3, 0.24, 0.18, 0.14, 0.1, 0.04],
                ),
            }
        )
    customers = pd.DataFrame(cust_rows)
    cust_weight = rng.lognormal(0, 0.95, size=n_cust)
    metro_city = np.array([CITIES[c][6] for c in cust_city])

    # --- products as arrays per subcategory ------------------------------------------------------------------
    prod = {}
    for sub_name in SUB_ID:
        part = products[products["category_name"] == sub_name]
        prod[sub_name] = {
            "id": part["product_id"].to_numpy(),
            "mrp": part["mrp"].to_numpy(),
            "disc": part["base_discount_pct"].to_numpy(),
            "cost": part["unit_cost"].to_numpy(),
            "pop": part["popularity"].to_numpy(),
            "launch": np.array([d.toordinal() for d in part["launch_date"]]),
            "own": part["is_own_label"].to_numpy(),
            "faulty": part["faulty_batch"].to_numpy(),
        }

    # --- coupons ---------------------------------------------------------------------------------------------
    coupons = [
        ("TEAKNEW150", "Rs 150 off your first order", "First order", "flat", 150, 999, START, END, "App and web"),
        ("APP15", "Extra 15% off on the new app", "App 5.0 launch", "percent", 15, 1499, date(2026, 3, 12),
         date(2026, 3, 31), "App only"),
        ("REFER200", "Rs 200 off for a friend you referred", "Referral", "flat", 200, 1499, START, END, "App and web"),
        ("CARD10", "10% off with partner credit cards", "Card offer", "percent", 10, 2499, START, END, "App and web"),
        ("PUSH12", "12% off from a push notification", "Push", "percent", 12, 999, START, END, "App only"),
        ("HOME20", "20% off home and living", "Home Refresh Week", "percent", 20, 1499, date(2026, 4, 17),
         date(2026, 4, 23), "App and web"),
    ]  # fmt: skip
    for sale in SALES:
        if sale[2] in ("End of season sale", "Festive sale", "Holiday sale"):
            code = sale[0].replace("-", "")
            flat = 500 if sale[2] == "Festive sale" else 250
            name = SALE_NAME[sale[0]]
            coupons.append((f"{code}X{flat}", f"Rs {flat} off in the {name}", name, "flat", flat,
                            2999 if flat == 500 else 1999, sale[3], sale[4], "App and web"))  # fmt: skip
    # influencer codes: one per creator, used across that creator's campaigns
    handles_a = ["style", "desi", "drape", "kurta", "sneaker", "decor", "glow", "thrift", "saree", "home", "denim",
                 "festive", "minimal", "ethnic", "street", "cosy", "mumbai", "blr", "delhi", "chai"]  # fmt: skip
    handles_b = ["diaries", "edit", "notes", "stories", "with", "byme", "club", "tales", "corner", "journal"]
    creators = []
    seen_handles = set()
    while len(creators) < 84:
        handle = f"{pick(handles_a)}{pick(handles_b)}{int(rng.integers(1, 99))}"
        if handle in seen_handles:
            continue
        seen_handles.add(handle)
        tier = pick(["Nano", "Micro", "Mid-tier", "Macro"], p=[0.35, 0.38, 0.19, 0.08])
        followers = int(
            {"Nano": rng.integers(5, 10), "Micro": rng.integers(10, 100), "Mid-tier": rng.integers(100, 500),
             "Macro": rng.integers(500, 1600)}[tier] * 1000
        )  # fmt: skip
        group = pick(GROUPS, p=[0.32, 0.18, 0.08, 0.12, 0.14, 0.16])
        code = (handle[:6] + str(10 + len(creators))).upper()
        creators.append({"handle": "@" + handle, "tier": tier, "followers": followers, "group": group, "code": code})
        coupons.append((code, f"Creator code for @{handle}", "Influencer", "percent", 10, 999, START, END,
                        "App and web"))  # fmt: skip
    coupon_df = pd.DataFrame(
        [
            {
                "coupon_id": i + 1,
                "coupon_code": c[0],
                "description": c[1],
                "campaign": c[2],
                "discount_type": c[3],
                "discount_value": c[4],
                "min_order_value": c[5],
                "valid_from": c[6],
                "valid_to": c[7],
                "channel": c[8],
            }
            for i, c in enumerate(coupons)
        ]
    )
    coupon_id = dict(zip(coupon_df["coupon_code"], coupon_df["coupon_id"], strict=True))
    coupon_spec = {c[0]: c for c in coupons}
    # influencer campaigns: each creator runs 2 to 7 campaigns, mostly around sales
    campaigns = []
    for creator in creators:
        for _ in range(int(rng.integers(2, 8))):
            if rng.random() < 0.6:
                sale = pick([s for s in SALES if s[2] != "Theme sale"])
                start = sale[3] - timedelta(days=int(rng.integers(0, 4)))
                sale_name = SALE_NAME[sale[0]]
            else:
                start = START + timedelta(days=int(rng.integers(0, DAYS - 20)))
                sale_name = None
            end = min(END, start + timedelta(days=int(rng.integers(7, 21))))
            campaigns.append({**creator, "start": start, "end": end, "sale": sale_name})
    campaigns.sort(key=lambda c: c["start"])

    # --- orders ----------------------------------------------------------------------------------------------
    hour_w = norm([1, 0.6, 0.3, 0.2, 0.2, 0.3, 0.6, 1.2, 1.8, 2.4, 2.8, 3.2, 3.8, 3.9, 3.4, 3.0, 2.9, 3.0, 3.3, 3.8,
                   4.6, 5.2, 4.8, 2.6])  # fmt: skip
    group_names = GROUPS
    orders, items, payments, shipments, returns, redemptions = [], [], [], [], [], []
    oid = item_id = 0
    first_order_done = np.zeros(n_cust, dtype=bool)
    first_order_done[:pre] = True  # customers from before 2025 had their first order then
    camp_by_day: dict[int, list[int]] = {}
    for ci, c in enumerate(campaigns):
        for k in range((c["start"] - START).days, (c["end"] - START).days + 1):
            camp_by_day.setdefault(k, []).append(ci)
    camp_orders = [[0, 0.0] for _ in campaigns]
    return_reasons_apparel = ["Size too small", "Size too large", "Didn't like the colour or look",
                              "Quality not as expected", "Damaged or defective", "Wrong item delivered",
                              "Changed my mind"]  # fmt: skip
    reason_w_apparel = [0.21, 0.19, 0.2, 0.15, 0.07, 0.05, 0.13]
    return_reasons_other = ["Damaged or defective", "Quality not as expected", "Not as shown in the photos",
                            "Wrong item delivered", "Changed my mind"]  # fmt: skip
    reason_w_other = [0.3, 0.25, 0.2, 0.1, 0.15]
    couriers = {
        "BHW": (["Delhivery", "Blue Dart", "Xpressbees", "Shadowfax", "Ekart"], [0.34, 0.16, 0.22, 0.14, 0.14]),
        "GGN": (["Delhivery", "Blue Dart", "Xpressbees", "Ekart", "Ecom Express"], [0.32, 0.18, 0.2, 0.18, 0.12]),
        "BLR": (["Delhivery", "Shadowfax", "Xpressbees", "Blue Dart", "Ekart"], [0.3, 0.24, 0.2, 0.14, 0.12]),
        "CCU": (["Delhivery", "Ecom Express", "Xpressbees", "India Post", "Blue Dart"], [0.36, 0.22, 0.2, 0.1, 0.12]),
        "HYD": (["Delhivery", "Shadowfax", "Xpressbees", "Ekart"], [0.34, 0.26, 0.22, 0.18]),
    }
    for d, day in enumerate(days):
        t = d / (DAYS - 1)
        sale = sale_on(day)
        n = int(rng.poisson(lam[d]))
        if n == 0:
            continue
        k = int(np.searchsorted(signup_days, d, side="right"))
        w = cust_weight[:k] * (1 + 9 * ((d - signup_days[:k]) < 10))
        chosen = rng.choice(k, size=n, p=w / w.sum())
        share = np.array([SHARE_START[g] + (SHARE_END[g] - SHARE_START[g]) * t for g in group_names])
        if day.month in (10, 11):
            share *= [1.12, 1.05, 1.05, 1.0, 1.05, 1.25]  # ethnic wear and Diwali decor
        if sale is not None and sale[8]:
            share *= [1.5 if g in sale[8] else 1.0 for g in group_names]
        share = norm(share)
        cod_p = 0.38 - 0.19 * t
        method_p = norm([0.30 + 0.22 * t, 0.17 - 0.03 * t, 0.07 - 0.03 * t, 0.05 + 0.04 * t, 0.03 - 0.01 * t])
        for ci in chosen:
            oid += 1
            hour = int(rng.choice(24, p=hour_w))
            ts = datetime(day.year, day.month, day.day, hour, int(rng.integers(0, 60)), int(rng.integers(0, 60)))
            city_i = int(cust_city[ci])
            city = CITIES[city_i]
            code = warehouse_for(city_i, day)
            app_share = 0.78 + 0.08 * t
            platform = pick(["Android", "iOS"], p=[0.72, 0.28]) if rng.random() < app_share else "Web"
            n_lines = int(min(5, 1 + rng.poisson(0.45)))
            total = cost = mrp_total = 0.0
            lines = []
            for _ in range(n_lines):
                g = group_names[int(rng.choice(len(group_names), p=share))]
                subs = list(CATALOGUE[g])
                sw = np.array([CATALOGUE[g][s][2] for s in subs])
                if day.month in (11, 12, 1):
                    sw = sw * [1.8 if CATALOGUE[g][s][4] == "winter" else 1.0 for s in subs]
                if day.month in (4, 5, 6):
                    sw = sw * [1.4 if CATALOGUE[g][s][4] == "summer" else 1.0 for s in subs]
                if g == "Men's fashion" and between(day, (date(2026, 3, 2), DENIM_FAULT[1])):
                    sw = sw * [2.0 if s == "Jeans" else 1.0 for s in subs]  # "The Denim Drop" campaign
                if day.month in (10, 11):
                    sw = sw * [1.5 if CATALOGUE[g][s][4] in ("ethnic", "festive_decor") else 1.0 for s in subs]
                sub = subs[int(rng.choice(len(subs), p=norm(sw)))]
                p = prod[sub]
                live = p["launch"] <= day.toordinal()
                pop = np.where(live, p["pop"], 0.0)
                if between(day, (date(2026, 3, 2), DENIM_FAULT[1])):
                    pop = np.where(p["faulty"], pop * 12, pop)  # the summer denim campaign
                if g == "Kids":
                    pop = np.where(p["own"], pop * (1.0 - 0.35 * t), pop)
                j = int(rng.choice(len(pop), p=pop / pop.sum()))
                qty = int(pick([1, 2, 3], p=[0.9, 0.08, 0.02]))
                cap = 0.4 if sub == "Teak furniture" else (0.35 if g == "Beauty" else 0.72)
                extra = sale[6] if sale is not None and (not sale[8] or g in sale[8]) else 0.0
                disc = min(cap, float(p["disc"][j]) + extra + float(rng.normal(0, 0.02)))
                disc = max(0.0, disc)
                unit_price = float(price9(p["mrp"][j] * (1 - disc)))
                item_id += 1
                line_total = unit_price * qty
                lines.append(
                    {
                        "order_item_id": item_id,
                        "order_id": oid,
                        "product_id": int(p["id"][j]),
                        "quantity": qty,
                        "mrp": float(p["mrp"][j]),
                        "unit_price": unit_price,
                        "discount_pct": round(1 - unit_price / float(p["mrp"][j]), 3),
                        "line_amount": line_total,
                        "line_cost": round(float(p["cost"][j]) * qty, 2),
                        "_group": g,
                        "_sub": sub,
                        "_faulty": bool(p["faulty"][j]) and between(day, DENIM_FAULT),
                        "_own": bool(p["own"][j]),
                    }
                )
                total += line_total
                cost += float(p["cost"][j]) * qty
                mrp_total += float(p["mrp"][j]) * qty
            # coupon
            coupon = None
            first = not first_order_done[ci]
            first_order_done[ci] = True
            r = rng.random()
            if first and total >= 999 and r < 0.55:
                coupon = "TEAKNEW150"
            elif camp_by_day.get(d) and r < 0.09:
                camp = camp_by_day[d][int(rng.integers(0, len(camp_by_day[d])))]
                coupon = campaigns[camp]["code"]
            elif sale is not None and r < 0.3:
                code_flat = next((c for c in coupon_spec if c.startswith(sale[0].replace("-", "") + "X")), None)
                coupon = code_flat
            elif between(day, (date(2026, 3, 12), date(2026, 3, 31))) and platform != "Web" and r < 0.35:
                coupon = "APP15"
            elif sale is not None and sale[0] == "HOME-26" and r < 0.45:
                coupon = "HOME20"
            elif r > 0.965:
                coupon = pick(["REFER200", "CARD10", "PUSH12"])
            coupon_disc = 0.0
            if coupon is not None:
                spec = coupon_spec[coupon]
                if total < spec[5]:
                    coupon = None
                else:
                    coupon_disc = float(spec[4]) if spec[3] == "flat" else round(min(500.0, total * spec[4] / 100))
            shipping_fee = 0.0 if total >= 799 else 79.0
            net = total - coupon_disc + shipping_fee
            # payment
            cod_allowed = net <= 15000
            cod_here = cod_p * (0.8 if metro_city[ci] else 1.3)
            if cod_allowed and rng.random() < cod_here:
                method = "Cash on delivery"
            else:
                method = pick(["UPI", "Card", "Wallet", "Pay later", "Net banking"], p=method_p)
            if coupon == "CARD10":
                method = "Card"
            provider = {
                "UPI": lambda: pick(["Google Pay", "PhonePe", "Paytm", "BHIM"], p=[0.38, 0.42, 0.14, 0.06]),
                "Card": lambda: pick(["Visa", "Mastercard", "RuPay"], p=[0.48, 0.34, 0.18]),
                "Wallet": lambda: pick(["Paytm Wallet", "Mobikwik", "Teak Wallet"], p=[0.5, 0.2, 0.3]),
                "Pay later": lambda: pick(["Simpl", "LazyPay", "Teak Later"], p=[0.45, 0.35, 0.2]),
                "Net banking": lambda: "Net banking",
                "Cash on delivery": lambda: "Cash",
            }[method]()
            # what happens to it
            recent = (END - day).days
            cancel_p = 0.07 if method == "Cash on delivery" else 0.03
            status = "Delivered"
            zone = zone_of(city_i, code)
            dispatched = delivered = None
            rto = False
            if rng.random() < cancel_p:
                status = "Cancelled"
            else:
                lag_h = float(rng.gamma(2.0, 4.5)) + (6 if sale is not None and sale[2] == "Festive sale" else 0)
                dispatched = ts + timedelta(hours=lag_h)
                transit = TRANSIT[zone] * float(rng.lognormal(0, 0.22))
                if sale is not None and sale[2] == "Festive sale":
                    transit += float(rng.uniform(0.0, 0.9))
                # a missed line haul or a failed first attempt: a few parcels every day, more in a rush
                festive = sale is not None and sale[2] == "Festive sale"
                if rng.random() < (0.13 if festive else 0.065):
                    transit += float(rng.uniform(1.0, 3.0))
                if code == "CCU" and between(day, FLOODS) and rng.random() < 0.65:
                    transit += float(rng.uniform(1.5, 4.5))
                fog = (day.month == 12 and day.day >= 15) or (day.month == 1 and day.day <= 15)
                if code == "GGN" and fog and rng.random() < 0.5:
                    transit += float(rng.uniform(0.5, 1.8))  # winter fog in the north
                if code == "HYD" and day < HYD_OPEN + timedelta(days=45):
                    transit += float(rng.uniform(0.0, 0.8))  # a new warehouse finding its feet
                delivered = dispatched + timedelta(days=transit)
                rto_p = 0.035
                if method == "Cash on delivery":
                    rto_p = (0.17 if metro_city[ci] else 0.25) - (0.035 if day >= ADDRESS_CHECKS else 0)
                if code == "CCU" and between(day, FLOODS):
                    rto_p += 0.09
                if rng.random() < rto_p:
                    rto = True
                    status = "RTO"
                    delivered = None
                if delivered is not None and delivered.date() > END:
                    status = "Shipped"
                    delivered = None
                if dispatched.date() > END or (recent <= 1 and rng.random() < 0.6):
                    status = "Processing"
                    dispatched = delivered = None
                    rto = False
            orders.append(
                {
                    "order_id": oid,
                    "order_number": f"TT{day:%y%m%d}{oid % 100000:05d}",
                    "customer_id": int(ci) + 1,
                    "order_ts": ts,
                    "order_date": day,
                    "platform": platform,
                    "warehouse_id": WH[code][0],
                    "ship_city": city[0],
                    "ship_state": city[1],
                    "ship_region": city[2],
                    "ship_pincode": customers.at[int(ci), "pincode"],
                    "items_count": len(lines),
                    "mrp_total": mrp_total,
                    "items_total": total,
                    "coupon_code": coupon,
                    "coupon_discount": coupon_disc,
                    "shipping_fee": shipping_fee,
                    "net_amount": net,
                    "payment_method": method,
                    "status": status,
                    "sale_event": SALE_NAME[sale[0]] if sale is not None else None,
                    "is_first_order": first,
                }
            )
            if coupon is not None:
                redemptions.append(
                    {
                        "redemption_id": len(redemptions) + 1,
                        "coupon_id": coupon_id[coupon],
                        "order_id": oid,
                        "customer_id": int(ci) + 1,
                        "redeemed_at": ts,
                        "discount_amount": coupon_disc,
                    }
                )
                if coupon_spec[coupon][2] == "Influencer":
                    for camp in camp_by_day.get(d, []):
                        if campaigns[camp]["code"] == coupon:
                            camp_orders[camp][0] += 1
                            camp_orders[camp][1] += total
                            break
            # payment row
            paid_at = ts + timedelta(seconds=int(rng.integers(20, 300)))
            refund = 0.0
            if method == "Cash on delivery":
                pay_status = {
                    "Delivered": "Collected on delivery",
                    "Cancelled": "Not collected",
                    "RTO": "Not collected",
                }
                pstatus = pay_status.get(status, "Due on delivery")
                paid = delivered if status == "Delivered" else None
                fee = 0.0
                cod_fee = 35.0 if status != "Cancelled" else 0.0
            else:
                pstatus = "Captured"
                paid = paid_at
                fee_rate = {"UPI": 0.0, "Card": 0.018, "Wallet": 0.015, "Pay later": 0.025, "Net banking": 0.012}
                fee = round(net * fee_rate[method], 2)
                cod_fee = 0.0
                if status in ("Cancelled", "RTO"):
                    pstatus = "Refunded"
                    refund = net
            payments.append(
                {
                    "payment_id": oid,
                    "order_id": oid,
                    "method": method,
                    "provider": provider,
                    "amount": net,
                    "status": pstatus,
                    "paid_at": paid,
                    "gateway_fee": fee,
                    "cod_handling_fee": cod_fee,
                    "refund_amount": refund,
                }
            )
            # shipment row
            if dispatched is not None:
                courier_names, courier_w = couriers[code]
                courier = pick(courier_names, p=courier_w)
                promised = (ts + timedelta(days=PROMISE[zone])).date()
                furniture = any(line["_sub"] == "Teak furniture" for line in lines)
                ship_cost = {"Local": 42, "Regional": 58, "National": 86, "Remote": 118}[zone] + 9 * (len(lines) - 1)
                if furniture:
                    ship_cost += 900
                shipments.append(
                    {
                        "shipment_id": oid,
                        "order_id": oid,
                        "warehouse_id": WH[code][0],
                        "courier": courier,
                        "zone": zone,
                        "ship_city": city[0],
                        "ship_state": city[1],
                        "ship_region": city[2],
                        "dispatched_at": dispatched.replace(microsecond=0),
                        "promised_date": promised,
                        "delivered_at": delivered.replace(microsecond=0) if delivered is not None else None,
                        "delivery_attempts": int(1 + rng.poisson(0.9 if rto else 0.15)),
                        "is_rto": rto,
                        "shipping_cost": float(ship_cost),
                        "status": "RTO" if rto else ("Delivered" if delivered is not None else "In transit"),
                    }
                )
            # returns of delivered lines
            all_returned = True
            for line in lines:
                if status != "Delivered" or delivered is None:
                    all_returned = False
                    break
                rate = CATALOGUE[line["_group"]][line["_sub"]][3]
                if line["_faulty"]:
                    rate = 0.55
                req = delivered + timedelta(days=float(rng.uniform(0.5, 9)))
                if rng.random() >= rate or req.date() > END:
                    all_returned = False
                    continue
                apparel = line["_group"] in ("Women's fashion", "Men's fashion", "Kids", "Footwear")
                if line["_faulty"]:
                    reason = "Size too small" if rng.random() < 0.82 else "Quality not as expected"
                elif apparel:
                    reason = pick(return_reasons_apparel, p=reason_w_apparel)
                else:
                    reason = pick(return_reasons_other, p=reason_w_other)
                size_reason = reason.startswith("Size")
                r_state = "Refunded"
                if size_reason and rng.random() < 0.32:
                    r_state = "Exchanged"
                elif rng.random() < 0.04:
                    r_state = "Rejected at quality check"
                if (END - req.date()).days < 4:
                    r_state = "Pickup scheduled"
                refund_amt = line["line_amount"] if r_state == "Refunded" else 0.0
                refund_mode = None
                if r_state == "Refunded":
                    refund_mode = "Bank transfer" if method == "Cash on delivery" else "Original payment method"
                    if rng.random() < 0.22:
                        refund_mode = "Teak Wallet credit"
                returns.append(
                    {
                        "return_id": len(returns) + 1,
                        "order_id": oid,
                        "order_item_id": line["order_item_id"],
                        "product_id": line["product_id"],
                        "requested_at": req.replace(microsecond=0),
                        "reason": reason,
                        "detail": "Waist runs about 2 inches small" if line["_faulty"] and size_reason else None,
                        "status": r_state,
                        "refund_amount": refund_amt,
                        "refund_mode": refund_mode,
                        "picked_up_at": (req + timedelta(days=float(rng.uniform(0.5, 2.5)))).replace(microsecond=0)
                        if r_state != "Pickup scheduled"
                        else None,
                    }
                )
                line["_returned"] = True
                payments[-1]["refund_amount"] += refund_amt
            if all_returned and status == "Delivered" and lines:
                orders[-1]["status"] = "Returned"
            for line in lines:
                line["is_returned"] = bool(line.pop("_returned", False))
                items.append(line)
    print("orders", len(orders), "items", len(items), "returns", len(returns), "redemptions", len(redemptions))

    orders_df = pd.DataFrame(orders)
    items_df = pd.DataFrame(items)
    # loyalty tier from what each customer spent on delivered orders
    spent = orders_df[orders_df["status"].isin(["Delivered", "Returned"])].groupby("customer_id")["net_amount"].sum()
    customers["lifetime_tier"] = (
        customers["customer_id"]
        .map(spent)
        .fillna(0)
        .map(lambda v: "Platinum" if v >= 40000 else "Gold" if v >= 15000 else "Silver" if v >= 5000 else "Member")
    )

    # --- weekly stock by warehouse and category ---------------------------------------------------------------
    o_small = orders_df[["order_id", "order_date", "warehouse_id"]]
    lines_wh = items_df[["order_id", "product_id", "quantity", "_sub"]].merge(o_small, on="order_id")
    lines_wh["week"] = pd.to_datetime(lines_wh["order_date"]).dt.to_period("W-SUN").dt.start_time.dt.date
    weekly = lines_wh.groupby(["week", "warehouse_id", "_sub"])["quantity"].sum()
    avg_cost = products.groupby("category_name")["unit_cost"].mean()
    mondays = [START + timedelta(days=(7 - START.weekday()) % 7 + 7 * k) for k in range(104)]
    mondays = [m for m in mondays if m <= END]
    stock = []
    for wcode in WH:
        wid, opened = WH[wcode][0], WH[wcode][8]
        for sub_name in SUB_ID:
            for m in mondays:
                if m < opened:
                    continue
                ahead = sum(float(weekly.get((m + timedelta(days=7 * k), wid, sub_name), 0)) for k in range(4))
                daily = max(ahead / 28.0, 0.05)
                cover = 1.35
                if m.month == 9 or (m.month == 10 and m.day < 12):
                    cover = 2.1  # stocking up for the festive sale
                if sale_on(m) is not None and sale_on(m)[2] == "Festive sale":
                    cover = 0.85
                if wcode == "CCU" and between(m, FLOODS):
                    cover = 0.95
                cover *= float(rng.lognormal(0, 0.12))
                units = int(daily * 28 * cover) + int(rng.integers(5, 40))
                stock.append(
                    {
                        "snapshot_date": m,
                        "warehouse_id": wid,
                        "category_id": SUB_ID[sub_name],
                        "units_on_hand": units,
                        "stock_value": round(units * float(avg_cost[sub_name]), 2),
                        "days_of_cover": round(units / daily, 1),
                        "stockout_skus": int(rng.poisson(max(0.2, (1.25 - cover) * 22))),
                    }
                )
    stock_df = pd.DataFrame(stock)
    stock_df.insert(0, "snapshot_id", range(1, len(stock_df) + 1))
    print("stock rows", len(stock_df))

    # --- the shop database -----------------------------------------------------------------------------------
    products_out = products.drop(columns=["popularity", "faulty_batch"])
    items_out = items_df.drop(columns=["_group", "_sub", "_faulty", "_own"])
    tables = {
        "warehouses": warehouses,
        "categories": categories,
        "brands": brands,
        "products": products_out,
        "customers": customers,
        "coupons": coupon_df,
        "orders": orders_df,
        "order_items": items_out,
        "payments": pd.DataFrame(payments),
        "shipments": pd.DataFrame(shipments),
        "returns": pd.DataFrame(returns),
        "coupon_redemptions": pd.DataFrame(redemptions),
        "inventory_snapshots": stock_df,
    }
    for name, df in tables.items():
        df.to_parquet(OUT / "shop" / f"{name}.parquet", index=False)
        print("shop", name, len(df))

    write_app(lam, days, products, items_df, orders_df, customers)
    write_files(lam, days, orders_df, items_df, customers, campaigns, camp_orders)
    print("done")


# --- The app's MongoDB -----------------------------------------------------------------------------------------------


def app_version(platform: str, day: date) -> str:
    if platform == "Web":
        return "web"
    steps = [
        (date(2025, 1, 1), "4.6"),
        (date(2025, 4, 8), "4.7"),
        (date(2025, 8, 5), "4.8"),
        (date(2025, 12, 2), "4.9"),
        (APP_V5, "5.0"),
        (date(2026, 6, 2), "5.1"),
        (date(2026, 9, 8), "5.2"),
        (date(2026, 11, 24), "5.3"),
    ]
    current = [i for i, (d, _) in enumerate(steps) if d <= day]
    i = current[-1]
    # people update over two or three weeks, so some still run the version before
    since = (day - steps[i][0]).days
    if i > 0 and rng.random() < max(0.0, 0.7 - since / 25):
        i -= 1
    patch = int(rng.integers(0, 4))
    return f"{steps[i][1]}.{patch}"


def write_app(lam, days, products, items_df, orders_df, customers) -> None:
    sessions = []
    android = ["Samsung Galaxy M34", "Redmi Note 13", "Vivo Y27", "OnePlus Nord CE 3", "Realme Narzo 60",
               "Oppo A78", "Samsung Galaxy A15", "Poco X6", "Motorola G54"]  # fmt: skip
    iphones = ["iPhone 12", "iPhone 13", "iPhone 14", "iPhone 15", "iPhone 16", "iPhone SE"]
    sources = ["Organic", "Push notification", "Paid social", "Search ads", "Influencer link", "Email", "Affiliate"]
    sid = 0
    for d, day in enumerate(days):
        t = d / (len(days) - 1)
        sale = sale_on(day)
        n = int(rng.poisson(lam[d] * 0.68))
        for _ in range(n):
            sid += 1
            platform = pick(["Android", "iOS", "Web"], p=norm([0.56 + 0.04 * t, 0.2 + 0.04 * t, 0.24 - 0.08 * t]))
            version = app_version(platform, day)
            v5 = platform != "Web" and not version.startswith("4.")
            src = pick(sources, p=[0.36, 0.17, 0.16, 0.12, 0.08, 0.06, 0.05])
            p_view = 0.58
            p_cart = 0.24 if v5 else 0.2
            p_check = 0.48 if v5 else 0.42
            p_order = 0.56 if v5 else 0.5
            if platform == "iOS":
                p_cart, p_order = p_cart * 1.08, p_order * 1.05
            if platform == "Web":
                p_cart, p_check = p_cart * 0.85, p_check * 0.9
            if sale is not None:
                p_cart, p_order = p_cart * 1.2, p_order * 1.1
            if src == "Push notification":
                p_view = 0.7
            viewed = rng.random() < p_view
            cart = viewed and rng.random() < p_cart
            check = cart and rng.random() < p_check
            ordered = check and rng.random() < min(0.95, p_order)
            hour = int(rng.choice(24, p=norm([1, 0.5, 0.3, 0.2, 0.2, 0.4, 0.8, 1.4, 2, 2.4, 2.6, 3, 3.4, 3.4, 3, 2.8,
                                              2.8, 3, 3.4, 4, 4.8, 5.2, 4.6, 2.4])))  # fmt: skip
            start = datetime(day.year, day.month, day.day, hour, int(rng.integers(0, 60)), int(rng.integers(0, 60)))
            screens = int(1 + rng.poisson(3 + 4 * viewed + 3 * cart + 2 * check))
            ci = int(rng.integers(0, len(customers)))
            logged_in = rng.random() < (0.55 if platform == "Web" else 0.82)
            if platform == "Android":
                device = {"model": pick(android), "os": "Android", "os_version": pick(["12", "13", "14", "15"])}
            elif platform == "iOS":
                device = {"model": pick(iphones), "os": "iOS", "os_version": pick(["16", "17", "18"])}
            else:
                browsers = ["Chrome on Windows", "Chrome on Android", "Safari on Mac", "Edge on Windows"]
                device = {"model": pick(browsers), "os": "Browser", "os_version": "-"}
            city = customers.at[ci, "city"]
            sessions.append(
                {
                    "session_id": f"s{day:%y%m%d}-{sid:06d}",
                    "started_at": mdate(start),
                    "platform": platform,
                    "app_version": version,
                    "device": device,
                    "traffic_source": src,
                    "customer_id": int(customers.at[ci, "customer_id"]) if logged_in else None,
                    "city": city,
                    "region": customers.at[ci, "region"],
                    "screens_viewed": screens,
                    "duration_seconds": int(screens * rng.uniform(14, 40)),
                    "funnel": {
                        "viewed_product": bool(viewed),
                        "added_to_cart": bool(cart),
                        "reached_checkout": bool(check),
                        "placed_order": bool(ordered),
                    },
                    "sale_event": SALE_NAME[sale[0]] if sale is not None else None,
                }
            )
    print("app sessions", len(sessions))

    # reviews: about one delivered line in ten, a few days after it arrived
    reviews = []
    delivered = orders_df[orders_df["status"].isin(["Delivered", "Returned"])][["order_id", "order_date", "platform"]]
    lines = items_df[["order_id", "product_id", "is_returned", "_faulty", "_group", "_sub"]].merge(delivered)
    pick_mask = rng.random(len(lines)) < np.where(lines["is_returned"], 0.18, 0.095)
    # itertuples can't name fields that start with "_"
    lines = lines[pick_mask].rename(columns={"_faulty": "faulty", "_group": "grp", "_sub": "sub"})
    prod_idx = products.set_index("product_id")
    good = ["Lovely, exactly as shown", "Great quality for the price", "Fits well, will buy again",
            "Beautiful colour", "Worth it", "Nice fabric, comfortable"]  # fmt: skip
    meh = ["Okay for the price", "Colour slightly different", "Decent, nothing special", "Average fabric"]
    bad = ["Very poor fit", "Not as shown in the photos", "Stitching came off", "Size is completely off",
           "Disappointed with the quality"]  # fmt: skip
    for row in lines.itertuples():
        p = prod_idx.loc[row.product_id]
        base = 4.25 if p["is_own_label"] else 4.0
        if row.is_returned:
            base -= 1.4
        if row.faulty:
            base = 1.7
        rating = int(np.clip(round(rng.normal(base, 0.85)), 1, 5))
        day = row.order_date + timedelta(days=int(rng.integers(4, 22)))
        if day > END:
            continue
        apparel = row.grp in ("Women's fashion", "Men's fashion", "Kids", "Footwear")
        fit = None
        if apparel:
            fit = (
                "Runs small" if row.faulty else pick(["True to size", "Runs small", "Runs large"], p=[0.74, 0.14, 0.12])
            )
        title = pick(good) if rating >= 4 else pick(meh) if rating == 3 else pick(bad)
        if row.faulty and rating <= 2:
            title = pick(["Waist is way too tight", "Size is completely off", "Had to return, runs 2 sizes small"])
        reviews.append(
            {
                "review_id": f"r{len(reviews) + 1:06d}",
                "sku": p["sku"],
                "product_name": p["product_name"],
                "brand": p["brand_name"],
                "own_label": bool(p["is_own_label"]),
                "category_group": row.grp,
                "category": row.sub,
                "rating": rating,
                "title": title,
                "size_feedback": fit,
                "verified_purchase": True,
                "helpful_votes": int(rng.poisson(2.5)),
                "platform": row.platform,
                "created_at": mdate(
                    datetime(day.year, day.month, day.day, int(rng.integers(8, 23)), int(rng.integers(0, 60)))
                ),
            }
        )
    reviews.sort(key=lambda r: r["created_at"]["$date"])
    print("reviews", len(reviews))

    # push campaigns: two or three a week, more during sales
    pushes = []
    themes = ["New arrivals", "Back in stock", "Price drop on your wishlist", "Weekend edit", "Sale starts now",
              "Last day of the sale", "Festive picks", "Home refresh ideas"]  # fmt: skip
    for d, day in enumerate(days):
        sale = sale_on(day)
        if rng.random() > (0.75 if sale is not None else 0.33):
            continue
        sent = int(rng.integers(180_000, 420_000) * (1 + 0.5 * d / len(days)))
        theme = pick(themes[4:7]) if sale is not None else pick(themes)
        group = pick([*GROUPS, "All"], p=[0.22, 0.15, 0.06, 0.1, 0.1, 0.17, 0.2])
        ctr = float(rng.uniform(0.018, 0.04) * (1.3 if sale is not None else 1.0))
        opened = int(sent * rng.uniform(0.07, 0.12))
        clicked = int(sent * ctr)
        orders = int(clicked * rng.uniform(0.025, 0.05))
        send_at = datetime(day.year, day.month, day.day, pick([10, 13, 19, 20, 21]), pick([0, 15, 30]))
        pushes.append(
            {
                "campaign_id": f"push-{len(pushes) + 1:04d}",
                "name": f"{theme}: {group if group != 'All' else 'everything'}",
                "sent_at": mdate(send_at),
                "audience": {"segment": pick(["All app users", "Lapsed 60 days", "Wishlist owners",
                                                "Teak Club members", "New installs"]),
                             "platform": pick(["Android and iOS", "Android", "iOS"], p=[0.7, 0.2, 0.1])},
                "category_group": group,
                "sale_event": SALE_NAME[sale[0]] if sale is not None else None,
                "sent": sent,
                "delivered": int(sent * rng.uniform(0.86, 0.94)),
                "opened": opened,
                "clicked": clicked,
                "orders": orders,
                "revenue_inr": round(orders * float(rng.uniform(1400, 2300)), 0),
            }
        )  # fmt: skip
    print("push campaigns", len(pushes))
    for name, docs in (("app_sessions", sessions), ("product_reviews", reviews), ("push_campaigns", pushes)):
        with open(OUT / "app" / f"{name}.jsonl", "w", encoding="utf-8") as fh:
            for doc in docs:
                fh.write(json.dumps(doc, ensure_ascii=False) + "\n")


# --- Uploaded files ---------------------------------------------------------------------------------------------------


def write_files(lam, days, orders_df, items_df, customers, campaigns, camp_orders) -> None:
    files = OUT / "files"
    # support tickets (SQLite)
    agents = []
    for i in range(36):
        female = rng.random() < 0.55
        agents.append(
            {
                "agent_id": i + 1,
                "agent_name": f"{pick(FIRST_F) if female else pick(FIRST_M)} {pick(LAST)}",
                "team": pick(["Bengaluru in-house", "Partner desk, Mysuru"], p=[0.45, 0.55]),
                "shift": pick(["Morning", "Evening", "Night"], p=[0.45, 0.4, 0.15]),
                "joined_on": (date(2023, 1, 1) + timedelta(days=int(rng.integers(0, 1300)))).isoformat(),
            }
        )
    tickets = []
    by_day = orders_df.groupby("order_date")
    order_groups = {k: v for k, v in by_day}
    cats = ["Where is my order", "Return or refund", "Size and fit", "Payment issue", "Damaged or wrong item",
            "Cancel order", "App or account", "Coupon or offer"]  # fmt: skip
    for d, day in enumerate(days):
        recent = [order_groups.get(day - timedelta(days=k)) for k in range(1, 8)]
        pool = pd.concat([r for r in recent if r is not None]) if any(r is not None for r in recent) else None
        if pool is None or pool.empty:
            continue
        n = int(rng.poisson(lam[max(0, d - 3)] * 0.165))
        w = np.array([0.3, 0.22, 0.1, 0.09, 0.08, 0.08, 0.07, 0.06])
        if between(day, (FLOODS[0], FLOODS[1] + timedelta(days=7))):
            w[0] *= 1.7
        if between(day, (DENIM_FAULT[0] + timedelta(days=5), DENIM_FAULT[1] + timedelta(days=12))):
            w[2] *= 2.4
            n = int(n * 1.15)
        if sale_on(day) is not None and sale_on(day)[2] == "Festive sale":
            w[0] *= 1.4
        w = norm(w)
        for _ in range(n):
            o = pool.iloc[int(rng.integers(0, len(pool)))]
            cat = cats[int(rng.choice(len(cats), p=w))]
            if cat == "Where is my order" and o["warehouse_id"] == 4 and between(day, FLOODS):
                pass  # the flood tickets come from Kolkata orders, picked below
            if between(day, FLOODS) and cat == "Where is my order" and rng.random() < 0.6:
                kol = pool[pool["warehouse_id"] == 4]
                if not kol.empty:
                    o = kol.iloc[int(rng.integers(0, len(kol)))]
            channel = pick(["In-app chat", "Email", "Phone", "WhatsApp"], p=[0.54, 0.18, 0.16, 0.12])
            created = datetime(day.year, day.month, day.day, int(rng.integers(7, 24)), int(rng.integers(0, 60)))
            first_resp = float(rng.gamma(2, 4) if channel in ("In-app chat", "WhatsApp") else rng.gamma(2, 120))
            hours = float(rng.lognormal(math.log({"Where is my order": 20, "Return or refund": 40,
                                                  "Size and fit": 26, "Payment issue": 30,
                                                  "Damaged or wrong item": 44, "Cancel order": 6,
                                                  "App or account": 14, "Coupon or offer": 8}[cat]), 0.75))  # fmt: skip
            if between(day, FLOODS) and o["warehouse_id"] == 4:
                hours *= 1.8
            resolved = created + timedelta(hours=hours)
            status = "Resolved"
            if resolved.date() > END:
                status = pick(["Open", "Waiting on customer", "In progress"])
                resolved = None
            csat = None
            if resolved is not None and rng.random() < 0.46:
                mean = 4.55 - 0.42 * math.log1p(hours / 8)
                csat = int(np.clip(round(rng.normal(mean, 0.7)), 1, 5))
            priority = pick(["Low", "Medium", "High", "Urgent"], p=[0.25, 0.5, 0.2, 0.05])
            if cat in ("Payment issue", "Damaged or wrong item"):
                priority = pick(["Medium", "High", "Urgent"], p=[0.4, 0.45, 0.15])
            tickets.append(
                {
                    "ticket_id": len(tickets) + 1,
                    "ticket_number": f"CX-{len(tickets) + 100001}",
                    "created_at": created.isoformat(sep=" "),
                    "first_response_at": (created + timedelta(minutes=first_resp)).isoformat(
                        sep=" ", timespec="seconds"
                    ),
                    "resolved_at": resolved.isoformat(sep=" ", timespec="seconds") if resolved is not None else None,
                    "channel": channel,
                    "category": cat,
                    "priority": priority,
                    "status": status,
                    "order_number": o["order_number"],
                    "customer_id": int(o["customer_id"]),
                    "city": o["ship_city"],
                    "region": o["ship_region"],
                    "warehouse_code": WAREHOUSES[int(o["warehouse_id"]) - 1][1],
                    "agent_id": int(rng.integers(1, 37)),
                    "first_response_minutes": round(first_resp, 1),
                    "resolution_hours": round(hours, 1) if resolved is not None else None,
                    "csat": csat,
                    "reopened": bool(rng.random() < 0.06),
                }
            )
    path = files / "threadteak_support.sqlite"
    path.unlink(missing_ok=True)
    with sqlite3.connect(path) as db:
        pd.DataFrame(agents).to_sql("agents", db, index=False)
        pd.DataFrame(tickets).to_sql("tickets", db, index=False)
    print("tickets", len(tickets))

    # marketing spend workbook: paid media by day, influencers and offline by month
    gmv_day = orders_df.groupby("order_date")["items_total"].sum()
    channels = {  # channel -> (share of the paid budget, return on spend)
        "Google Search": (0.22, 5.4),
        "Google Shopping": (0.17, 6.6),
        "Meta Ads": (0.3, 3.3),
        "YouTube": (0.1, 1.5),
        "App install ads": (0.11, 2.1),
        "Affiliates": (0.1, 4.2),
    }
    paid = []
    for day in days:
        sale = sale_on(day)
        ahead = sale_on(day + timedelta(days=3))
        budget = float(gmv_day.get(day, 0)) * 0.085 * (1.25 if ahead is not None and sale is None else 1.0)
        for ch, (share, roas) in channels.items():
            spend = budget * share * float(rng.lognormal(0, 0.18))
            revenue = spend * roas * float(rng.lognormal(0, 0.22))
            clicks = int(spend / rng.uniform(5.5, 14))
            kind = "Sale burst" if sale is not None else ("Brand" if ch == "YouTube" else "Always on")
            paid.append(
                {
                    "date": pd.Timestamp(day),
                    "channel": ch,
                    "campaign_type": kind,
                    "spend_inr": round(spend, 0),
                    "impressions": int(clicks * rng.uniform(40, 90)),
                    "clicks": clicks,
                    "app_installs": int(clicks * rng.uniform(0.06, 0.14)) if ch in ("App install ads", "Meta Ads")
                    else int(clicks * rng.uniform(0.0, 0.02)),
                    "attributed_orders": int(revenue / rng.uniform(1500, 2100)),
                    "attributed_revenue_inr": round(revenue, 0),
                }
            )  # fmt: skip
    months = pd.period_range("2025-01", "2026-12", freq="M")
    influ = []
    camp_df = pd.DataFrame(
        [
            {**c, "orders": camp_orders[i][0], "revenue": camp_orders[i][1], "month": pd.Period(c["start"], "M")}
            for i, c in enumerate(campaigns)
        ]
    )
    fee_base = {"Nano": 6000, "Micro": 25000, "Mid-tier": 90000, "Macro": 320000}
    camp_df["fee_inr"] = [round(fee_base[tier] * float(rng.lognormal(0, 0.3)), -2) for tier in camp_df["tier"]]
    for month in months:
        for tier in ["Nano", "Micro", "Mid-tier", "Macro"]:
            part = camp_df[(camp_df["month"] == month) & (camp_df["tier"] == tier)]
            influ.append(
                {
                    "month": month.to_timestamp(),
                    "tier": tier,
                    "creators": int(part["handle"].nunique()),
                    "posts": int(len(part) * rng.integers(2, 5)),
                    "spend_inr": float(part["fee_inr"].sum()),
                    "reach": int(part["followers"].sum() * rng.uniform(0.3, 0.6)),
                    "attributed_orders": int(part["orders"].sum()),
                    "attributed_revenue_inr": round(float(part["revenue"].sum()), 0),
                }
            )
    offline = []
    media = {"Outdoor hoardings": 1.0, "Metro station branding": 0.6, "Print": 0.35, "Radio": 0.4, "Pop-up stores": 0.5}
    for month in months:
        festive = month.month in (9, 10)
        for medium, scale in media.items():
            for city in ["Bengaluru", "Mumbai", "Delhi NCR", "Hyderabad", "Kolkata"]:
                if not festive and rng.random() < 0.55:
                    continue
                spend = 180000 * scale * (2.6 if festive else 1.0) * float(rng.lognormal(0, 0.3))
                offline.append(
                    {
                        "month": month.to_timestamp(),
                        "medium": medium,
                        "city": city,
                        "spend_inr": round(spend, -3),
                        "estimated_reach": int(spend * rng.uniform(6, 14)),
                    }
                )
    with pd.ExcelWriter(files / "marketing_spend.xlsx") as xw:
        pd.DataFrame(paid).to_excel(xw, sheet_name="Paid media", index=False)
        pd.DataFrame(influ).to_excel(xw, sheet_name="Influencers", index=False)
        pd.DataFrame(offline).to_excel(xw, sheet_name="Offline", index=False)
    print("marketing", len(paid), len(influ), len(offline))

    # influencer campaigns (CSV): orders and revenue are the orders that used the creator's code in the campaign
    out = []
    for i, c in camp_df.iterrows():
        out.append(
            {
                "campaign_id": f"INF-{i + 1:04d}",
                "creator_handle": c["handle"],
                "platform": pick(["Instagram", "YouTube", "Moj"], p=[0.72, 0.22, 0.06]),
                "tier": c["tier"],
                "followers": c["followers"],
                "category_group": c["group"],
                "sale_event": c["sale"],
                "content_type": pick(["Reel", "Video", "Story set", "Livestream"], p=[0.55, 0.2, 0.18, 0.07]),
                "start_date": c["start"].isoformat(),
                "end_date": c["end"].isoformat(),
                "fee_inr": c["fee_inr"],
                "coupon_code": c["code"],
                "link_clicks": int(c["followers"] * rng.uniform(0.004, 0.02)),
                "orders": int(c["orders"]),
                "revenue_inr": round(float(c["revenue"]), 0),
            }
        )
    pd.DataFrame(out).to_csv(files / "influencer_campaigns.csv", index=False)
    print("influencer campaigns", len(out))

    # the sale calendar (JSON): the growth team's plan for each sale, and the GMV finance wrote back after it
    calendar = []
    for s in SALES:
        in_sale = (orders_df["sale_event"] == SALE_NAME[s[0]]) & (orders_df["status"] != "Cancelled")
        actual = float(orders_df.loc[in_sale, "items_total"].sum())
        stretch = 1 / 1.06 if s[0] == "BFS-26" else float(rng.uniform(0.92, 1.1))  # 2026's festive sale beat plan
        calendar.append(
            {
                "event_id": s[0],
                "name": SALE_NAME[s[0]],
                "kind": s[2],
                "start_date": s[3].isoformat(),
                "end_date": s[4].isoformat(),
                "days": (s[4] - s[3]).days + 1,
                "headline_offer": s[7],
                "categories": ", ".join(s[8]) if s[8] else "All categories",
                "planned_gmv_inr": int(round(actual * stretch, -5)),
                "actual_gmv_inr": int(round(actual, -3)) if s[4] < END else None,
            }
        )
    (files / "sale_calendar.json").write_text(json.dumps(calendar, indent=2), encoding="utf-8")
    print("sale calendar", len(calendar))


if __name__ == "__main__":
    main()
