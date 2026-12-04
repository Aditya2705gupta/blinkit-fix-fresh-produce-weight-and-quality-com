import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from analysis import action, p_chart, tradeoff  # noqa: E402
from generate_dataset import BAD_SCALE, generate  # noqa: E402
from helpers import load, queries, run  # noqa: E402

HAS_DB = os.environ.get("DATABASE_URL") or (Path(__file__).parent.parent / ".env").exists()


def weekly(stores: dict[str, tuple[int, float]], seed: int = 1) -> pd.DataFrame:
    """4 weeks per store: {store_id: (fresh orders per week, complaint rate)} with binomial noise."""
    rng = np.random.default_rng(seed)
    return pd.DataFrame([{"store_id": s, "week": w, "fresh_orders": n, "complaints": int(rng.binomial(n, p))}
                         for s, (n, p) in stores.items() for w in range(4)])


def test_data_reproduces():
    files = sorted(generate().parent.glob("*.csv"))
    first = [f.read_text() for f in files]
    generate()
    assert first == [f.read_text() for f in files]


def test_data_matches_public_facts():
    days = pd.read_csv(generate().parent / "store_day.csv")
    # 40% of ~1,670 orders/store/day are fresh orders (assumption on a bytepost.co.in fact)
    assert 600 < days.fresh_orders.mean() < 760
    c = pd.read_csv(generate().parent / "complaints.csv")
    bad = c[(c.reason == "underweight") & c.store_id.isin(BAD_SCALE) & (c.sku_id == "F01")]  # Tomato 500 g
    assert bad.reported_weight_g.between(340, 390).all()  # "500g orders arriving at 350-370g"


def test_queries_are_named():
    assert len(queries()) >= 6


# Scenario 1: a healthy network with no problem stores raises (almost) no flags.
def test_healthy_network_has_no_flags():
    chart = p_chart(weekly({f"S{i}": (4500, 0.0065) for i in range(60)}))
    assert chart.flagged.sum() <= 1


# Scenario 2: same complaint rate, different size: the small store's wider limit keeps it unflagged.
def test_small_store_is_not_flagged_on_a_few_complaints():
    w = weekly({f"S{i}": (4500, 0.0065) for i in range(58)} | {"SMALL": (300, 0.0), "BIG": (6000, 0.0)})
    w.loc[w.store_id == "SMALL", "complaints"] = 3  # exactly 10 per 1,000 every week
    w.loc[w.store_id == "BIG", "complaints"] = 60  # exactly 10 per 1,000 every week
    chart = p_chart(w).set_index("store_id")
    assert not chart.loc["SMALL", "flagged"]
    assert chart.loc["BIG", "flagged"]


# Scenario 3: one store with a bad scale: flagged, and sent to recalibration, not stricter picking.
def test_bad_scale_store_gets_recalibration():
    stores = {f"S{i}": (4500, 0.0065) for i in range(59)} | {"SCALE": (4500, 0.0065 + 0.006)}
    chart = p_chart(weekly(stores)).set_index("store_id")
    assert chart.loc["SCALE", "flagged"]
    underweight_share = 0.006 / 0.0125  # extra complaints are all weight complaints
    assert action(underweight_share, loss_pct=3.5, median_loss_pct=4.0) == "Recalibrate scales"
    assert action(0.1, loss_pct=3.5, median_loss_pct=4.0) == "Tighten picking"
    assert action(0.1, loss_pct=5.0, median_loss_pct=4.0) == "Check storage"


def test_tradeoff_money():
    stores = pd.DataFrame([
        {"action": "Tighten picking", "quality_refunds_inr": 1000, "weight_refunds_inr": 0, "quality_complaints": 25,
         "underweight": 0, "complaints": 25, "fresh_orders": 2000, "writeoff_inr": 400, "fresh_sales_inr": 10000},
        {"action": "Recalibrate scales", "quality_refunds_inr": 0, "weight_refunds_inr": 500, "quality_complaints": 0,
         "underweight": 10, "complaints": 10, "fresh_orders": 2000, "writeoff_inr": 400, "fresh_sales_inr": 10000},
    ])
    t = tradeoff(stores, catch=0.5, reject_per_prevented=1.0, scale_fix=1.0, cost_ratio=0.75)
    assert t["refunds_saved_inr"] == 1000  # 500 picking + 500 scales
    assert t["extra_writeoff_inr"] == 375  # 500 * 0.75 * 1
    assert t["net_inr"] == 625
    assert t["complaints_prevented"] == 22  # 12.5 + 10, rounded
    # at the break-even ratio, picking alone nets zero
    even = tradeoff(stores, catch=0.5, reject_per_prevented=t["break_even_rejects"], scale_fix=0, cost_ratio=0.75)
    assert abs(even["picking_net_inr"]) <= 2


@pytest.mark.skipif(not HAS_DB, reason="needs DATABASE_URL (Neon)")
def test_every_query_runs_on_neon():
    generate()
    load()
    for name in queries():
        assert len(run(name)), f"{name} returned no rows"


@pytest.mark.skipif(not HAS_DB, reason="needs DATABASE_URL (Neon)")
def test_headline_and_flags():
    import analysis
    r = analysis.main()
    assert r["worst_decile_per_1000"] > 1.5 * r["median_store_per_1000"]
    assert r["flagged_false"] == 0 and r["flagged_planted"] >= 8
    assert r["right_action"] == r["flagged"]
    assert r["tradeoff"]["rate_after"] < r["tradeoff"]["rate_before"]
