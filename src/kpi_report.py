"""
kpi_report.py
Automated KPI report generator — reads from MDMS SQLite DB and
produces visual dashboard + CSV summaries for management reporting.

Mirrors the weekly Excel dashboard + KPI reporting done in production.
Run after etl_pipeline.py:  python src/kpi_report.py
Author: Ansh Singh
"""

import pandas as pd
import sqlite3
import matplotlib
matplotlib.use("Agg")                      # render to files, no display needed
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import matplotlib.ticker as mtick
import seaborn as sns
import os
import re

DB_PATH = "data/mdms.db"
SQL_PATH = "sql/analytics_queries.sql"
OUT_DIR = "outputs"
os.makedirs(OUT_DIR, exist_ok=True)
sns.set_theme(style="whitegrid", palette="muted")


def run_query(query: str, conn) -> pd.DataFrame:
    return pd.read_sql(query, conn)


# ══════════════════════════════════════════════════════════════════════════════
#  SQL FILE → NAMED QUERIES
# ══════════════════════════════════════════════════════════════════════════════

def load_queries(path: str = SQL_PATH) -> dict:
    """
    Split analytics_queries.sql into {slug: sql}. Each query is introduced by
    a header comment like '-- 2. DATA AVAILABILITY BY ZONE AND FEEDER'.
    """
    text = open(path, encoding="utf-8").read()
    queries = {}
    for block in text.split(";"):
        header = re.search(r"--\s*(\d+)\.\s*(.+)", block)
        if header and "SELECT" in block.upper():
            slug = f"{int(header.group(1)):02d}_" + re.sub(
                r"[^a-z0-9]+", "_", header.group(2).strip().lower()).strip("_")
            queries[slug] = block.strip()
    return queries


def export_query_results(conn) -> dict:
    """Run every query in the SQL file and save each result as a CSV."""
    results = {}
    for slug, sql in load_queries().items():
        df = run_query(sql, conn)
        df.to_csv(os.path.join(OUT_DIR, f"kpi_{slug}.csv"), index=False)
        results[slug] = df
        print(f"  {slug:<55} {len(df):>4} rows → outputs/kpi_{slug}.csv")
    return results


# ══════════════════════════════════════════════════════════════════════════════
#  DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════

def build_dashboard(conn, path: str = os.path.join(OUT_DIR, "kpi_dashboard.png")):
    monthly = run_query("""
        SELECT month_year,
               SUM(total_energy_kwh) / 1000.0                         AS energy_mwh,
               SUM(total_bill_inr) / 1e5                              AS billing_lakh,
               AVG(data_availability_pct)                             AS availability_pct,
               SUM(comm_failure_days)                                 AS comm_failures
        FROM fact_monthly_kpi GROUP BY month_year ORDER BY month_year""", conn)
    by_type = run_query("""
        SELECT consumer_type, SUM(total_bill_inr) / 1e5 AS billing_lakh
        FROM fact_monthly_kpi GROUP BY consumer_type ORDER BY billing_lakh DESC""", conn)
    feeder = run_query("""
        SELECT feeder_id,
               100.0 * SUM(communication_status = 'OK') / COUNT(*)    AS availability_pct
        FROM fact_billing GROUP BY feeder_id ORDER BY feeder_id""", conn)
    util = run_query("""
        SELECT consumer_type, demand_utilisation_pct
        FROM fact_billing WHERE demand_utilisation_pct IS NOT NULL""", conn)

    fig = plt.figure(figsize=(16, 10))
    fig.suptitle("MDMS KPI Dashboard — Smart Meter Operations", fontsize=16, fontweight="bold")
    gs = gridspec.GridSpec(2, 3, figure=fig, hspace=0.35, wspace=0.28)

    # 1. Monthly energy (bars) + billing (line)
    ax = fig.add_subplot(gs[0, 0:2])
    ax.bar(monthly["month_year"], monthly["energy_mwh"], color="steelblue", label="Energy (MWh)")
    ax.set_ylabel("Energy (MWh)")
    ax2 = ax.twinx()
    ax2.plot(monthly["month_year"], monthly["billing_lakh"], color="darkorange",
             marker="o", lw=2, label="Billing (₹ lakh)")
    ax2.set_ylabel("Billing (₹ lakh)")
    ax2.grid(False)
    ax.set_title("Monthly energy and billing")

    # 2. Billing share by consumer type
    ax = fig.add_subplot(gs[0, 2])
    ax.pie(by_type["billing_lakh"], labels=by_type["consumer_type"], autopct="%1.0f%%",
           startangle=90, wedgeprops={"edgecolor": "white"})
    ax.set_title("Billing share by consumer type")

    # 3. Data availability per month against a 98% target
    ax = fig.add_subplot(gs[1, 0])
    ax.plot(monthly["month_year"], monthly["availability_pct"], marker="o", lw=2, color="seagreen")
    ax.axhline(98, color="red", ls="--", lw=1, label="98% target")
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=1))
    ax.set_title("Data availability by month")
    ax.tick_params(axis="x", rotation=30)
    ax.legend(loc="lower right")

    # 4. Availability by feeder
    ax = fig.add_subplot(gs[1, 1])
    ax.bar(feeder["feeder_id"], feeder["availability_pct"], color="slateblue")
    ax.set_ylim(max(0, feeder["availability_pct"].min() - 2), 100)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=1))
    ax.set_title("Data availability by feeder")

    # 5. Demand utilisation distribution by consumer type
    ax = fig.add_subplot(gs[1, 2])
    sns.boxplot(data=util, x="consumer_type", y="demand_utilisation_pct",
                ax=ax, showfliers=False)
    ax.axhline(100, color="red", ls="--", lw=1)
    ax.set_title("Daily demand utilisation (% of contract)")
    ax.set_xlabel("")
    ax.set_ylabel("Utilisation %")
    ax.tick_params(axis="x", rotation=20)

    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    print(f"  Dashboard → {path}")
    return monthly


def write_summary(conn, path: str = os.path.join(OUT_DIR, "kpi_summary.csv")) -> pd.DataFrame:
    """One-row headline KPIs for the management summary."""
    summary = run_query("""
        SELECT
            (SELECT COUNT(*) FROM dim_consumers)                               AS consumers,
            (SELECT COUNT(*) FROM dim_consumers WHERE status = 'ACTIVE')       AS active_consumers,
            (SELECT COUNT(*) FROM fact_readings)                               AS readings,
            ROUND((SELECT SUM(total_energy_kwh) FROM fact_monthly_kpi) / 1000, 2)  AS energy_mwh,
            ROUND((SELECT SUM(total_bill_inr) FROM fact_monthly_kpi), 2)       AS total_billing_inr,
            ROUND((SELECT 100.0 * SUM(communication_status = 'OK') / COUNT(*)
                   FROM fact_readings), 2)                                     AS data_availability_pct,
            (SELECT SUM(is_estimated) FROM fact_billing)                       AS estimated_readings,
            (SELECT SUM(is_anomaly)   FROM fact_billing)                       AS anomalies""", conn)
    summary.to_csv(path, index=False)
    print(f"  Summary   → {path}")
    return summary


def main():
    if not os.path.exists(DB_PATH):
        raise SystemExit(f"{DB_PATH} not found. Run `python src/etl_pipeline.py` first.")
    print("=" * 60)
    print("  MDMS KPI Report")
    print("=" * 60)
    with sqlite3.connect(DB_PATH) as conn:
        export_query_results(conn)
        build_dashboard(conn)
        summary = write_summary(conn)
    print("\n" + summary.T.to_string(header=False))
    print("\n✓ KPI report complete.")


if __name__ == "__main__":
    main()
