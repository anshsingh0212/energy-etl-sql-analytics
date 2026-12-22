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
