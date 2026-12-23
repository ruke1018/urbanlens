"""PHASE 6 — Exploratory Data Analysis & Inferential Statistical Modeling.

Tests Hypotheses H1, H4, and H5 using non-parametric tests (Mann-Whitney U)
and heteroskedasticity-robust Hedonic Log-Linear OLS (statsmodels HC3) + VIF diagnostics.
"""

from __future__ import annotations

import json
from typing import Any

import duckdb
import matplotlib
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import mannwhitneyu
from statsmodels.stats.outliers_influence import variance_inflation_factor

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.config import PROCESSED_DIR, PROJECT_ROOT

DB_PATH = PROCESSED_DIR / "urbanlens.duckdb"
FIGURES_DIR = PROJECT_ROOT / "experiments" / "figures"


def _fit_hedonic_ols(df: pd.DataFrame, feature_cols: list[str], model_name: str) -> tuple[dict[str, Any], pd.DataFrame]:
    sub = df.dropna(subset=["log_unit_price"] + feature_cols).copy()
    X = sm.add_constant(sub[feature_cols].astype(float))
    y = sub["log_unit_price"].astype(float)
    fit = sm.OLS(y, X).fit(cov_type="HC3")

    rows = []
    # Compute VIF on non-constant columns
    X_vals = X.values
    for i, col in enumerate(X.columns):
        vif = float(variance_inflation_factor(X_vals, i)) if col != "const" else np.nan
        coef = float(fit.params[col])
        se = float(fit.bse[col])
        ci_low, ci_high = fit.conf_int().loc[col]
        rows.append(
            {
                "model": model_name,
                "term": col,
                "coef": round(coef, 5),
                "se_hc3": round(se, 5),
                "t_stat": round(float(fit.tvalues[col]), 3),
                "p_value": float(fit.pvalues[col]),
                "ci_low": round(float(ci_low), 5),
                "ci_high": round(float(ci_high), 5),
                "pct_effect_per_unit": round((np.exp(coef) - 1.0) * 100.0, 2) if abs(coef) < 2.5 else None,
                "vif": round(vif, 2) if not np.isnan(vif) else None,
            }
        )

    summary = {
        "model": model_name,
        "n_obs": int(fit.nobs),
        "r2": round(float(fit.rsquared), 4),
        "adj_r2": round(float(fit.rsquared_adj), 4),
        "aic": round(float(fit.aic), 1),
        "f_stat": round(float(fit.fvalue), 2) if fit.fvalue is not None else None,
        "max_vif": round(float(pd.Series([r["vif"] for r in rows if r["vif"] is not None]).max()), 2),
    }
    return summary, pd.DataFrame(rows)


