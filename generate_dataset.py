"""Synthetic fresh-produce orders, write-offs and complaints for 60 dark stores in one city over 28 days.
Fixed seed, so it reproduces exactly. SYNTHETIC: no real Blinkit data.

Shaped to public facts (see RESEARCH.md):
- ~1,670 orders per store per day and net AOV ₹525: https://bytepost.co.in/how-blinkit-makes-money/
- inventory loss 1.8% of NOV, mostly perishables: https://www.icoderzsolutions.com/blog/blinkit-business-model/
- "500g orders arriving at 350-370g": https://swadeshiapps.com/e-commerce/blinkit
Everything else (fresh share of orders, complaint rates, prices, margin) is an assumption, noted inline.
"""
import csv
from datetime import date, timedelta
from pathlib import Path

import numpy as np

SEED = 42
DATA = Path(__file__).parent / "data"
START, DAYS, N_STORES = date(2026, 10, 5), 28, 60  # 4 full weeks, Monday start
ORDERS_PER_STORE_DAY = 1670  # bytepost
FRESH_SHARE = 0.40  # assumption: share of orders with at least one fresh item
LINES_PER_FRESH_ORDER = 2.2  # assumption: top-20 fresh SKUs per fresh order
COST_RATIO = 0.75  # assumption: 25% gross margin on fresh
ZONES = ["Central Delhi", "South Delhi", "West Delhi", "East Delhi", "Gurugram", "Noida"]

# name, category, pack_g (None = sold by count), price ₹, shelf life days, popularity weight
SKUS = [
    ("Tomato", "Vegetable", 500, 32, 3, 1.6), ("Onion", "Vegetable", 1000, 45, 14, 1.5),
    ("Potato", "Vegetable", 1000, 38, 14, 1.4), ("Coriander", "Vegetable", 100, 15, 2, 1.2),
    ("Green chilli", "Vegetable", 100, 12, 4, 1.0), ("Lemon 4 pcs", "Vegetable", None, 25, 7, 0.8),
    ("Cucumber", "Vegetable", 500, 28, 4, 0.7), ("Capsicum", "Vegetable", 250, 30, 4, 0.6),
    ("Carrot", "Vegetable", 500, 35, 7, 0.6), ("Ginger", "Vegetable", 100, 18, 10, 0.7),
    ("Garlic", "Vegetable", 100, 30, 14, 0.6), ("Spinach", "Vegetable", 250, 22, 2, 0.5),
    ("Lady finger", "Vegetable", 250, 28, 3, 0.5), ("Cauliflower 1 pc", "Vegetable", None, 40, 4, 0.5),
    ("Banana 6 pcs", "Fruit", None, 48, 3, 1.1), ("Apple 4 pcs", "Fruit", None, 160, 10, 0.6),
    ("Pomegranate 2 pcs", "Fruit", None, 140, 10, 0.4), ("Papaya 1 pc", "Fruit", None, 60, 3, 0.4),
    ("Orange", "Fruit", 1000, 110, 7, 0.5), ("Grapes", "Fruit", 500, 90, 3, 0.4),
]

# Planted problems. Hidden from the CSVs; tests and analysis.py use them only to score the flags.
UNDER_REJECT = ["S07", "S14", "S22", "S35", "S41", "S53"]  # pass soft produce to customers, low write-off
STORAGE = ["S03", "S28", "S47", "S58"]  # cold-chain trouble: more spoilage and more complaints
BAD_SCALE = ["S11", "S19", "S44"]  # weighed packs come out short

# Base complaint probability per order line (assumption, ~6 complaints per 1,000 fresh orders)
P_OVERRIPE, P_DAMAGED, P_UNDERWEIGHT = 0.0016, 0.0006, 0.0004


def store_ids():
    return [f"S{i:02d}" for i in range(1, N_STORES + 1)]


def perishable(shelf_days: int) -> bool:
    return shelf_days <= 3


