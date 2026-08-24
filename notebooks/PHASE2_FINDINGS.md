# Phase 2: EDA & Model Results

## A note on tooling
This build environment has no internet access, so `xgboost`, `prophet`, and
`statsmodels` couldn't be installed. Everything below uses **scikit-learn's
`HistGradientBoostingClassifier`/`Regressor`** (functionally the same
gradient-boosted-tree approach as XGBoost) and **engineered lag/seasonal
features** in place of Prophet. If you have internet access locally, you can
swap in `xgboost.XGBClassifier` and `Prophet`/`SARIMAX` against the exact
same feature sets — the modeling story and evaluation methodology don't
change, and it's worth doing so before you screenshot this for a portfolio,
since XGBoost and Prophet are the names hiring managers expect to see.

---

## EDA Findings

**Dataset:** 2,046,049 demand records across 80 hospitals and 36 products,
July 2023 – June 2025.

### 1. Supplier delivery performance diverges sharply over time
Average delay by supplier (full 24-month period):

| Supplier | Avg delay (days) |
|---|---|
| S013 | 16.6 |
| S009 | 9.0 |
| S003 | 6.0 |
| S001 (normal baseline) | 0.6 |

`S013`, `S009`, and `S003` are also the top 3 suppliers by quality-issue
count (67, 50, 57 issues respectively, vs. a normal supplier average in the
low 20s). **This is your supplier risk scoring target and your DMAIC case
study subject** — S013 in particular is the clearest "before" story: a
supplier whose lateness compounded steadily over two years with no
intervention.

*(chart: `notebooks/eda_outputs/supplier_delay_trend.png`)*

### 2. Demand is seasonal, with PPE and Pharma most affected
Weekly demand for PPE and Pharma categories shows a clear winter peak
(flu-season effect), while Diagnostic and DME demand is comparatively flat.

*(chart: `notebooks/eda_outputs/demand_seasonality.png`)*

### 3. Expiry exposure is material
As of the latest inventory snapshot (2025-06-28):
- **$21.1M** in perishable stock is set to expire within 60 days
- **$4.1M** in stock has *already* expired and is sitting unflagged
- Surgical products carry the largest expiry exposure ($9.6M), followed by
  Pharma ($7.9M) and Diagnostic ($3.7M)

This is a strong, quantified hook for the expiry-risk model and for the
executive dashboard's headline risk number.

*(chart: `notebooks/eda_outputs/expiry_risk_by_category.png`)*

### 4. Stockout events are rare but real
1.3% of all inventory snapshots show stock at or below the reorder point —
consistent with a well-run but imperfect supply chain, and a realistically
imbalanced target for the prediction model below (this is exactly the kind
of class imbalance you'll see in real operational data, and is worth calling
out explicitly in an interview).

---

## Model 1: Stockout Prediction

**Setup:** for every (product, hospital) inventory snapshot, predict whether
the *next* snapshot (~14 days later) will be at or below the reorder point.

**Features:** current stock, reorder point, stock-to-reorder ratio, days of
supply (stock ÷ daily demand rate), 14-day trailing demand, product category,
criticality tier, perishability, unit cost, and the product's average
supplier delay/damage rate.

**Result (holdout test set, 16,640 rows, 1.2% positive rate):**

| Metric | Score |
|---|---|
| ROC-AUC | 0.996 |
| Precision | 0.43 |
| Recall | 0.96 |
| F1 | 0.59 |

**How to talk about this in an interview:** recall of 96% means the model
catches nearly every real stockout risk before it happens — which is the
right trade-off for an early-warning system, where missing a real shortage
(a hospital running out of a critical supply) is far more costly than a
false alarm that a planner spends 30 seconds dismissing. Precision of 0.43
means more than half of flagged items turn out fine — that's a deliberate
and explainable trade-off, not a flaw, and you should say so directly if
asked why precision looks "low."

**Top predictive features** (by permutation importance on ROC-AUC):
1. `stock_to_reorder_ratio` — by far the strongest signal
2. `quantity_on_hand`
3. `reorder_point`
4. `damage_rate` / `avg_delay` (supplier-driven risk) — smaller but present

**Business value:** flags at-risk SKU/hospital pairs ~2 weeks ahead of a
stockout, giving procurement time to expedite an order or substitute supply
instead of reacting after the fact.

---

## Model 2: Demand Forecasting

**Setup:** weekly demand per product category, engineered with annual
Fourier seasonality terms, 1/2/4/8-week lags, and a 4-week rolling
mean/std. Evaluated on an 8-week holdout.

| Category | MAPE | Avg weekly demand |
|---|---|---|
| Surgical | 0.4% | ~101,300 units |
| Durable Medical Equipment | 0.6% | ~76,300 units |
| PPE | 1.1% | ~101,250 units |
| Pharma | 1.5% | ~101,140 units |
| Diagnostic | 0.5% | ~72,150 units |

**Important caveat to state up front in your writeup:** these MAPE scores
are unrealistically low because the underlying demand signal in this
synthetic dataset is smooth and aggregates cleanly at the category-week
level — real hospital demand data is noisier and typically sees forecast
MAPE in the 10–25% range at this horizon. Say this explicitly in your
README and interview answers; claiming sub-2% MAPE on real-world demand
data without qualification would read as a red flag to an experienced
hiring manager, not a strength. Frame the result as "the pipeline and
feature-engineering approach are sound and validated end-to-end on
realistic-shaped data" rather than "this model achieves 1% error."

**Business value:** feeds the reorder-point/safety-stock recommendations in
the inventory optimization model (Phase 3) — better forecasts mean tighter
safety stock, which means lower carrying cost without more stockout risk.

---

## Files produced this phase

```
notebooks/
├── 01_eda.py                    # EDA script
├── 02_stockout_model.py         # stockout classifier
├── 03_demand_forecast.py        # demand forecasting
└── eda_outputs/
    ├── demand_seasonality.png
    ├── supplier_delay_trend.png
    └── expiry_risk_by_category.png
models/
├── stockout_model.joblib
├── stockout_feature_importance.csv
├── stockout_model_metrics.txt
├── demand_forecast_models.joblib
└── demand_forecast_metrics.csv
```

## Next: Phase 3
Supplier risk scoring model, expiry risk model, and the EOQ-based inventory
optimization / reorder-point recommendation engine — these three feed
directly into the Power BI dashboard and the DMAIC case study.
