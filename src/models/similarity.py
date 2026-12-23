"""Multi-dimensional Comparable Complex Finder (유사 단지 매칭 엔진)."""

from __future__ import annotations

from typing import Any

import duckdb
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from src.config import PROCESSED_DIR

DB_PATH = PROCESSED_DIR / "urbanlens.duckdb"

SIM_FEATURES = [
    "median_unit_price_manwon_m2",
    "median_area_m2",
    "building_age_2026",
    "land_price_won_m2",
    "context_living_pop",
    "context_comm_sales_2025_eok",
    "dong_flood_ratio",
    "dist_subway_m",
]


def find_similar_complexes(
    df_val: pd.DataFrame,
    complex_key: str,
    top_k: int = 5,
    same_district_only: bool = False,
) -> list[dict[str, Any]]:
    """Find top-K comparable complexes within the same housing type with explainable feature diffs."""
    target_rows = df_val[df_val["complex_key"] == complex_key]
    if target_rows.empty:
        return []
    target = target_rows.iloc[0]

    pool = df_val[
        (df_val["housing_type"] == target["housing_type"])
        & (df_val["complex_key"] != complex_key)
        & (df_val["tx_count_total"] >= 2)
    ].copy()
    if same_district_only:
        pool = pool[pool["gu_code"] == target["gu_code"]].copy()
    if pool.empty:
        return []

    # Use active features that are non-null on the target complex
    active_cols = [c for c in SIM_FEATURES if c in pool.columns and pd.notna(target[c])]
    if not active_cols:
        active_cols = ["median_unit_price_manwon_m2", "median_area_m2"]

    sub = pd.concat([target_rows[active_cols], pool[active_cols]], ignore_index=True)
    for c in active_cols:
        sub[c] = pd.to_numeric(sub[c], errors="coerce").fillna(pd.to_numeric(sub[c], errors="coerce").median())

    scaler = StandardScaler()
    Z = scaler.fit_transform(sub.values)
    z_target = Z[0]
    z_pool = Z[1:]

    # Weighted Euclidean distance (higher weight on price, area, age, land price)
    weights = np.array([1.5 if c in ("median_unit_price_manwon_m2", "median_area_m2", "building_age_2026") else 1.0 for c in active_cols])
    dists = np.sqrt(np.sum(((z_pool - z_target) ** 2) * weights, axis=1))
    sim_scores = np.round(100.0 / (1.0 + dists), 1)

    pool = pool.reset_index(drop=True)
    pool["similarity_score"] = sim_scores
    top = pool.sort_values("similarity_score", ascending=False).head(top_k)

    results = []
    for _, r in top.iterrows():
        price_diff_pct = round(
            (float(r["median_unit_price_manwon_m2"]) - float(target["median_unit_price_manwon_m2"]))
            / max(float(target["median_unit_price_manwon_m2"]), 1.0)
            * 100.0,
            1,
        )
        age_diff = (
            int(r["building_age_2026"] - target["building_age_2026"])
            if pd.notna(r["building_age_2026"]) and pd.notna(target["building_age_2026"])
            else None
        )
        results.append(
            {
                "complex_key": r["complex_key"],
                "building_name": r["building_name"] or "(무명 단지)",
                "gu_name": r["gu_name"],
                "legal_dong_name": r["legal_dong_name"],
                "housing_type": r["housing_type"],
                "geo_precision_tier": r["geo_precision_tier"],
                "similarity_score": float(r["similarity_score"]),
                "median_unit_price_manwon_m2": float(r["median_unit_price_manwon_m2"]),
                "pred_unit_price_p50": float(r["pred_unit_price_p50"]) if pd.notna(r["pred_unit_price_p50"]) else None,
                "price_diff_vs_target_pct": price_diff_pct,
                "median_area_m2": float(r["median_area_m2"]),
                "building_age_2026": int(r["building_age_2026"]) if pd.notna(r["building_age_2026"]) else None,
                "age_diff_years": age_diff,
                "tx_count_12m": int(r["tx_count_12m"]),
                "risk_tier": r["risk_tier"],
                "risk_score": float(r["risk_score"]),
                "dist_subway_m": float(r["dist_subway_m"]) if pd.notna(r["dist_subway_m"]) else None,
            }
        )
    return results
