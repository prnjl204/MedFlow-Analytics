"""
MedFlow Analytics — Phase 2a: Exploratory Data Analysis
==========================================================
Connects to data/medflow.db, produces summary stats + charts into
notebooks/eda_outputs/, and prints a findings summary used to write
EDA_FINDINGS.md.
"""

import sqlite3
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import os

BASE = os.path.dirname(__file__)
DB_PATH = os.path.join(BASE, "..", "data", "medflow.db")
OUT = os.path.join(BASE, "eda_outputs")
os.makedirs(OUT, exist_ok=True)

conn = sqlite3.connect(DB_PATH)

# ------------------------------------------------------------------
# 1. Demand seasonality by category
# ------------------------------------------------------------------
demand = pd.read_sql("""
    SELECT d.date, d.qty_consumed, p.category
    FROM fact_demand_history d
    JOIN dim_products p ON d.product_id = p.product_id
""", conn, parse_dates=["date"])

weekly = (demand.set_index("date")
          .groupby("category")
          .resample("W")["qty_consumed"].sum()
          .reset_index())

fig, ax = plt.subplots(figsize=(11, 5))
for cat, grp in weekly.groupby("category"):
    ax.plot(grp["date"], grp["qty_consumed"], label=cat)
ax.set_title("Weekly Demand by Product Category")
ax.set_ylabel("Units Consumed")
ax.legend(fontsize=8)
fig.tight_layout()
fig.savefig(os.path.join(OUT, "demand_seasonality.png"), dpi=110)
plt.close(fig)

# ------------------------------------------------------------------
# 2. Supplier delay trend (problem suppliers vs. rest)
# ------------------------------------------------------------------
delays = pd.read_sql("""
    SELECT o.supplier_id, o.order_date, s.delay_days
    FROM fact_orders o
    JOIN fact_shipments s ON o.order_id = s.order_id
""", conn, parse_dates=["order_date"])
delays["month"] = delays["order_date"].dt.to_period("M").dt.to_timestamp()
monthly_delay = delays.groupby(["supplier_id", "month"])["delay_days"].mean().reset_index()

worst_suppliers = (delays.groupby("supplier_id")["delay_days"].mean()
                    .sort_values(ascending=False).head(4).index.tolist())

fig, ax = plt.subplots(figsize=(11, 5))
for sup in worst_suppliers:
    grp = monthly_delay[monthly_delay.supplier_id == sup]
    ax.plot(grp["month"], grp["delay_days"], marker="o", markersize=3, label=sup)
overall = monthly_delay.groupby("month")["delay_days"].mean()
ax.plot(overall.index, overall.values, "k--", label="All suppliers (avg)", linewidth=1)
ax.set_title("Average Delivery Delay by Supplier Over Time")
ax.set_ylabel("Avg Delay (days)")
ax.legend(fontsize=8)
fig.tight_layout()
fig.savefig(os.path.join(OUT, "supplier_delay_trend.png"), dpi=110)
plt.close(fig)

# ------------------------------------------------------------------
# 3. Expiry risk exposure ($ value of stock expiring in next 60 days
#    as of the latest snapshot date)
# ------------------------------------------------------------------
inv = pd.read_sql("""
    SELECT i.product_id, i.hospital_id, i.snapshot_date, i.quantity_on_hand,
           i.expiry_date, p.unit_cost, p.is_perishable, p.category
    FROM fact_inventory i
    JOIN dim_products p ON i.product_id = p.product_id
    WHERE p.is_perishable = 1
""", conn, parse_dates=["snapshot_date", "expiry_date"])

latest_snap = inv["snapshot_date"].max()
latest_inv = inv[inv.snapshot_date == latest_snap].copy()
latest_inv["days_to_expiry"] = (latest_inv["expiry_date"] - latest_snap).dt.days
latest_inv["value_at_risk"] = latest_inv["quantity_on_hand"] * latest_inv["unit_cost"]

at_risk_60 = latest_inv[latest_inv["days_to_expiry"].between(0, 60)]
already_expired = latest_inv[latest_inv["days_to_expiry"] < 0]

expiry_by_cat = at_risk_60.groupby("category")["value_at_risk"].sum().sort_values(ascending=False)

fig, ax = plt.subplots(figsize=(8, 5))
expiry_by_cat.plot(kind="bar", ax=ax, color="#c0392b")
ax.set_title(f"$ Inventory Value Expiring Within 60 Days (as of {latest_snap.date()})")
ax.set_ylabel("Value at Risk ($)")
fig.tight_layout()
fig.savefig(os.path.join(OUT, "expiry_risk_by_category.png"), dpi=110)
plt.close(fig)

# ------------------------------------------------------------------
# 4. Stockout frequency (snapshots where stock <= reorder point)
# ------------------------------------------------------------------
full_inv = pd.read_sql("""
    SELECT snapshot_date, quantity_on_hand, reorder_point, product_id
    FROM fact_inventory
""", conn, parse_dates=["snapshot_date"])
full_inv["below_reorder"] = full_inv["quantity_on_hand"] <= full_inv["reorder_point"]
stockout_rate = full_inv["below_reorder"].mean()

# ------------------------------------------------------------------
# 5. Quality issues by supplier
# ------------------------------------------------------------------
quality = pd.read_sql("SELECT supplier_id, severity FROM fact_quality_issues", conn)
quality_counts = quality.groupby("supplier_id").size().sort_values(ascending=False).head(6)

# ------------------------------------------------------------------
# Print findings summary (captured into EDA_FINDINGS.md by hand/script)
# ------------------------------------------------------------------
print("=" * 60)
print("EDA FINDINGS SUMMARY")
print("=" * 60)
print(f"Total demand records: {len(demand):,}")
print(f"Date range: {demand.date.min().date()} to {demand.date.max().date()}")
print()
print("Top 4 suppliers by avg delay (days):")
print(delays.groupby("supplier_id")["delay_days"].mean().sort_values(ascending=False).head(4).round(2))
print()
print(f"Snapshots at/below reorder point: {stockout_rate:.1%} of all inventory snapshots")
print()
print(f"$ value of perishable stock expiring within 60 days (as of {latest_snap.date()}): "
      f"${at_risk_60['value_at_risk'].sum():,.0f}")
print(f"$ value of stock already past expiry: ${already_expired['value_at_risk'].sum():,.0f}")
print()
print("Expiry risk value by category:")
print(expiry_by_cat.round(0))
print()
print("Quality issue count, top suppliers:")
print(quality_counts)
print()
print(f"Charts written to: {OUT}")

conn.close()
