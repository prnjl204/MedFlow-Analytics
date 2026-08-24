-- ============================================================
-- MedFlow Analytics — Healthcare Supply Chain Database Schema
-- Star schema: dimension tables (dim_) + fact tables (fact_)
-- ============================================================

-- ------------------------------------------------------------
-- DIMENSION TABLES
-- ------------------------------------------------------------

CREATE TABLE dim_products (
    product_id          TEXT PRIMARY KEY,
    product_name        TEXT NOT NULL,
    category             TEXT NOT NULL,   -- PPE, Pharma, Surgical, Diagnostic, Durable_Medical_Equipment
    unit_cost            REAL NOT NULL,
    shelf_life_days      INTEGER,          -- NULL if not perishable
    is_perishable         INTEGER NOT NULL, -- 0/1
    criticality_tier     TEXT NOT NULL     -- Critical, Standard, Non-critical
);

CREATE TABLE dim_hospitals (
    hospital_id           TEXT PRIMARY KEY,
    hospital_name          TEXT NOT NULL,
    region                 TEXT NOT NULL,   -- Region_North, Region_South, Region_East, Region_West
    bed_count               INTEGER,
    facility_type           TEXT,            -- Hospital, Clinic, Surgical_Center, Urgent_Care
    avg_monthly_volume_usd REAL
);

CREATE TABLE dim_suppliers (
    supplier_id            TEXT PRIMARY KEY,
    supplier_name            TEXT NOT NULL,
    category                 TEXT,            -- product category they primarily supply
    contract_start_date       TEXT,
    avg_lead_time_days        REAL,
    region                    TEXT
);

-- ------------------------------------------------------------
-- FACT TABLES
-- ------------------------------------------------------------

CREATE TABLE fact_inventory (
    inventory_id      TEXT PRIMARY KEY,
    product_id        TEXT NOT NULL REFERENCES dim_products(product_id),
    hospital_id       TEXT NOT NULL REFERENCES dim_hospitals(hospital_id),
    snapshot_date     TEXT NOT NULL,
    quantity_on_hand  INTEGER NOT NULL,
    reorder_point     INTEGER NOT NULL,
    batch_id          TEXT,
    expiry_date       TEXT
);

CREATE TABLE fact_orders (
    order_id       TEXT PRIMARY KEY,
    hospital_id    TEXT NOT NULL REFERENCES dim_hospitals(hospital_id),
    product_id     TEXT NOT NULL REFERENCES dim_products(product_id),
    supplier_id    TEXT NOT NULL REFERENCES dim_suppliers(supplier_id),
    order_date     TEXT NOT NULL,
    qty_ordered    INTEGER NOT NULL,
    promised_date  TEXT NOT NULL,
    order_status   TEXT NOT NULL   -- Delivered, Delayed, Cancelled, In_Transit
);

CREATE TABLE fact_shipments (
    shipment_id    TEXT PRIMARY KEY,
    order_id       TEXT NOT NULL REFERENCES fact_orders(order_id),
    ship_date      TEXT NOT NULL,
    delivery_date  TEXT,
    carrier        TEXT,
    delay_days     INTEGER,
    damaged_flag   INTEGER NOT NULL  -- 0/1
);

CREATE TABLE fact_warehouse_ops (
    record_id        TEXT PRIMARY KEY,
    warehouse_id      TEXT NOT NULL,
    ops_date          TEXT NOT NULL,
    orders_processed  INTEGER,
    avg_pick_time_min REAL,
    error_rate        REAL,
    labor_hours       REAL
);

CREATE TABLE fact_returns (
    return_id     TEXT PRIMARY KEY,
    order_id      TEXT NOT NULL REFERENCES fact_orders(order_id),
    reason_code   TEXT NOT NULL,   -- Damaged, Expired, Wrong_Item, Excess
    qty           INTEGER NOT NULL,
    return_date   TEXT NOT NULL
);

CREATE TABLE fact_quality_issues (
    issue_id     TEXT PRIMARY KEY,
    supplier_id  TEXT NOT NULL REFERENCES dim_suppliers(supplier_id),
    product_id   TEXT NOT NULL REFERENCES dim_products(product_id),
    issue_date   TEXT NOT NULL,
    issue_type   TEXT NOT NULL,   -- Defect, Recall, Contamination, Mislabel
    severity     TEXT NOT NULL    -- Low, Medium, High, Critical
);

CREATE TABLE fact_demand_history (
    date          TEXT NOT NULL,
    hospital_id   TEXT NOT NULL REFERENCES dim_hospitals(hospital_id),
    product_id    TEXT NOT NULL REFERENCES dim_products(product_id),
    qty_consumed  INTEGER NOT NULL,
    PRIMARY KEY (date, hospital_id, product_id)
);

-- ------------------------------------------------------------
-- Helpful indexes for analytics queries
-- ------------------------------------------------------------
CREATE INDEX idx_demand_product ON fact_demand_history(product_id);
CREATE INDEX idx_demand_hospital ON fact_demand_history(hospital_id);
CREATE INDEX idx_orders_supplier ON fact_orders(supplier_id);
CREATE INDEX idx_inventory_product ON fact_inventory(product_id);
CREATE INDEX idx_shipments_order ON fact_shipments(order_id);
