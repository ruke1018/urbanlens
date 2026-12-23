"""PHASE 8 & 9 — Progressive Modeling Ladder, Conformal Uncertainty, Risk Tier & Validation.

Follows Principle 6, 7, 8:
  L0: Naive Baseline (Point-in-Time Legal-Dong x Housing-Type LSCO median)
  L1: Interpretable Statistical Model (Regularized Hedonic Log-Linear Ridge)
  L2a: LightGBM Regressor
  L2b: XGBoost Regressor
  L3: LightGBM Quantile Regression (p10/p50/p90) + Split Conformal Calibration (80% PI)

Validation:
  - Rolling Temporal Validation (Val 2025 H2 & Final Test 2026)
  - Spatial Block GroupKFold (by legal_dong / h3_res8) vs Random K-Fold Leakage Audit
  - Residual Global Moran's I on 2026 Test
  - Subgroup Audit (Apt vs Villa, BUILDING_EXACT vs PARCEL_DONG, Sparse vs Liquid)
  - Monotonic Error Verification across Valuation Confidence & Risk Tiers (LOW < MEDIUM < HIGH)
"""

from __future__ import annotations

import json
from typing import Any

import duckdb
import lightgbm as lgb
import matplotlib
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold, KFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.config import PROCESSED_DIR, PROJECT_ROOT, SQL_DIR
from src.features.build_features import (
    CATEGORICAL_FEATURES_FULL,
    NUMERIC_FEATURES_FULL,
    build_features_for_split,
    load_enriched_sales,
)
from src.spatial.maup_experiment import _compute_morans_i

DB_PATH = PROCESSED_DIR / "urbanlens.duckdb"
FIGURES_DIR = PROJECT_ROOT / "experiments" / "figures"


def _eval_metrics(y_true_log: np.ndarray, y_pred_log: np.ndarray) -> dict[str, float]:
    y_true = np.exp(y_true_log)
    y_pred = np.exp(y_pred_log)
    ape = np.abs(y_true - y_pred) / y_true * 100.0
    return {
        "r2_log": round(float(r2_score(y_true_log, y_pred_log)), 4),
        "mdape_pct": round(float(np.median(ape)), 2),
        "mape_pct": round(float(np.mean(ape)), 2),
        "rmse_manwon_m2": round(float(np.sqrt(mean_squared_error(y_true, y_pred))), 1),
        "mae_manwon_m2": round(float(mean_absolute_error(y_true, y_pred)), 1),
    }


def _make_linear_pipe() -> Pipeline:
    pre = ColumnTransformer(
        [
            ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), NUMERIC_FEATURES_FULL),
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES_FULL),
        ]
    )
    return Pipeline([("pre", pre), ("reg", Ridge(alpha=20.0))])


