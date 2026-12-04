// Same rules as analysis.py (p_chart, action, tradeoff), so the screen recomputes in the browser.
const COUNT = {
  all: (s) => s.complaints,
  quality: (s) => s.overripe + s.damaged,
  underweight: (s) => s.underweight,
};

function actionFor(s, medianLoss) {
  if (s.underweight / s.complaints >= 0.3) return "Recalibrate scales";
  if (s.loss_pct >= medianLoss) return "Check storage";
  return "Tighten picking";
}

// p-chart: flag a store when its 4-week rate is above p_bar + 3 * sqrt(p_bar * (1 - p_bar) / n).
function flagStores(stores, reason, medianLoss) {
  const count = COUNT[reason];
  const p = stores.reduce((a, s) => a + count(s), 0) / stores.reduce((a, s) => a + s.fresh_orders, 0);
  return stores.map((s) => {
    const rate = count(s) / s.fresh_orders;
    const flagged = rate > p + 3 * Math.sqrt((p * (1 - p)) / s.fresh_orders);
    return { ...s, rate: 1000 * rate, flagged, action: flagged ? actionFor(s, medianLoss) : "No action" };
  });
}

// Pooled rate of the worst 10% of stores (by the current rate), per 1,000 fresh orders.
function worstDecile(rows) {
  const top = [...rows].sort((a, b) => b.rate - a.rate).slice(0, Math.max(1, Math.round(rows.length / 10)));
  return top.reduce((a, s) => a + (s.rate * s.fresh_orders) / 1000, 0) / top.reduce((a, s) => a + s.fresh_orders, 0) * 1000;
}

function median(xs) {
  const v = [...xs].sort((a, b) => a - b), m = v.length >> 1;
  return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
}

function tradeoff(rows, { catchRate, rejectPerPrevented, scaleFix }, costRatio) {
  const pick = rows.filter((s) => s.action === "Tighten picking");
  const scale = rows.filter((s) => s.action === "Recalibrate scales");
  const sum = (xs, f) => xs.reduce((a, s) => a + f(s), 0);
  const pickSaved = sum(pick, (s) => s.quality_refunds_inr) * catchRate;
  const scaleSaved = sum(scale, (s) => s.weight_refunds_inr) * scaleFix;
  const extra = pickSaved * costRatio * rejectPerPrevented;
  const prevented = sum(pick, (s) => s.overripe + s.damaged) * catchRate + sum(scale, (s) => s.underweight) * scaleFix;
  const acted = pick.concat(scale);
  const orders = sum(acted, (s) => s.fresh_orders), sales = sum(acted, (s) => s.fresh_sales_inr);
  const complaints = sum(acted, (s) => s.complaints), writeoff = sum(acted, (s) => s.writeoff_inr);
  return {
    stores: acted.length,
    saved: pickSaved + scaleSaved,
    extra,
    net: pickSaved + scaleSaved - extra,
    rateBefore: orders ? (1000 * complaints) / orders : 0,
    rateAfter: orders ? (1000 * (complaints - prevented)) / orders : 0,
    lossBefore: sales ? (100 * writeoff) / sales : 0,
    lossAfter: sales ? (100 * (writeoff + extra)) / sales : 0,
  };
}

if (typeof module !== "undefined") module.exports = { flagStores, worstDecile, median, tradeoff };
