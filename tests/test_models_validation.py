"""Automated tests for PHASE 8-9 Modeling, Conformal Calibration, Risk Tiers & Similarity."""

import json
import duckdb
import pandas as pd

from src.config import PROCESSED_DIR, SQL_DIR
from src.models.similarity import find_similar_complexes

DB_PATH = PROCESSED_DIR / "urbanlens.duckdb"


def test_model_artifacts_and_ladder_improvement():
    report = json.loads((PROCESSED_DIR / "model_validation_report.json").read_text(encoding="utf-8"))
    bench = pd.read_csv(PROCESSED_DIR / "model_benchmark.csv")
    assert len(bench) == 5

    l0 = bench.loc[bench["model"] == "L0_Naive_Baseline"].iloc[0]
    l1 = bench.loc[bench["model"] == "L1_Hedonic_Ridge"].iloc[0]
    l2a = bench.loc[bench["model"] == "L2a_LightGBM"].iloc[0]

    # Principle 6 & 7: Statistical beats Naive, ML beats Statistical on unseen 2026 Test!
    assert l1["mdape_pct"] < l0["mdape_pct"], "Statistical Hedonic model must beat Naive Baseline"
    assert l2a["mdape_pct"] < l1["mdape_pct"], "LightGBM must beat Linear Statistical model to justify ML"
    assert l2a["r2_log"] > l1["r2_log"] > l0["r2_log"]


def test_conformal_calibration_and_monotonic_risk_tiers():
    report = json.loads((PROCESSED_DIR / "model_validation_report.json").read_text(encoding="utf-8"))
    cal = report["conformal_calibration_2026"]
    # Calibrated 80% PI must be within +/- 8%p of nominal 0.80 on unseen 2026 Test
    assert 0.72 <= cal["calibrated_cqr_coverage_all"] <= 0.88, f"Uncalibrated PI coverage: {cal}"

    tv = report["risk_tier_validation_2026"]
    assert tv["LOW"]["test_mdape_pct"] < tv["MEDIUM"]["test_mdape_pct"] < tv["HIGH"]["test_mdape_pct"], (
        f"Risk Tiers must show monotonic out-of-sample error increase: {tv}"
    )


def test_spatial_cv_audit_and_similarity_engine():
    report = json.loads((PROCESSED_DIR / "model_validation_report.json").read_text(encoding="utf-8"))
    cv = report["spatial_vs_random_cv_audit"]
    # Spatial Block CV must be harder (higher error) than Random K-Fold, proving spatial leakage diagnosis
    assert cv["spatial_block_legal_dong_5fold_cv"]["mean_mdape_pct"] > cv["random_5fold_cv"]["mean_mdape_pct"]

    df_val = pd.read_csv(PROCESSED_DIR / "complex_valuation_risk.csv", dtype={"gu_code": str, "pnu_19": str})
    sample_ck = df_val.sort_values("tx_count_total", ascending=False).iloc[0]["complex_key"]
    sims = find_similar_complexes(df_val, sample_ck, top_k=5)
    assert len(sims) == 5
    assert all(s["complex_key"] != sample_ck for s in sims)


def test_valuation_sql_seed_executable_in_duckdb():
    con = duckdb.connect(":memory:")
    con.execute((SQL_DIR / "04_mart_valuation_risk_seed.sql").read_text(encoding="utf-8"))
    assert con.execute("SELECT COUNT(*) FROM mart.model_benchmark").fetchone()[0] == 5
    assert con.execute("SELECT COUNT(*) FROM mart.complex_risk_summary").fetchone()[0] >= 150
    con.close()
