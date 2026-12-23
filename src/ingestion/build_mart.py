"""PHASE 5 — Build DuckDB Spatial Data Mart (stg -> mart) & Export CSV/JSON/SQL."""

from __future__ import annotations

import json
import duckdb
import pandas as pd

from src.config import PILOT_DISTRICTS, PROCESSED_DIR, SQL_DIR

DB_PATH = PROCESSED_DIR / "urbanlens.duckdb"


def build_data_mart() -> dict[str, int]:
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))
    con.execute("CREATE SCHEMA IF NOT EXISTS stg;")

    # 1. Load Staging Tables from verified PHASE 3 & PHASE 4 processed CSVs
    pd_df = pd.DataFrame(list(PILOT_DISTRICTS.items()), columns=["gu_code", "gu_name"])
    con.register("_pilot_districts", pd_df)
    con.execute("CREATE TABLE stg.pilot_districts AS SELECT * FROM _pilot_districts;")

    csv_tables = {
        "stg.sales_clean": PROCESSED_DIR / "sales_clean_pilot.csv",
        "stg.complex_master": PROCESSED_DIR / "complex_master_pilot.csv",
        "stg.rent_summary_pnu": PROCESSED_DIR / "rent_summary_pnu_pilot.csv",
        "stg.land_price": PROCESSED_DIR / "land_price_pilot.csv",
        "stg.subway_stations": PROCESSED_DIR / "subway_stations_seoul.csv",
        "stg.commercial_dong": PROCESSED_DIR / "commercial_dong_pilot.csv",
        "stg.living_pop_dong": PROCESSED_DIR / "living_pop_dong_pilot.csv",
        "stg.legal_to_admin_dong_map": PROCESSED_DIR / "legal_to_admin_dong_map.csv",
        "stg.dq_audit_log": PROCESSED_DIR / "dq_issues_summary.csv",
        "stg.complex_spatial_exact": PROCESSED_DIR / "complex_spatial_features_exact.csv",
    }

    for tbl, path in csv_tables.items():
        # Preserve all code columns strictly as VARCHAR!
        df = pd.read_csv(
            path,
            dtype={
                c: str
                for c in (
                    "gu_code", "pnu_19", "legal_dong_code_10", "admin_dong_code_8",
                    "complex_key", "deal_id", "deal_ym", "station_id", "ref_quarter",
                    "ref_month", "h3_res8", "h3_res9",
                )
            },
            low_memory=False,
        )
        # Rename Korean commercial sales column for clean SQL portability
        if "commercial_sales_2025_억원" in df.columns:
            df = df.rename(columns={"commercial_sales_2025_억원": "commercial_sales_2025_eok"})
        con.register("_tmp_df", df)
        con.execute(f"CREATE TABLE {tbl} AS SELECT * FROM _tmp_df;")

    # 2. Execute Medallion SQL Models (sql/03_mart_models.sql)
    mart_sql = (SQL_DIR / "03_mart_models.sql").read_text(encoding="utf-8")
    con.execute(mart_sql)

    # 2b. If valuation risk CSV already exists (cold-start CI/clone bootstrap), load mart.complex_valuation_risk too
    val_csv = PROCESSED_DIR / "complex_valuation_risk.csv"
    if val_csv.exists():
        df_val = pd.read_csv(
            val_csv,
            dtype={
                c: str
                for c in (
                    "complex_key", "pnu_19", "gu_code", "legal_dong_code_10",
                    "admin_dong_code_8", "h3_res8",
                )
            },
            low_memory=False,
        )
        con.register("_val_cm_boot", df_val)
        con.execute("CREATE OR REPLACE TABLE mart.complex_valuation_risk AS SELECT * FROM _val_cm_boot;")

    # 3. Export Mart Tables to CSV & JSON (PC + GitHub!)
    mart_exports = {
        "mart.dim_dong_context": "mart_dong_context.csv",
        "mart.dim_complex_profile": "mart_complex_profile.csv",
        "mart.mart_region_summary": "mart_region_summary.csv",
        "mart.mart_h3_res8_grid": "mart_h3_res8_summary.csv",
    }
    counts: dict[str, int] = {}
    for tbl, fname in mart_exports.items():
        df_m = con.execute(f"SELECT * FROM {tbl}").df()
        df_m.to_csv(PROCESSED_DIR / fname, index=False, encoding="utf-8-sig")
        counts[tbl] = len(df_m)

    counts["mart.fact_sales_enriched"] = int(
        con.execute("SELECT COUNT(*) FROM mart.fact_sales_enriched").fetchone()[0]
    )

    # Export clean JSON summary for API / Docs / GitHub
    region_json = con.execute("SELECT * FROM mart.mart_region_summary ORDER BY gu_code, legal_dong_code_10, housing_type").df().to_dict(orient="records")
    (PROCESSED_DIR / "mart_region_summary.json").write_text(
        json.dumps(region_json, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    mart_meta = {
        "db_file": str(DB_PATH.name),
        "table_row_counts": counts,
        "pit_window_check_zero_leakage": int(
            con.execute(
                "SELECT COUNT(*) FROM mart.fact_sales_enriched WHERE jeonse_ref_year > deal_year AND deal_year >= 2025"
            ).fetchone()[0]
        ),
    }
    (PROCESSED_DIR / "mart_metadata.json").write_text(
        json.dumps(mart_meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    con.close()
    print("[PHASE 5 DATA MART COMPLETE]", counts)
    return counts


if __name__ == "__main__":
    build_data_mart()
