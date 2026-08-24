# MedFlow Analytics — Phase 1: Data Foundation

Synthetic healthcare supply-chain database for a fictional regional distributor
("MedFlow Distribution") serving 80 hospital/clinic sites via 15 suppliers.

## What's in this phase

```
medflow-analytics/
├── sql/
│   └── schema.sql          # star schema DDL (3 dim tables, 7 fact tables)
├── scripts/
│   └── generate_data.py    # synthetic data generator (pandas/numpy, seeded)
├── data/
│   ├── medflow.db           # full SQLite database (generated, not committed — see below)
│   ├── *.csv                 # full CSV exports of every table (generated, not committed)
│   └── samples/               # small CSV samples safe to commit to GitHub
└── README.md
```

## How to run it

```bash
pip install pandas numpy
python scripts/generate_data.py
```

This regenerates all CSVs and `data/medflow.db` deterministically (seeded RNG,
so results are reproducible run to run).

## Data volume (generated)

| Table | Rows |
|---|---|
| dim_products | 36 |
| dim_hospitals | 80 |
| dim_suppliers | 15 |
| fact_demand_history | ~2,046,000 |
| fact_orders | ~101,000 |
| fact_shipments | ~99,000 |
| fact_inventory | ~84,800 |
| fact_warehouse_ops | 2,924 |
| fact_returns | 600 |
| fact_quality_issues | 550 |

`medflow.db` is ~225MB — **don't commit the full DB or full CSVs to GitHub.**
Add `data/*.csv` and `data/*.db` to `.gitignore`, commit only `data/samples/`,
and let anyone who clones the repo regenerate the full dataset by running the
script. This is standard practice for portfolio repos with generated data —
mention it explicitly in your top-level README so it reads as intentional,
not like you forgot to upload something.

## Patterns intentionally seeded into the data (use these in your analysis)

1. **Three "problem suppliers"** (`S003`, `S009`, `S013`) — their on-time
   delivery performance degrades progressively over the 24-month window
   (confirmed: `S003`'s average delay grew from ~0.4 days in month 1 to
   ~11.8 days by month 24, while a normal supplier like `S001` stayed flat
   around 0.5 days). This is your supplier risk scoring target and your
   DMAIC/root-cause case study subject.
2. **Seasonality** in PPE and Pharma demand (winter/flu-season peak) — feeds
   the demand forecasting model.
3. **Random demand spike events** (~1% of days) simulating local outbreaks or
   surges — good test cases for anomaly detection.
4. **Expiry-dated batches**, some already past-expiry or close to it, on
   perishable products — feeds the expiry risk model.
5. **Elevated damage rate and quality issues** concentrated on the problem
   suppliers — reinforces the supplier risk score and gives you a "quality"
   dimension beyond just lateness.

## Suggested sanity-check query (used to confirm the degradation pattern above)

```sql
SELECT supplier_id,
       strftime('%Y-%m', order_date) AS month,
       AVG(delay_days) AS avg_delay
FROM fact_orders o
JOIN fact_shipments s ON o.order_id = s.order_id
WHERE supplier_id IN ('S003','S013','S001')
GROUP BY supplier_id, month
ORDER BY supplier_id, month;
```

## Next: Phase 2

EDA in Python + first pass at the demand forecasting and stockout prediction
models (see the full project blueprint for the 6-week roadmap).
