"""
kpi_report.py
Automated KPI report generator — reads from MDMS SQLite DB and
produces visual dashboard + CSV summaries for management reporting.

Mirrors the weekly Excel dashboard + KPI reporting done in production.
Author: Ansh Singh
"""

import pandas as pd
import sqlite3
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import seaborn as sns
import os

DB_PATH = "data/mdms.db"
os.makedirs("outputs", exist_ok=True)
sns.set_theme(style="whitegrid", palette="muted")

def run_query(query: str, conn) -> pd.DataFrame:
    return pd.read_sql(query, conn)


def build_kpis(conn) -> dict:
    with open("sql/analytics_queries.sql", encoding="utf-8") as f:
        monthly = run_query(f.read(), conn)

    by_type = run_query("""
        SELECT consumer_type,
               COUNT(DISTINCT consumer_id)    AS consumers,
               ROUND(SUM(energy_kwh), 2)      AS total_energy_kwh,
               ROUND(SUM(billing_amount), 2)  AS total_billing_inr
        FROM fact_billing
        GROUP BY consumer_type
        ORDER BY total_billing_inr DESC
    """, conn)

    by_zone = run_query("""
        SELECT zone,
               COUNT(DISTINCT consumer_id)           AS consumers,
               ROUND(SUM(total_energy_kwh), 2)       AS total_energy_kwh,
               ROUND(SUM(billing_amount), 2)         AS total_billing_inr,
               SUM(comm_failure_days)                AS total_comm_failure_days,
               ROUND(AVG(data_availability_pct), 2)  AS avg_data_availability_pct
        FROM fact_monthly_kpi
        GROUP BY zone
        ORDER BY zone
    """, conn)

    return {"monthly": monthly, "consumer_type": by_type, "zone": by_zone}


def plot_dashboard(kpis: dict):
    monthly, by_type, by_zone = kpis["monthly"], kpis["consumer_type"], kpis["zone"]
    color = "steelblue"

    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    fig.suptitle("Smart Meter KPI Dashboard", fontsize=15, fontweight="bold")

    ax = axes[0, 0]
    bars = ax.bar(monthly["month_year"], monthly["total_energy_kwh"] / 1000, color=color, width=0.6)
    ax.bar_label(bars, fmt="%.0f", padding=3)
    ax.set_title("Energy Consumed per Month (MWh)")

    ax = axes[0, 1]
    ax.plot(monthly["month_year"], monthly["avg_data_availability_pct"], color=color, lw=2, marker="o", markersize=8)
    ax.set_ylim(95, 100)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.set_title("Data Availability per Month (axis starts at 95%)")

    ax = axes[1, 0]
    bars = ax.barh(by_type["consumer_type"].str.title(), by_type["total_billing_inr"] / 1e5, color=color, height=0.6)
    ax.bar_label(bars, fmt="%.1f", padding=3)
    ax.invert_yaxis()
    ax.set_title("Energy Charges by Consumer Type (₹ lakh)")

    ax = axes[1, 1]
    bars = ax.bar(by_zone["zone"], by_zone["total_comm_failure_days"], color=color, width=0.5)
    ax.bar_label(bars, padding=3)
    ax.set_title("Communication Failures by Zone (meter-days)")

    for ax in (axes[0, 0], axes[0, 1], axes[1, 1]):
        ax.grid(axis="x", visible=False)
        ax.margins(y=0.12)
    axes[1, 0].grid(axis="y", visible=False)
    axes[1, 0].margins(x=0.12)
    sns.despine(fig)

    plt.tight_layout()
    plt.savefig("outputs/kpi_dashboard.png", dpi=130)
    plt.close()
    print("Saved: outputs/kpi_dashboard.png")


def main():
    conn = sqlite3.connect(DB_PATH)
    kpis = build_kpis(conn)
    conn.close()

    for name, df in kpis.items():
        path = f"outputs/kpi_{name}.csv"
        df.to_csv(path, index=False)
        print(f"Saved: {path}")
    plot_dashboard(kpis)


if __name__ == "__main__":
    main()