def problem_pairs() -> set[tuple[str, str]]:
    """(store_id, sku_id) pairs where a problem was planted."""
    pairs = set()
    for n, (_, _, pack_g, _, shelf, _) in enumerate(SKUS, 1):
        sku = f"F{n:02d}"
        if perishable(shelf):
            pairs |= {(s, sku) for s in UNDER_REJECT + STORAGE}
        if pack_g:
            pairs |= {(s, sku) for s in BAD_SCALE}
    return pairs


def generate() -> Path:
    rng = np.random.default_rng(SEED)
    DATA.mkdir(exist_ok=True)
    stores = store_ids()
    size = rng.uniform(0.6, 1.4, N_STORES)  # store volume relative to the 1,670 average
    noise = rng.lognormal(0, 0.15, N_STORES)  # everyday store-to-store variation in handling
    weights = np.array([s[5] for s in SKUS])
    share = weights / weights.sum()

    def write(name, header, rows):
        with (DATA / f"{name}.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)

    write("stores", ["store_id", "zone"], [(s, ZONES[i % len(ZONES)]) for i, s in enumerate(stores)])
    write("skus", ["sku_id", "name", "category", "pack_g", "price_inr", "cost_inr", "shelf_life_days", "weighed_in_store"],
          [(f"F{n:02d}", name, cat, pack or "", price, round(price * COST_RATIO, 2), shelf, int(bool(pack)))
           for n, (name, cat, pack, price, shelf, _) in enumerate(SKUS, 1)])

    store_day, lines, complaints = [], [], []
    for d in range(DAYS):
        day = START + timedelta(days=d)
        weekend = 1.15 if day.weekday() >= 5 else 1.0
        for i, s in enumerate(stores):
            fresh_orders = int(rng.poisson(ORDERS_PER_STORE_DAY * FRESH_SHARE * size[i] * weekend))
            store_day.append((day, s, fresh_orders))
            for n, (name, _, pack, price, shelf, _) in enumerate(SKUS, 1):
                sku = f"F{n:02d}"
                q = int(rng.poisson(fresh_orders * LINES_PER_FRESH_ORDER * share[n - 1]))
                soft = 1.6 if perishable(shelf) else 0.7
                p_over, p_dmg = P_OVERRIPE * soft * noise[i], P_DAMAGED * noise[i]
                p_under = P_UNDERWEIGHT * noise[i] if pack else 0.0
                p_loss = (0.09 if perishable(shelf) else 0.04) * rng.lognormal(0, 0.1) * noise[i]
                if s in UNDER_REJECT and perishable(shelf):
                    p_over, p_loss = p_over * 3.0, p_loss * 0.6
                if s in STORAGE and perishable(shelf):
                    p_over, p_dmg, p_loss = p_over * 2.6, p_dmg * 1.5, p_loss * 1.7
                if s in BAD_SCALE and pack:
                    p_under *= 12
                lines.append((day, s, sku, q, int(rng.binomial(q, min(p_loss, 1)))))
                for reason, p in (("overripe", p_over), ("damaged", p_dmg), ("underweight", p_under)):
                    for _ in range(int(rng.binomial(q, p))):
                        weight = ""
                        if reason == "underweight":  # a bad scale gives the 350-370g-of-500g kind of shortfall
                            frac = rng.uniform(0.68, 0.78) if s in BAD_SCALE else rng.uniform(0.85, 0.95)
                            weight = int(round(pack * frac / 5) * 5)
                        complaints.append([day, s, sku, reason, price, weight])

    write("store_day", ["day", "store_id", "fresh_orders"], store_day)
    write("store_sku_day", ["day", "store_id", "sku_id", "order_lines", "units_written_off"], lines)
    write("complaints", ["complaint_id", "day", "store_id", "sku_id", "reason", "refund_inr", "reported_weight_g"],
          [[k, *c] for k, c in enumerate(complaints, 1)])
    return DATA / "complaints.csv"


if __name__ == "__main__":
    print(f"wrote {generate()}")
