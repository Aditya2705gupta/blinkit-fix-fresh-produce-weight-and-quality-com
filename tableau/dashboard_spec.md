# Tableau dashboard spec: Fresh complaints by store

Aditya publishes this on Tableau Public from the extracts in `tableau/` (written by `analysis.py`). Synthetic data.

## Data source
- `store_summary.csv`: one row per store (60). Main source.
- `store_sku_rates.csv`: one row per store and SKU (1,200), joined to `store_summary` on `store_id` (left join from store_sku_rates).
- `weekly_store_rate.csv`: one row per store and week (240), joined on `store_id`.

## Calculated fields
- `Complaints per 1,000` = `SUM([complaints]) / SUM([fresh_orders]) * 1000`
- `Loss %` = `SUM([writeoff_inr]) / SUM([fresh_sales_inr]) * 100`
- `Refunds` = `SUM([quality_refunds_inr]) + SUM([weight_refunds_inr])`

## Sheets
1. **Rate vs loss** (scatter): Columns `Loss %`, Rows `Complaints per 1,000`, Detail `store_id`, Colour `action`
   (Recalibrate scales blue, Tighten picking amber, Check storage red, No action grey), Label `store_id` when `flagged`.
   Reference line on Columns: median. Filter: `zone`.
2. **Store ranking** (horizontal bar): Rows `store_id` sorted descending by `Complaints per 1,000`, Columns
   `Complaints per 1,000`, Colour `action`, Tooltip `loss_pct`, `weeks_above`.
3. **Weekly trend** (line): Columns `week` (exact date), Rows `per_1000`, Detail `store_id`; filter to flagged stores
   with a `store_id` action filter from sheet 1.
4. **Worst SKUs** (highlight table): Rows `name`, Columns `store_id`, Colour `complaints_per_1000`, filtered by the
   store selected in sheet 1.
5. **KPI**: big number `Complaints per 1,000` for the worst decile of stores (filter: top 6 stores by
   `Complaints per 1,000`), with the network value beside it.

## Dashboard layout (1200 × 800)
- Top row: KPI (worst 10% of stores: 12.66 per 1,000 fresh orders against 5.63 for the median store).
- Left, 60%: Rate vs loss scatter. Right, 40%: Store ranking.
- Bottom left: Weekly trend. Bottom right: Worst SKUs.
- Zone filter top right, applied to all sheets.

## Click steps
1. Connect > Text file > `store_summary.csv`. Add `store_sku_rates.csv` and `weekly_store_rate.csv` as related
   tables on `store_id`.
2. Create the three calculated fields above (Analysis > Create Calculated Field).
3. Build each sheet as listed. For colours, click Colour > Edit Colours and set the four action colours.
4. Dashboard > New Dashboard, size Fixed 1200 × 800, drag sheets into the layout above.
5. On the scatter: Dashboard > Actions > Add Action > Filter, source Rate vs loss, targets Weekly trend and Worst SKUs,
   run on Select.
6. Show the `zone` filter and set it to Apply to Worksheets > All Using This Data Source.
7. Server > Tableau Public > Save to Tableau Public.

## Published link
Paste here after publishing.
