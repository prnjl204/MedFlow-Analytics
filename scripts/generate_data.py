"""
MedFlow Analytics — Synthetic Data Generator
==============================================
Generates realistic healthcare supply-chain data with intentional patterns:
  - seasonal demand spikes (PPE in flu season, etc.)
  - a handful of "problem suppliers" with worsening on-time performance
  - expiry-risk batches for perishable products
  - a bottlenecked region/supplier causing late deliveries (for the DMAIC case study)

Outputs CSVs to ../data/ and loads everything into a SQLite DB at ../data/medflow.db
"""

import numpy as np
import pandas as pd
import sqlite3
import os
from datetime import datetime, timedelta

RNG = np.random.default_rng(42)
OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
os.makedirs(OUT_DIR, exist_ok=True)

START_DATE = datetime(2023, 7, 1)
END_DATE = datetime(2025, 6, 30)   # 24 months of daily demand history
ALL_DATES = pd.date_range(START_DATE, END_DATE, freq="D")

REGIONS = ["Region_North", "Region_South", "Region_East", "Region_West"]

# ------------------------------------------------------------------
# 1. dim_products
# ------------------------------------------------------------------
CATEGORIES = {
    "PPE": {"perishable": False, "cost_range": (0.10, 3.5), "crit": "Critical"},
    "Pharma": {"perishable": True, "cost_range": (2, 150), "crit": "Critical"},
    "Surgical": {"perishable": True, "cost_range": (5, 400), "crit": "Critical"},
    "Diagnostic": {"perishable": True, "cost_range": (10, 250), "crit": "Standard"},
    "Durable_Medical_Equipment": {"perishable": False, "cost_range": (50, 2000), "crit": "Standard"},
}

PRODUCT_NAMES = {
    "PPE": ["Nitrile Gloves (Box)", "Surgical Masks (Box)", "N95 Respirators (Box)", "Isolation Gowns",
            "Face Shields", "Shoe Covers", "Bouffant Caps", "Hand Sanitizer 1L"],
    "Pharma": ["Saline IV Solution 1L", "Insulin Vials", "Epinephrine Auto-Injectors", "Lidocaine 2%",
               "Amoxicillin 500mg", "Morphine Sulfate Vials", "Heparin Vials", "Albuterol Inhalers"],
    "Surgical": ["Suture Kit - Absorbable", "Scalpel Blades #10", "Surgical Staplers", "Wound Dressing Kit",
                 "Sterile Gauze Pads", "Surgical Drapes", "Trocar Sets", "Electrocautery Pencils"],
    "Diagnostic": ["Rapid Flu Test Kits", "COVID Antigen Test Kits", "Blood Glucose Test Strips",
                   "Urinalysis Test Strips", "Pregnancy Test Kits", "Rapid Strep Test Kits"],
    "Durable_Medical_Equipment": ["Infusion Pump", "Patient Monitor", "Wheelchair - Standard",
                                  "Hospital Bed Frame", "Portable Ventilator", "Defibrillator (AED)"],
}

products = []
pid = 1
for cat, meta in CATEGORIES.items():
    for name in PRODUCT_NAMES[cat]:
        product_id = f"P{pid:04d}"
        unit_cost = round(RNG.uniform(*meta["cost_range"]), 2)
        is_perishable = 1 if meta["perishable"] else 0
        shelf_life = int(RNG.integers(60, 540)) if is_perishable else None
        # slightly randomize criticality so it's not purely category-determined
        crit = meta["crit"] if RNG.random() > 0.15 else RNG.choice(["Critical", "Standard", "Non-critical"])
        products.append([product_id, name, cat, unit_cost, shelf_life, is_perishable, crit])
        pid += 1

dim_products = pd.DataFrame(products, columns=[
    "product_id", "product_name", "category", "unit_cost",
    "shelf_life_days", "is_perishable", "criticality_tier"
])

# ------------------------------------------------------------------
# 2. dim_hospitals
# ------------------------------------------------------------------
FACILITY_TYPES = ["Hospital", "Clinic", "Surgical_Center", "Urgent_Care"]
hospitals = []
for i in range(1, 81):
    hospital_id = f"H{i:03d}"
    region = REGIONS[i % 4]
    ftype = RNG.choice(FACILITY_TYPES, p=[0.45, 0.25, 0.15, 0.15])
    beds = int(RNG.integers(0, 450)) if ftype == "Hospital" else 0
    volume = round(RNG.uniform(15000, 500000), 2)
    hospitals.append([hospital_id, f"{region.replace('Region_','')} {ftype} #{i}", region, beds, ftype, volume])

