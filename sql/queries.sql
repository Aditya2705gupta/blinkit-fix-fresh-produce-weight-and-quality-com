-- Every query starts with "-- name: <query_name>". helpers.py runs them by name.
-- Postgres (Neon). helpers.py sets the search_path to this project's schema, so use bare table names.

-- name: store_complaint_rate
-- Complaints per 1,000 fresh orders for every store, ranked, with its decile (10 = worst).
WITH orders AS (
  SELECT store_id, SUM(fresh_orders) AS fresh_orders FROM store_day GROUP BY store_id
), comp AS (
  SELECT store_id,
         COUNT(*) AS complaints,
         COUNT(*) FILTER (WHERE reason = 'underweight') AS underweight,
         COUNT(*) FILTER (WHERE reason = 'overripe') AS overripe,
         COUNT(*) FILTER (WHERE reason = 'damaged') AS damaged
  FROM complaints GROUP BY store_id
)
SELECT s.store_id, s.zone, o.fresh_orders,
       COALESCE(c.complaints, 0) AS complaints, COALESCE(c.underweight, 0) AS underweight,
       COALESCE(c.overripe, 0) AS overripe, COALESCE(c.damaged, 0) AS damaged,
       ROUND(1000.0 * COALESCE(c.complaints, 0) / o.fresh_orders, 2) AS per_1000,
       RANK() OVER (ORDER BY 1.0 * COALESCE(c.complaints, 0) / o.fresh_orders DESC) AS rank,
       NTILE(10) OVER (ORDER BY 1.0 * COALESCE(c.complaints, 0) / o.fresh_orders) AS decile
FROM stores s
JOIN orders o USING (store_id)
LEFT JOIN comp c USING (store_id)
ORDER BY rank;

-- name: worst_decile_vs_network
-- Headline: pooled rate of the worst-decile stores vs the median store and the rest of the network.
WITH rates AS (
  SELECT d.store_id, SUM(d.fresh_orders) AS fresh_orders,
         (SELECT COUNT(*) FROM complaints c WHERE c.store_id = d.store_id) AS complaints
  FROM store_day d GROUP BY d.store_id
), ranked AS (
  SELECT *, 1000.0 * complaints / fresh_orders AS per_1000,
         NTILE(10) OVER (ORDER BY 1.0 * complaints / fresh_orders) AS decile
  FROM rates
)
SELECT ROUND(1000.0 * SUM(complaints) FILTER (WHERE decile = 10) / SUM(fresh_orders) FILTER (WHERE decile = 10), 2) AS worst_decile_per_1000,
       ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY per_1000)::numeric, 2) AS median_store_per_1000,
       ROUND(1000.0 * SUM(complaints) FILTER (WHERE decile < 10) / SUM(fresh_orders) FILTER (WHERE decile < 10), 2) AS rest_per_1000,
       ROUND(100.0 * SUM(complaints) FILTER (WHERE decile = 10) / SUM(complaints), 1) AS worst_decile_share_of_complaints_pct,
       COUNT(*) FILTER (WHERE decile = 10) AS worst_decile_stores
FROM ranked;

-- name: weekly_store_rate
-- Weekly rate per store, with the change from the week before (LAG). Feeds the p-chart.
WITH weekly AS (
  SELECT d.store_id, DATE_TRUNC('week', d.day::date)::date AS week, SUM(d.fresh_orders) AS fresh_orders
  FROM store_day d GROUP BY 1, 2
), wc AS (
  SELECT store_id, DATE_TRUNC('week', day::date)::date AS week, COUNT(*) AS complaints,
         COUNT(*) FILTER (WHERE reason = 'underweight') AS underweight
  FROM complaints GROUP BY 1, 2
)
SELECT w.store_id, w.week, w.fresh_orders, COALESCE(wc.complaints, 0) AS complaints,
       COALESCE(wc.underweight, 0) AS underweight,
       ROUND(1000.0 * COALESCE(wc.complaints, 0) / w.fresh_orders, 2) AS per_1000,
       ROUND(1000.0 * COALESCE(wc.complaints, 0) / w.fresh_orders
             - LAG(1000.0 * COALESCE(wc.complaints, 0) / w.fresh_orders) OVER (PARTITION BY w.store_id ORDER BY w.week), 2) AS change_vs_last_week
FROM weekly w LEFT JOIN wc USING (store_id, week)
ORDER BY w.store_id, w.week;

-- name: reason_mix
-- What customers complain about, the refunds it costs, and the running share.
SELECT reason, COUNT(*) AS complaints, SUM(refund_inr) AS refunds_inr,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_pct,
       ROUND(100.0 * SUM(COUNT(*)) OVER (ORDER BY COUNT(*) DESC) / SUM(COUNT(*)) OVER (), 1) AS running_share_pct