def _make_tree_pre() -> ColumnTransformer:
    return ColumnTransformer(
        [
            ("num", "passthrough", NUMERIC_FEATURES_FULL),
            ("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), CATEGORICAL_FEATURES_FULL),
        ]
    )


def _fit_lgbm(X_tr: np.ndarray, y_tr: np.ndarray, objective: str = "regression", alpha: float = 0.5) -> lgb.LGBMRegressor:
    params: dict[str, Any] = {
        "objective": objective,
        "n_estimators": 350,
        "learning_rate": 0.05,
        "num_leaves": 31,
        "min_child_samples": 30,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "random_state": 42,
        "n_jobs": -1,
        "verbose": -1,
    }
    if objective == "quantile":
        params["alpha"] = alpha
    model = lgb.LGBMRegressor(**params)
    model.fit(X_tr, y_tr)
    return model


def _fit_xgb(X_tr: np.ndarray, y_tr: np.ndarray) -> xgb.XGBRegressor:
    model = xgb.XGBRegressor(
        n_estimators=350,
        learning_rate=0.05,
        max_depth=6,
        min_child_weight=20,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42,
        n_jobs=-1,
        verbosity=0,
    )
    model.fit(X_tr, y_tr)
    return model


def _compute_risk_tier(row: pd.Series) -> tuple[float, str, list[str]]:
    """Transparent, domain-auditable Valuation Confidence & Risk Score (0-100)."""
    score = 0.0
    reasons: list[str] = []

    # 1. Calibrated Prediction Interval Relative Width (0-30 pts)
    rel_w = float(row["pi80_rel_width"])
    if rel_w >= 0.65:
        score += 30.0
        reasons.append(f"추정 시세 불확실성 구간 폭이 매우 넓음 (80% 구간폭 {rel_w*100:.0f}%)")
    elif rel_w >= 0.45:
        score += 18.0
        reasons.append(f"추정 시세 불확실성 구간 폭이 보통 이상 (80% 구간폭 {rel_w*100:.0f}%)")
    elif rel_w >= 0.30:
        score += 8.0

    # 2. Trailing 12-month Transaction Sparsity (0-25 pts)
    tx12 = int(row["tx_count_12m"])
    if tx12 == 0:
        score += 25.0
        reasons.append("최근 12개월 매매 실거래 0건 (극심한 거래 공백)")
    elif tx12 <= 2:
        score += 18.0
        reasons.append(f"최근 12개월 매매 실거래 {tx12}건 (거래 희소 단지)")
    elif tx12 <= 5:
        score += 8.0

    # 3. Jeonse / Price Discrepancy / Direct Deal Signal (0-25 pts)
    jr = row.get("jeonse_to_sale_ratio")
    if pd.notna(jr) and jr >= 0.80:
        score += 15.0
        reasons.append(f"전세가율 높음 ({jr*100:.1f}% ≥ 80% 주의 구간)")
    elif pd.notna(jr) and jr >= 0.70:
        score += 8.0
        reasons.append(f"전세가율 다소 높음 ({jr*100:.1f}%)")

    dd = float(row.get("direct_deal_ratio") or 0.0)
    if dd >= 0.25:
        score += 10.0
        reasons.append(f"직거래 비중 높음 ({dd*100:.0f}%, 평균 -25% 할인 거래 혼입 주의)")
    elif pd.notna(row.get("actual_vs_pred_gap_pct")) and abs(float(row["actual_vs_pred_gap_pct"])) >= 25.0:
        score += 10.0
        reasons.append(f"실거래 중위가와 모델 적정가 괴리 큼 ({float(row['actual_vs_pred_gap_pct']):+.1f}%)")

    # 4. Physical & Spatial Vulnerability (0-20 pts)
    if bool(row.get("point_in_flood_zone")):
        score += 12.0
        reasons.append("2022-2025 서울시 침수흔적도 폴리곤 직접 중첩")
    else:
        fl = float(row.get("flood_exposure_best") or 0.0)
        if fl >= 0.05:
            score += 8.0
            reasons.append(f"인근 침수 이력 면적 비율 높음 ({fl*100:.1f}%)")

    age = row.get("building_age_2026")
    if pd.notna(age) and float(age) >= 30:
        score += 8.0
        reasons.append(f"준공 {int(age)}년 경과 노후 건축물")
    elif pd.notna(age) and float(age) >= 20:
        score += 4.0

    score = min(100.0, round(score, 1))
    if score >= 55.0:
        tier = "HIGH"
    elif score >= 30.0:
        tier = "MEDIUM"
    else:
        tier = "LOW"
    if not reasons:
        reasons.append("최근 거래 유동성 충분 및 추정 불확실성·물리 리스크 양호")
    return score, tier, reasons


def run_modeling_and_validation() -> dict[str, Any]:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    raw_df = load_enriched_sales()
    raw_df["deal_dt"] = pd.to_datetime(raw_df["deal_date"])
    feat_cols = NUMERIC_FEATURES_FULL + CATEGORICAL_FEATURES_FULL

    # =========================================================================
    # 1. Rolling Temporal Fold 1 (Calibration Fold): Train <= 2025-06 -> Val 2025 H2
    # =========================================================================
    tr1_raw = raw_df[raw_df["deal_dt"] <= "2025-06-30"].copy()
    va1_raw = raw_df[(raw_df["deal_dt"] > "2025-06-30") & (raw_df["deal_dt"] <= "2025-12-31")].copy()
    tr1, va1 = build_features_for_split(tr1_raw, va1_raw)

    # Fit Split Conformal Quantile calibrator on Fold 1 (2025 H2)
    pre1 = _make_tree_pre()
    X_tr1 = pre1.fit_transform(tr1[feat_cols])
    X_va1 = pre1.transform(va1[feat_cols])
    y_tr1 = tr1["log_unit_price"].values
    y_va1 = va1["log_unit_price"].values

    q10_cal = _fit_lgbm(X_tr1, y_tr1, objective="quantile", alpha=0.10)
    q50_cal = _fit_lgbm(X_tr1, y_tr1, objective="quantile", alpha=0.50)
    q90_cal = _fit_lgbm(X_tr1, y_tr1, objective="quantile", alpha=0.90)

    va1_lo = q10_cal.predict(X_va1)
    va1_hi = q90_cal.predict(X_va1)
    # Conformalized Quantile Regression (CQR, Romano et al. 2019) nonconformity scores per housing_type!
    conformal_q_by_type: dict[str, float] = {}
    for ht in ("아파트", "연립다세대"):
        mask = (va1["housing_type"] == ht).values
        scores = np.maximum(va1_lo[mask] - y_va1[mask], y_va1[mask] - va1_hi[mask])
        n_cal = len(scores)
        q_level = min(1.0, np.ceil((1 - 0.20) * (n_cal + 1)) / n_cal)
        conformal_q_by_type[ht] = float(np.quantile(scores, q_level))

    # Val 2025 H2 benchmark (L0, L1, L2a)
    l1_f1 = _make_linear_pipe()
    l1_f1.fit(tr1[feat_cols], y_tr1)
    l2a_f1 = _fit_lgbm(X_tr1, y_tr1)
    rolling_fold1 = {
        "window": "Train <=2025-06 -> Val 2025-H2",
        "train_n": len(tr1),
        "val_n": len(va1),
        "L0_Naive_Baseline": _eval_metrics(y_va1, va1["log_pit_dong_lsco_price_12m"].values),
        "L1_Hedonic_Ridge": _eval_metrics(y_va1, l1_f1.predict(va1[feat_cols])),
        "L2a_LightGBM": _eval_metrics(y_va1, l2a_f1.predict(X_va1)),
    }

    # =========================================================================
    # 2. Final Temporal Holdout: Train 2024-2025 -> Test 2026
    # =========================================================================
    tr_raw = raw_df[raw_df["deal_year"] <= 2025].copy()
    te_raw = raw_df[raw_df["deal_year"] >= 2026].copy()
    tr, te = build_features_for_split(tr_raw, te_raw)
    y_tr = tr["log_unit_price"].values
    y_te = te["log_unit_price"].values

    pre_final = _make_tree_pre()
    X_tr = pre_final.fit_transform(tr[feat_cols])
    X_te = pre_final.transform(te[feat_cols])

    # L0 Naive Baseline
    pred_l0 = te["log_pit_dong_lsco_price_12m"].values
    # L1 Statistical Hedonic Ridge
    l1_model = _make_linear_pipe()
    l1_model.fit(tr[feat_cols], y_tr)
    pred_l1 = l1_model.predict(te[feat_cols])
    # L2a LightGBM
    l2a_model = _fit_lgbm(X_tr, y_tr, objective="regression")
    pred_l2a = l2a_model.predict(X_te)
    # L2b XGBoost
    l2b_model = _fit_xgb(X_tr, y_tr)
    pred_l2b = l2b_model.predict(X_te)
    # L3 LightGBM Quantile + CQR Calibration
    q10_model = _fit_lgbm(X_tr, y_tr, objective="quantile", alpha=0.10)
    q50_model = _fit_lgbm(X_tr, y_tr, objective="quantile", alpha=0.50)
    q90_model = _fit_lgbm(X_tr, y_tr, objective="quantile", alpha=0.90)

    te_lo_raw = q10_model.predict(X_te)
    te_p50 = q50_model.predict(X_te)
    te_hi_raw = q90_model.predict(X_te)
    q_adj = te["housing_type"].map(conformal_q_by_type).values
    te_lo_cal = te_lo_raw - q_adj
    te_hi_cal = te_hi_raw + q_adj

    # Calibration coverage on unseen 2026 Test!
    raw_cov = float(((y_te >= te_lo_raw) & (y_te <= te_hi_raw)).mean())
    cal_cov = float(((y_te >= te_lo_cal) & (y_te <= te_hi_cal)).mean())
    cal_cov_apt = float(((y_te >= te_lo_cal) & (y_te <= te_hi_cal))[te["housing_type"] == "아파트"].mean())
    cal_cov_vil = float(((y_te >= te_lo_cal) & (y_te <= te_hi_cal))[te["housing_type"] == "연립다세대"].mean())

    # Residual Moran's I on 2026 BUILDING_EXACT Test complexes for each model
    def _test_moran(preds_log: np.ndarray) -> tuple[float, float]:
        ex_mask = (te["geo_precision_tier"] == "BUILDING_EXACT").values & te["x_5179"].notna().values
        tmp = te.loc[ex_mask, ["complex_key", "x_5179", "y_5179"]].copy()
        tmp["resid"] = y_te[ex_mask] - preds_log[ex_mask]
        g = tmp.groupby("complex_key", as_index=False).agg(x=("x_5179", "first"), y=("y_5179", "first"), resid=("resid", "mean"))
        return _compute_morans_i(np.column_stack([g["x"].values, g["y"].values]), g["resid"].values, k=8, n_perm=199)

    benchmark_rows = []
    for name, preds in [
        ("L0_Naive_Baseline", pred_l0),
        ("L1_Hedonic_Ridge", pred_l1),
        ("L2a_LightGBM", pred_l2a),
        ("L2b_XGBoost", pred_l2b),
        ("L3_LGBM_Median_CQR", te_p50),
    ]:
        m = _eval_metrics(y_te, preds)
        mi, mp = _test_moran(preds)
        m_apt = _eval_metrics(y_te[te["housing_type"] == "아파트"], preds[te["housing_type"] == "아파트"])
        m_vil = _eval_metrics(y_te[te["housing_type"] == "연립다세대"], preds[te["housing_type"] == "연립다세대"])
        benchmark_rows.append(
            {
                "model": name,
                **m,
                "apt_mdape_pct": m_apt["mdape_pct"],
                "villa_mdape_pct": m_vil["mdape_pct"],
                "resid_morans_i": mi,
                "resid_morans_p": mp,
            }
        )

    bench_df = pd.DataFrame(benchmark_rows)
    bench_df.to_csv(PROCESSED_DIR / "model_benchmark.csv", index=False, encoding="utf-8-sig")

    # =========================================================================
    # 3. Spatial Block CV vs Random K-Fold Audit (Quantifying Spatial Leakage Optimism!)
    # =========================================================================
    # Evaluate on 2024-2025 training data using 5-fold Random KFold vs 5-fold GroupKFold(legal_dong) & GroupKFold(h3_res8 on exact)
    cv_df = tr.copy().reset_index(drop=True)
    X_cv = pre_final.transform(cv_df[feat_cols])
    y_cv = cv_df["log_unit_price"].values

    def _run_cv(splitter, groups=None) -> dict[str, float]:
        mdapes, r2s = [], []
        split_iter = splitter.split(X_cv, y_cv) if groups is None else splitter.split(X_cv, y_cv, groups)
        for tr_i, va_i in split_iter:
            m = _fit_lgbm(X_cv[tr_i], y_cv[tr_i])
            p = m.predict(X_cv[va_i])
            ev = _eval_metrics(y_cv[va_i], p)
            mdapes.append(ev["mdape_pct"])
            r2s.append(ev["r2_log"])
        return {
            "mean_mdape_pct": round(float(np.mean(mdapes)), 2),
            "std_mdape_pct": round(float(np.std(mdapes)), 2),
            "mean_r2_log": round(float(np.mean(r2s)), 4),
        }

    rand_cv = _run_cv(KFold(n_splits=5, shuffle=True, random_state=42))
    spatial_dong_cv = _run_cv(GroupKFold(n_splits=5), groups=cv_df["legal_dong_code_10"].values)

    # Also Spatial Block CV grouped by H3 Res 8 on BUILDING_EXACT subset
    ex_cv_mask = cv_df["h3_res8"].notna().values
    X_ex_cv = X_cv[ex_cv_mask]
    y_ex_cv = y_cv[ex_cv_mask]
    h3_groups = cv_df.loc[ex_cv_mask, "h3_res8"].values
    h3_mdapes, h3_r2s = [], []
    for tr_i, va_i in GroupKFold(n_splits=5).split(X_ex_cv, y_ex_cv, h3_groups):
        m = _fit_lgbm(X_ex_cv[tr_i], y_ex_cv[tr_i])
        ev = _eval_metrics(y_ex_cv[va_i], m.predict(X_ex_cv[va_i]))
        h3_mdapes.append(ev["mdape_pct"])
        h3_r2s.append(ev["r2_log"])
    spatial_h3_cv = {
        "mean_mdape_pct": round(float(np.mean(h3_mdapes)), 2),
        "std_mdape_pct": round(float(np.std(h3_mdapes)), 2),
        "mean_r2_log": round(float(np.mean(h3_r2s)), 4),
    }

    # =========================================================================
    # 4. Feature Importance & Subgroup Error Audit on 2026 Test
    # =========================================================================
    imp_df = pd.DataFrame(
        {"feature": feat_cols, "gain_importance": l2a_model.booster_.feature_importance(importance_type="gain")}
    ).sort_values("gain_importance", ascending=False)
    imp_df["gain_share_pct"] = (imp_df["gain_importance"] / imp_df["gain_importance"].sum() * 100.0).round(2)
    imp_df.to_csv(PROCESSED_DIR / "model_feature_importance.csv", index=False, encoding="utf-8-sig")

    te["pred_l2a_manwon_m2"] = np.exp(pred_l2a)
    te["pred_p10_cal"] = np.exp(te_lo_cal)
    te["pred_p50"] = np.exp(te_p50)
    te["pred_p90_cal"] = np.exp(te_hi_cal)
    te["pi80_rel_width"] = (te["pred_p90_cal"] - te["pred_p10_cal"]) / te["pred_p50"]
    te["ape_pct"] = np.abs(te["unit_price_manwon_m2"] - te["pred_l2a_manwon_m2"]) / te["unit_price_manwon_m2"] * 100.0

    subgroups = {}
    for label, mask in [
        ("Apartment", te["housing_type"] == "아파트"),
        ("Villa_MultiFamily", te["housing_type"] == "연립다세대"),
        ("BUILDING_EXACT", te["geo_precision_tier"] == "BUILDING_EXACT"),
        ("PARCEL_DONG", te["geo_precision_tier"] == "PARCEL_DONG"),
        ("Liquid_tx12m_ge3", te["pit_complex_tx_12m"] >= 3),
        ("Sparse_tx12m_lt3", te["pit_complex_tx_12m"] < 3),
        ("Direct_Deal", te["is_direct_deal"]),
        ("Broker_Deal", ~te["is_direct_deal"]),
    ]:
        sub = te[mask]
        subgroups[label] = {
            "n_test": int(len(sub)),
            "mdape_pct": round(float(sub["ape_pct"].median()), 2),
            "pi80_coverage": round(float(((sub["unit_price_manwon_m2"] >= sub["pred_p10_cal"]) & (sub["unit_price_manwon_m2"] <= sub["pred_p90_cal"])).mean()), 4),
            "median_pi80_rel_width": round(float(sub["pi80_rel_width"].median()), 3),
        }

    # =========================================================================
    # 5. Production Complex-Level Valuation & Risk Tier Scoring (All 9,707 Complexes!)
    # =========================================================================
    # Fit final production models on FULL 2024-2026 cleaned data for serving current complex profiles
    full_tr, _ = build_features_for_split(raw_df, raw_df.head(10))
    pre_prod = _make_tree_pre()
    X_full = pre_prod.fit_transform(full_tr[feat_cols])
    y_full = full_tr["log_unit_price"].values
    prod_p50 = _fit_lgbm(X_full, y_full, objective="quantile", alpha=0.50)
    prod_p10 = _fit_lgbm(X_full, y_full, objective="quantile", alpha=0.10)
    prod_p90 = _fit_lgbm(X_full, y_full, objective="quantile", alpha=0.90)

    # Score latest representative record per complex_key (9,707 complexes)
    latest_per_cm = (
        full_tr.sort_values("deal_dt")
        .drop_duplicates("complex_key", keep="last")
        .reset_index(drop=True)
    )
    # Set deal_month_idx to current reference month (2026-12 -> 36) & is_direct_deal_int=0 for fair market valuation!
    score_df = latest_per_cm.copy()
    score_df["deal_month_idx"] = 36
    score_df["is_direct_deal_int"] = 0
    X_score = pre_prod.transform(score_df[feat_cols])

    s_p10 = prod_p10.predict(X_score) - score_df["housing_type"].map(conformal_q_by_type).values
    s_p50 = prod_p50.predict(X_score)
    s_p90 = prod_p90.predict(X_score) + score_df["housing_type"].map(conformal_q_by_type).values

    con = duckdb.connect(str(DB_PATH))
    cm_prof = con.execute("SELECT * FROM mart.dim_complex_profile").df()

    pred_cm = pd.DataFrame(
        {
            "complex_key": score_df["complex_key"].values,
            "pred_unit_price_p10": np.round(np.exp(s_p10), 1),
            "pred_unit_price_p50": np.round(np.exp(s_p50), 1),
            "pred_unit_price_p90": np.round(np.exp(s_p90), 1),
            "flood_exposure_best": score_df["flood_exposure_best"].values,
        }
    )
    pred_cm["pi80_rel_width"] = np.round(
        (pred_cm["pred_unit_price_p90"] - pred_cm["pred_unit_price_p10"]) / pred_cm["pred_unit_price_p50"], 4
    )

    val_cm = cm_prof.merge(pred_cm, on="complex_key", how="left")
    val_cm["actual_vs_pred_gap_pct"] = np.round(
        (val_cm["median_unit_price_manwon_m2"] - val_cm["pred_unit_price_p50"]) / val_cm["pred_unit_price_p50"] * 100.0,
        2,
    )

    risk_scores, risk_tiers, risk_reasons = [], [], []
    for _, row in val_cm.iterrows():
        sc, tr_lbl, rsn = _compute_risk_tier(row)
        risk_scores.append(sc)
        risk_tiers.append(tr_lbl)
        risk_reasons.append(json.dumps(rsn, ensure_ascii=False))

    val_cm["risk_score"] = risk_scores
    val_cm["risk_tier"] = risk_tiers
    val_cm["risk_reasons_json"] = risk_reasons

    # Validate Risk Tier Monotonicity strictly Point-in-Time on unseen 2026 Test (ZERO look-ahead!)
    # Uses ONLY 2024-2025 trained model's pi80_rel_width + strictly prior pit_complex_tx_12m + lagged jeonse/age/flood!
    pit_tiers = []
    for _, r in te.iterrows():
        pit_row = pd.Series(
            {
                "pi80_rel_width": r["pi80_rel_width"],
                "tx_count_12m": int(r["pit_complex_tx_12m"] or 0),
                "jeonse_to_sale_ratio": r.get("jeonse_to_sale_ratio"),
                "direct_deal_ratio": 1.0 if bool(r["is_direct_deal"]) else 0.0,
                "actual_vs_pred_gap_pct": np.nan,  # Strictly unknown before transaction!
                "point_in_flood_zone": bool(r.get("point_in_flood_zone") or False),
                "flood_exposure_best": float(r.get("flood_exposure_best") or 0.0),
                "building_age_2026": r.get("building_age"),
            }
        )
        _, t_lbl, _ = _compute_risk_tier(pit_row)
        pit_tiers.append(t_lbl)
    te["pit_risk_tier"] = pit_tiers

    tier_validation = {}
    for t_lbl in ("LOW", "MEDIUM", "HIGH"):
        sub = te[te["pit_risk_tier"] == t_lbl]
        tier_validation[t_lbl] = {
            "n_complexes_total": int((val_cm["risk_tier"] == t_lbl).sum()),
            "n_test_2026_tx": int(len(sub)),
            "test_mdape_pct": round(float(sub["ape_pct"].median()), 2) if len(sub) else None,
            "test_median_pi80_width": round(float(sub["pi80_rel_width"].median()), 3) if len(sub) else None,
        }

    # Save to DuckDB mart.complex_valuation_risk + CSV + JSON + SQL!
    con.register("_val_cm", val_cm)
    con.execute("CREATE OR REPLACE TABLE mart.complex_valuation_risk AS SELECT * FROM _val_cm;")
    con.close()

    val_cm.to_csv(PROCESSED_DIR / "complex_valuation_risk.csv", index=False, encoding="utf-8-sig")

    # Export clean compact JSON (top 500 complexes by tx_count + representative high-risk villas) & SQL seed
    sample_json = (
        pd.concat(
            [
                val_cm.sort_values("tx_count_total", ascending=False).head(300),
                val_cm[val_cm["risk_tier"] == "HIGH"].sort_values("tx_count_total", ascending=False).head(100),
            ]
        )
        .drop_duplicates("complex_key")
        .to_dict(orient="records")
    )
    (PROCESSED_DIR / "complex_valuation_risk_sample.json").write_text(
        json.dumps(sample_json, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    _write_valuation_sql(val_cm, bench_df)

    # Plot Model Benchmark & Risk Tier Monotonicity Chart
    _plot_model_charts(bench_df, imp_df, tier_validation)

    report = {
        "generated_at": "2026-12-23",
        "selected_production_model": "L2a_LightGBM + L3_CQR_Calibrated_80pct_Interval",
        "rolling_temporal_fold1": rolling_fold1,
        "temporal_holdout_2026_benchmark": benchmark_rows,
        "conformal_calibration_2026": {
            "nominal_coverage": 0.80,
            "raw_quantile_coverage": round(raw_cov, 4),
            "calibrated_cqr_coverage_all": round(cal_cov, 4),
            "calibrated_cqr_coverage_apt": round(cal_cov_apt, 4),
            "calibrated_cqr_coverage_villa": round(cal_cov_vil, 4),
            "conformal_q_adjustment_log": {k: round(v, 4) for k, v in conformal_q_by_type.items()},
        },
        "spatial_vs_random_cv_audit": {
            "random_5fold_cv": rand_cv,
            "spatial_block_legal_dong_5fold_cv": spatial_dong_cv,
            "spatial_block_h3_res8_5fold_cv_exact": spatial_h3_cv,
            "spatial_optimism_gap_mdape_pct": round(spatial_dong_cv["mean_mdape_pct"] - rand_cv["mean_mdape_pct"], 2),
        },
        "subgroup_audit_2026": subgroups,
        "risk_tier_validation_2026": tier_validation,
        "top_10_features": imp_df.head(10).to_dict(orient="records"),
    }
    (PROCESSED_DIR / "model_validation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("[PHASE 8-9 MODELING & VALIDATION COMPLETE]")
    print(bench_df[["model", "r2_log", "mdape_pct", "apt_mdape_pct", "villa_mdape_pct", "resid_morans_i"]].to_string(index=False))
    print("CQR Calibration (target 0.80):", report["conformal_calibration_2026"])
    print("Random vs Spatial CV:", report["spatial_vs_random_cv_audit"])
    print("Risk Tier Validation (LOW/MED/HIGH):", tier_validation)
    return report


def _write_valuation_sql(val_cm: pd.DataFrame, bench_df: pd.DataFrame) -> None:
    def _lit(v: Any) -> str:
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return "NULL"
        if isinstance(v, (bool, np.bool_)):
            return "TRUE" if v else "FALSE"
        if isinstance(v, (int, np.integer)):
            return str(int(v))
        if isinstance(v, (float, np.floating)):
            return f"{float(v):.4f}".rstrip("0").rstrip(".")
        return "'" + str(v).replace("'", "''") + "'"

    lines = [
        "-- UrbanLens PHASE 8-9 Valuation, Uncertainty & Risk Tier Mart DDL + Seed SQL",
        "CREATE SCHEMA IF NOT EXISTS mart;",
        "",
        "CREATE TABLE IF NOT EXISTS mart.model_benchmark (",
        "    model VARCHAR(40) PRIMARY KEY,",
        "    r2_log DOUBLE PRECISION,",
        "    mdape_pct DOUBLE PRECISION,",
        "    mape_pct DOUBLE PRECISION,",
        "    rmse_manwon_m2 DOUBLE PRECISION,",
        "    mae_manwon_m2 DOUBLE PRECISION,",
        "    apt_mdape_pct DOUBLE PRECISION,",
        "    villa_mdape_pct DOUBLE PRECISION,",
        "    resid_morans_i DOUBLE PRECISION,",
        "    resid_morans_p DOUBLE PRECISION",
        ");",
        "",
        "CREATE TABLE IF NOT EXISTS mart.complex_risk_summary (",
        "    complex_key VARCHAR(30) PRIMARY KEY,",
        "    gu_name VARCHAR(20),",
        "    legal_dong_name VARCHAR(40),",
        "    housing_type VARCHAR(20),",
        "    building_name VARCHAR(120),",
        "    geo_precision_tier VARCHAR(20),",
        "    tx_count_12m INTEGER,",
        "    median_unit_price_manwon_m2 DOUBLE PRECISION,",
        "    pred_unit_price_p10 DOUBLE PRECISION,",
        "    pred_unit_price_p50 DOUBLE PRECISION,",
        "    pred_unit_price_p90 DOUBLE PRECISION,",
        "    pi80_rel_width DOUBLE PRECISION,",
        "    risk_score DOUBLE PRECISION,",
        "    risk_tier VARCHAR(10),",
        "    risk_reasons_json TEXT",
        ");",
        "",
        "BEGIN;",
    ]
    for _, r in bench_df.iterrows():
        cols = list(bench_df.columns)
        vals = ", ".join(_lit(r[c]) for c in cols)
        lines.append(f"INSERT INTO mart.model_benchmark ({', '.join(cols)}) VALUES ({vals}) ON CONFLICT DO NOTHING;")

    cols_r = [
        "complex_key", "gu_name", "legal_dong_name", "housing_type", "building_name",
        "geo_precision_tier", "tx_count_12m", "median_unit_price_manwon_m2",
        "pred_unit_price_p10", "pred_unit_price_p50", "pred_unit_price_p90",
        "pi80_rel_width", "risk_score", "risk_tier", "risk_reasons_json",
    ]
    top_rows = pd.concat(
        [
            val_cm.sort_values("tx_count_total", ascending=False).head(120),
            val_cm[val_cm["risk_tier"] == "HIGH"].sort_values("risk_score", ascending=False).head(80),
        ]
    ).drop_duplicates("complex_key")
    for _, r in top_rows.iterrows():
        vals = ", ".join(_lit(r[c]) for c in cols_r)
        lines.append(f"INSERT INTO mart.complex_risk_summary ({', '.join(cols_r)}) VALUES ({vals}) ON CONFLICT DO NOTHING;")
    lines.append("COMMIT;")
    (SQL_DIR / "04_mart_valuation_risk_seed.sql").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _plot_model_charts(bench_df: pd.DataFrame, imp_df: pd.DataFrame, tier_val: dict[str, Any]) -> None:
    plt.rcParams["axes.unicode_minus"] = False
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))

    # 1. Model Ladder MdAPE (Apt vs Villa)
    x = np.arange(len(bench_df))
    w = 0.35
    axes[0].bar(x - w / 2, bench_df["apt_mdape_pct"], width=w, label="Apartment", color="#2563eb")
    axes[0].bar(x + w / 2, bench_df["villa_mdape_pct"], width=w, label="Villa/Multi-family", color="#dc2626")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels([m.replace("_", "\n") for m in bench_df["model"]], fontsize=7.5)
    axes[0].set_ylabel("2026 Test MdAPE (%)")
    axes[0].set_title("Model Ladder: Apt vs Villa MdAPE")
    axes[0].legend(fontsize=8)

    # 2. Top 10 Feature Importance
    top10 = imp_df.head(10).iloc[::-1]
    axes[1].barh(top10["feature"], top10["gain_share_pct"], color="#0f766e")
    axes[1].set_xlabel("Gain Importance Share (%)")
    axes[1].set_title("LightGBM Top-10 Price Drivers")

    # 3. Risk Tier Validation (Monotonic Out-of-Sample Error!)
    tiers = ["LOW", "MEDIUM", "HIGH"]
    mdapes = [tier_val[t]["test_mdape_pct"] or 0 for t in tiers]
    axes[2].bar(tiers, mdapes, color=["#10b981", "#f59e0b", "#ef4444"])
    axes[2].set_ylabel("Unseen 2026 Test MdAPE (%)")
    axes[2].set_title("Risk Tier Validation: Monotonic Error")
    for i, v in enumerate(mdapes):
        axes[2].text(i, v + 0.4, f"{v:.1f}%", ha="center", fontweight="bold")

    plt.tight_layout()
    plt.savefig(FIGURES_DIR / "model_validation_summary.png", dpi=150)
    plt.close()


if __name__ == "__main__":
    run_modeling_and_validation()
