# ⚡ Energy ETL Pipeline & SQL Analytics

> Turning raw smart meter files into a **query-ready billing database**: 29,484 daily
> readings extracted, validated, enriched with tariffs and loaded into SQLite in seconds.

![Python](https://img.shields.io/badge/Python-3776AB?style=flat&logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-150458?style=flat&logo=pandas&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=flat&logo=sqlite&logoColor=white)

---

## 📌 Table of contents
- [What this project does](#-what-this-project-does)
- [Results at a glance](#-results-at-a-glance)
- [Architecture](#-architecture)
- [Pipeline stages](#-pipeline-stages)
- [Database schema](#-database-schema)
- [SQL analytics](#-sql-analytics)
- [Run it yourself](#-run-it-yourself)
- [Project structure](#-project-structure)
- [Limitations](#-limitations)

---

## 🎯 What this project does

A Meter Data Management System (MDMS) takes in meter readings, checks them and prepares
them for billing. This project builds a small version of that flow:

1. **Extracts** consumer, tariff and reading data from CSV files.
2. **Checks** data quality and writes a report.
3. **Transforms** readings: fills gaps, applies tariffs, calculates charges and flags anomalies.
4. **Loads** everything into an indexed SQLite database for SQL analysis.
5. **Reports** KPIs as a dashboard image and CSV summaries.

The scenario is modelled on AMI/MDMS systems under India's RDSS smart metering programme.
All data is synthetic.

---

## 📊 Results at a glance

| Metric | Value |
|---|--:|
| Period | Oct 2024 – Mar 2025 |
| Consumers in master data | 200 (162 with readings) |
| Daily readings processed | 29,484 |
| Readings present | 98.07% (568 missing, filled by interpolation) |
| Total energy | 1,189,080 kWh |
| Energy charges | ₹88.6 lakh |

| Consumer type | Consumers | Energy (kWh) | Energy charges (₹) |
|---|--:|--:|--:|
| Industrial | 24 | 811,492 | 60,86,189 |
| Commercial | 32 | 188,752 | 16,98,773 |
| Residential | 95 | 138,686 | 9,01,463 |
| Agricultural | 11 | 50,149 | 1,75,522 |

Industrial consumers are 15% of the connections but 69% of the energy charges.

![KPI dashboard](assets/kpi_dashboard.png)

---

## 🏗 Architecture

```mermaid
flowchart LR
    A[consumers.csv] --> D[Extract]
    B[tariffs.csv] --> D
    C[meter_readings.csv] --> D
    D --> E[Validate]
    E --> F[Transform<br/>fill gaps · apply tariff<br/>flag anomalies]
    E --> G[data_quality_report.json]
    F --> H[(SQLite<br/>data/mdms.db)]
    H --> I[analytics_queries.sql]
    I --> J[kpi_report.py<br/>dashboard + CSVs]
```

---

## 🔄 Pipeline stages

| Stage | What happens |
|---|---|
| **Generate** | Creates the three source CSVs. About 2% of readings are missing, as with real communication failures. |
| **Extract** | Reads the CSVs and logs row and column counts. |
| **Validate** | Counts missing, negative and duplicate readings and saves a JSON report. |
| **Transform** | Joins consumers and tariffs, interpolates gaps per consumer, and calculates energy charges and demand utilisation. Flags failed communication and readings more than 3 standard deviations above the consumer's mean. |
| **Load** | Writes five tables, adds indexes and logs row counts. |
| **Report** | `kpi_report.py` runs the KPI queries and saves a dashboard and three CSVs. |

Each run is logged to the console and to `outputs/etl_pipeline.log`.

---

## 🗄 Database schema

| Table | Rows | Contents |
|---|--:|---|
| `dim_consumers` | 200 | Type, tariff, zone, feeder, meter serial number, contracted demand, status |
| `dim_tariffs` | 4 | Unit rate, fixed charge, peak rate and peak hours |
| `fact_readings` | 29,484 | Daily readings as received |
| `fact_billing` | 29,484 | Cleaned readings with tariff, charges and anomaly flag |
| `fact_monthly_kpi` | 972 | Monthly totals, failed days and data availability per consumer |

Indexes cover consumer and date on `fact_readings`, and month on `fact_billing`.

| Tariff | Rate (₹/kWh) |
|---|--:|
| T1 Residential | 6.50 |
| T2 Commercial | 9.00 |
| T3 Industrial | 7.50 |
| T4 Agricultural | 3.50 |

---

## 🧮 SQL analytics

`sql/analytics_queries.sql` holds the monthly KPI query. Its main columns return:

| Month | Consumers | Energy (kWh) | Energy charges (₹) | Failed meter-days | Data availability |
|---|--:|--:|--:|--:|--:|
| 2024-10 | 162 | 203,641.80 | 15,17,903.61 | 108 | 97.85% |
| 2024-11 | 162 | 194,602.10 | 14,49,971.16 | 85 | 98.25% |
| 2024-12 | 162 | 203,752.05 | 15,18,363.45 | 101 | 97.99% |
| 2025-01 | 162 | 203,520.16 | 15,16,941.39 | 82 | 98.37% |
| 2025-02 | 162 | 183,211.50 | 13,65,656.79 | 97 | 97.86% |
| 2025-03 | 162 | 200,352.49 | 14,93,109.89 | 95 | 98.11% |

The database suits further queries too. For example, energy charges by zone:

```sql
SELECT zone, ROUND(SUM(billing_amount), 2) AS energy_charges_inr
FROM fact_billing
GROUP BY zone
ORDER BY energy_charges_inr DESC;
```

---

## 🚀 Run it yourself

```bash
git clone https://github.com/anshsingh0212/energy-etl-sql-analytics.git
cd energy-etl-sql-analytics
pip install -r requirements.txt

python src/etl_pipeline.py    # build the database
python src/kpi_report.py      # dashboard and CSVs in outputs/
```

To run the KPI query on its own:

```bash
python -c "import sqlite3, pandas as pd; print(pd.read_sql(open('sql/analytics_queries.sql', encoding='utf-8').read(), sqlite3.connect('data/mdms.db')).to_string())"
```

You can also open `data/mdms.db` in [DB Browser for SQLite](https://sqlitebrowser.org/).

---

## 📁 Project structure

```
energy-etl-sql-analytics/
├── src/
│   ├── etl_pipeline.py          # generate, extract, validate, transform, load
│   └── kpi_report.py            # KPI dashboard and CSV summaries
├── sql/analytics_queries.sql    # monthly KPI query
├── assets/                      # dashboard used in this README
├── requirements.txt
├── data/                        # CSVs and database, created on run (not committed)
└── outputs/                     # log, quality report and KPIs, created on run (not committed)
```

---

## 🚧 Limitations

- **Charges cover energy only.** Fixed charges and peak-hour rates are stored but not applied.
- **Filled gaps are billed as estimates.** Interpolated readings are charged like real ones;
  `communication_status` shows which they are.
- **The data is synthetic**, so the usage patterns are simpler than real consumers'.

---

## 👤 Author

**Ansh Singh** · Electrical Engineer, Smart Metering & Data Analytics
[LinkedIn](https://linkedin.com/in/anshsingh-data) · [Email](mailto:anshsingh2022@gmail.com)