FROM complaints
GROUP BY reason
ORDER BY complaints DESC;

-- name: store_sku_rates
-- One row per store and SKU: complaint rates per 1,000 order lines by reason and the write-off rate. Input to the outlier model.
WITH sales AS (
  SELECT l.store_id, l.sku_id, SUM(l.order_lines) AS order_lines, SUM(l.units_written_off) AS written_off
  FROM store_sku_day l GROUP BY 1, 2
), comp AS (
  SELECT store_id, sku_id,
         COUNT(*) FILTER (WHERE reason = 'overripe') AS overripe,
         COUNT(*) FILTER (WHERE reason = 'damaged') AS damaged,
         COUNT(*) FILTER (WHERE reason = 'underweight') AS underweight
  FROM complaints GROUP BY 1, 2
)
SELECT s.store_id, s.sku_id, k.name, s.order_lines,
       COALESCE(c.overripe, 0) AS overripe, COALESCE(c.damaged, 0) AS damaged, COALESCE(c.underweight, 0) AS underweight,
       1000.0 * COALESCE(c.overripe, 0) / s.order_lines AS overripe_per_1000,
       1000.0 * COALESCE(c.damaged, 0) / s.order_lines AS damaged_per_1000,
       1000.0 * COALESCE(c.underweight, 0) / s.order_lines AS underweight_per_1000,
       1000.0 * (COALESCE(c.overripe, 0) + COALESCE(c.damaged, 0) + COALESCE(c.underweight, 0)) / s.order_lines AS complaints_per_1000,
       100.0 * s.written_off / s.order_lines AS writeoff_pct
FROM sales s
JOIN skus k USING (sku_id)
LEFT JOIN comp c USING (store_id, sku_id)
ORDER BY complaints_per_1000 DESC;

-- name: store_rate_vs_loss
-- Each store's complaint rate against its fresh inventory-loss rate (write-off at cost / fresh sales), and refunds paid.
WITH money AS (
  SELECT l.store_id,
         SUM(l.order_lines * k.price_inr)::numeric AS fresh_sales_inr,
         SUM(l.units_written_off * k.cost_inr)::numeric AS writeoff_inr
  FROM store_sku_day l JOIN skus k USING (sku_id)
  GROUP BY l.store_id
), refunds AS (
  SELECT store_id,
         SUM(refund_inr) FILTER (WHERE reason <> 'underweight') AS quality_refunds_inr,
         SUM(refund_inr) FILTER (WHERE reason = 'underweight') AS weight_refunds_inr
  FROM complaints GROUP BY store_id
), median AS (
  SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY 100.0 * writeoff_inr / fresh_sales_inr) AS loss_pct FROM money
)
SELECT m.store_id, ROUND(m.fresh_sales_inr) AS fresh_sales_inr, ROUND(m.writeoff_inr) AS writeoff_inr,
       ROUND(100.0 * m.writeoff_inr / m.fresh_sales_inr, 2) AS loss_pct,
       COALESCE(r.quality_refunds_inr, 0) AS quality_refunds_inr, COALESCE(r.weight_refunds_inr, 0) AS weight_refunds_inr,
       ROUND((100.0 * m.writeoff_inr / m.fresh_sales_inr)::numeric - md.loss_pct::numeric, 2) AS loss_vs_median_pp
FROM money m CROSS JOIN median md LEFT JOIN refunds r USING (store_id)
ORDER BY loss_pct DESC;

-- name: underweight_by_sku
-- For weighed SKUs: how many weight complaints, and how short the packs were on average.
SELECT k.name, k.pack_g, COUNT(*) AS underweight_complaints,
       ROUND(AVG(c.reported_weight_g)) AS avg_reported_g,
       ROUND((100.0 * (1 - AVG(c.reported_weight_g) / k.pack_g))::numeric, 1) AS avg_shortfall_pct,
       COUNT(DISTINCT c.store_id) AS stores
FROM complaints c JOIN skus k USING (sku_id)
WHERE c.reason = 'underweight'
GROUP BY k.name, k.pack_g
ORDER BY underweight_complaints DESC;

-- name: worst_skus_per_store
-- The three SKU-and-reason pairs with the most complaints in each store (ROW_NUMBER), used for the picker check list.
WITH counts AS (
  SELECT store_id, sku_id, reason, COUNT(*) AS complaints,
         ROW_NUMBER() OVER (PARTITION BY store_id ORDER BY COUNT(*) DESC, sku_id) AS rn
  FROM complaints GROUP BY store_id, sku_id, reason
)
SELECT c.store_id, k.name, c.reason, c.complaints
FROM counts c JOIN skus k USING (sku_id)
WHERE rn <= 3
ORDER BY c.store_id, rn;
