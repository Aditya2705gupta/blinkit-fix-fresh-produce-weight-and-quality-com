"""Store-level control chart, store-SKU outlier model and the ₹ trade-off of stricter picking.
Reads the SQL results from Neon (helpers.run) and writes:
  results.json                 every number quoted in README, report and project.json
  app/data.js                  the data behind the prototype
  tableau/*.csv                Tableau extracts
  report/store_quadrant.png    static chart for README and report
"""
import json
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

import helpers
from generate_dataset import BAD_SCALE, COST_RATIO, STORAGE, UNDER_REJECT, problem_pairs

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).parent
DEFAULTS = {"catch": 0.6, "reject_per_prevented": 1.0, "scale_fix": 0.9}
ALERTS = 60  # alert budget for the store-SKU comparison: 5% of 1,200 pairs


def p_chart(weekly: pd.DataFrame, sigmas: float = 3) -> pd.DataFrame:
    """p-chart across stores. A store is flagged when its 4-week complaint rate is above its upper limit,
    p_bar + 3 * sqrt(p_bar * (1 - p_bar) / n): the limit is wider for small stores, so a few complaints in a
    quiet store do not trigger a visit. weeks_above counts the single weeks above the weekly limit, as a
    persistence check. weekly needs store_id, week, complaints, fresh_orders."""
    p_bar = weekly.complaints.sum() / weekly.fresh_orders.sum()
    limit = lambda n: p_bar + sigmas * np.sqrt(p_bar * (1 - p_bar) / n)  # noqa: E731
    w = weekly.assign(above=weekly.complaints / weekly.fresh_orders > limit(weekly.fresh_orders))
    out = w.groupby("store_id").agg(complaints=("complaints", "sum"), fresh_orders=("fresh_orders", "sum"),
                                    weeks_above=("above", "sum")).reset_index()
    out["ucl_per_1000"] = (1000 * limit(out.fresh_orders)).round(2)
    out["flagged"] = out.complaints / out.fresh_orders > out.ucl_per_1000 / 1000
    out.attrs["p_bar"] = p_bar
    return out.drop(columns=["complaints", "fresh_orders"])


def action(underweight_share: float, loss_pct: float, median_loss_pct: float) -> str:
    """The fix for a flagged store, from its complaint mix and its loss rate."""
    if underweight_share >= 0.3:
        return "Recalibrate scales"
    if loss_pct >= median_loss_pct:
        return "Check storage"
    return "Tighten picking"


def tradeoff(stores: pd.DataFrame, catch: float, reject_per_prevented: float, scale_fix: float,
             cost_ratio: float = COST_RATIO) -> dict:
    """₹ effect of the recommended fixes on flagged stores over the 28 days.
    Tighten picking: catches `catch` of quality complaints before dispatch; every complaint prevented
    throws out `reject_per_prevented` units at cost. Recalibrate scales: removes `scale_fix` of weight
    complaints at no write-off. Check storage: not sized (needs a site visit first)."""
    pick = stores[stores.action == "Tighten picking"]
    scale = stores[stores.action == "Recalibrate scales"]
    pick_saved = pick.quality_refunds_inr.sum() * catch
    scale_saved = scale.weight_refunds_inr.sum() * scale_fix
    extra_writeoff = pick_saved * cost_ratio * reject_per_prevented
    prevented = pick.quality_complaints.sum() * catch + scale.underweight.sum() * scale_fix
    acted = pd.concat([pick, scale])
    return {
        "refunds_saved_inr": round(pick_saved + scale_saved),
        "extra_writeoff_inr": round(extra_writeoff),
        "net_inr": round(pick_saved + scale_saved - extra_writeoff),
        "picking_net_inr": round(pick_saved - extra_writeoff),
        "scale_saved_inr": round(scale_saved),
        "complaints_prevented": round(prevented),
        "rate_before": round(1000 * acted.complaints.sum() / acted.fresh_orders.sum(), 2) if len(acted) else 0.0,
        "rate_after": round(1000 * (acted.complaints.sum() - prevented) / acted.fresh_orders.sum(), 2) if len(acted) else 0.0,
        "loss_pct_before": round(100 * acted.writeoff_inr.sum() / acted.fresh_sales_inr.sum(), 2) if len(acted) else 0.0,
        "loss_pct_after": round(100 * (acted.writeoff_inr.sum() + extra_writeoff) / acted.fresh_sales_inr.sum(), 2) if len(acted) else 0.0,
        "break_even_rejects": round(1 / cost_ratio, 2),
    }


