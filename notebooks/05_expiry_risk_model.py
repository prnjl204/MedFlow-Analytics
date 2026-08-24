"""
MedFlow Analytics — Phase 3b: Expiry Risk Model
==================================================
For every current batch of perishable inventory, estimates whether it will
be consumed before it expires, using the hospital's actual recent
consumption rate for that product. Rule-based / explainable by design --
this is the right approach for a business-facing risk flag (a black-box ML
model here would be harder to justify to an ops audience and isn't needed:
the physics of "will we use this before it expires" is a straightforward
rate comparison).
"""

import sqlite3
import pandas as pd
import numpy as np
import os

BASE = os.path.dirname(__file__)
DB_PATH = os.path.join(BASE, "..", "data", "medflow.db")
MODEL_DIR = os.path.join(BASE, "..", "models")
os.makedirs(MODEL_DIR, exist_ok=True)

conn = sqlite3.connect(DB_PATH)

inv = pd.read_sql("""
    SELECT i.inventory_id, i.product_id, i.hospital_id, i.snapshot_date,
           i.quantity_on_hand, i.batch_id, i.expiry_date,
           p.product_name, p.category, p.unit_cost, p.is_perishable
    FROM fact_inventory i
    JOIN dim_products p ON i.product_id = p.product_id
    WHERE p.is_perishable = 1
""", conn, parse_dates=["snapshot_date", "expiry_date"])

# use the latest snapshot per (product, hospital, batch) as "current state"
latest_date = inv["snapshot_date"].max()
current = inv[inv["snapshot_date"] == latest_date].copy()

# recent daily consumption rate per (product, hospital), trailing 60 days
demand = pd.read_sql("""
    SELECT date, product_id, hospital_id, qty_consumed FROM fact_demand_history
""", conn, parse_dates=["date"])
window_start = demand["date"].max() - pd.Timedelta(days=60)
recent_demand = demand[demand.date >= window_start]
daily_rate = (recent_demand.groupby(["product_id", "hospital_id"])["qty_consumed"]
              .sum() / 60).rename("daily_consumption_rate").reset_index()

current = current.merge(daily_rate, on=["product_id", "hospital_id"], how="left")
current["daily_consumption_rate"] = current["daily_consumption_rate"].fillna(0)

current["days_to_expiry"] = (current["expiry_date"] - latest_date).dt.days
current["projected_consumption_by_expiry"] = (
    current["daily_consumption_rate"] * current["days_to_expiry"].clip(lower=0)
)
current["projected_unsold_qty"] = np.maximum(
    0, current["quantity_on_hand"] - current["projected_consumption_by_expiry"]
)
# already-expired stock counts its full quantity as loss
current.loc[current["days_to_expiry"] < 0, "projected_unsold_qty"] = current["quantity_on_hand"]

current["value_at_risk"] = current["projected_unsold_qty"] * current["unit_cost"]

def risk_bucket(row):
    if row["days_to_expiry"] < 0:
        return "Already Expired"
    elif row["days_to_expiry"] <= 30 and row["projected_unsold_qty"] > 0:
        return "Critical (<=30 days)"
    elif row["days_to_expiry"] <= 90 and row["projected_unsold_qty"] > 0:
        return "Elevated (31-90 days)"
    elif row["projected_unsold_qty"] > 0:
        return "Watch (>90 days, pace insufficient)"
    return "On Track"

current["risk_bucket"] = current.apply(risk_bucket, axis=1)

summary = current.groupby("risk_bucket").agg(
    batches=("batch_id", "count"),
    total_value_at_risk=("value_at_risk", "sum")
).sort_values("total_value_at_risk", ascending=False)

top_at_risk = (current[current.value_at_risk > 0]
               .sort_values("value_at_risk", ascending=False)
               .head(20)[["product_name", "category", "hospital_id", "batch_id",
                          "days_to_expiry", "quantity_on_hand", "projected_unsold_qty",
                          "value_at_risk", "risk_bucket"]])

out_cols = ["inventory_id", "product_id", "product_name", "category", "hospital_id",
            "batch_id", "expiry_date", "days_to_expiry", "quantity_on_hand",
            "daily_consumption_rate", "projected_unsold_qty", "value_at_risk", "risk_bucket"]
current[out_cols].to_csv(os.path.join(MODEL_DIR, "expiry_risk_detail.csv"), index=False)
summary.to_csv(os.path.join(MODEL_DIR, "expiry_risk_summary.csv"))

print(f"Expiry risk assessment as of {latest_date.date()}\n")
print("Summary by risk bucket:")
print(summary.round(0).to_string())
print(f"\nTotal $ value at risk (all buckets with projected unsold stock): "
      f"${current['value_at_risk'].sum():,.0f}")
print("\nTop 20 highest-value at-risk batches:")
print(top_at_risk.to_string(index=False))

conn.close()
