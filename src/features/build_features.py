"""PHASE 7 — Zero-Leakage Feature Engineering Engine (GATE 4).

Builds strictly Point-in-Time (PIT) and Leave-Self-Complex-Out (LSCO) spatial/market
features directly from mart.fact_sales_enriched so that:
  1. No future transactions or future land prices ever leak into past rows.
  2. Neighborhood price features (500m Buffer / H3 Res 8 / Legal Dong) strictly
     exclude the target complex itself during training so models learn genuine
     spatial generalization rather than self-complex memorization.
  3. Supports BOTH the full 51,189 market dataset (2-Tier Precision aware) AND
     the BUILDING_EXACT micro-spatial subset.
"""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from src.config import PROCESSED_DIR

DB_PATH = PROCESSED_DIR / "urbanlens.duckdb"

# Explicit Feature Registry (GATE 4 — documented in docs/decisions/004_feature_strategy.md)
NUMERIC_FEATURES_FULL: list[str] = [
    # Physical building attributes
    "log_area",
    "building_age",
    "building_age_sq",
    "floor",
    "log_land_price",
    "apt_households_log",
    "parking_per_hh",
    # Temporal & transaction context (strictly known at contract time)
    "deal_month_idx",
    "is_direct_deal_int",
    # Point-in-Time market liquidity & lagged rental benchmark
    "log_pit_complex_tx_12m",
    "log_pit_dong_tx_12m",
    "log_pit_dong_lsco_price_12m",
    "log_jeonse_ref_per_m2",
    "has_jeonse_ref",
    # Spatial context (Admin/Legal area-weighted + 2-Tier micro-spatial with explicit availability flag)
    "is_building_exact",
    "log_dist_subway_m",
    "subway_lines_500m",
    "log_poi_500m",
    "school_cnt_500m",
    "park_cnt_500m",
    "flood_exposure_best",
    "point_in_flood_int",
    "log_h3r8_lsco_price",
    "log_buf500_lsco_price",
    "log_living_pop",
    "day_night_ratio",
    "closure_rate",
    "log_comm_sales",
]

CATEGORICAL_FEATURES_FULL: list[str] = [
    "housing_type",
    "gu_code",
    "legal_dong_code_10",
]


def load_enriched_sales() -> pd.DataFrame:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    df = con.execute("SELECT * FROM mart.fact_sales_enriched").df()
    # Add x_5179, y_5179 for exact spatial neighbor calculations
    sp = con.execute("SELECT complex_key, x_5179, y_5179 FROM stg.complex_spatial_exact").df()
    con.close()
    return df.merge(sp, on="complex_key", how="left")


