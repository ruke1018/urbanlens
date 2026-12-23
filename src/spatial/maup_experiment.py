"""PHASE 4 — Spatial Analysis Design & MAUP (Modifiable Areal Unit Problem) Experiment.

Compares 4 spatial units on the exact same verified BUILDING_EXACT pilot sample:
  1. Legal Dong (법정동 — 59 polygons)
  2. Admin Dong (행정동 — 74 polygons)
  3. Continuous Distance / Walking Buffers (EPSG:5179 — 300m / 500m / 1000m)
  4. Uber H3 Hexagonal Grid (Res 8 & Res 9)
  + Hybrid (Buffer + H3 Res 8 + Admin/Legal context)

Evaluates:
  - Geometry & area uniformity (CV of polygon area, cell sparsity)
  - Boundary effect exposure (% complexes within 200m of legal dong boundary)
  - Controlled Temporal Holdout (Train 2024-2025 -> Test 2026) predictive metrics
    (R2, MdAPE, RMSE) holding building physical controls strictly constant
  - Residual spatial autocorrelation (Global Moran's I + permutation p-value)
  - MAUP sensitivity on high-risk flood/sparsity zone classification (Spearman rho & Top-20% Jaccard)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import h3
import matplotlib
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from scipy.stats import spearmanr
from shapely.geometry import Polygon
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.config import (
    CRS_KOREA_METRIC,
    CRS_WGS84,
    PROCESSED_DIR,
    PROJECT_ROOT,
    RAW_DIR,
)

EXPERIMENTS_DIR = PROJECT_ROOT / "experiments"
FIGURES_DIR = EXPERIMENTS_DIR / "figures"


def _compute_morans_i(coords_m: np.ndarray, values: np.ndarray, k: int = 8, n_perm: int = 199, seed: int = 42) -> tuple[float, float]:
    """Compute Global Moran's I with row-standardized k-NN weights + Monte Carlo p-value."""
    n = len(values)
    if n <= k + 1:
        return 0.0, 1.0
    z = values - values.mean()
    denom = float(np.dot(z, z))
    if denom <= 0:
        return 0.0, 1.0

    tree = cKDTree(coords_m)
    _, idxs = tree.query(coords_m, k=k + 1)
    nbrs = idxs[:, 1:]  # exclude self (col 0)
    # Row-standardized W: w_ij = 1/k, sum(W) = n -> I = (z . (W z)) / (z . z)
    wz = z[nbrs].mean(axis=1)
    moran_obs = float(np.dot(z, wz) / denom)

    rng = np.random.default_rng(seed)
    ge_cnt = 0
    for _ in range(n_perm):
        zp = rng.permutation(z)
        wzp = zp[nbrs].mean(axis=1)
        m_sim = float(np.dot(zp, wzp) / denom)
        if abs(m_sim) >= abs(moran_obs):
            ge_cnt += 1
    p_val = float((ge_cnt + 1) / (n_perm + 1))
    return round(moran_obs, 4), round(p_val, 4)


def _h3_to_polygon(cell_id: str) -> Polygon:
    # h3 v4 returns list of (lat, lon); Shapely expects (lon, lat)
    boundary = h3.cell_to_boundary(cell_id)
    coords = [(lon, lat) for lat, lon in boundary]
    return Polygon(coords)