dim_hospitals = pd.DataFrame(hospitals, columns=[
    "hospital_id", "hospital_name", "region", "bed_count", "facility_type", "avg_monthly_volume_usd"
])

# ------------------------------------------------------------------
# 3. dim_suppliers  (seed 3 "problem suppliers" deliberately)
# ------------------------------------------------------------------
SUPPLIER_NAMES = [
    "Apex MedSupply Co", "Nationwide Surgical Distributors", "PrimeCare Pharma Logistics",
    "Guardian PPE Group", "Meridian Diagnostics Inc", "Summit Medical Equipment",
    "TrueLine Distribution", "Horizon Health Supply", "Cascade Surgical Partners",
    "Beacon Pharma Direct", "Ironclad Logistics Health", "Vertex Medical Distributors",
    "Coastal Supply Chain Co", "Reliant PPE Solutions", "Foundation Med Group"
]
suppliers = []
PROBLEM_SUPPLIERS = {"S003", "S009", "S013"}  # will get worse lead times / more quality issues
for i, name in enumerate(SUPPLIER_NAMES, start=1):
    supplier_id = f"S{i:03d}"
    cat = RNG.choice(list(CATEGORIES.keys()))
    contract_start = (START_DATE - timedelta(days=int(RNG.integers(30, 900)))).date().isoformat()
    base_lead = RNG.uniform(2, 10)
    if supplier_id in PROBLEM_SUPPLIERS:
        base_lead += RNG.uniform(4, 8)  # inherently slower
    region = RNG.choice(REGIONS)
    suppliers.append([supplier_id, name, cat, contract_start, round(base_lead, 1), region])

dim_suppliers = pd.DataFrame(suppliers, columns=[
    "supplier_id", "supplier_name", "category", "contract_start_date", "avg_lead_time_days", "region"
])

# ------------------------------------------------------------------
# 4. fact_demand_history (daily, per hospital x product subset)
#    To keep volume sane (~2-3M rows) each hospital carries a demand
#    signal for ~35 of the 50 products (its typical formulary).
# ------------------------------------------------------------------
demand_rows = []
day_of_year = np.array([d.timetuple().tm_yday for d in ALL_DATES])
# flu-season / winter seasonality multiplier peaks around day ~15 (mid Jan) and ~350 (mid Dec)
seasonality = 1 + 0.35 * np.cos(2 * np.pi * (day_of_year - 15) / 365.0)

product_ids = dim_products["product_id"].tolist()
hospital_ids = dim_hospitals["hospital_id"].tolist()