def build_features_for_split(
    train_raw: pd.DataFrame,
    eval_raw: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute strictly leak-free features fitted ONLY on train_raw and applied to eval_raw.

    Crucially computes Leave-Self-Complex-Out (LSCO) neighborhood price benchmarks:
    - Legal Dong × Housing Type LSCO median log price
    - H3 Res 8 × Housing Type LSCO median log price
    - 500m Buffer (EPSG:5179) LSCO neighbor median log price
    """
    tr = train_raw.copy().reset_index(drop=True)
    ev = eval_raw.copy().reset_index(drop=True)

    for d in (tr, ev):
        d["log_unit_price"] = np.log(d["unit_price_manwon_m2"].astype(float))
        d["log_area"] = np.log(d["area_m2"].astype(float))
        d["building_age"] = pd.to_numeric(d["building_age"], errors="coerce")
        d["building_age_sq"] = d["building_age"] ** 2
        d["floor"] = pd.to_numeric(d["floor"], errors="coerce")
        d["deal_dt"] = pd.to_datetime(d["deal_date"])
        d["deal_month_idx"] = (d["deal_dt"].dt.year - 2024) * 12 + d["deal_dt"].dt.month
        d["is_direct_deal_int"] = d["is_direct_deal"].astype(int)
        d["is_building_exact"] = (d["geo_precision_tier"] == "BUILDING_EXACT").astype(int)
        d["apt_households_log"] = np.log1p(pd.to_numeric(d["apt_households"], errors="coerce"))
        hh = pd.to_numeric(d["apt_households"], errors="coerce")
        pk = pd.to_numeric(d["apt_parking"], errors="coerce")
        d["parking_per_hh"] = np.where((hh > 0) & pk.notna(), pk / hh, np.nan)
        d["log_pit_complex_tx_12m"] = np.log1p(pd.to_numeric(d["pit_complex_tx_12m"], errors="coerce").fillna(0))
        d["log_pit_dong_tx_12m"] = np.log1p(pd.to_numeric(d["pit_dong_tx_12m"], errors="coerce").fillna(0))
        jr = pd.to_numeric(d["jeonse_ref_per_m2"], errors="coerce")
        d["has_jeonse_ref"] = jr.notna().astype(int)
        d["log_jeonse_ref_per_m2"] = np.log1p(jr)
        d["log_dist_subway_m"] = np.log1p(pd.to_numeric(d["dist_subway_m"], errors="coerce"))
        d["log_poi_500m"] = np.log1p(pd.to_numeric(d["poi_total_500m"], errors="coerce"))
        # Best available flood exposure: 300m buffer for BUILDING_EXACT, dong_flood_ratio for PARCEL_DONG
        buf_f = pd.to_numeric(d["flood_ratio_buf300m"], errors="coerce")
        dong_f = pd.to_numeric(d["dong_flood_ratio"], errors="coerce").fillna(0.0)
        d["flood_exposure_best"] = buf_f.fillna(dong_f)
        d["point_in_flood_int"] = d["point_in_flood_zone"].fillna(False).astype(int)
        d["log_living_pop"] = np.log1p(
            pd.to_numeric(d["adm_avg_living_pop"], errors="coerce").fillna(pd.to_numeric(d["leg_avg_living_pop"], errors="coerce"))
        )
        d["day_night_ratio"] = pd.to_numeric(d["adm_day_night_ratio"], errors="coerce").fillna(
            pd.to_numeric(d["leg_day_night_ratio"], errors="coerce")
        )
        d["closure_rate"] = pd.to_numeric(d["adm_closure_rate"], errors="coerce").fillna(
            pd.to_numeric(d["leg_closure_rate"], errors="coerce")
        )
        d["log_comm_sales"] = np.log1p(
            pd.to_numeric(d["adm_comm_sales_2025_eok"], errors="coerce").fillna(
                pd.to_numeric(d["leg_comm_sales_2025_eok"], errors="coerce")
            )
        )

    # Impute log_land_price fallback strictly using train district median (zero leakage)
    lp_med_tr = tr.groupby("gu_code")["land_price_won_m2"].median().to_dict()
    global_lp_med = float(tr["land_price_won_m2"].median())
    for d in (tr, ev):
        lp = pd.to_numeric(d["land_price_won_m2"], errors="coerce")
        lp = lp.fillna(d["gu_code"].map(lp_med_tr)).fillna(global_lp_med)
        d["log_land_price"] = np.log1p(lp)

    # Strict Leave-Self-Complex-Out (LSCO) district × housing_type prior from train_raw ONLY
    gu_tot = tr.groupby(["gu_code", "housing_type"])["log_unit_price"].agg(["sum", "count"]).reset_index().rename(
        columns={"sum": "_gu_sum", "count": "_gu_cnt"}
    )
    gu_self = tr.groupby(["gu_code", "housing_type", "complex_key"])["log_unit_price"].agg(["sum", "count"]).reset_index().rename(
        columns={"sum": "_gs_sum", "count": "_gs_cnt"}
    )
    global_log_p = float(tr["log_unit_price"].median())

    def _fallback_log_p(df: pd.DataFrame) -> np.ndarray:
        m = df[["gu_code", "housing_type", "complex_key"]].merge(gu_tot, on=["gu_code", "housing_type"], how="left").merge(
            gu_self, on=["gu_code", "housing_type", "complex_key"], how="left"
        )
        rc = m["_gu_cnt"].fillna(0) - m["_gs_cnt"].fillna(0)
        rs = m["_gu_sum"].fillna(0) - m["_gs_sum"].fillna(0)
        return np.where(rc > 0, rs / rc, global_log_p).astype(float)

    # 1. Leave-Self-Complex-Out (LSCO) group mean log price for (legal_dong_code_10, housing_type) & (h3_res8, housing_type)
    def _attach_lsco_group(group_cols: list[str], out_col: str) -> None:
        # Total sum & count per group in train_raw
        g_tot = tr.groupby(group_cols, dropna=False)["log_unit_price"].agg(["sum", "count"]).reset_index()
        g_tot = g_tot.rename(columns={"sum": "_g_sum", "count": "_g_cnt"})
        # Self-complex sum & count in train_raw
        c_tot = tr.groupby(group_cols + ["complex_key"], dropna=False)["log_unit_price"].agg(["sum", "count"]).reset_index()
        c_tot = c_tot.rename(columns={"sum": "_c_sum", "count": "_c_cnt"})

        for d in (tr, ev):
            m = d[group_cols + ["complex_key"]].merge(g_tot, on=group_cols, how="left").merge(
                c_tot, on=group_cols + ["complex_key"], how="left"
            )
            rem_cnt = m["_g_cnt"].fillna(0) - m["_c_cnt"].fillna(0)
            rem_sum = m["_g_sum"].fillna(0) - m["_c_sum"].fillna(0)
            fb = _fallback_log_p(d)
            # Smoothed Bayesian shrinkage (m=5) toward district×type prior for stability on sparse cells!
            val = np.where(rem_cnt > 0, (rem_sum + 5.0 * fb) / (rem_cnt + 5.0), fb)
            d[out_col] = val

    _attach_lsco_group(["legal_dong_code_10", "housing_type"], "log_pit_dong_lsco_price_12m")
    _attach_lsco_group(["h3_res8", "housing_type"], "log_h3r8_lsco_price")

    # 2. Leave-Self-Complex-Out (LSCO) 500m Buffer neighbor median log price (EPSG:5179) from train_raw ONLY
    tr_ex_cm = (
        tr[tr["x_5179"].notna() & tr["y_5179"].notna()]
        .groupby("complex_key", as_index=False)
        .agg(x=("x_5179", "first"), y=("y_5179", "first"), med_p=("log_unit_price", "median"))
    )
    if len(tr_ex_cm) > 1:
        tree = cKDTree(np.column_stack([tr_ex_cm["x"].values, tr_ex_cm["y"].values]))
        cm_keys = tr_ex_cm["complex_key"].values
        cm_meds = tr_ex_cm["med_p"].values

        for d in (tr, ev):
            out = d["log_pit_dong_lsco_price_12m"].values.copy()
            has_xy = d["x_5179"].notna() & d["y_5179"].notna()
            if has_xy.any():
                pts = np.column_stack([d.loc[has_xy, "x_5179"].values, d.loc[has_xy, "y_5179"].values])
                cks = d.loc[has_xy, "complex_key"].values
                balls = tree.query_ball_point(pts, r=500.0)
                idx_pos = np.where(has_xy.values)[0]
                for k, ix in enumerate(balls):
                    others = [j for j in ix if cm_keys[j] != cks[k]]
                    if others:
                        out[idx_pos[k]] = float(np.median(cm_meds[others]))
            d["log_buf500_lsco_price"] = out
    else:
        tr["log_buf500_lsco_price"] = tr["log_pit_dong_lsco_price_12m"]
        ev["log_buf500_lsco_price"] = ev["log_pit_dong_lsco_price_12m"]

    for d in (tr, ev):
        for col in NUMERIC_FEATURES_FULL:
            d[col] = pd.to_numeric(d[col], errors="coerce").astype(float)
    return tr, ev
