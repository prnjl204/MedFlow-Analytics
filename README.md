# MedFlow Analytics
### AI-Powered Healthcare Supply Chain Intelligence Platform

A portfolio analytics project simulating a Data Analyst / Business Analyst
/ Process Improvement Consultant engagement at a regional healthcare
product distributor — built end-to-end: synthetic data generation, SQL
data modeling, predictive ML, supplier risk scoring, a BI dashboard, an
LLM-powered insights assistant, and a Lean Six Sigma case study.

---

## The problem

**MedFlow Distribution** (fictional) supplies medical products to 80
hospitals/clinics via 15 suppliers, and is losing an estimated **$2.3M
annually** to stockouts of critical supplies, expired inventory
write-offs, and unreliable supplier delivery — discovered reactively,
after the fact, through manual Excel reporting.

This project builds the system a lean ops team would actually use to
catch these problems early: predictive risk models, a supplier
accountability scorecard, and an AI assistant that surfaces what needs
attention before it becomes a crisis.

## What makes this different from a typical portfolio dashboard

Most portfolio supply-chain projects are a single Power BI dashboard over
a static CSV. This one is a full analytics pipeline:

- **Synthetic data generated with intentional, realistic patterns** — not
  random noise. A supplier's performance genuinely deteriorates over 24
  months in the data; that same deterioration is what the risk model
  catches and what the DMAIC case study investigates. The whole project
  is one connected story, traceable from raw data → model → dashboard →
  business action.
- **Two predictive models + one risk-scoring model + one rule-based risk
  model + one OR-based optimization model** — not just visualizations.
- **A working AI assistant** (real API-backed script) that answers
  natural-language questions grounded in the actual data, and explicitly
  declines to answer when the data doesn't support it.
- **An honest limitations section** (below) — this project states clearly
  where synthetic data makes results look better than real-world data
  would, rather than overselling model performance. That's a deliberate
  choice, not an omission.

## Key findings

| Finding | Number |
|---|---|
| Perishable inventory at risk of expiry write-off | **$18.3M** (319 batches) |
| Suppliers in Red risk tier | **3 of 15** |
| Worst supplier's on-time rate | **46.8% → 0%**, sustained for 18 months |
| Worst supplier's average delay growth | **1.6 → 32.5 days** over 24 months |
| Stockout early-warning model recall | **96%** (ROC-AUC 0.996) |
| Reorder points needing recalibration | **1,284** of 1,560 SKU/hospital combos |
| Estimated excess carrying cost from miscalibrated stock | **$1.81M/year** |

## Architecture

```
   ┌─────────────────┐      ┌──────────────┐      ┌───────────────────┐
   │ Synthetic Data   │ ───▶ │  SQLite DB    │ ───▶ │  Python ML Models  │
   │ Generator        │      │ (star schema) │      │  (Phases 2 & 3)    │
   │ (Faker-free,     │      │  10 tables    │      │  stockout,         │
   │  seeded patterns)│      └──────┬───────┘      │  forecast,          │
   └─────────────────┘             │               │  supplier risk,     │
                                     │               │  expiry risk,       │
                                     │               │  inventory optim.   │
                                     │               └─────────┬──────────┘
                                     │                         │
                                     ▼                         ▼
                          ┌────────────────────┐   ┌────────────────────────┐
                          │  Power BI Dashboard  │   │  AI Insights Assistant  │
                          │  (5 pages, DAX)      │   │  (Anthropic API,        │
                          │  + web dashboard      │   │   natural-language      │
                          │   option (Phase 4)    │   │   Q&A + narrative)      │
                          └────────────────────┘   └────────────────────────┘
                                     │
                                     ▼
                          ┌────────────────────┐
                          │  DMAIC / A3 Case     │
                          │  Study (Lean Six      │
                          │  Sigma root-cause     │
                          │  analysis on S013)    │
                          └────────────────────┘
```


## Tech stack

- **Data:** Python (pandas, numpy), SQLite, SQL
- **ML/Analytics:** scikit-learn (HistGradientBoosting — swap for
  XGBoost with internet access), engineered time-series features
  (swap for Prophet/statsmodels with internet access)
- **BI:** Power BI (DAX measures + build guide included) and/or a custom
  web dashboard (React/Tailwind — AI-agent prompt included)
- **AI:** Anthropic API for natural-language insights and Q&A
- **Process improvement:** DMAIC / A3 methodology

## Repository structure

```
medflow-analytics/
├── README.md                          # this file
├── sql/schema.sql                     # star schema DDL
├── scripts/generate_data.py           # synthetic data generator
├── data/
│   ├── DATA_README.md                 # data volume + seeded patterns
│   └── samples/                       # small CSVs safe to commit
│                                       # (full CSVs/db are .gitignored — regenerate via the script)
├── notebooks/
│   ├── 01_eda.py … 06_inventory_optimization.py
│   ├── PHASE2_FINDINGS.md             # EDA + forecasting + stockout model results
│   ├── PHASE3_FINDINGS.md             # supplier risk + expiry risk + inventory optimization results
│   └── eda_outputs/                   # charts
├── models/                            # trained models + scored outputs (CSVs, joblib)
├── dashboard/
│   ├── executive_overview_mockup.html # visual preview
│   ├── dax_measures.md                # full DAX library
│   ├── build_guide.md                 # page-by-page Power BI instructions
│   ├── data_model_relationships.md    # Power BI model setup
│   └── AI_AGENT_DASHBOARD_PROMPT.md   # prompt for building a modern web dashboard
├── ai_assistant/
│   ├── generate_insights.py           # Anthropic API integration
│   └── SAMPLE_OUTPUT.md               # example narrative + Q&A output
├── dmaic_case_study/
│   └── A3_report_S013.md              # Lean Six Sigma root-cause case study
└── docs/
    ├── architecture_diagram.svg
    ├── resume_bullets.md
    ├── linkedin_post.md
    └── interview_prep.md
```

## How to run this project

```bash
# 1. Generate the data
pip install pandas numpy
python scripts/generate_data.py

# 2. Run the analytics pipeline
python notebooks/01_eda.py
python notebooks/02_stockout_model.py
python notebooks/03_demand_forecast.py
python notebooks/04_supplier_risk_model.py
python notebooks/05_expiry_risk_model.py
python notebooks/06_inventory_optimization.py

# 3. AI Insights Assistant — free by default via Ollama (local LLM, no API key)
#    Install Ollama (https://ollama.com), then: ollama pull llama3.1
python ai_assistant/generate_insights.py --narrative
python ai_assistant/generate_insights.py --ask "which suppliers are most likely to cause a stockout next month?"
#    Optional paid/cloud alternatives:
#    python ai_assistant/generate_insights.py --provider anthropic --narrative   # needs ANTHROPIC_API_KEY + billing
#    python ai_assistant/generate_insights.py --provider gemini --narrative      # needs free GEMINI_API_KEY

# 4. Dashboard
# Link  - 
```

