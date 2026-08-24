"""
MedFlow Analytics — Phase 2c: Demand Forecasting Model
=========================================================
Forecasts weekly demand per product category using engineered lag +
seasonal (Fourier) features and HistGradientBoostingRegressor.

Note: this environment has no internet access, so Prophet/statsmodels
aren't installable here. The engineered-feature + gradient-boosting
approach below is a legitimate, widely-used alternative — in an
environment with internet access, swap this for `Prophet` or
`statsmodels.tsa.SARIMAX` with the same weekly series; the evaluation
methodology (holdout on the last 8 weeks, MAPE) stays the same either way.
"""

import sqlite3
import pandas as pd
import numpy as np
import joblib
import os
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_percentage_error, mean_absolute_error

BASE = os.path.dirname(__file__)
DB_PATH = os.path.join(BASE, "..", "data", "medflow.db")
MODEL_DIR = os.path.join(BASE, "..", "models")
os.makedirs(MODEL_DIR, exist_ok=True)

conn = sqlite3.connect(DB_PATH)

demand = pd.read_sql("""
    SELECT d.date, d.qty_consumed, p.category
    FROM fact_demand_history d
    JOIN dim_products p ON d.product_id = p.product_id
""", conn, parse_dates=["date"])
conn.close()

weekly = (demand.set_index("date")
          .groupby("category")
          .resample("W")["qty_consumed"].sum()
          .reset_index()
          .rename(columns={"qty_consumed": "weekly_qty"}))

# drop the trailing partial week (data ends mid-week, so the last "W" bucket
# is a truncated stub — including it would badly distort MAPE)
weekly = weekly[weekly["date"] <= demand["date"].max() - pd.Timedelta(days=6)]

def build_features(df):
    df = df.sort_values("date").reset_index(drop=True).copy()
    doy = df["date"].dt.dayofyear
    df["sin_annual"] = np.sin(2 * np.pi * doy / 365.25)
    df["cos_annual"] = np.cos(2 * np.pi * doy / 365.25)
    df["week_of_year"] = df["date"].dt.isocalendar().week.astype(int)
    for lag in [1, 2, 4, 8]:
        df[f"lag_{lag}"] = df["weekly_qty"].shift(lag)
    df["roll_mean_4"] = df["weekly_qty"].shift(1).rolling(4).mean()
    df["roll_std_4"] = df["weekly_qty"].shift(1).rolling(4).std()
    return df.dropna().reset_index(drop=True)

results = {}
HOLDOUT_WEEKS = 8
feature_cols = ["sin_annual", "cos_annual", "week_of_year",
                 "lag_1", "lag_2", "lag_4", "lag_8", "roll_mean_4", "roll_std_4"]

all_models = {}
for cat, grp in weekly.groupby("category"):
    fdf = build_features(grp)
    if len(fdf) < HOLDOUT_WEEKS + 15:
        continue
    train, test = fdf.iloc[:-HOLDOUT_WEEKS], fdf.iloc[-HOLDOUT_WEEKS:]
    model = HistGradientBoostingRegressor(max_iter=250, learning_rate=0.07,
                                          max_depth=4, random_state=42)
    model.fit(train[feature_cols], train["weekly_qty"])
    preds = model.predict(test[feature_cols])
    mape = mean_absolute_percentage_error(test["weekly_qty"], preds)
    mae = mean_absolute_error(test["weekly_qty"], preds)
    results[cat] = {"mape": mape, "mae": mae, "avg_weekly_demand": grp["weekly_qty"].mean()}
    all_models[cat] = model
    print(f"{cat:<28} MAPE: {mape:6.1%}   MAE: {mae:8.1f} units   "
          f"(avg weekly demand: {grp['weekly_qty'].mean():,.0f})")

joblib.dump(all_models, os.path.join(MODEL_DIR, "demand_forecast_models.joblib"))

results_df = pd.DataFrame(results).T
results_df.to_csv(os.path.join(MODEL_DIR, "demand_forecast_metrics.csv"))
print(f"\nModels + metrics saved to {MODEL_DIR}")
print(f"\nOverall avg MAPE across categories: {results_df['mape'].mean():.1%}")