for h in hospital_ids:
    # each hospital regularly orders ~35 of 50 products
    formulary = RNG.choice(product_ids, size=35, replace=False)
    hosp_scale = RNG.uniform(0.5, 3.0)  # bigger hospitals consume more
    for p in formulary:
        cat = dim_products.loc[dim_products.product_id == p, "category"].values[0]
        base_demand = RNG.uniform(1, 25) * hosp_scale
        seasonal = seasonality if cat in ("PPE", "Pharma") else np.ones_like(seasonality)
        noise = RNG.normal(1, 0.25, size=len(ALL_DATES)).clip(0.1, None)
        qty = np.maximum(0, np.round(base_demand * seasonal * noise)).astype(int)
        # occasional demand spike events (e.g., local outbreak) on ~1% of days
        spike_days = RNG.choice(len(ALL_DATES), size=max(1, len(ALL_DATES)//300), replace=False)
        qty[spike_days] = (qty[spike_days] * RNG.uniform(2, 4)).astype(int)
        for d, q in zip(ALL_DATES, qty):
            if q > 0:
                demand_rows.append((d.date().isoformat(), h, p, int(q)))

fact_demand_history = pd.DataFrame(demand_rows, columns=["date", "hospital_id", "product_id", "qty_consumed"])

# ------------------------------------------------------------------
# 5. fact_orders + fact_shipments
#    Orders derived from periodic reorders; problem suppliers get
#    progressively worse on-time performance over the 24 months.
# ------------------------------------------------------------------
orders = []
shipments = []
order_counter = 1
shipment_counter = 1

# assign each product a primary supplier (weighted, not purely random)
product_supplier_map = {p: RNG.choice(dim_suppliers["supplier_id"].values) for p in product_ids}

order_dates = pd.date_range(START_DATE, END_DATE, freq="7D")  # weekly reorder cycles
for h in hospital_ids:
    hosp_formulary = RNG.choice(product_ids, size=20, replace=False)
    for p in hosp_formulary:
        supplier_id = product_supplier_map[p]
        base_lead = dim_suppliers.loc[dim_suppliers.supplier_id == supplier_id, "avg_lead_time_days"].values[0]
        for od in order_dates:
            if RNG.random() > 0.6:  # not every product reordered every week
                continue
            order_id = f"O{order_counter:07d}"
            order_counter += 1
            qty = int(RNG.integers(10, 500))
            promised = od + timedelta(days=float(base_lead))

            # time-worsening effect for problem suppliers
            months_elapsed = (od - START_DATE).days / 30.0
            degradation = 1.0
            if supplier_id in PROBLEM_SUPPLIERS:
                degradation = 1 + (months_elapsed / 24.0) * 1.8  # up to +180% lead time by month 24

            actual_lead = base_lead * degradation * RNG.uniform(0.8, 1.3)
            delivery = od + timedelta(days=float(actual_lead))
            delay_days = max(0, (delivery - promised).days)

            status = "Delivered"
            if RNG.random() < 0.02:
                status = "Cancelled"
            elif delay_days > 0:
                status = "Delayed"

            orders.append([order_id, h, p, supplier_id, od.date().isoformat(),
                           qty, promised.date().isoformat(), status])

            if status != "Cancelled":
                shipment_id = f"SH{shipment_counter:07d}"
                shipment_counter += 1
                damaged = 1 if RNG.random() < (0.015 if supplier_id not in PROBLEM_SUPPLIERS else 0.05) else 0
                carrier = RNG.choice(["FedEx Freight", "UPS Healthcare", "Regional Med Courier", "XPO Logistics"])
                shipments.append([shipment_id, order_id, od.date().isoformat(),
                                  delivery.date().isoformat(), carrier, delay_days, damaged])

fact_orders = pd.DataFrame(orders, columns=[
    "order_id", "hospital_id", "product_id", "supplier_id", "order_date",
    "qty_ordered", "promised_date", "order_status"
])
fact_shipments = pd.DataFrame(shipments, columns=[
    "shipment_id", "order_id", "ship_date", "delivery_date", "carrier", "delay_days", "damaged_flag"
])

# ------------------------------------------------------------------
# 6. fact_inventory (weekly snapshots per hospital x product formulary)
# ------------------------------------------------------------------
inv_rows = []
inv_counter = 1
snapshot_dates = pd.date_range(START_DATE, END_DATE, freq="14D")
for h in hospital_ids:
    formulary = RNG.choice(product_ids, size=20, replace=False)
    for p in formulary:
        prod = dim_products[dim_products.product_id == p].iloc[0]
        reorder_point = int(RNG.integers(20, 200))
        stock = reorder_point + int(RNG.integers(-15, 300))
        for sd in snapshot_dates:
            stock = max(0, stock + int(RNG.integers(-40, 60)))
            batch_id = f"B{inv_counter:07d}"
            expiry = None
            if prod.is_perishable:
                # some batches deliberately close to expiry to power the expiry-risk model
                days_to_expire = int(RNG.integers(-10, int(prod.shelf_life_days)))
                expiry = (sd + timedelta(days=days_to_expire)).date().isoformat()
            inv_rows.append([f"INV{inv_counter:07d}", p, h, sd.date().isoformat(), stock, reorder_point, batch_id, expiry])
            inv_counter += 1

fact_inventory = pd.DataFrame(inv_rows, columns=[
    "inventory_id", "product_id", "hospital_id", "snapshot_date",
    "quantity_on_hand", "reorder_point", "batch_id", "expiry_date"
])

# ------------------------------------------------------------------
# 7. fact_warehouse_ops
# ------------------------------------------------------------------
warehouses = ["WH_North", "WH_South", "WH_East", "WH_West"]
wh_rows = []
wh_counter = 1
for wh in warehouses:
    base_error = RNG.uniform(0.01, 0.03)
    for d in pd.date_range(START_DATE, END_DATE, freq="D"):
        orders_processed = int(RNG.integers(80, 400))
        pick_time = round(RNG.normal(6.5, 1.2), 2)
        error_rate = round(max(0, base_error + RNG.normal(0, 0.005)), 4)
        labor_hours = round(orders_processed * RNG.uniform(0.08, 0.15), 1)
        wh_rows.append([f"WOP{wh_counter:07d}", wh, d.date().isoformat(), orders_processed, pick_time, error_rate, labor_hours])
        wh_counter += 1

fact_warehouse_ops = pd.DataFrame(wh_rows, columns=[
    "record_id", "warehouse_id", "ops_date", "orders_processed", "avg_pick_time_min", "error_rate", "labor_hours"
])

# ------------------------------------------------------------------
# 8. fact_returns
# ------------------------------------------------------------------
return_reasons = ["Damaged", "Expired", "Wrong_Item", "Excess"]
sample_orders = fact_orders.sample(n=min(600, len(fact_orders)), random_state=1)
returns = []
for i, row in enumerate(sample_orders.itertuples(), start=1):
    reason = RNG.choice(return_reasons, p=[0.3, 0.25, 0.2, 0.25])
    qty = int(RNG.integers(1, max(2, row.qty_ordered // 4 + 1)))
    ret_date = (pd.to_datetime(row.order_date) + timedelta(days=int(RNG.integers(3, 45)))).date().isoformat()
    returns.append([f"R{i:06d}", row.order_id, reason, qty, ret_date])

fact_returns = pd.DataFrame(returns, columns=["return_id", "order_id", "reason_code", "qty", "return_date"])

# ------------------------------------------------------------------
# 9. fact_quality_issues (problem suppliers get more issues)
# ------------------------------------------------------------------
issue_types = ["Defect", "Recall", "Contamination", "Mislabel"]
severities = ["Low", "Medium", "High", "Critical"]
quality_rows = []
for i in range(1, 551):
    supplier_id = RNG.choice(
        dim_suppliers["supplier_id"].values,
        p=[0.12 if s in PROBLEM_SUPPLIERS else (1 - 0.12*len(PROBLEM_SUPPLIERS)) / (len(dim_suppliers)-len(PROBLEM_SUPPLIERS))
           for s in dim_suppliers["supplier_id"].values]
    )
    product_id = RNG.choice(product_ids)
    issue_date = (START_DATE + timedelta(days=int(RNG.integers(0, (END_DATE-START_DATE).days)))).date().isoformat()
    issue_type = RNG.choice(issue_types, p=[0.55, 0.05, 0.1, 0.3])
    severity = RNG.choice(severities, p=[0.4, 0.35, 0.18, 0.07])
    quality_rows.append([f"QI{i:05d}", supplier_id, product_id, issue_date, issue_type, severity])

fact_quality_issues = pd.DataFrame(quality_rows, columns=[
    "issue_id", "supplier_id", "product_id", "issue_date", "issue_type", "severity"
])

# ------------------------------------------------------------------
# WRITE OUT: CSVs + SQLite DB
# ------------------------------------------------------------------
tables = {
    "dim_products": dim_products,
    "dim_hospitals": dim_hospitals,
    "dim_suppliers": dim_suppliers,
    "fact_demand_history": fact_demand_history,
    "fact_orders": fact_orders,
    "fact_shipments": fact_shipments,
    "fact_inventory": fact_inventory,
    "fact_warehouse_ops": fact_warehouse_ops,
    "fact_returns": fact_returns,
    "fact_quality_issues": fact_quality_issues,
}

for name, df in tables.items():
    df.to_csv(os.path.join(OUT_DIR, f"{name}.csv"), index=False)

db_path = os.path.join(OUT_DIR, "medflow.db")
if os.path.exists(db_path):
    os.remove(db_path)
conn = sqlite3.connect(db_path)
with open(os.path.join(os.path.dirname(__file__), "..", "sql", "schema.sql")) as f:
    conn.executescript(f.read())
for name, df in tables.items():
    df.to_sql(name, conn, if_exists="append", index=False)
conn.commit()
conn.close()

print("Row counts:")
for name, df in tables.items():
    print(f"  {name:<22} {len(df):>10,} rows")
print(f"\nDatabase written to: {db_path}")
print(f"CSV files written to: {OUT_DIR}")