def _build_exact_spatial_features() -> tuple[pd.DataFrame, gpd.GeoDataFrame, dict[str, Any]]:
    cm = pd.read_csv(PROCESSED_DIR / "complex_master_pilot.csv", dtype={"gu_code": str, "pnu_19": str, "legal_dong_code_10": str, "admin_dong_code_8": str})
    exact = cm[cm["geo_precision_tier"] == "BUILDING_EXACT"].copy().reset_index(drop=True)

    gdf_leg = gpd.read_file(PROCESSED_DIR / "legal_dong_pilot.geojson").to_crs(CRS_KOREA_METRIC)
    gdf_adm = gpd.read_file(PROCESSED_DIR / "admin_dong_pilot.geojson").to_crs(CRS_KOREA_METRIC)
    gdf_flood = gpd.read_file(PROCESSED_DIR / "flood_zones_pilot.geojson").to_crs(CRS_KOREA_METRIC)

    sub = pd.read_csv(PROCESSED_DIR / "subway_stations_seoul.csv")
    gdf_sub = gpd.GeoDataFrame(sub, geometry=gpd.points_from_xy(sub["lon"], sub["lat"]), crs=CRS_WGS84).to_crs(CRS_KOREA_METRIC)

    osm_poi_raw = json.loads((RAW_DIR / "d10_osm_poi_pilot.json").read_text(encoding="utf-8"))
    df_poi = pd.DataFrame(osm_poi_raw)
    gdf_poi = gpd.GeoDataFrame(df_poi, geometry=gpd.points_from_xy(df_poi["lon"], df_poi["lat"]), crs=CRS_WGS84).to_crs(CRS_KOREA_METRIC)

    gdf_ex = gpd.GeoDataFrame(exact, geometry=gpd.points_from_xy(exact["lon"], exact["lat"]), crs=CRS_WGS84).to_crs(CRS_KOREA_METRIC)
    ex_coords = np.column_stack([gdf_ex.geometry.x.values, gdf_ex.geometry.y.values])
    sub_coords = np.column_stack([gdf_sub.geometry.x.values, gdf_sub.geometry.y.values])
    poi_coords = np.column_stack([gdf_poi.geometry.x.values, gdf_poi.geometry.y.values])

    # 1. Continuous Distance & Buffer Features (EPSG:5179 meters)
    sub_tree = cKDTree(sub_coords)
    dist_sub, idx_sub = sub_tree.query(ex_coords, k=1)
    exact["dist_subway_m"] = np.round(dist_sub, 1)
    exact["nearest_subway_name"] = gdf_sub.iloc[idx_sub]["station_name"].values
    exact["nearest_subway_lines"] = gdf_sub.iloc[idx_sub]["line_count"].values

    # Walking buffers: 500m & 1000m subway counts and total line connections
    sub_500 = sub_tree.query_ball_point(ex_coords, r=500.0)
    sub_1000 = sub_tree.query_ball_point(ex_coords, r=1000.0)
    sub_line_arr = gdf_sub["line_count"].values
    exact["subway_cnt_500m"] = [len(ix) for ix in sub_500]
    exact["subway_lines_500m"] = [int(sub_line_arr[ix].sum()) if ix else 0 for ix in sub_500]
    exact["subway_cnt_1000m"] = [len(ix) for ix in sub_1000]

    # Civic POIs (schools, parks, hospitals/clinics) within 500m & 1000m
    poi_tree = cKDTree(poi_coords)
    poi_cats = gdf_poi["category"].values
    poi_500 = poi_tree.query_ball_point(ex_coords, r=500.0)
    poi_1000 = poi_tree.query_ball_point(ex_coords, r=1000.0)
    exact["poi_total_500m"] = [len(ix) for ix in poi_500]
    exact["school_cnt_500m"] = [int(np.sum(poi_cats[ix] == "school")) if ix else 0 for ix in poi_500]
    exact["park_cnt_500m"] = [int(np.sum(poi_cats[ix] == "park")) if ix else 0 for ix in poi_500]
    exact["medical_cnt_500m"] = [int(np.sum(np.isin(poi_cats[ix], ["hospital", "clinic"]))) if ix else 0 for ix in poi_500]
    exact["poi_total_1000m"] = [len(ix) for ix in poi_1000]

    # 300m buffer flood exposure ratio (micro physical risk!)
    flood_union = gdf_flood.geometry.union_all() if not gdf_flood.empty else None
    buf300_area = np.pi * (300.0 ** 2)
    if flood_union is not None:
        buf300 = gdf_ex.geometry.buffer(300.0)
        exact["flood_ratio_buf300m"] = np.round(buf300.intersection(flood_union).area.values / buf300_area, 5)
    else:
        exact["flood_ratio_buf300m"] = 0.0

    # Local neighbor density (500m complex count & 12m tx sum excluding self)
    ex_tree = cKDTree(ex_coords)
    nbr_500 = ex_tree.query_ball_point(ex_coords, r=500.0)
    tx12_arr = exact["tx_count_12m"].values
    exact["nbr_complex_cnt_500m"] = [max(0, len(ix) - 1) for ix in nbr_500]
    exact["nbr_tx12m_sum_500m"] = [int(tx12_arr[ix].sum() - tx12_arr[i]) for i, ix in enumerate(nbr_500)]

    # 2. Boundary Effect Exposure: distance to nearest legal dong boundary (m)
    leg_boundaries = gdf_leg.geometry.boundary.union_all()
    exact["dist_legal_boundary_m"] = np.round(gdf_ex.geometry.distance(leg_boundaries).values, 1)
    exact["within_200m_legal_boundary"] = exact["dist_legal_boundary_m"] <= 200.0

    # 3. Uber H3 Indices (Res 8 ~531m radius / 0.74 km2; Res 9 ~201m radius / 0.11 km2)
    exact["h3_res8"] = [h3.latlng_to_cell(lat, lon, 8) for lat, lon in zip(exact["lat"], exact["lon"])]
    exact["h3_res9"] = [h3.latlng_to_cell(lat, lon, 9) for lat, lon in zip(exact["lat"], exact["lon"])]

    # Build H3 Res 8 & Res 9 polygon GeoDataFrames for cells covering our complexes + flood/POI aggregation
    h3_diag: dict[str, Any] = {}
    gdf_h3_res8 = None
    for res, col in [(8, "h3_res8"), (9, "h3_res9")]:
        cells = sorted(exact[col].unique())
        polys = [_h3_to_polygon(c) for c in cells]
        g_h3 = gpd.GeoDataFrame({col: cells, "geometry": polys}, crs=CRS_WGS84)
        g_h3_m = g_h3.to_crs(CRS_KOREA_METRIC)
        g_h3_m["cell_area_m2"] = g_h3_m.geometry.area
        if flood_union is not None:
            g_h3_m["h3_flood_ratio"] = np.round(g_h3_m.geometry.intersection(flood_union).area / g_h3_m["cell_area_m2"], 5)
        else:
            g_h3_m["h3_flood_ratio"] = 0.0
        # Count POIs & subways inside each H3 cell
        poi_in = gpd.sjoin(gdf_poi[["category", "geometry"]], g_h3_m[[col, "geometry"]], how="inner", predicate="within")
        poi_cnt = poi_in.groupby(col).size().rename(f"h3_r{res}_poi_cnt")
        sub_in = gpd.sjoin(gdf_sub[["line_count", "geometry"]], g_h3_m[[col, "geometry"]], how="inner", predicate="within")
        sub_cnt = sub_in.groupby(col)["line_count"].sum().rename(f"h3_r{res}_sub_lines")

        agg_cm = (
            exact.groupby(col, as_index=False)
            .agg(
                complex_cnt=("complex_key", "count"),
                tx_total=("tx_count_total", "sum"),
                tx_12m=("tx_count_12m", "sum"),
                sparse_ratio=("is_sparse_12m", "mean"),
                median_unit_price=("median_unit_price_manwon_m2", "median"),
                gu_name=("gu_name", lambda s: s.mode().iloc[0]),
            )
        )
        g_h3_full = g_h3.merge(g_h3_m[[col, "cell_area_m2", "h3_flood_ratio"]], on=col).merge(agg_cm, on=col)
        g_h3_full = g_h3_full.merge(poi_cnt, on=col, how="left").merge(sub_cnt, on=col, how="left")
        g_h3_full[f"h3_r{res}_poi_cnt"] = g_h3_full[f"h3_r{res}_poi_cnt"].fillna(0).astype(int)
        g_h3_full[f"h3_r{res}_sub_lines"] = g_h3_full[f"h3_r{res}_sub_lines"].fillna(0).astype(int)

        exact = exact.merge(
            g_h3_full[[col, "h3_flood_ratio", f"h3_r{res}_poi_cnt", f"h3_r{res}_sub_lines", "complex_cnt"]].rename(
                columns={
                    "h3_flood_ratio": f"h3_r{res}_flood_ratio",
                    "complex_cnt": f"h3_r{res}_complex_cnt",
                }
            ),
            on=col,
            how="left",
        )
        areas_km2 = g_h3_full["cell_area_m2"] / 1e6
        h3_diag[f"h3_res{res}"] = {
            "n_units": int(len(g_h3_full)),
            "area_km2_mean": round(float(areas_km2.mean()), 4),
            "area_km2_cv": round(float(areas_km2.std() / areas_km2.mean()), 4),
            "complexes_per_unit_median": float(g_h3_full["complex_cnt"].median()),
            "pct_units_single_complex": round(float((g_h3_full["complex_cnt"] == 1).mean()), 4),
        }
        if res == 8:
            gdf_h3_res8 = g_h3_full

    # Admin & Legal polygon area diagnostics + Admin dong flood ratio
    leg_areas = gdf_leg.geometry.area / 1e6
    adm_areas = gdf_adm.geometry.area / 1e6
    adm_cd_col = "adm_cd2" if "adm_cd2" in gdf_adm.columns else next(c for c in gdf_adm.columns if "cd" in c.lower())
    gdf_adm["admin_dong_code_8"] = gdf_adm[adm_cd_col].astype(str).str.slice(0, 8)
    if flood_union is not None:
        gdf_adm["admin_flood_ratio"] = np.round(gdf_adm.geometry.intersection(flood_union).area / gdf_adm.geometry.area, 5)
    else:
        gdf_adm["admin_flood_ratio"] = 0.0
    exact = exact.merge(gdf_adm[["admin_dong_code_8", "admin_flood_ratio"]].drop_duplicates(), on="admin_dong_code_8", how="left")

    leg_cm_cnt = exact.groupby("legal_dong_code_10").size()
    adm_cm_cnt = exact.groupby("admin_dong_code_8").size()
    unit_geometry_diag = {
        "legal_dong": {
            "n_units": int(len(gdf_leg)),
            "area_km2_mean": round(float(leg_areas.mean()), 4),
            "area_km2_cv": round(float(leg_areas.std() / leg_areas.mean()), 4),
            "complexes_per_unit_median": float(leg_cm_cnt.median()),
            "pct_units_single_complex": round(float((leg_cm_cnt == 1).mean()), 4),
        },
        "admin_dong": {
            "n_units": int(len(gdf_adm)),
            "area_km2_mean": round(float(adm_areas.mean()), 4),
            "area_km2_cv": round(float(adm_areas.std() / adm_areas.mean()), 4),
            "complexes_per_unit_median": float(adm_cm_cnt.median()),
            "pct_units_single_complex": round(float((adm_cm_cnt == 1).mean()), 4),
        },
        **h3_diag,
        "boundary_effect": {
            "total_exact_complexes": int(len(exact)),
            "within_200m_legal_boundary_cnt": int(exact["within_200m_legal_boundary"].sum()),
            "within_200m_legal_boundary_pct": round(float(exact["within_200m_legal_boundary"].mean()), 4),
            "median_dist_to_legal_boundary_m": round(float(exact["dist_legal_boundary_m"].median()), 1),
        },
    }

    exact["x_5179"] = np.round(ex_coords[:, 0], 2)
    exact["y_5179"] = np.round(ex_coords[:, 1], 2)
    return exact, gdf_h3_res8, unit_geometry_diag


