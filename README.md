# Find the dark stores sending out underweight and overripe produce, and the right fix for each

An independent project on **Blinkit**, built with public information by Aditya Gupta, B.Tech, NSUT.
It is not affiliated with or endorsed by Blinkit.

**Live prototype:** https://blinkit-fix-fresh-produce-weight-an.vercel.app  ·  **Report:** [report/report.pdf](report/report.pdf)

**Prototype 2** (a simpler, story-first version of the same analysis, same numbers): https://blinkit-fix-fresh-produce-weight-an.vercel.app/prototype2/

> Synthetic data, generated to match public facts. Findings are illustrative, not the company's real numbers.

## Problem

Fresh produce is where a quick-commerce order most often lets a customer down, and the cost shows up twice:
once as a refund and once as inventory loss.

- **Customers notice.** Fresh quality and weight shortfalls were one of the top five complaint themes in about
  45 public reviews read for this project (roughly 5 of 45), including reported weight discrepancies of
  "500g orders arriving at 350-370g" ([swadeshiapps.com](https://swadeshiapps.com/e-commerce/blinkit)).
- **The business already measures the cost.** Blinkit reports inventory loss of 1.8% of net order value, mostly
  perishables ([icoderzsolutions.com](https://www.icoderzsolutions.com/blog/blinkit-business-model/)).
- **The work is store by store.** Each dark store is the whole shelf for the pin codes it serves
  ([retailtribe.in](https://www.retailtribe.in/operations/quick-commerce-stock-availability-blinkit-3500-stores)),
  so a city-wide complaint rate hides the handful of stores that cause most of the problem.

## The customer

Someone cooking dinner who ordered vegetables 15 minutes ago.

1. Adds tomatoes, onions and coriander to the cart, pays, and plans the meal around them.
2. Opens the bag: the 500 g of tomatoes looks light, some are soft. In the words of one reviewer: "I've received
   soft, overripe tomatoes, stale bread, leaking milk packets, and once even a box of eggs with two broken
   inside." ([MouthShut](https://m.mouthshut.com/review/blinkit-review-mssqunquoop))
3. Has no kitchen scale to prove the weight, and has to raise it in chat, where reviewers say resolution is
   hard: "There's no proper refund option. Just some generic chatbot saying they'll check and get back."
   ([MouthShut](https://www.mouthshut.com/review/blinkit-review-omqomltomop))
4. Gets a refund at best, but dinner is already short.

The refund fixes the money. It does not fix the dinner, and it does not stop the same store sending the same
soft tomatoes tomorrow. That is the gap this project works on: find the store, name the cause, fix it upstream.

## Product thinking

- **Why this first.** Complaints already carry a store and a SKU, so a store-level view needs no new data
  collection, and it points ops teams at specific stores instead of the whole network.
- **Success metric:** fresh-quality complaints per 1,000 fresh orders, by store.
- **Guardrail metric:** fresh inventory loss as a % of fresh sales. A stricter picker can cut complaints by
  throwing out more stock, which moves cost from refunds into write-off.
- **Smallest version worth shipping:** one city (60 stores), the top 20 fresh SKUs, one weekly screen for the
  fresh category lead and the store quality lead.
- **Trade-off I made:** I flag stores with a simple control chart instead of the ML model, because the model did
  not beat a plain ranking on this data (see Findings). Simpler to explain to a store manager, same result.
- **What I'd test next:** whether a weighed-pack check at picking cuts weight complaints as
  much as a scale recalibration, at stores that cannot get a technician quickly.

## Business questions

1. Which stores have an unusual fresh-complaint rate, after allowing for how many orders they handle?
2. For each of those stores, is the cause weight, picking quality or storage?
3. What does fixing them save in refunds, and what does it add to inventory loss?
4. Does an ML outlier model find problem store-SKUs better than a simple ranking?

## Findings

Synthetic data: 60 dark stores in Delhi NCR, 20 fresh SKUs, 28 days (5 Oct to 1 Nov 2026), 1,187,069 fresh
orders and 7,743 fresh complaints (6.52 per 1,000 fresh orders).

![Complaint rate against inventory loss, by store](report/store_quadrant.png)

1. **The worst 10% of stores run at 12.66 complaints per 1,000 fresh orders, 2.2 times the median store
   (5.63).** These 6 stores carry 19.2% of all fresh complaints.
2. **A control chart flags 9 stores, and all 9 are real problems.** The limit is wider for small stores, so a
   quiet store with a few complaints is not flagged. It found 9 of the 13 stores with a planted problem and
   raised no false flags. It missed 3 of the 4 stores with a storage problem, whose complaint rates are only
   slightly high; those stand out on the loss axis instead (5.2% and 4.8% loss against a 4.03% median), which
   is why the screen plots both.
3. **Each flagged store gets a different fix, and the rule got all 9 right:** 3 "Recalibrate scales" (weight
   complaints are 30% or more of their mix), 5 "Tighten picking" (quality complaints with low loss: soft
   produce is going out instead of being written off), 1 "Check storage" (quality complaints with high loss).
4. **Weight complaints are concentrated.** The 3 scale stores produce 42.7% of all underweight complaints. At
   those stores a 500 g tomato pack was reported at 365 g on average, in line with the review above.
5. **Overripe produce is the biggest reason:** 64.8% of complaints and ₹2,03,984 of the ₹3,10,855 refunded in
   28 days. Damaged is 19.4%, underweight 15.8%.
6. **Fixing the 8 stores with a sized fix cuts their rate from 11.71 to 5.16 per 1,000** (60% of bad units
   caught at picking, 90% of weight complaints removed by recalibration). Refunds saved ₹40,340, extra write-off
   ₹18,302, net ₹22,038 over 28 days. Their inventory loss rises from 3.69% to 3.81% of fresh sales.
7. **Stricter picking pays for itself only below 1.33 units thrown out per complaint prevented.** At 1 unit it
   nets ₹6,101; at 2 units it loses ₹12,202, and only the scale fix (₹15,937, no extra write-off) keeps the plan
   positive. The pilot has to measure this ratio.
8. **ML did not beat the simple ranking.** With the same 60 alerts over 1,200 store-SKU pairs, an Isolation
   Forest found 55 real problem pairs and "top 60 by complaint rate" found 57. The model was better only on
   weight problems (26 vs 22 of 42 pairs). I kept the ranking.

## Recommendations

1. **Recalibrate the scales at the 3 flagged stores this week.** Owner: dark-store operations lead. Expected:
   removes most weight complaints (₹15,937 of refunds in 28 days at 90%) with no extra write-off. Test: compare
   weight complaints per 1,000 orders for 2 weeks before and after, against the other 57 stores as control.
2. **Pilot a press-test and weigh check for the top 3 SKUs at the 5 "Tighten picking" stores.** Owner: fresh
   category lead with store managers. Expected: rate falls toward the network median; across the 8 fixed stores,
   loss rises from 3.69% to 3.81% of fresh sales. Test: A/B by store (3 pilot stores, 2 matched controls) for 4 weeks, and log every unit
   thrown out so the "units per complaint prevented" ratio is measured, not assumed. Stop if it goes above 1.33.
3. **Send the storage store (S28) and the high-loss stores the chart misses to a cold-chain audit.** Owner:
   regional ops. Not sized here: the fix depends on what the visit finds.
4. **Run the screen weekly in shadow mode first.** Flags are shown to the quality lead but not acted on for 2
   weeks, to check that the flagged stores match what the field team already knows.

## SQL queries

All in `sql/queries.sql`, run on Postgres (Neon) by `helpers.py`.

| Query | Purpose | Rows |
|---|---|---|
| `store_complaint_rate` | Complaint-to-order join per store, rate per 1,000, RANK and NTILE decile | 60 |
| `worst_decile_vs_network` | Headline: worst decile vs median store vs the rest, PERCENTILE_CONT | 1 |
| `weekly_store_rate` | Weekly rate per store with LAG week-over-week change; feeds the control chart | 240 |
| `reason_mix` | Complaints and refunds by reason with running share (window SUM) | 3 |
| `store_sku_rates` | Store-SKU complaint rates by reason and write-off rate; input to the outlier model | 1,200 |
| `store_rate_vs_loss` | Each store's loss % at cost, refunds, and distance from the median loss | 60 |
| `underweight_by_sku` | Weight complaints per SKU and the average shortfall against pack size | 14 |
| `worst_skus_per_store` | Top 3 SKU and reason pairs per store (ROW_NUMBER), for the picker check | 180 |

## Walkthrough

The page opens in the customer view, in dark theme (a switch in the header turns it light). "Guide me" walks
through every step below.

1. **Customer view, after the fix.** Tap "Place the order", "Pack it at the store", "Deliver it" and "Open the
   bag" to follow one 500 g tomato order (₹32) from S44, a store flagged for its scale. The picker weighs the
   pack and rejects anything under 490 g, so a full 500 g arrives.
2. **Customer view, today.** Tap "Today's store" and go again: the pack leaves at about 365 g (the average
   reported weight at the 3 scale stores), and "Report an issue" ends in a ₹32 refund. S44 had 35 tomato weight
   complaints in 4 weeks.
3. Flip the switch to the **Blinkit team view**. The top row shows the worst 10% of stores (12.7 per 1,000),
   the median store (5.6), 9 of 60 stores above their control limit, and the net ₹ of the fixes.
4. The scatter puts every store on complaint rate against inventory loss. Coloured dots are flagged stores:
   blue for scales, amber for picking, red for storage. Click a dot or a store ID in the table.
5. The "Picker check" panel lists the three things that store's pickers should check, built from its own worst
   SKUs (S44: weigh every tomato pack, reject under 490 g).
6. Move "Units thrown out per complaint prevented" from 1.0 to 2.0: net falls from ₹22,038 to ₹3,736 and loss
   rises to 3.93%. Set "Bad units caught at picking" to 0 to see the scale fix alone.
7. Switch "Complaint type" to Underweight: only the 3 scale stores stay flagged. Pick a zone to plan for one
   area manager.
8. "Copy visit list" copies the flagged stores and their fix, ready to paste into the weekly ops thread.
9. "Check the numbers" links each number to its query lines in `sql/queries.sql` and to the CSV files in `data/`.

Until the Tableau version is published, the chart above is the static view; the spec is in
`tableau/dashboard_spec.md` and the extracts are in `tableau/`.

## Tested with

`python -m pytest -q`: 9 tests, all passing. The three scenarios differ from the main data:

| Scenario | What it checks | Result |
|---|---|---|
| Healthy network: 60 identical stores, binomial noise | The control chart does not invent problems | 0 or 1 flags (passes) |
| A 300-orders-a-week store and a 6,000-orders-a-week store, both at exactly 10 per 1,000 | Small stores get a wider limit | Small store not flagged, big store flagged (passes) |
| One store with extra weight complaints only | It is flagged and sent to "Recalibrate scales", not "Tighten picking" | Passes |

Other tests: the data reproduces byte for byte, matches the public facts it is shaped to (fresh orders per
store-day, 340 to 390 g reported for a bad-scale 500 g tomato pack), every SQL query returns rows on Neon, the
₹ trade-off arithmetic and its break-even point, and the headline numbers.

The prototype was driven in headless Chrome: every filter, slider, store click and the show-all toggle
recomputes, and the browser's numbers match `results.json` exactly. Screens checked at 1280 px and 360 px.

## How I used AI

Claude (Anthropic) wrote the first drafts of the data generator, SQL, analysis, prototype and this README from
my brief and Muse's research notes. What was checked, and what was corrected:

- **Checked:** every number here is read from `results.json` or a query result, not typed from memory. The
  JavaScript in the prototype reimplements the Python rules; the browser's numbers were compared with
  `results.json` and match to the rupee.
- **Corrected:** the first control-chart rule (flag a store if it is above the weekly limit in 2 of 4 weeks)
  caught only 7 of the 13 problem stores. Switching to the 4-week rate against its own limit caught 9 with no
  false flags; the week count is kept as a persistence column.
- **Corrected:** the first small-store test drew complaints at random and the "small" store came out at 18 per
  1,000, so it was rightly flagged and the test failed for the wrong reason. The scenario now uses exact counts.
- **Corrected:** two queries failed on Postgres (PERCENTILE_CONT is not allowed as a window function, and ROUND
  needs a numeric). Rewritten with a median CTE and casts.

## Decisions

- **One city, Delhi NCR, 60 stores.** The idea asked for one city's stores; Delhi NCR is the city the research gives the
  most detail on (an assortment of about 100,000 SKUs). 60 stores gives deciles of 6.
- **Fresh order = an order with at least one fresh item,** set at 40% of the ~1,670 orders a store handles a day.
  This share is an assumption; nothing public gives it.
- **Refund = the item's full price** for every complaint type, including underweight.
- **25% gross margin on fresh,** so a written-off unit costs 75% of its price. Assumption.
- **Fresh loss lands at 4.05% of fresh sales (at cost).** Blinkit's 1.8% is of total order value and mostly
  perishables, so the fresh-only rate should be several times higher; the exact figure is an assumption.
- **Control chart over ML for the store flag,** because it is size-aware, explainable to a store manager, and the
  model did not beat a ranking at the store-SKU level.
- **Storage fixes are not sized in ₹.** There is no honest way to guess what a cold-chain fix saves before a visit.

## Limitations

- Synthetic data: real numbers will differ, and the planted problems are cleaner than real ones.
- Complaints are not the same as bad produce. Many customers do not complain, so real bad-unit rates are higher
  and the "units thrown out per complaint prevented" ratio is likely above 1.
- The chart flags on complaints only, so storage problems with a normal complaint rate are missed (3 of 4 here).
- Refunds are the only cost counted. Lost repeat orders from a bad experience are not, which understates the
  value of fixing quality.
- 28 days is short. A real rollout needs a few months to see whether flagged stores stay fixed.

## Reproduce

Needs a Postgres connection string in `.env` as `DATABASE_URL` (a free Neon database works).

```bash
pip install -r requirements.txt
python generate_dataset.py      # writes data/*.csv (fixed seed)
python analysis.py              # loads the CSVs into Postgres, runs the SQL, writes results.json, app/data.js, tableau/ and the chart
python -m pytest -q
```

Open `app/index.html` in a browser for the prototype.
