"""Automated tests for PHASE 7 Zero-Leakage Feature Engineering (LSCO + PIT)."""

import numpy as np
import pandas as pd

from src.features.build_features import (
    CATEGORICAL_FEATURES_FULL,
    NUMERIC_FEATURES_FULL,
    build_features_for_split,
    load_enriched_sales,
)


def test_lsco_no_self_complex_leakage():
    df = load_enriched_sales()
    tr_raw = df[df["deal_year"] <= 2025].copy()
    ev_raw = df[df["deal_year"] >= 2026].copy()

    # Pick a single complex and perturb ONLY its train prices massively (+5.0 log)
    # Its own LSCO neighbor features MUST NOT change at all!
    sample_ck = tr_raw[tr_raw["geo_precision_tier"] == "BUILDING_EXACT"]["complex_key"].value_counts().index[0]
    tr_a, ev_a = build_features_for_split(tr_raw, ev_raw)

    tr_mod = tr_raw.copy()
    tr_mod.loc[tr_mod["complex_key"] == sample_ck, "unit_price_manwon_m2"] *= 50.0
    tr_b, ev_b = build_features_for_split(tr_mod, ev_raw)

    for col in ("log_pit_dong_lsco_price_12m", "log_h3r8_lsco_price", "log_buf500_lsco_price"):
        a_vals = ev_a.loc[ev_a["complex_key"] == sample_ck, col].values
        b_vals = ev_b.loc[ev_b["complex_key"] == sample_ck, col].values
        assert len(a_vals) > 0
        assert np.allclose(a_vals, b_vals, equal_nan=True), f"Self-complex leakage detected in {col}!"


def test_feature_columns_present_and_finite():
    df = load_enriched_sales()
    tr, ev = build_features_for_split(df[df["deal_year"] <= 2025], df[df["deal_year"] >= 2026])
    for col in NUMERIC_FEATURES_FULL + CATEGORICAL_FEATURES_FULL:
        assert col in tr.columns and col in ev.columns, f"Missing feature column: {col}"
    # Verify no infinities in numeric features
    num_vals = tr[NUMERIC_FEATURES_FULL].select_dtypes(include=[np.number]).values
    assert not np.isinf(num_vals).any(), "Infinite values found in numeric features"