FEATURES = ["overripe_per_1000", "damaged_per_1000", "underweight_per_1000", "writeoff_pct"]


def outlier_scores(store_sku: pd.DataFrame) -> pd.Series:
    """Isolation Forest on each store-SKU's complaint rates by reason and its write-off rate. Higher = more
    unusual. Pairs below the SKU's median complaint rate score 0, because an unusually good store-SKU is
    not an alert. (Rates relative to each SKU's median scored worse: 40 real problems in 60 alerts.)"""
    model = IsolationForest(n_estimators=300, random_state=0).fit(store_sku[FEATURES])
    score = pd.Series(-model.score_samples(store_sku[FEATURES]), index=store_sku.index)
    above = store_sku.complaints_per_1000 > store_sku.groupby("sku_id").complaints_per_1000.transform("median")
    return score.where(above, 0.0)


def hits(top: pd.DataFrame, truth: set) -> int:
    return sum((s, k) in truth for s, k in zip(top.store_id, top.sku_id))


def main() -> dict:
    eng = helpers.engine()
    rate = helpers.run("store_complaint_rate", eng)
    loss = helpers.run("store_rate_vs_loss", eng)
    weekly = helpers.run("weekly_store_rate", eng)
    head = helpers.run("worst_decile_vs_network", eng).iloc[0]
    reasons = helpers.run("reason_mix", eng)
    under = helpers.run("underweight_by_sku", eng)
    worst = helpers.run("worst_skus_per_store", eng)
    store_sku = helpers.run("store_sku_rates", eng)

    # Control chart and the action per flagged store
    chart = p_chart(weekly)
    stores = rate.merge(loss, on="store_id").merge(chart, on="store_id")
    stores["quality_complaints"] = stores.overripe + stores.damaged
    stores["underweight_share"] = stores.underweight / stores.complaints
    median_loss = stores.loss_pct.median()
    stores["action"] = [action(u, lp, median_loss) if f else "No action"
                        for u, lp, f in zip(stores.underweight_share, stores.loss_pct, stores.flagged)]

    planted = set(UNDER_REJECT + STORAGE + BAD_SCALE)
    flagged = set(stores.store_id[stores.flagged])
    expected = {**{s: "Tighten picking" for s in UNDER_REJECT}, **{s: "Check storage" for s in STORAGE},
                **{s: "Recalibrate scales" for s in BAD_SCALE}}
    right_action = sum(expected.get(s) == a for s, a in zip(stores.store_id, stores.action) if s in flagged)

    # Store-SKU outliers: Isolation Forest vs top-N by raw complaint rate, same alert budget
    truth = problem_pairs()
    store_sku["score"] = outlier_scores(store_sku)
    model_hits = hits(store_sku.nlargest(ALERTS, "score"), truth)
    base_hits = hits(store_sku.nlargest(ALERTS, "complaints_per_1000"), truth)
    weight_truth = {(s, k) for s, k in truth if s in BAD_SCALE}
    model_weight = hits(store_sku.nlargest(ALERTS, "score"), weight_truth)
    base_weight = hits(store_sku.nlargest(ALERTS, "complaints_per_1000"), weight_truth)

    trade = tradeoff(stores, **DEFAULTS)
    r = {
        "stores": len(stores), "skus": int(store_sku.sku_id.nunique()), "days": 28,
        "fresh_orders": int(stores.fresh_orders.sum()), "complaints": int(stores.complaints.sum()),
        "network_per_1000": round(1000 * stores.complaints.sum() / stores.fresh_orders.sum(), 2),
        "worst_decile_per_1000": float(head.worst_decile_per_1000),
        "median_store_per_1000": float(head.median_store_per_1000),
        "rest_per_1000": float(head.rest_per_1000),
        "worst_decile_share_pct": float(head.worst_decile_share_of_complaints_pct),
        "worst_decile_stores": int(head.worst_decile_stores),
        "network_loss_pct": round(100 * stores.writeoff_inr.sum() / stores.fresh_sales_inr.sum(), 2),
        "median_loss_pct": round(float(median_loss), 2),
        "refunds_inr": int(reasons.refunds_inr.sum()),
        "reasons": reasons.to_dict("records"),
        "p_bar_per_1000": round(1000 * chart.attrs["p_bar"], 2),
        "flagged": int(len(flagged)), "flagged_planted": len(flagged & planted), "planted": len(planted),
        "flagged_false": len(flagged - planted), "right_action": int(right_action),
        "actions": stores[stores.flagged].action.value_counts().to_dict(),
        "alerts": ALERTS, "truth_pairs": len(truth), "model_hits": model_hits, "baseline_hits": base_hits,
        "weight_truth_pairs": len(weight_truth), "model_weight_hits": model_weight, "baseline_weight_hits": base_weight,
        "tradeoff_defaults": DEFAULTS, "tradeoff": trade,
        "tradeoff_strict": tradeoff(stores, catch=0.6, reject_per_prevented=2.0, scale_fix=0.9),
        "underweight_top": under.head(3).to_dict("records"),
        "scale_stores_underweight_share_pct": round(100 * stores[stores.action == "Recalibrate scales"].underweight.sum()
                                                    / stores.underweight.sum(), 1),
    }
    (ROOT / "results.json").write_text(json.dumps(r, indent=2, default=float))

    # Prototype data
    cols = ["store_id", "zone", "fresh_orders", "complaints", "overripe", "damaged", "underweight", "per_1000",
            "loss_pct", "fresh_sales_inr", "writeoff_inr", "quality_refunds_inr", "weight_refunds_inr",
            "weeks_above", "flagged", "action"]
    app = {"stores": stores[cols].to_dict("records"),
           "worst": worst.groupby("store_id")[["name", "reason", "complaints"]].apply(lambda g: g.to_dict("records")).to_dict(),
           "packs": dict(zip(under.name, under.pack_g)), "costRatio": COST_RATIO, "defaults": DEFAULTS,
           "medianLoss": round(float(median_loss), 2)}
    (ROOT / "app" / "data.js").write_text("window.DATA = " + json.dumps(app, default=float) + ";\n")

    # Tableau extracts
    (ROOT / "tableau").mkdir(exist_ok=True)
    stores[cols].to_csv(ROOT / "tableau" / "store_summary.csv", index=False)
    store_sku.drop(columns="score").assign(outlier_score=store_sku.score.round(4)).to_csv(
        ROOT / "tableau" / "store_sku_rates.csv", index=False)
    weekly.to_csv(ROOT / "tableau" / "weekly_store_rate.csv", index=False)

    # Static chart: complaint rate vs loss rate, coloured by action
    colours = {"No action": "#9aa0a6", "Tighten picking": "#c26d00", "Check storage": "#b3261e", "Recalibrate scales": "#1a5fb4"}
    fig, ax = plt.subplots(figsize=(7, 4.2), dpi=150)
    for a, g in stores.groupby("action"):
        ax.scatter(g.loss_pct, g.per_1000, s=28, color=colours[a], label=f"{a} ({len(g)})")
    for _, s in stores[stores.flagged].iterrows():
        ax.annotate(s.store_id, (s.loss_pct, s.per_1000), xytext=(4, 2), textcoords="offset points", fontsize=7)
    ax.axvline(median_loss, color="#ccc", lw=1)
    ax.axhline(stores.per_1000.median(), color="#ccc", lw=1)
    ax.set_xlabel("Fresh inventory loss, % of fresh sales")
    ax.set_ylabel("Complaints per 1,000 fresh orders")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(ROOT / "report" / "store_quadrant.png")
    return r


if __name__ == "__main__":
    helpers.load()
    print(json.dumps(main(), indent=2, default=float))
