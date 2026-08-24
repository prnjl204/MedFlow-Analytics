"""
MedFlow Analytics — Phase 3c: Inventory Optimization / Reorder Point Engine
==============================================================================
Computes a statistically-grounded recommended reorder point for every
(product, hospital) combination and compares it to the reorder point
currently on file, surfacing where current settings are too low (stockout
exposure) or too high (excess carrying cost).

Formulas:
  - Safety stock = z * sigma_d * sqrt(L)
        z      = service-level factor (95% service level -> z = 1.65)
        sigma_d = standard deviation of daily demand
        L      = supplier lead time (days)
  - Reorder point (ROP) = (avg daily demand * L) + safety stock
  - EOQ = sqrt( (2 * D * S) / H )
        D = annual demand, S = fixed order cost (assumed), H = annual holding
            cost per unit (assumed % of unit cost)
"""

import sqlite3
import pandas as pd
import numpy as np
import os
from scipy.stats import norm

BASE = os.path.dirname(__file__)
DB_PATH = os.path.join(BASE, "..", "data", "medflow.db")
MODEL_DIR = os.path.join(BASE, "..", "models")
os.makedirs(MODEL_DIR, exist_ok=True)

SERVICE_LEVEL = 0.95
Z = norm.ppf(SERVICE_LEVEL)
ORDER_COST = 25.0          # assumed fixed cost per purchase order ($)
HOLDING_COST_PCT = 0.20    # assumed annual holding cost as % of unit cost

conn = sqlite3.connect(DB_PATH)

demand = pd.read_sql("""
    SELECT date, product_id, hospital_id, qty_consumed FROM fact_demand_history
""", conn, parse_dates=["date"])

products = pd.read_sql("SELECT product_id, product_name, unit_cost FROM dim_products", conn)
inv_current = pd.read_sql("""
    SELECT product_id, hospital_id, reorder_point, snapshot_date
    FROM fact_inventory
    ORDER BY snapshot_date DESC
""", conn, parse_dates=["snapshot_date"])
current_rop = inv_current.drop_duplicates(["product_id", "hospital_id"], keep="first")[
    ["product_id", "hospital_id", "reorder_point"]
].rename(columns={"reorder_point": "current_reorder_point"})

# primary supplier + lead time per product (same mapping logic as generator)
orders_supplier = pd.read_sql("""
    SELECT product_id, supplier_id, COUNT(*) as n
    FROM fact_orders GROUP BY product_id, supplier_id
""", conn)
primary_supplier = (orders_supplier.sort_values("n", ascending=False)
                     .drop_duplicates("product_id"))[["product_id", "supplier_id"]]
suppliers = pd.read_sql("SELECT supplier_id, avg_lead_time_days FROM dim_suppliers", conn)
lead_time = primary_supplier.merge(suppliers, on="supplier_id", how="left")[
    ["product_id", "avg_lead_time_days"]
]

# daily demand stats per (product, hospital)
daily = demand.groupby(["product_id", "hospital_id", "date"])["qty_consumed"].sum().reset_index()
stats = daily.groupby(["product_id", "hospital_id"])["qty_consumed"].agg(
    avg_daily_demand="mean", std_daily_demand="std", days_observed="count"
).reset_index()
stats["std_daily_demand"] = stats["std_daily_demand"].fillna(0)

opt = stats.merge(lead_time, on="product_id", how="left")
opt = opt.merge(products, on="product_id", how="left")
opt = opt.merge(current_rop, on=["product_id", "hospital_id"], how="left")
opt["avg_lead_time_days"] = opt["avg_lead_time_days"].fillna(opt["avg_lead_time_days"].mean())

opt["safety_stock"] = Z * opt["std_daily_demand"] * np.sqrt(opt["avg_lead_time_days"])
opt["recommended_reorder_point"] = (
    opt["avg_daily_demand"] * opt["avg_lead_time_days"] + opt["safety_stock"]
).round(0)

annual_demand = opt["avg_daily_demand"] * 365
holding_cost_per_unit = opt["unit_cost"] * HOLDING_COST_PCT
opt["eoq"] = np.sqrt((2 * annual_demand * ORDER_COST) / holding_cost_per_unit.replace(0, np.nan))
opt["eoq"] = opt["eoq"].round(0)

opt["rop_gap"] = opt["recommended_reorder_point"] - opt["current_reorder_point"]
opt["rop_gap_pct"] = (opt["rop_gap"] / opt["current_reorder_point"].replace(0, np.nan)) * 100

def flag(row):
    if pd.isna(row["current_reorder_point"]):
        return "No current data"
    if row["rop_gap_pct"] > 25:
        return "Under-protected (raise ROP - stockout risk)"
    elif row["rop_gap_pct"] < -25:
        return "Over-protected (lower ROP - excess carrying cost)"
    return "Well-calibrated"

opt["calibration_flag"] = opt.apply(flag, axis=1)

out_cols = ["product_id", "product_name", "hospital_id", "avg_daily_demand", "std_daily_demand",
            "avg_lead_time_days", "safety_stock", "recommended_reorder_point",
            "current_reorder_point", "rop_gap", "rop_gap_pct", "eoq", "calibration_flag"]
opt_out = opt[out_cols].dropna(subset=["current_reorder_point"])
opt_out.to_csv(os.path.join(MODEL_DIR, "inventory_optimization.csv"), index=False)

print(f"Service level target: {SERVICE_LEVEL:.0%} (z = {Z:.2f})\n")
print("Calibration flag counts:")
print(opt_out["calibration_flag"].value_counts().to_string())

under = opt_out[opt_out.calibration_flag.str.startswith("Under")]
over = opt_out[opt_out.calibration_flag.str.startswith("Over")]
print(f"\n{len(under)} product/hospital combos are UNDER-protected "
      f"(current ROP too low vs. demand variability + lead time)")
print(f"{len(over)} product/hospital combos are OVER-protected "
      f"(tying up excess working capital)")

print("\nTop 10 most under-protected (highest stockout risk given current settings):")
print(under.sort_values("rop_gap_pct", ascending=False).head(10)[
    ["product_name", "hospital_id", "current_reorder_point", "recommended_reorder_point", "rop_gap_pct"]
].round(1).to_string(index=False))

# rough carrying-cost impact of over-protected items
over_calc = over.copy()
over_calc = over_calc.merge(products[["product_id", "unit_cost"]], on="product_id", how="left")
over_calc["excess_units"] = -over_calc["rop_gap"]
over_calc["annual_excess_carrying_cost"] = over_calc["excess_units"] * over_calc["unit_cost"] * HOLDING_COST_PCT
print(f"\nEstimated annual carrying cost tied up in over-protected reorder points: "
      f"${over_calc['annual_excess_carrying_cost'].sum():,.0f}")

conn.close()
