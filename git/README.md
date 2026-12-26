# Zippto Night Owl: Are Late-Night Orders Making or Losing Money?

End-to-end data analytics project evaluating Zippto's midnight-to-4 AM grocery delivery launch across 4 Indian cities (Bengaluru, Mumbai, Gurugram, Hyderabad) and its randomized free-delivery experiment over 16 weeks (3 August – 22 November 2026; Night Owl launched **28 September 2026 00:00 IST**).

## Pipeline

```text
Raw CSVs (data/, gitignored)
  -> Supabase (PostgreSQL) via scripts/load_to_supabase.py
  -> SQL Cleaning (sql/cleaning.sql) -> orders_clean, orders_delivered, orders_refunds, data_quality_summary
  -> SQL Analysis (sql/questions.sql) -> question_answers, results/answers.csv
  -> Deep-Dive Stats (scripts/run_deep_dive.py) -> results/*.csv
  -> Power BI Dashboard (3 pages: Overview, City Drill-Down, Experiment Readout)
  -> Executive Report & 1-Page CFO Memo (report.md)
```

## Headline Findings (Since Launch: Weeks 9–16)

| Metric | Night (00:00–04:00 IST) | Day (04:00–24:00 IST) |
|---|---:|---:|
| Delivered Orders | 29,343 (16.89%) | 144,383 (83.11%) |
| Average Order Value (GMV) | ₹475.08 | ₹575.30 |
| On-Time % | 80.31% | 66.58% |
| Refund Rate (% of GMV) | 2.72% | 1.81% |
| Variable Margin / Order *(before store cost)* | +₹48.71 | +₹97.17 |
| **Contribution Margin / Order** *(incl. ₹2,300/store/night)* | **−₹21.52** | **+₹97.17** |

- **Verdict:** **Fix, don't kill.** Night orders are variable-margin positive (+₹48.71/order). Fixed night store costs (₹20,60,800 across 896 store-nights) cause the −₹6,31,513.43 total night loss, and **83.81%** of that loss comes from **Hyderabad (−₹52.14/order)** and **Gurugram (−₹50.65/order)**.
- **Free-delivery experiment:** Produced a headline **+14.85%** lift in night orders per assigned user (0.7467 vs 0.6501, p < 0.0001), **but** the lift decayed from **+36.57% in Week 9 to −0.03% in Week 16** (pure novelty effect) while slashing variable margin per assigned user by **−30.96%** (₹27.82 vs ₹40.30). **Stop free delivery.**

> **Key assumption:** Contribution margin = `22% × (gmv − discount) + delivery_fee − rider_cost_by_hour − ₹7 packaging − ₹2,300/night-enabled store/night (incl. empty nights)`. **Refunds are not subtracted from margin.**

## Repository Structure

```text
.
├── .env.example                 # Template for Supabase credentials (never commit .env)
├── .gitignore                   # Ignores data/, .env, caches, *.zip
├── problem.md                   # Original project brief & evaluation rubric
├── questions.md                 # The 12 business questions & definitions
├── report.md                    # 1-page CFO memo, deep dive, and 12 Q&As with SQL
├── README.md                    # Project overview and reproduction guide
├── sql/
│   ├── cleaning.sql             # Data cleaning pipeline & audit summary table
│   └── questions.sql            # The 12 business questions & answer table
├── scripts/
│   ├── load_to_supabase.py      # Creates tables & chunk-loads CSVs via COPY
│   ├── run_sql.py               # Runs a SQL file against Supabase using .env
│   ├── run_questions.py         # Runs questions.sql & exports results/answers.csv
│   └── run_deep_dive.py         # Computes unit economics & experiment stats
└── results/
    ├── answers.csv              # Verified answers to the 12 business questions
    ├── data_quality.csv         # Before/after cleaning audit log
    ├── unit_economics_by_band.csv
    ├── unit_economics_night_by_city.csv
    ├── night_by_hour.csv
    ├── experiment_order_metrics.csv
    ├── experiment_stats.csv
    └── experiment_weekly.csv
```

## Links

- **Report & CFO Memo:** [report.md](report.md)
- **Live Power BI Dashboard:** `<add your published Power BI link here>`
- **Raw Dataset:** Excluded from Git via `.gitignore` (see [problem.md](problem.md) for the dataset link).

## Data Quality Summary

| Step | Issue / Milestone | Row Count |
|---|---|---:|
| Raw | Total rows loaded from `orders.csv` | 340,249 |
| Audit | UTC rows (`legacy_pos`, shifted +5h 30m to IST) | 102,224 |
| Audit | Non-standard city spellings fixed | 102,359 |
| Audit | Raw duplicate rows on `(order_id, status)` | 3,702 |
| Removed | Test orders (`is_test = TRUE`) | 917 |
| Removed | Non-test duplicates on `(order_id, status)` | 3,685 |
| Output | Clean rows (`DELIVERED` + `REFUNDED` + `CANCELLED`) | 335,647 |
| Output | **Delivered orders (`orders_delivered`)** | **316,981** |
| Output | Refund rows (`orders_refunds`, negative GMV, `-R` stripped) | 10,005 |
| Output | Cancelled rows | 8,661 |

## How to Reproduce Locally

1. Clone this repository and place the dataset CSVs (`orders.csv`, `stores.csv`, `riders.csv`, `customers.csv`, `experiment_assignment.csv`, `cost_rider_by_hour.csv`) in `data/`.
2. Copy `.env.example` to `.env` and fill in your Supabase PostgreSQL credentials. **Never commit `.env`.**
3. Install Python dependencies (`psycopg`, `python-dotenv`, `pandas`).
4. Run the pipeline:
   ```bash
   python scripts/load_to_supabase.py
   python scripts/run_sql.py sql/cleaning.sql
   python scripts/run_questions.py
   python scripts/run_deep_dive.py
   ```
5. Connect Power BI Desktop to the Supabase views (`orders_delivered`, `orders_refunds`, `night_store_calendar`) and dimension tables (`stores`, `experiment_assignment`, `cost_rider_by_hour`).

## Security Note

- Raw data (`data/`) and credentials (`.env`) are excluded from version control via `.gitignore`.
- All scripts load database credentials strictly from environment variables via `python-dotenv`.
