"""Tests for src/etl_pipeline.py. Run from the repo root with:  pytest"""
import importlib.util
import json
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "etl_pipeline.py"


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory):
    """Import and run the pipeline in an empty folder, like a fresh clone."""
    workdir = tmp_path_factory.mktemp("fresh_clone")
    with pytest.MonkeyPatch.context() as mp:
        mp.chdir(workdir)
        spec = importlib.util.spec_from_file_location("etl_pipeline", SRC)
        etl = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(etl)          # used to crash: outputs/ missing
        transformed = etl.run_pipeline()
    return workdir, transformed


def test_runs_in_empty_folder(pipeline):
    workdir, _ = pipeline
    assert (workdir / "outputs" / "etl_pipeline.log").exists()
    assert (workdir / "data" / "mdms.db").exists()


def test_missing_readings_are_marked_failed(pipeline):
    workdir, _ = pipeline
    raw = pd.read_csv(workdir / "data" / "raw" / "meter_readings.csv")
    missing = raw["energy_kwh"].isna()
    assert missing.sum() > 0
    assert (raw.loc[missing, "communication_status"] == "FAILED").all()
    assert (raw.loc[~missing, "communication_status"] == "OK").all()
    assert raw.loc[missing, "max_demand_kva"].isna().all()


def test_quality_report_keeps_decimals(pipeline):
    workdir, _ = pipeline
    dq = json.loads((workdir / "outputs" / "data_quality_report.json").read_text())
    assert dq["comm_failures"] == dq["missing_energy"] > 0
    assert isinstance(dq["data_integrity_pct"], float)
    assert dq["data_integrity_pct"] < 100


def test_transform_fills_every_gap(pipeline):
    _, transformed = pipeline
    assert transformed["energy_kwh"].notna().all()


def test_monthly_kpi_counts_only_comm_failures(pipeline):
    workdir, transformed = pipeline
    with sqlite3.connect(workdir / "data" / "mdms.db") as conn:
        kpi = pd.read_sql("SELECT * FROM fact_monthly_kpi", conn)
    failed = (transformed["communication_status"] == "FAILED").sum()
    assert kpi["comm_failure_days"].sum() == failed
    assert kpi["anomaly_days"].sum() == transformed["is_anomaly"].sum()
    assert (kpi["data_availability_pct"] <= 100).all()


def test_estimated_flag_and_fixed_charges(pipeline):
    workdir, transformed = pipeline
    raw = pd.read_csv(workdir / "data" / "raw" / "meter_readings.csv")
    assert transformed["is_estimated"].sum() == raw["energy_kwh"].isna().sum()
    with sqlite3.connect(workdir / "data" / "mdms.db") as conn:
        kpi = pd.read_sql("SELECT * FROM fact_monthly_kpi", conn)
    assert kpi["estimated_days"].sum() == transformed["is_estimated"].sum()
    diff = (kpi["total_bill_inr"] - kpi["billing_amount"] - kpi["fixed_charge_inr"]).abs()
    assert (diff < 0.01).all()
    assert (kpi["fixed_charge_inr"] > 0).all()


def test_kpi_report_runs_every_query(pipeline):
    workdir, _ = pipeline
    root = Path(__file__).resolve().parents[1]
    (workdir / "sql").mkdir(exist_ok=True)
    (workdir / "sql" / "analytics_queries.sql").write_text(
        (root / "sql" / "analytics_queries.sql").read_text())
    with pytest.MonkeyPatch.context() as mp:
        mp.chdir(workdir)
        spec = importlib.util.spec_from_file_location("kpi_report", root / "src" / "kpi_report.py")
        kpi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kpi)
        queries = kpi.load_queries()
        kpi.main()
    assert len(queries) == 8
    for slug in queries:
        assert len(pd.read_csv(workdir / "outputs" / f"kpi_{slug}.csv")) > 0
    assert (workdir / "outputs" / "kpi_dashboard.png").stat().st_size > 10_000
    summary = pd.read_csv(workdir / "outputs" / "kpi_summary.csv").iloc[0]
    assert summary["data_availability_pct"] < 100