def run_eda_stats() -> dict[str, Any]:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH), read_only=True)
    df_sales = con.execute("SELECT * FROM mart.fact_sales_enriched").df()
    df_cm = con.execute("SELECT * FROM mart.dim_complex_profile").df()
    con.close()

    # 1. Hypothesis H1: Apt vs Villa sparsity, price level, price CV, and jeonse-to-sale ratio
    apt_cm = df_cm[df_cm["housing_type"] == "아파트"]
    vil_cm = df_cm[df_cm["housing_type"] == "연립다세대"]

    u_tx, p_tx = mannwhitneyu(apt_cm["tx_count_12m"], vil_cm["tx_count_12m"], alternative="greater")
    apt_jr = apt_cm["jeonse_to_sale_ratio"].dropna()
    vil_jr = vil_cm["jeonse_to_sale_ratio"].dropna()
    apt_jr = apt_jr[(apt_jr > 0.1) & (apt_jr < 1.5)]
    vil_jr = vil_jr[(vil_jr > 0.1) & (vil_jr < 1.5)]
    u_jr, p_jr = mannwhitneyu(vil_jr, apt_jr, alternative="greater")

    # Direct deal discount test
    dir_s = df_sales[df_sales["is_direct_deal"]]["unit_price_manwon_m2"]
    brk_s = df_sales[~df_sales["is_direct_deal"]]["unit_price_manwon_m2"]
    _, p_dir = mannwhitneyu(brk_s, dir_s, alternative="greater")

    h1_tests = {
        "apt_complex_cnt": int(len(apt_cm)),
        "villa_complex_cnt": int(len(vil_cm)),
        "apt_tx12m_median": float(apt_cm["tx_count_12m"].median()),
        "villa_tx12m_median": float(vil_cm["tx_count_12m"].median()),
        "apt_sparse_12m_rate": round(float(apt_cm["is_sparse_12m"].mean()), 4),
        "villa_sparse_12m_rate": round(float(vil_cm["is_sparse_12m"].mean()), 4),
        "tx12m_mannwhitney_p": float(p_tx),
        "apt_jeonse_ratio_median": round(float(apt_jr.median()), 4),
        "villa_jeonse_ratio_median": round(float(vil_jr.median()), 4),
        "apt_high_jeonse_gt80pct_rate": round(float((apt_jr >= 0.80).mean()), 4),
        "villa_high_jeonse_gt80pct_rate": round(float((vil_jr >= 0.80).mean()), 4),
        "jeonse_ratio_villa_gt_apt_p": float(p_jr),
        "direct_deal_share": round(float(df_sales["is_direct_deal"].mean()), 4),
        "direct_deal_median_unit_price": round(float(dir_s.median()), 2),
        "broker_deal_median_unit_price": round(float(brk_s.median()), 2),
        "broker_gt_direct_p": float(p_dir),
    }

    # 2. Prepare clean covariates for Hedonic Log-Linear OLS (H4 & H5)
    df_reg = df_sales.copy()
    df_reg["log_unit_price"] = np.log(df_reg["unit_price_manwon_m2"])
    df_reg["log_area"] = np.log(df_reg["area_m2"])
    df_reg["log_land_price"] = np.log1p(df_reg["land_price_won_m2"])
    df_reg["is_villa"] = (df_reg["housing_type"] == "연립다세대").astype(float)
    df_reg["is_direct"] = df_reg["is_direct_deal"].astype(float)
    df_reg["is_2025"] = (df_reg["deal_year"] == 2025).astype(float)
    df_reg["is_2026"] = (df_reg["deal_year"] == 2026).astype(float)
    # District dummies (baseline = 관악구 11620)
    df_reg["gu_seongdong"] = (df_reg["gu_code"] == "11200").astype(float)
    df_reg["gu_mapo"] = (df_reg["gu_code"] == "11440").astype(float)
    df_reg["gu_gangseo"] = (df_reg["gu_code"] == "11500").astype(float)
    df_reg["building_age_10y"] = df_reg["building_age"] / 10.0
    df_reg["building_age_10y_sq"] = df_reg["building_age_10y"] ** 2
    df_reg["log_living_pop"] = np.log1p(df_reg["leg_avg_living_pop"].fillna(0))
    df_reg["log_comm_sales"] = np.log1p(df_reg["leg_comm_sales_2025_eok"].fillna(0))
    df_reg["dong_flood_pct"] = df_reg["dong_flood_ratio"].fillna(0) * 100.0

    cols_full = [
        "is_villa", "gu_seongdong", "gu_mapo", "gu_gangseo",
        "log_area", "building_age_10y", "building_age_10y_sq", "floor",
        "log_land_price", "is_direct", "is_2025", "is_2026",
        "dong_flood_pct", "log_living_pop", "leg_closure_rate", "log_comm_sales",
    ]
    sum_full, coef_full = _fit_hedonic_ols(df_reg, cols_full, "OLS_Full_Market")

    # Model B: BUILDING_EXACT micro-spatial Hedonic OLS (H4 + H5 micro flood & subway distance)
    df_ex = df_reg[df_reg["geo_precision_tier"] == "BUILDING_EXACT"].copy()
    df_ex["log_dist_subway"] = np.log1p(df_ex["dist_subway_m"])
    df_ex["log_poi_500m"] = np.log1p(df_ex["poi_total_500m"].fillna(0))
    df_ex["flood_buf300_pct"] = df_ex["flood_ratio_buf300m"].fillna(0) * 100.0
    df_ex["in_flood_zone"] = df_ex["point_in_flood_zone"].astype(float)
    df_ex["log_households"] = np.log1p(df_ex["apt_households"].fillna(df_ex["apt_households"].median()))

    cols_exact = [
        "gu_seongdong", "gu_mapo", "gu_gangseo",
        "log_area", "building_age_10y", "building_age_10y_sq", "floor",
        "log_land_price", "log_households", "is_direct", "is_2025", "is_2026",
        "log_dist_subway", "subway_lines_500m", "log_poi_500m", "park_cnt_500m",
        "flood_buf300_pct", "in_flood_zone",
    ]
    sum_exact, coef_exact = _fit_hedonic_ols(df_ex, cols_exact, "OLS_Building_Exact_Spatial")

    coef_all = pd.concat([coef_full, coef_exact], ignore_index=True)
    coef_all.to_csv(PROCESSED_DIR / "hedonic_ols_coefficients.csv", index=False, encoding="utf-8-sig")

    # Plot EDA figures
    _plot_eda_charts(df_cm, coef_exact)

    out = {
        "generated_at": "2026-12-23",
        "h1_apt_vs_villa_tests": h1_tests,
        "ols_full_summary": sum_full,
        "ols_exact_summary": sum_exact,
        "key_coefficients_full": coef_full.to_dict(orient="records"),
        "key_coefficients_exact": coef_exact.to_dict(orient="records"),
    }
    (PROCESSED_DIR / "eda_statistical_results.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("[PHASE 6 EDA & STATS COMPLETE]")
    print("H1:", h1_tests)
    print("OLS Full:", sum_full)
    print("OLS Exact:", sum_exact)
    print(coef_exact[coef_exact["term"].isin(["log_dist_subway", "subway_lines_500m", "building_age_10y", "is_direct", "flood_buf300_pct", "in_flood_zone", "log_households", "log_land_price"])][["term", "coef", "t_stat", "p_value", "pct_effect_per_unit"]].to_string(index=False))
    return out


def _plot_eda_charts(df_cm: pd.DataFrame, coef_exact: pd.DataFrame) -> None:
    plt.rcParams["axes.unicode_minus"] = False

    # Chart 1: Apt vs Villa Sparsity & Jeonse-to-Sale Ratio
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    apt_jr = df_cm.loc[df_cm["housing_type"] == "아파트", "jeonse_to_sale_ratio"].dropna()
    vil_jr = df_cm.loc[df_cm["housing_type"] == "연립다세대", "jeonse_to_sale_ratio"].dropna()
    apt_jr = apt_jr[(apt_jr > 0.1) & (apt_jr < 1.3)]
    vil_jr = vil_jr[(vil_jr > 0.1) & (vil_jr < 1.3)]

    axes[0].hist(apt_jr, bins=35, alpha=0.65, label=f"Apartment (med={apt_jr.median():.2f})", color="#2563eb", density=True)
    axes[0].hist(vil_jr, bins=35, alpha=0.65, label=f"Villa/Multi-family (med={vil_jr.median():.2f})", color="#dc2626", density=True)
    axes[0].axvline(0.80, color="#111827", linestyle="--", linewidth=1.4, label="High-Risk Threshold (0.80)")
    axes[0].set_title("Jeonse-to-Sale Ratio Distribution (Apt vs Villa)")
    axes[0].set_xlabel("Jeonse-to-Sale Ratio")
    axes[0].set_ylabel("Density")
    axes[0].legend(fontsize=8)

    # Sparsity bar by district & type
    sp = df_cm.groupby(["gu_code", "housing_type"])["is_sparse_12m"].mean().unstack() * 100
    gu_labels = {"11200": "Seongdong", "11440": "Mapo", "11500": "Gangseo", "11620": "Gwanak"}
    sp.index = [gu_labels.get(i, i) for i in sp.index]
    sp.plot(kind="bar", ax=axes[1], color=["#2563eb", "#dc2626"])
    axes[1].set_title("Complexes with <3 Sales in Last 12M (%)")
    axes[1].set_ylabel("Sparse Complex Share (%)")
    axes[1].set_xticklabels(sp.index, rotation=0)
    axes[1].legend(["Apartment", "Villa/Multi-family"], fontsize=8)
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "eda_apt_vs_villa_risk.png", dpi=150)
    plt.close()

    # Chart 2: Forest plot of key HC3 OLS coefficients (BUILDING_EXACT)
    key_terms = [
        "log_land_price", "log_households", "log_dist_subway", "subway_lines_500m",
        "log_poi_500m", "park_cnt_500m", "building_age_10y", "is_direct",
        "flood_buf300_pct", "in_flood_zone", "is_2025", "is_2026",
    ]
    sub = coef_exact[coef_exact["term"].isin(key_terms)].copy()
    sub = sub.sort_values("coef")
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    y_pos = np.arange(len(sub))
    colors = ["#059669" if c > 0 else "#dc2626" for c in sub["coef"]]
    ax.errorbar(
        sub["coef"], y_pos,
        xerr=[sub["coef"] - sub["ci_low"], sub["ci_high"] - sub["coef"]],
        fmt="o", color="#1e293b", ecolor="#64748b", capsize=3, markersize=5,
    )
    ax.scatter(sub["coef"], y_pos, color=colors, zorder=3, s=40)
    ax.axvline(0, color="#111827", linestyle="--", linewidth=1)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(sub["term"], fontsize=9)
    ax.set_xlabel("Log Unit-Price Effect (HC3 Robust 95% CI)")
    ax.set_title("Hedonic OLS (BUILDING_EXACT): Physical & Spatial Price Determinants")
    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "hedonic_ols_forest.png", dpi=150)
    plt.close()


if __name__ == "__main__":
    run_eda_stats()
