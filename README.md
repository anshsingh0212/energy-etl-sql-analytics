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
6. **Analyse** with 8 SQL queries
7. **Report**: export every query to CSV and build a KPI dashboard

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
- Flags every missing reading as `is_estimated`, then fills it per consumer by linear interpolation, with forward and back fill at the edges
- Adds `billing_amount` (daily energy × rate), `month_year`, `day_of_week` and `is_weekend`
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
| `fact_monthly_kpi` | Aggregate | Per consumer per month: total and average energy, energy charge, fixed charge, total bill, estimated days, communication-failure days, anomaly days, days in the month and data availability % |

It also creates indexes on consumer, reading date and billing month, then logs the row count of every table.

---

## 🧮 SQL analytics

`sql/analytics_queries.sql` holds 8 queries, using CTEs, window functions (`RANK`, `LAG`), `HAVING` filters and a dimension join:

| # | Query | Answers |
|---|---|---|
| 1 | Monthly KPI dashboard | Consumers, data availability, energy, total billing (₹), consumption per consumer, communication-failure and estimated days, per month |
| 2 | Data availability by zone and feeder | Which part of the network loses the most readings |
| 3 | Revenue and consumption by consumer type | Each category's share of energy and billing, and its effective rate |
| 4 | Top 10 consumers by consumption | The biggest consumers, with their rank inside their type |
| 5 | Month-over-month growth by consumer type | Consumption trend per category |
| 6 | Demand utilisation | Consumers at 90% of their contracted demand or more |
| 7 | Repeated communication failures | Meters with 3 or more failed days, as field-visit candidates |
| 8 | Anomaly hotspots | Feeder-months with the highest anomaly rate |

## 📈 KPI report

`src/kpi_report.py` reads the database and:
- runs every query in `sql/analytics_queries.sql` and saves each result as `outputs/kpi_<query>.csv`
- builds `outputs/kpi_dashboard.png`: monthly energy and billing, billing share by consumer type, data availability by month against a 98% target, availability by feeder, and daily demand utilisation by consumer type
- writes the headline numbers to `outputs/kpi_summary.csv`

From a run of the current code:

| KPI | Value |
|---|---|
| Consumers (active) | 200 (134) |
| Daily readings | 29,484 |
| Energy | 1,189.4 MWh |
| Billing, energy plus fixed charges | ₹93.1 lakh |
| Data availability | 98.04% |
| Estimated readings | 579 |
| Anomalies flagged | 611 |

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

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the pipeline: generate → extract → validate → transform → load
python src/etl_pipeline.py

# 4. Run the SQL analytics and build the KPI report
python src/kpi_report.py
```

To run the queries by hand instead, use any SQLite client, for example `sqlite3 -header -column data/mdms.db < sql/analytics_queries.sql`.

Run everything from the repository root, because the scripts use relative paths.

### 🧪 Tests

```bash
pip install pytest
pytest
```

The tests run the whole pipeline and the KPI report in a temporary empty folder. They check that it starts on a fresh clone, that missing readings are marked as communication failures and flagged as estimated, that every gap is filled, that the monthly KPIs count failures and fixed charges correctly, and that all 8 queries return rows.

**Configuration:** no environment variables are needed. The database path is `DB_PATH` at the top of each script, and data volumes and date ranges are set in `generate_raw_data()`.

### 📊 Outputs

| File | Contents |
|---|---|
| `data/raw/*.csv` | Generated source files |
| `data/mdms.db` | SQLite MDMS database |
| `outputs/data_quality_report.json` | Data quality counts and integrity % |
| `outputs/etl_pipeline.log` | Timestamped log of every stage |
| `outputs/kpi_<query>.csv` | One CSV per SQL query |
| `outputs/kpi_dashboard.png` | KPI dashboard |
| `outputs/kpi_summary.csv` | Headline KPIs |

These files are not committed. They are created when you run the pipeline.

---

## 🏗️ Project structure

```
energy-etl-sql-analytics/
├── src/
│   ├── etl_pipeline.py        # data generation, extract, validate, transform, load
│   └── kpi_report.py          # runs the SQL, saves CSVs, builds the KPI dashboard
├── sql/
│   └── analytics_queries.sql  # SQL analytics on the MDMS database
├── tests/
│   └── test_etl_pipeline.py   # end-to-end pipeline and report tests (pytest)
├── requirements.txt
└── README.md
```

---

## 🧭 Status and next steps

**Working:** data generation, extract, validation, transform and load into SQLite, 8 SQL queries, the KPI report and dashboard, and automated tests.

**Limits of the simulated data:**
- Readings are daily totals, so the time-of-day peak rates in the tariff table can't be applied. That needs 15-minute or hourly interval data.
- Billing covers energy and fixed charges only, without taxes, subsidies or slab rates.

**Ideas for next steps:** load 15-minute block-load data to apply time-of-day billing, and move the database to PostgreSQL for a multi-user setup.

---

## 👤 Author

**Ansh Singh**
Electrical Engineer | Smart Metering & Data Analytics
