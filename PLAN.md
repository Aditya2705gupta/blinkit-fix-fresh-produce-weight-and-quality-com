# Plan

## Who uses it
The fresh category lead and the dark-store quality/operations lead for one city (Delhi NCR in this version).
They meet weekly and decide which stores get a visit, and what fix each store gets.

## The one question
Which dark stores are sending out underweight or poor-quality fresh produce, and for each one, is the fix
a scale recalibration, a stricter picking check, or a storage problem, and what does that fix cost in
extra inventory loss?

## Data model (synthetic, fixed seed, 60 stores × 20 fresh SKUs × 28 days)
- `stores`: store_id, zone.
- `skus`: sku_id, name, category, pack_g, price_inr, cost_inr, shelf_life_days, weighed_in_store.
- `store_day`: day, store_id, fresh_orders (orders with at least one fresh item; the denominator).
- `store_sku_day`: day, store_id, sku_id, order_lines, units_written_off.
- `complaints`: complaint_id, day, store_id, sku_id, reason (underweight / overripe / damaged), refund_inr,
  reported_weight_g (underweight only).

Shaped to public facts in RESEARCH.md: ~1,670 orders per store per day, net AOV ₹525, inventory loss 1.8% of
NOV mostly perishables, "500g orders arriving at 350-370g". Planted problems (known only to the generator,
used to score the flags): 6 stores that under-reject at picking, 4 with a storage problem, 3 with a bad scale.

## Analysis
- SQL (`sql/queries.sql`, Postgres on Neon): complaint-to-order joins, rate per 1,000 fresh orders, NTILE
  deciles, weekly rates with LAG, reason mix with running totals, store rate vs loss rate, underweight
  shortfall by SKU, worst SKU per store with ROW_NUMBER.
- Python (`analysis.py`): weekly p-chart per store (3-sigma limit that widens for small stores); a store is
  flagged when it is above the limit in 2 of 4 weeks. Each flagged store gets an action from its complaint
  mix and its loss rate.
- ML: Isolation Forest on store-SKU rates (overripe, damaged, underweight, write-off) vs a baseline of "top N
  store-SKUs by raw complaint rate", same alert budget, scored against the planted problems.
- ₹ trade-off: refunds saved by a stricter picking check vs the extra write-off it creates, and the break-even
  number of units thrown out per complaint prevented.

## Prototype screen
One screen, "Fresh complaints by store": a scatter of complaint rate vs inventory-loss rate, a ranked store
table with the action for each flagged store, filters for zone and complaint reason, and three inputs for
the trade-off (catch rate at picking, units thrown out per complaint prevented, share of weight complaints a
scale fix removes) that recompute refunds saved, extra write-off, net ₹ and the loss-rate guardrail. Picking
a store shows a picker check list built from that store's worst SKUs.

## Test scenarios that differ from the main data
1. A healthy network with no planted problems: the p-chart should flag few or no stores.
2. A very small store with a few complaints: its wider limit should keep it unflagged, while a big store at
   the same rate is flagged.
3. A single store with a bad scale on one SKU: it should be flagged with the action "Recalibrate scales",
   not "Tighten picking".

## Headline number
Fresh-quality complaints per 1,000 fresh orders for the worst-decile stores, against the network median.
