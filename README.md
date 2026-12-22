# ⚡ Energy ETL Pipeline & SQL Analytics (MDMS)

> **Production-style ETL pipeline + SQL analytics for smart meter data**
> Simulates an MDMS database with 200 consumers across 6 months, loaded into a star schema in SQLite and queried with SQL.

---

## 📋 Overview

This project demonstrates an end-to-end **Extract → Transform → Load** pipeline for smart electricity meter data, modelled on the AMI/MDMS systems used in India's RDSS smart metering programme.

A meter data management system (MDMS) collects readings from smart meters, checks their quality, fills gaps, works out billing and reports KPIs such as data availability. This pipeline does the same on simulated data:

1. **Generate** raw source files: a consumer master, a tariff table and daily meter readings
2. **Extract** them from CSV
3. **Validate** data quality and write a report
4. **Transform**: join consumer and tariff details, fill gaps, calculate billing and demand utilisation, flag anomalies
5. **Load** everything into a SQLite database with dimension, fact and monthly KPI tables, plus indexes
6. **Analyse** with SQL

Every step is logged with timestamps to the console and to a log file.

---

## 🔌 The data

`generate_raw_data()` in `src/etl_pipeline.py` writes three raw files to `data/raw/`:

| File | Contents |
|---|---|
| `consumers.csv` | 200 consumers with type (residential 55%, commercial 25%, industrial 12%, agricultural 8%), tariff code, zone, feeder, meter serial number, installation date, contracted demand and status (active, disconnected or inactive) |
| `tariffs.csv` | 4 tariffs (T1 to T4) with energy rate (₹/kWh), fixed monthly charge, time-of-day peak rate and peak hours |
| `meter_readings.csv` | Daily readings from 1 Oct 2024 to 31 Mar 2025 for every consumer that is not inactive: **29,484 rows**. Includes energy, import/export kWh, maximum demand, average power factor, communication status and reading source (AMI, AMR or manual). About 2% of readings are missing to simulate communication failures. |

The generator is seeded, so every run produces the same data.

---

## 🔄 Pipeline stages

### Extract
Reads the three raw CSVs and logs the row and column counts.

### Validate
Counts missing readings, negative energy, communication failures and duplicate consumer-day readings, works out a data integrity percentage, and saves the results to `outputs/data_quality_report.json`.

### Transform
- Joins each reading with its consumer's type, tariff, zone, feeder and contracted demand, and with the tariff rates
- Fills missing energy per consumer by linear interpolation, then forward and back fill at the edges
- Adds `billing_amount` (energy × rate), `month_year`, `day_of_week` and `is_weekend`
- Adds `demand_utilisation_pct` (maximum demand as a share of contracted demand, capped at 200%)
- Flags `is_anomaly` for readings more than 3 standard deviations above the consumer's mean, negative readings and failed communication

### Load
Writes to `data/mdms.db`:

| Table | Type | Contents |
|---|---|---|
| `dim_consumers` | Dimension | Consumer master |
| `dim_tariffs` | Dimension | Tariff table |
| `fact_readings` | Fact | Raw daily readings as received |
| `fact_billing` | Fact | Transformed readings with tariff, billing, utilisation and anomaly columns |
| `fact_monthly_kpi` | Aggregate | Per consumer per month: total and average energy, billing, anomaly days, days with data and data availability % |

It also creates indexes on consumer, reading date and billing month, then logs the row count of every table.

---

## 🧮 SQL analytics

`sql/analytics_queries.sql` holds the analytics queries. The current query is a **monthly KPI dashboard** over `fact_monthly_kpi`: consumers, average data availability, total energy, total billing (₹), average consumption per consumer and total anomaly days, per month.

---

## 🛠️ Tech stack

`Python` · `pandas` · `NumPy` · `SQLite` (`sqlite3`) · `SQL` · `logging`

---

## 🚀 Getting started

**Requirements:** Python 3 with `pip`. SQLite is built into Python, so no database server is needed.

```bash
# 1. Clone the repo
git clone https://github.com/anshsingh0212/energy-etl-sql-analytics.git
cd energy-etl-sql-analytics

# 2. Install dependencies (pandas 2.x, see note below)
pip install -r requirements.txt "pandas<3"

# 3. Create the output folder (the log file is opened before the script creates it)
mkdir -p outputs

# 4. Run the pipeline: generate → extract → validate → transform → load
python src/etl_pipeline.py

# 5. Run the SQL analytics (needs the sqlite3 command-line tool)
sqlite3 -header -column data/mdms.db < sql/analytics_queries.sql
```

Run everything from the repository root, because the scripts use relative paths.

> **pandas version:** the transform step uses `fillna(method="ffill")`, which pandas 3.0 removed. Install pandas 2.x as shown until that call is updated to `.ffill()`.

**Configuration:** no environment variables are needed. The database path is `DB_PATH` at the top of each script, and data volumes and date ranges are set in `generate_raw_data()`.

### 📊 Outputs

| File | Contents |
|---|---|
| `data/raw/*.csv` | Generated source files |
| `data/mdms.db` | SQLite MDMS database |
| `outputs/data_quality_report.json` | Data quality counts and integrity % |
| `outputs/etl_pipeline.log` | Timestamped log of every stage |

These files are not committed. They are created when you run the pipeline.

---

## 🏗️ Project structure

```
energy-etl-sql-analytics/
├── src/
│   ├── etl_pipeline.py        # data generation, extract, validate, transform, load
│   └── kpi_report.py          # KPI report generator (in progress)
├── sql/
│   └── analytics_queries.sql  # SQL analytics on the MDMS database
├── requirements.txt
└── README.md
```

---

## 🧭 Status and roadmap

**Working:** data generation, extract, validation, transform and load into SQLite, plus the monthly KPI query.

**In progress:**
- **KPI report** (`src/kpi_report.py`): so far it sets up the database connection and a query helper. The plan is a visual dashboard and CSV summaries for management reporting.
- **More SQL analytics** in `sql/analytics_queries.sql`.

**Known issues to fix:**
- Missing readings are marked `OK` instead of `FAILED`, because the generator checks `if energy`, and a missing value (NaN) counts as true in Python. As a result, communication failures are reported as 0 and data availability looks close to 100%.
- `data_integrity_pct` is saved as a whole number in the quality report, so 98.07% is written as 98.
- `fact_monthly_kpi.comm_failure_days` counts every anomaly, including high-consumption spikes, not only communication failures.
- The fixed monthly charge and time-of-day rate are loaded but not yet used in billing.
- No automated tests yet.

---

## 👤 Author

**Ansh Singh**
Electrical Engineer | Smart Metering & Data Analytics
