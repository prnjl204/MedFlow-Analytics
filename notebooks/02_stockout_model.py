"""
MedFlow Analytics — Phase 2b: Stockout Prediction Model
==========================================================
Predicts whether a given product/hospital combination will fall at-or-below
its reorder point by the NEXT inventory snapshot (~14 days out) — i.e. an
early warning for stockout risk.

Model: HistGradientBoostingClassifier (scikit-learn's XGBoost-equivalent —
swap in `xgboost.XGBClassifier` with the same feature matrix if you have it
installed locally; API is nearly identical).
"""

import sqlite3
import pandas as pd
import numpy as np
import joblib
import os
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import (roc_auc_score, precision_score, recall_score,
                              f1_score, classification_report)
from sklearn.inspection import permutation_importance

BASE = os.path.dirname(__file__)
DB_PATH = os.path.join(BASE, "..", "data", "medflow.db")
MODEL_DIR = os.path.join(BASE, "..", "models")
os.makedirs(MODEL_DIR, exist_ok=True)

conn = sqlite3.connect(DB_PATH)

# ------------------------------------------------------------------
# 1. Build the inventory snapshot sequence with forward-looking label
# ------------------------------------------------------------------
inv = pd.read_sql("""
    SELECT product_id, hospital_id, snapshot_date, quantity_on_hand, reorder_point
    FROM fact_inventory
    ORDER BY product_id, hospital_id, snapshot_date
""", conn, parse_dates=["snapshot_date"])

inv["below_reorder"] = (inv["quantity_on_hand"] <= inv["reorder_point"]).astype(int)

# next snapshot per (product, hospital) group -> this is our prediction target
inv["next_below_reorder"] = (inv.groupby(["product_id", "hospital_id"])["below_reorder"]
                              .shift(-1))
inv = inv.dropna(subset=["next_below_reorder"])
inv["next_below_reorder"] = inv["next_below_reorder"].astype(int)

# ------------------------------------------------------------------
# 2. Feature engineering
# ------------------------------------------------------------------
products = pd.read_sql("SELECT * FROM dim_products", conn)
suppliers_delay = pd.read_sql("""
    SELECT o.product_id, AVG(s.delay_days) AS avg_delay, AVG(s.damaged_flag) AS damage_rate
    FROM fact_orders o JOIN fact_shipments s ON o.order_id = s.order_id
    GROUP BY o.product_id
""", conn)

demand = pd.read_sql("""
    SELECT date, product_id, hospital_id, qty_consumed FROM fact_demand_history
""", conn, parse_dates=["date"])

inv = inv.merge(products[["product_id", "category", "criticality_tier", "is_perishable", "unit_cost"]],
                 on="product_id", how="left")
inv = inv.merge(suppliers_delay, on="product_id", how="left")
inv[["avg_delay", "damage_rate"]] = inv[["avg_delay", "damage_rate"]].fillna(0)

# recent demand velocity: 14-day rolling sum per product/hospital, computed via
# a vectorized rolling-window + merge_asof join (fast enough for ~2M demand rows)
demand_daily = (demand.groupby(["product_id", "hospital_id", "date"])["qty_consumed"]
                 .sum().reset_index())
demand_daily = demand_daily.sort_values("date")
demand_daily["roll14"] = (demand_daily.groupby(["product_id", "hospital_id"])["qty_consumed"]
                           .transform(lambda s: s.rolling(14, min_periods=1).sum()))

inv = inv.sort_values("snapshot_date")
inv = pd.merge_asof(
    inv.sort_values("snapshot_date"),
    demand_daily[["product_id", "hospital_id", "date", "roll14"]].sort_values("date"),
    left_on="snapshot_date", right_on="date",
    by=["product_id", "hospital_id"],
    direction="backward"
)
inv["roll14"] = inv["roll14"].fillna(0)
inv["stock_to_reorder_ratio"] = inv["quantity_on_hand"] / inv["reorder_point"].replace(0, 1)
inv["days_of_supply"] = inv["quantity_on_hand"] / (inv["roll14"] / 14).replace(0, np.nan)
inv["days_of_supply"] = inv["days_of_supply"].fillna(999).clip(upper=999)

cat_cols = ["category", "criticality_tier"]
inv_encoded = pd.get_dummies(inv, columns=cat_cols, drop_first=True)

feature_cols = [c for c in inv_encoded.columns if c.startswith(("category_", "criticality_tier_"))] + [
    "quantity_on_hand", "reorder_point", "stock_to_reorder_ratio", "days_of_supply",
    "roll14", "avg_delay", "damage_rate", "is_perishable", "unit_cost"
]

X = inv_encoded[feature_cols]
y = inv_encoded["next_below_reorder"]

print(f"Dataset size: {len(X):,} rows | Positive rate (will hit reorder point): {y.mean():.2%}")

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)

model = HistGradientBoostingClassifier(
    max_iter=300, learning_rate=0.08, max_depth=6,
    class_weight="balanced", random_state=42
)
model.fit(X_train, y_train)

y_pred = model.predict(X_test)
y_proba = model.predict_proba(X_test)[:, 1]

print("\n--- Model Evaluation (holdout test set) ---")
print(f"ROC-AUC:   {roc_auc_score(y_test, y_proba):.3f}")
print(f"Precision: {precision_score(y_test, y_pred):.3f}")
print(f"Recall:    {recall_score(y_test, y_pred):.3f}")
print(f"F1:        {f1_score(y_test, y_pred):.3f}")
print("\n" + classification_report(y_test, y_pred, target_names=["No stockout risk", "Stockout risk"]))

# Feature importance via permutation (works for any sklearn estimator, unlike .feature_importances_ on HGB)
print("Computing permutation feature importance (this samples the test set)...")
imp = permutation_importance(model, X_test, y_test, n_repeats=5, random_state=42,
                              n_jobs=-1, scoring="roc_auc")
importance_df = pd.DataFrame({
    "feature": feature_cols,
    "importance": imp.importances_mean
}).sort_values("importance", ascending=False)
print("\nTop features driving stockout risk predictions:")
print(importance_df.head(10).to_string(index=False))

joblib.dump(model, os.path.join(MODEL_DIR, "stockout_model.joblib"))
importance_df.to_csv(os.path.join(MODEL_DIR, "stockout_feature_importance.csv"), index=False)

with open(os.path.join(MODEL_DIR, "stockout_model_metrics.txt"), "w") as f:
    f.write(f"Dataset size: {len(X):,} rows | Positive rate: {y.mean():.2%}\n")
    f.write(f"ROC-AUC: {roc_auc_score(y_test, y_proba):.3f}\n")
    f.write(f"Precision: {precision_score(y_test, y_pred):.3f}\n")
    f.write(f"Recall: {recall_score(y_test, y_pred):.3f}\n")
    f.write(f"F1: {f1_score(y_test, y_pred):.3f}\n\n")
    f.write("Top features:\n")
    f.write(importance_df.head(10).to_string(index=False))

print(f"\nModel + metrics saved to {MODEL_DIR}")
conn.close()
