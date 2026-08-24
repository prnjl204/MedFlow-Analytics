# Phase 3: Supplier Risk, Expiry Risk & Inventory Optimization

## Model 1: Supplier Risk Scoring

**Method:** composite 0–100 score (100 = lowest risk) weighting on-time
delivery rate (40%), delay *trend* over the last 6 months vs. the prior
period (25%), quality-issue rate (20%), and cancellation rate (15%). The
trend component is the important design choice here — it catches a
supplier that's *getting worse*, not just one that's currently bad, which
is what actually lets procurement intervene early.

**Result:** the model correctly identified all three suppliers with seeded
performance problems as Red-tier, with `S013` scoring lowest (13.8/100) —
its average delay grew by **+16.2 days** comparing the recent 6-month
window to the prior period, by far the steepest deterioration of any
supplier.

| Tier | Suppliers |
|---|---|
| Red (score < 50) | S013 (13.8), S003 (21.9), S009 (26.5) |
| Yellow (50–75) | 7 suppliers |
| Green (75+) | 5 suppliers |

**Business value:** gives procurement a defensible, quantified basis for
contract renegotiation or supplier replacement decisions, and — because of
the trend weighting — flags deterioration before it becomes a crisis.

**Use this for the DMAIC case study:** `S013` (Coastal Supply Chain Co,
Durable Medical Equipment, Region West) is your "before" subject — walk
through Define → Measure → Analyze → Improve → Control using this exact
data.

---

## Model 2: Expiry Risk Model

**Method:** deliberately rule-based rather than ML — for every current
batch of perishable inventory, compares the hospital's actual 60-day
consumption rate for that product against days remaining until expiry, to
estimate units likely to go unused. This is the right level of complexity
for the use case: the underlying logic ("will this run out before it
expires, at current usage pace") is a rate comparison, not a pattern a
black-box model would do better at, and a rule-based flag is far easier to
defend to an ops audience asking "why is this flagged?"

**Result (as of the latest snapshot):**

| Risk bucket | Batches | $ Value at risk |
|---|---|---|
| Already Expired | 50 | $4.14M |
| Critical (≤30 days) | 104 | $6.50M |
| Elevated (31–90 days) | 97 | $4.37M |
| Watch (>90 days, pace insufficient) | 68 | $3.26M |
| **Total exposure** | **319 batches** | **$18.26M** |

Surgical products dominate the top-20 highest-value at-risk batches
(surgical staplers, wound dressing kits, scalpel blades) — consistent with
the EDA finding that Surgical carries the largest overall expiry exposure.

**Business value:** a prioritized, dollar-ranked action list — the kind of
thing an inventory manager could work top-down starting Monday morning
(redistribute stock to a higher-consumption facility, discount/return to
supplier if contractually possible, or accept the write-off deliberately
rather than by surprise).

---

## Model 3: Inventory Optimization / Reorder Point Engine

**Method:** classic operations research — safety stock = z × σ_daily-demand
× √(lead time), reorder point = (avg daily demand × lead time) + safety
stock, targeting a 95% service level (z = 1.65). EOQ computed alongside
using assumed order cost ($25) and holding cost (20% of unit cost
annually) — swap in your real cost assumptions if you extend this.

**Result:** compared against the reorder points currently on file:
- **808** product/hospital combinations are **under-protected** — current
  ROP is set too low given actual demand variability and lead time,
  meaning real stockout exposure the current settings don't account for.
- **476** are **over-protected**, tying up an estimated **$1.81M/year** in
  unnecessary carrying cost.
- **276** are already well-calibrated.

**Important caveat to state clearly in your writeup:** in this synthetic
dataset, reorder points were seeded independently of actual demand (to keep
the data generator simple), so some of the gaps shown here are unrealistically
large (some over 1000%). In a real dataset you'd expect most gaps to be much
smaller. **The deliverable that matters is the methodology and the
calibration-flag logic** — say exactly that if asked, rather than quoting
the raw gap percentages as if they were realistic. The $1.81M carrying-cost
number is a good example of the *kind* of insight this model produces, not
a number to defend as precise.

**Business value:** turns "what should our reorder points be" from a gut-feel
setting into a statistically grounded, per-SKU recommendation — directly
actionable by inventory planners, and a natural feed into the demand
forecasting model from Phase 2 (better forecasts → tighter, more confident
safety stock).

---

## Files produced this phase

```
notebooks/
├── 04_supplier_risk_model.py
├── 05_expiry_risk_model.py
└── 06_inventory_optimization.py
models/
├── supplier_risk_scores.csv
├── expiry_risk_detail.csv
├── expiry_risk_summary.csv
└── inventory_optimization.csv
```

## Next: Phase 4
Power BI dashboard build across all 5 pages, pulling from the SQLite DB and
the CSV outputs from Phases 2–3. Then Phase 5: the LLM-powered AI Insights
assistant (natural-language querying + auto-generated executive narrative)
and the DMAIC/A3 case study document using the `S013` supplier data above.
