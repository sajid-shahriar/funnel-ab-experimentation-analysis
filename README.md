# Product Funnel & A/B Experimentation Analysis

End-to-end analytics and experimentation pipeline built on real Kaggle datasets (`data/raw/transaction-clickstream/` for Stage 1 funnel & drop-off segmentation, and `data/raw/ab-data/` for Stage 2 A/B statistical validation and release decisioning).

## Project Architecture

```text
funnel-ab-experimentation/
├── README.md
├── DECISION_MEMO.md
├── requirements.txt
├── .env.example
├── .gitignore
├── data/
│   ├── raw/
│   │   ├── transaction-clickstream/   # Stage 1: events.csv, sessions.csv, ...
│   │   └── ab-data/                   # Stage 2: ab_data.csv
│   └── processed/                     # Cleaned CSVs & SQLite DB (funnel_ab.db)
├── sql/
│   └── funnel_analysis.sql            # Cross-dialect SQL (PostgreSQL & SQLite)
├── src/
│   ├── __init__.py
│   ├── config.py                      # Env config + PostgreSQL/SQLite DB engine
│   ├── data_prep.py                   # Real Kaggle ingestion, hygiene & DB loading
│   ├── funnel.py                      # SQL execution & worst bottleneck flagging
│   ├── experiment_stats.py            # SRM, Z-test, Chi-square, Wilson/Newcombe CIs, Power
│   ├── decision.py                    # SHIP / DO_NOT_SHIP / HOLD_INVESTIGATE_SRM + Memo
│   └── run_pipeline.py                # CLI entrypoint
└── tests/
    ├── test_funnel.py
    ├── test_experiment_stats.py
    └── test_decision.py
```

## Setup (Conda `data_analysis`)

1. Activate your existing `data_analysis` conda environment:
   ```bash
   conda activate data_analysis
   ```
2. Optional: Copy `.env.example` to `.env` if you want to connect to PostgreSQL instead of the default local SQLite database:
   ```bash
   cp .env.example .env
   ```

## Datasets Expected in `data/raw/`

1. **Stage 1 (`data/raw/transaction-clickstream/`):**
   - `events.csv` (`event_id`, `session_id`, `timestamp`, `event_type`)
   - `sessions.csv` (`session_id`, `customer_id`, `start_time`, `device`, `source`, `country`)
   - Joined on `session_id` to analyze the session-level funnel (`page_view -> add_to_cart -> checkout -> purchase`) across `device_type` (`mobile`, `desktop`, `tablet`) and `traffic_channel` (`organic`, `direct`, `paid`, `social`, `email`, `referral`).
2. **Stage 2 (`data/raw/ab-data/ab_data.csv`):**
   - `user_id`, `timestamp`, `group`, `landing_page`, `converted`
   - Cleaned by removing misaligned `group`/`landing_page` rows and deduplicating `user_id`.

To swap in updated Kaggle CSVs with the same schema, replace the files under `data/raw/transaction-clickstream/` or `data/raw/ab-data/` and re-run the pipeline.

## Running Tests & Pipeline

Run the automated test suite:
```bash
python -m unittest discover -s tests -v
```

Run the full end-to-end pipeline:
```bash
python -m src.run_pipeline
```

This writes cleaned datasets to `data/processed/`, populates the SQLite/PostgreSQL database, prints summary tables to stdout, and generates `DECISION_MEMO.md`.

### Sample Terminal Output

```text
=== STAGE 1 & 2 DATA HYGIENE SUMMARY ===
+--------------------+----------+------------+-------------------------------------+
| Dataset            | Raw Rows | Clean Rows | Details                             |
+--------------------+----------+------------+-------------------------------------+
| Clickstream Events | 760,958  | 760,958    | 120,000 sessions / 19,945 customers |
| A/B Assignments    | 294,478  | 290,584    | removed 3,893 misaligned, 1 dupes   |
+--------------------+----------+------------+-------------------------------------+

=== STAGE 1: OVERALL SESSION FUNNEL ===
+-------------+----------+-----------+----------+--------------+
| Step        | Sessions | Step Conv | Drop-off | Overall Conv |
+-------------+----------+-----------+----------+--------------+
| page_view   | 120,000  | 100.00%   | 0.00%    | 100.00%      |
| add_to_cart | 81,518   | 67.93%    | 32.07%   | 67.93%       |
| checkout    | 44,909   | 55.09%    | 44.91%   | 37.42%       |
| purchase    | 33,580   | 74.77%    | 25.23%   | 27.98%       |
+-------------+----------+-----------+----------+--------------+

=== STAGE 2: A/B EXPERIMENT VALIDATION & DECISION ===
+---------------------------------+---------------------------------------------------+
| Metric                          | Value                                             |
+---------------------------------+---------------------------------------------------+
| Control (old_page)              | 17,489 / 145,274 (12.04%)                         |
| Treatment (new_page)            | 17,264 / 145,310 (11.88%)                         |
| Absolute / Relative Lift        | -0.16% / -1.31%                                   |
| 95% Diff CI (Newcombe)          | [-0.39%, +0.08%]                                  |
| SRM Check (alpha=0.01)          | p=0.9468 (SRM Detected: False)                    |
| Z-Test / Chi-Square             | z=-1.3109 (p=0.1899) | chi2=1.7185 (p=0.1899)     |
| Achieved Power (NormalIndPower) | 25.87% (h=0.0049)                                 |
| Final Decision                  | DO_NOT_SHIP                                       |
+---------------------------------+---------------------------------------------------+
```
