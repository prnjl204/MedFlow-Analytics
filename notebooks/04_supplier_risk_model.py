"""
MedFlow Analytics — Phase 3a: Supplier Risk Scoring
======================================================
Composite 0-100 risk score per supplier combining:
  - on-time delivery rate (40%)
  - delay trend, last 6mo vs. prior period (25%) -- catches DETERIORATING
    suppliers, not just currently-bad ones
  - damage/quality issue rate (20%)
  - order cancellation rate (15%)

Higher score = LOWER risk (100 = perfect). Tiered into Green/Yellow/Red.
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

orders = pd.read_sql("""
    SELECT o.order_id, o.supplier_id, o.order_date, o.order_status,
           s.delay_days, s.damaged_flag
    FROM fact_orders o
    LEFT JOIN fact_shipments s ON o.order_id = s.order_id
""", conn, parse_dates=["order_date"])

quality = pd.read_sql("SELECT supplier_id, severity FROM fact_quality_issues", conn)
suppliers = pd.read_sql("SELECT * FROM dim_suppliers", conn)

cutoff = orders["order_date"].max() - pd.Timedelta(days=182)  # ~6 months
recent = orders[orders.order_date >= cutoff]
prior = orders[orders.order_date < cutoff]

def supplier_metrics(df):
    g = df.groupby("supplier_id")
    out = pd.DataFrame({
        "on_time_rate": g.apply(lambda x: (x["delay_days"].fillna(0) <= 0).mean()),
        "avg_delay": g["delay_days"].mean(),
        "damage_rate": g["damaged_flag"].mean(),
        "cancel_rate": g.apply(lambda x: (x["order_status"] == "Cancelled").mean()),
        "order_count": g.size(),
    })
    return out

recent_m = supplier_metrics(recent).add_suffix("_recent")
prior_m = supplier_metrics(prior).add_suffix("_prior")

quality_rate = (quality.groupby("supplier_id").size() / orders.groupby("supplier_id").size()).rename("quality_issue_rate")

risk = suppliers.set_index("supplier_id")[["supplier_name", "category", "region", "avg_lead_time_days"]].join(
    [recent_m, prior_m, quality_rate], how="left"
).fillna(0)

# delay trend: positive = worsening (recent delay higher than prior)
risk["delay_trend"] = risk["avg_delay_recent"] - risk["avg_delay_prior"]
# normalize trend into a 0-1 "trend risk" (worse trend = higher risk), capped
max_abs_trend = risk["delay_trend"].abs().max() or 1
risk["trend_risk_norm"] = (risk["delay_trend"] / max_abs_trend).clip(0, 1)

# normalize damage/quality rates to 0-1 using max observed (avoids assuming fixed scale)
risk["damage_risk_norm"] = (risk["damage_rate_recent"] / (risk["damage_rate_recent"].max() or 1))
risk["quality_risk_norm"] = (risk["quality_issue_rate"] / (risk["quality_issue_rate"].max() or 1))
risk["cancel_risk_norm"] = (risk["cancel_rate_recent"] / (risk["cancel_rate_recent"].max() or 1))
risk["ontime_risk_norm"] = 1 - risk["on_time_rate_recent"]

# composite risk (0 = no risk, 1 = max risk), then invert to a 0-100 SCORE where 100 = best
risk["composite_risk"] = (
    0.40 * risk["ontime_risk_norm"] +
    0.25 * risk["trend_risk_norm"] +
    0.20 * risk["quality_risk_norm"] +
    0.15 * risk["cancel_risk_norm"]
)
risk["risk_score"] = (100 * (1 - risk["composite_risk"])).round(1)

def tier(score):
    if score >= 75:
        return "Green"
    elif score >= 50:
        return "Yellow"
    return "Red"

risk["risk_tier"] = risk["risk_score"].apply(tier)

result = risk[[
    "supplier_name", "category", "region", "risk_score", "risk_tier",
    "on_time_rate_recent", "avg_delay_recent", "delay_trend",
    "damage_rate_recent", "quality_issue_rate", "cancel_rate_recent"
]].sort_values("risk_score")

result.to_csv(os.path.join(MODEL_DIR, "supplier_risk_scores.csv"))

print("Supplier Risk Scorecard (lowest score = highest risk):\n")
print(result.round(3).to_string())

print("\nRed-tier suppliers (immediate attention):")
print(result[result.risk_tier == "Red"][["supplier_name", "risk_score", "delay_trend"]].to_string())

conn.close()
