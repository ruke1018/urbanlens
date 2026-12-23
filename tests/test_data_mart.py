"""Automated tests for PHASE 5 SQL Medallion Data Mart (stg -> mart)."""

import duckdb
import pandas as pd

from src.config import PROCESSED_DIR

DB_PATH = PROCESSED_DIR / "urbanlens.duckdb"


def test_mart_tables_and_grain_integrity():
    assert DB_PATH.exists(), "urbanlens.duckdb missing"
    con = duckdb.connect(str(DB_PATH), read_only=True)

    # Grain checks (strict 1:1 row uniqueness on declared PKs)
    n_sales = con.execute("SELECT COUNT(*), COUNT(DISTINCT deal_id) FROM mart.fact_sales_enriched").fetchone()
    assert n_sales[0] == n_sales[1] and n_sales[0] > 45_000, f"fact_sales_enriched grain broken: {n_sales}"

    n_cm = con.execute("SELECT COUNT(*), COUNT(DISTINCT complex_key) FROM mart.dim_complex_profile").fetchone()
    assert n_cm[0] == n_cm[1] and n_cm[0] > 9_000, f"dim_complex_profile grain broken: {n_cm}"

    n_dong = con.execute("SELECT COUNT(*), COUNT(DISTINCT legal_dong_code_10) FROM mart.dim_dong_context").fetchone()
    assert n_dong[0] == n_dong[1] and n_dong[0] == 59

    n_h3 = con.execute("SELECT COUNT(*), COUNT(DISTINCT h3_res8) FROM mart.mart_h3_res8_grid").fetchone()
    assert n_h3[0] == n_h3[1] and n_h3[0] > 100

    # Point-in-Time window invariant: pit_complex_tx_12m >= 0 and no future jeonse leak for 2025-2026
    bad_pit = con.execute(
        "SELECT COUNT(*) FROM mart.fact_sales_enriched WHERE pit_complex_tx_12m < 0 OR (deal_year >= 2025 AND jeonse_ref_year > deal_year)"
    ).fetchone()[0]
    assert bad_pit == 0, f"Point-in-Time invariant violated: {bad_pit}"
    con.close()


def test_mart_csv_json_exports_exist():
    for f in [
        "mart_dong_context.csv",
        "mart_complex_profile.csv",
        "mart_region_summary.csv",
        "mart_h3_res8_summary.csv",
        "mart_region_summary.json",
        "mart_metadata.json",
    ]:
        p = PROCESSED_DIR / f
        assert p.exists() and p.stat().st_size > 0