def run_maup_experiment() -> dict[str, Any]:
    EXPERIMENTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    exact, gdf_h3_res8, unit_diag = _build_exact_spatial_features()

    # Load auxiliary dong tables & cleaned sales
    sales = pd.read_csv(
        PROCESSED_DIR / "sales_clean_pilot.csv",
        dtype={"gu_code": str, "pnu_19": str, "legal_dong_code_10": str, "admin_dong_code_8": str},
    )
    pop = pd.read_csv(PROCESSED_DIR / "living_pop_dong_pilot.csv", dtype={"admin_dong_code_8": str})
    comm = pd.read_csv(PROCESSED_DIR / "commercial_dong_pilot.csv", dtype={"admin_dong_code_8": str})
    cw = pd.read_csv(PROCESSED_DIR / "legal_to_admin_dong_map.csv", dtype={"legal_dong_code_10": str, "admin_dong_code_8": str})

    # Compute area-weighted legal_dong living pop & commercial vitality (for M1 Legal Dong model)
    cw_aux = cw.merge(pop, on="admin_dong_code_8", how="left").merge(
        comm[["admin_dong_code_8", "total_stores", "closure_rate", "commercial_sales_2025_억원"]],
        on="admin_dong_code_8",
        how="left",
    )
    for col in ("avg_living_pop", "day_night_ratio", "total_stores", "closure_rate", "commercial_sales_2025_억원"):
        cw_aux[f"w_{col}"] = cw_aux[col].fillna(0) * cw_aux["area_weight_norm"]
    leg_aux = (
        cw_aux.groupby("legal_dong_code_10", as_index=False)
        .agg(
            leg_living_pop=("w_avg_living_pop", "sum"),
            leg_day_night_ratio=("w_day_night_ratio", "sum"),
            leg_total_stores=("w_total_stores", "sum"),
            leg_closure_rate=("w_closure_rate", "sum"),
            leg_comm_sales=("w_commercial_sales_2025_억원", "sum"),
        )
    )

    # Filter to BUILDING_EXACT sales (strictly identical sample across ALL spatial units!)
    df = sales[sales["geo_precision_tier"] == "BUILDING_EXACT"].copy()
    spatial_cols = [
        "complex_key", "dist_subway_m", "nearest_subway_lines", "subway_cnt_500m",
        "subway_lines_500m", "subway_cnt_1000m", "poi_total_500m", "school_cnt_500m",
        "park_cnt_500m", "medical_cnt_500m", "poi_total_1000m", "flood_ratio_buf300m",
        "nbr_complex_cnt_500m", "nbr_tx12m_sum_500m", "dist_legal_boundary_m",
        "within_200m_legal_boundary", "h3_res8", "h3_res9",
        "h3_r8_flood_ratio", "h3_r8_poi_cnt", "h3_r8_sub_lines", "h3_r8_complex_cnt",
        "h3_r9_flood_ratio", "h3_r9_poi_cnt", "h3_r9_sub_lines", "h3_r9_complex_cnt",
        "dong_flood_ratio", "admin_flood_ratio", "apt_households", "apt_parking",
        "x_5179", "y_5179",
    ]
    df = df.merge(exact[spatial_cols], on="complex_key", how="inner")
    df = df.merge(pop[["admin_dong_code_8", "avg_living_pop", "day_night_ratio"]], on="admin_dong_code_8", how="left")
    df = df.merge(comm[["admin_dong_code_8", "total_stores", "closure_rate", "commercial_sales_2025_억원"]], on="admin_dong_code_8", how="left")
    df = df.merge(leg_aux, on="legal_dong_code_10", how="left")

    # Derived log features & temporal index (no leakage!)
    df["log_unit_price"] = np.log(df["unit_price_manwon_m2"])
    df["log_area"] = np.log(df["area_m2"])
    df["log_land_price"] = np.log1p(df["land_price_won_m2"].fillna(df["land_price_won_m2"].median()))
    df["deal_month_idx"] = (df["deal_year"] - 2024) * 12 + pd.to_datetime(df["deal_date"]).dt.month
    df["log_dist_subway"] = np.log1p(df["dist_subway_m"])

    # Strict Temporal Split: Train = 2024-2025, Test = 2026 (Zero Temporal Leakage!)
    train_df = df[df["deal_year"] <= 2025].copy().reset_index(drop=True)
    test_df = df[df["deal_year"] >= 2026].copy().reset_index(drop=True)

    # Compute out-of-fold / train-only spatial target-context aggregates (strictly from train_df!)
    for unit_col, prefix in [
        ("legal_dong_code_10", "leg"),
        ("admin_dong_code_8", "adm"),
        ("h3_res8", "h3r8"),
        ("h3_res9", "h3r9"),
    ]:
        stats = (
            train_df.groupby(unit_col, as_index=False)
            .agg(
                **{
                    f"{prefix}_train_med_log_p": ("log_unit_price", "median"),
                    f"{prefix}_train_tx_cnt": ("deal_id", "count"),
                    f"{prefix}_train_iqr_p": ("log_unit_price", lambda s: float(s.quantile(0.75) - s.quantile(0.25))),
                }
            )
        )
        train_df = train_df.merge(stats, on=unit_col, how="left")
        test_df = test_df.merge(stats, on=unit_col, how="left")
        # Fallback for unseen test cells (sparse H3 Res 9 cells!) -> district train median
        gu_med = train_df.groupby("gu_code")["log_unit_price"].median().to_dict()
        for d in (train_df, test_df):
            d[f"{prefix}_train_med_log_p"] = d[f"{prefix}_train_med_log_p"].fillna(d["gu_code"].map(gu_med))
            d[f"{prefix}_train_tx_cnt"] = d[f"{prefix}_train_tx_cnt"].fillna(0)
            d[f"{prefix}_train_iqr_p"] = d[f"{prefix}_train_iqr_p"].fillna(0)

    # Also compute Buffer 500m train-only neighbor median log price (distance-weighted k-NN/radius on train_df!)
    tr_coords = np.column_stack([train_df["x_5179"].values, train_df["y_5179"].values])
    te_coords = np.column_stack([test_df["x_5179"].values, test_df["y_5179"].values])
    tr_prices = train_df["log_unit_price"].values
    tr_ck = train_df["complex_key"].values
    tr_tree = cKDTree(tr_coords)

    # Unique complex-level train medians so neighbor computation is ultra-fast & excludes self-complex!
    tr_cm = (
        train_df.groupby("complex_key", as_index=False)
        .agg(x=("x_5179", "first"), y=("y_5179", "first"), med_p=("log_unit_price", "median"), tx=("deal_id", "count"))
    )
    cm_tree = cKDTree(np.column_stack([tr_cm["x"].values, tr_cm["y"].values]))
    cm_meds = tr_cm["med_p"].values
    cm_keys = tr_cm["complex_key"].values
    cm_txs = tr_cm["tx"].values
    gu_med_map = train_df.groupby("gu_code")["log_unit_price"].median().to_dict()

    def _buf500_neighbor_stats(sub: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        pts = np.column_stack([sub["x_5179"].values, sub["y_5179"].values])
        cks = sub["complex_key"].values
        gus = sub["gu_code"].values
        balls = cm_tree.query_ball_point(pts, r=500.0)
        med_out = np.empty(len(sub))
        cnt_out = np.empty(len(sub))
        for i, ix in enumerate(balls):
            other = [j for j in ix if cm_keys[j] != cks[i]]
            if other:
                med_out[i] = float(np.median(cm_meds[other]))
                cnt_out[i] = float(cm_txs[other].sum())
            else:
                med_out[i] = gu_med_map[gus[i]]
                cnt_out[i] = 0.0
        return med_out, cnt_out

    train_df["buf500_nbr_med_log_p"], train_df["buf500_nbr_tx_cnt"] = _buf500_neighbor_stats(train_df)
    test_df["buf500_nbr_med_log_p"], test_df["buf500_nbr_tx_cnt"] = _buf500_neighbor_stats(test_df)

    # Base building physical controls (strictly identical across M0..M5)
    base_num = ["log_area", "building_age", "floor", "log_land_price", "deal_month_idx", "is_direct_deal"]
    base_cat = ["housing_type", "gu_code"]

    experiments = [
        ("M0_Physical_Only", base_num, base_cat),
        (
            "M1_Legal_Dong",
            base_num + ["dong_flood_ratio", "leg_living_pop", "leg_day_night_ratio", "leg_total_stores", "leg_closure_rate", "leg_comm_sales", "leg_train_med_log_p", "leg_train_tx_cnt"],
            base_cat,
        ),
        (
            "M2_Admin_Dong",
            base_num + ["admin_flood_ratio", "avg_living_pop", "day_night_ratio", "total_stores", "closure_rate", "commercial_sales_2025_억원", "adm_train_med_log_p", "adm_train_tx_cnt"],
            base_cat,
        ),
        (
            "M3_Buffer_Distance",
            base_num + ["log_dist_subway", "nearest_subway_lines", "subway_cnt_500m", "subway_lines_500m", "subway_cnt_1000m", "poi_total_500m", "school_cnt_500m", "park_cnt_500m", "medical_cnt_500m", "flood_ratio_buf300m", "buf500_nbr_med_log_p", "buf500_nbr_tx_cnt"],
            base_cat,
        ),
        (
            "M4a_H3_Res8",
            base_num + ["h3_r8_flood_ratio", "h3_r8_poi_cnt", "h3_r8_sub_lines", "h3_r8_complex_cnt", "h3r8_train_med_log_p", "h3r8_train_tx_cnt", "h3r8_train_iqr_p"],
            base_cat,
        ),
        (
            "M4b_H3_Res9",
            base_num + ["h3_r9_flood_ratio", "h3_r9_poi_cnt", "h3_r9_sub_lines", "h3_r9_complex_cnt", "h3r9_train_med_log_p", "h3r9_train_tx_cnt", "h3r9_train_iqr_p"],
            base_cat,
        ),
        (
            "M5_Hybrid_Buf_H3R8_Adm",
            base_num
            + ["log_dist_subway", "subway_lines_500m", "poi_total_500m", "school_cnt_500m", "park_cnt_500m", "flood_ratio_buf300m", "buf500_nbr_med_log_p"]
            + ["h3_r8_flood_ratio", "h3r8_train_med_log_p", "h3r8_train_tx_cnt"]
            + ["avg_living_pop", "day_night_ratio", "closure_rate", "commercial_sales_2025_억원"],
            base_cat,
        ),
    ]

    # Complex-level unique test coordinates for Moran's I on mean complex residual
    metrics_rows = []
    for name, num_cols, cat_cols in experiments:
        pre = ColumnTransformer(
            [
                ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num_cols),
                ("cat", OneHotEncoder(handle_unknown="ignore"), cat_cols),
            ]
        )
        pipe = Pipeline([("pre", pre), ("reg", Ridge(alpha=10.0))])
        pipe.fit(train_df[num_cols + cat_cols], train_df["log_unit_price"])
        pred_log = pipe.predict(test_df[num_cols + cat_cols])
        pred_price = np.exp(pred_log)
        true_price = test_df["unit_price_manwon_m2"].values

        r2_log = float(r2_score(test_df["log_unit_price"], pred_log))
        mdape = float(np.median(np.abs(true_price - pred_price) / true_price) * 100.0)
        rmse = float(np.sqrt(mean_squared_error(true_price, pred_price)))

        # Compute Global Moran's I on complex-level mean residual in Test 2026
        tmp = test_df[["complex_key", "x_5179", "y_5179"]].copy()
        tmp["resid"] = test_df["log_unit_price"].values - pred_log
        cm_res = tmp.groupby("complex_key", as_index=False).agg(x=("x_5179", "first"), y=("y_5179", "first"), resid=("resid", "mean"))
        moran_i, moran_p = _compute_morans_i(
            np.column_stack([cm_res["x"].values, cm_res["y"].values]),
            cm_res["resid"].values,
            k=8,
            n_perm=199,
        )

        # Measure unseen test cells rate for grid/dong models
        unseen_rate = 0.0
        if "H3_Res8" in name:
            unseen_rate = float((~test_df["h3_res8"].isin(set(train_df["h3_res8"]))).mean())
        elif "H3_Res9" in name:
            unseen_rate = float((~test_df["h3_res9"].isin(set(train_df["h3_res9"]))).mean())
        elif "Legal_Dong" in name:
            unseen_rate = float((~test_df["legal_dong_code_10"].isin(set(train_df["legal_dong_code_10"]))).mean())
        elif "Admin_Dong" in name:
            unseen_rate = float((~test_df["admin_dong_code_8"].isin(set(train_df["admin_dong_code_8"]))).mean())

        metrics_rows.append(
            {
                "model_spec": name,
                "n_features": len(num_cols) + len(cat_cols),
                "train_n": len(train_df),
                "test_n": len(test_df),
                "test_r2_log": round(r2_log, 4),
                "test_mdape_pct": round(mdape, 2),
                "test_rmse_manwon_m2": round(rmse, 1),
                "resid_morans_i": moran_i,
                "resid_morans_p": moran_p,
                "unseen_unit_rate_test": round(unseen_rate, 4),
            }
        )

    metrics_df = pd.DataFrame(metrics_rows)
    metrics_df.to_csv(PROCESSED_DIR / "spatial_maup_metrics.csv", index=False, encoding="utf-8-sig")

    # 4. MAUP Sensitivity Analysis on Flood Risk Exposure Across Spatial Units
    flood_cols = {
        "legal_dong": "dong_flood_ratio",
        "admin_dong": "admin_flood_ratio",
        "buffer_300m": "flood_ratio_buf300m",
        "h3_res8": "h3_r8_flood_ratio",
        "h3_res9": "h3_r9_flood_ratio",
    }
    maup_sens = {}
    keys_list = list(flood_cols.keys())
    for i in range(len(keys_list)):
        for j in range(i + 1, len(keys_list)):
            k1, k2 = keys_list[i], keys_list[j]
            s1 = exact[flood_cols[k1]].fillna(0).values
            s2 = exact[flood_cols[k2]].fillna(0).values
            rho, _ = spearmanr(s1, s2)
            # Top 20% highest flood exposure sets
            t1 = set(exact.index[s1 >= np.quantile(s1, 0.80)]) if np.quantile(s1, 0.80) > 0 else set(exact.index[s1 > 0])
            t2 = set(exact.index[s2 >= np.quantile(s2, 0.80)]) if np.quantile(s2, 0.80) > 0 else set(exact.index[s2 > 0])
            jacc = len(t1 & t2) / len(t1 | t2) if (t1 | t2) else 1.0
            maup_sens[f"{k1}_vs_{k2}"] = {
                "spearman_rho": round(float(rho) if not np.isnan(rho) else 0.0, 4),
                "high_risk_jaccard": round(float(jacc), 4),
            }

    # Export spatial features CSV & H3 Res 8 GeoJSON (PC + GitHub!)
    exact.to_csv(PROCESSED_DIR / "complex_spatial_features_exact.csv", index=False, encoding="utf-8-sig")
    if gdf_h3_res8 is not None:
        gdf_h3_res8.to_file(PROCESSED_DIR / "h3_res8_pilot.geojson", driver="GeoJSON")

    # Save charts for experiments/01_spatial_maup_report.md
    _plot_maup_charts(metrics_df, unit_diag, exact)

    results = {
        "generated_at": "2026-12-23",
        "sample_definition": "BUILDING_EXACT complexes across 4 pilot districts; Temporal Holdout Train=2024-2025, Test=2026",
        "n_exact_complexes": int(len(exact)),
        "train_n": int(len(train_df)),
        "test_n": int(len(test_df)),
        "unit_geometry_diagnostics": unit_diag,
        "regression_comparison": metrics_rows,
        "maup_flood_risk_sensitivity": maup_sens,
    }
    (PROCESSED_DIR / "spatial_maup_results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("[PHASE 4 MAUP COMPLETE]")
    print(metrics_df[["model_spec", "test_r2_log", "test_mdape_pct", "test_rmse_manwon_m2", "resid_morans_i", "unseen_unit_rate_test"]].to_string(index=False))
    print("Boundary <=200m:", unit_diag["boundary_effect"])
    print("MAUP Flood Risk Sensitivity (Buffer300m vs Legal/Admin/H3R8/H3R9):")
    for k, v in maup_sens.items():
        if "buffer_300m" in k:
            print(" ", k, v)
    return results


def _plot_maup_charts(metrics_df: pd.DataFrame, unit_diag: dict[str, Any], exact: pd.DataFrame) -> None:
    plt.rcParams["axes.unicode_minus"] = False
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    labels = [m.replace("_", "\n") for m in metrics_df["model_spec"]]
    x = np.arange(len(labels))

    axes[0].bar(x, metrics_df["test_mdape_pct"], color=["#94a3b8", "#60a5fa", "#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#0f766e"])
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(labels, fontsize=8)
    axes[0].set_ylabel("Test 2026 MdAPE (%) — Lower is Better")
    axes[0].set_title("Spatial Unit Comparison: Out-of-Sample MdAPE")
    for i, v in enumerate(metrics_df["test_mdape_pct"]):
        axes[0].text(i, v + 0.25, f"{v:.2f}%", ha="center", fontsize=8, fontweight="bold")

    axes[1].bar(x, metrics_df["resid_morans_i"], color=["#94a3b8", "#60a5fa", "#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#0f766e"])
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(labels, fontsize=8)
    axes[1].set_ylabel("Residual Global Moran's I — Lower is Better")
    axes[1].set_title("Residual Spatial Autocorrelation by Spatial Unit")
    for i, v in enumerate(metrics_df["resid_morans_i"]):
        axes[1].text(i, v + 0.015, f"{v:.3f}", ha="center", fontsize=8, fontweight="bold")

    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "maup_model_comparison.png", dpi=150)
    plt.close()


if __name__ == "__main__":
    run_maup_experiment()
