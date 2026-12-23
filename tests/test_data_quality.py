"""Automated Data Quality Test Suite (PHASE 3) — validates all 13 DQ invariants."""

import json
import duckdb
import geopandas as gpd
import pandas as pd

from src.config import PILOT_GU_CODES, PROCESSED_DIR, SEOUL_BBOX, SQL_DIR, TARGET_HOUSING_TYPES


def test_required_exports_exist():
    expected_processed = [
        "sales_clean_pilot.csv",
        "rent_summary_pnu_pilot.csv",
        "complex_master_pilot.csv",
        "complex_master_pilot.geojson",
        "land_price_pilot.csv",
        "subway_stations_seoul.csv",
        "commercial_dong_pilot.csv",
        "living_pop_dong_pilot.csv",
        "legal_to_admin_dong_map.csv",
        "admin_dong_pilot.geojson",
        "legal_dong_pilot.geojson",
        "flood_zones_pilot.geojson",
        "dq_issues_summary.csv",
        "dq_report.json",
        "pilot_summary.json",
    ]
    for fname in expected_processed:
        p = PROCESSED_DIR / fname
        assert p.exists() and p.stat().st_size > 0, f"Missing or empty processed file: {fname}"
    assert (SQL_DIR / "01_staging_schema.sql").exists()
    assert (SQL_DIR / "02_staging_seed_data.sql").exists()


def test_dq_zero_unresolved_critical():
    report = json.loads((PROCESSED_DIR / "dq_report.json").read_text(encoding="utf-8"))
    assert len(report["checks"]) == 13
    assert report["critical_unresolved"] == 0


def test_sales_clean_invariants():
    df = pd.read_csv(PROCESSED_DIR / "sales_clean_pilot.csv", dtype={"gu_code": str, "pnu_19": str, "legal_dong_code_10": str})
    assert len(df) > 40_000, f"Expected >40k cleaned pilot sales, got {len(df)}"
    assert set(df["gu_code"].unique()) == PILOT_GU_CODES
    assert set(df["housing_type"].unique()) == TARGET_HOUSING_TYPES
    assert (df["pnu_19"].str.len() == 19).all(), "All cleaned sales must have valid 19-digit PNU"
    assert (df["price_manwon"] > 0).all()
    assert (df["area_m2"] > 0).all()
    assert df["deal_id"].is_unique
    assert "취소일" not in df.columns, "Target leakage column must be excluded"


def test_coordinates_and_spatial_validity():
    cm = pd.read_csv(PROCESSED_DIR / "complex_master_pilot.csv", dtype={"gu_code": str, "pnu_19": str})
    exact = cm[cm["geo_precision_tier"] == "BUILDING_EXACT"]
    dong = cm[cm["geo_precision_tier"] == "PARCEL_DONG"]
    assert len(exact) > 500, "Expected substantial BUILDING_EXACT complexes"
    assert exact["lon"].between(SEOUL_BBOX["min_lon"], SEOUL_BBOX["max_lon"]).all()
    assert exact["lat"].between(SEOUL_BBOX["min_lat"], SEOUL_BBOX["max_lat"]).all()
    assert dong["lon"].isna().all() and dong["lat"].isna().all(), "PARCEL_DONG must never hold fake coords"

    # Verify BUILDING_EXACT points fall inside declared district polygon
    gdf_leg = gpd.read_file(PROCESSED_DIR / "legal_dong_pilot.geojson")
    leg_cd_col = next(c for c in gdf_leg.columns if "CD" in c.upper())
    gdf_leg["gu_code"] = gdf_leg[leg_cd_col].astype(str).str[:5]
    gu_polys = gdf_leg.dissolve(by="gu_code").reset_index()[["gu_code", "geometry"]]
    pts = gpd.GeoDataFrame(exact[["complex_key", "gu_code"]], geometry=gpd.points_from_xy(exact["lon"], exact["lat"]), crs="EPSG:4326")
    joined = gpd.sjoin(pts, gu_polys, how="left", predicate="within")
    assert (joined["gu_code_left"] == joined["gu_code_right"]).all(), "Spatial mismatch detected!"


def test_legal_to_admin_crosswalk_weights():
    cw = pd.read_csv(PROCESSED_DIR / "legal_to_admin_dong_map.csv", dtype=str)
    cw["area_weight_norm"] = cw["area_weight_norm"].astype(float)
    sums = cw.groupby("legal_dong_code_10")["area_weight_norm"].sum()
    assert ((sums - 1.0).abs() < 1e-3).all(), "Crosswalk area weights must sum to 1.0"


def test_sql_ddl_and_seed_executable_in_duckdb():
    """Verify generated SQL DDL & seed statements execute cleanly in DuckDB."""
    con = duckdb.connect(":memory:")
    ddl = (SQL_DIR / "01_staging_schema.sql").read_text(encoding="utf-8")
    # DuckDB supports CREATE SCHEMA/TABLE/INDEX cleanly (strip REFERENCES for standalone seed test)
    ddl_duck = ddl.replace("REFERENCES stg.complex_master(complex_key)", "")
    con.execute(ddl_duck)
    seed = (SQL_DIR / "02_staging_seed_data.sql").read_text(encoding="utf-8")
    con.execute(seed)
    assert con.execute("SELECT COUNT(*) FROM stg.pilot_districts").fetchone()[0] == 4
    assert con.execute("SELECT COUNT(*) FROM stg.dq_audit_log").fetchone()[0] == 13
    assert con.execute("SELECT COUNT(*) FROM stg.complex_master").fetchone()[0] == 200
    con.close()
