"""Automated tests for PHASE 4 Spatial Analysis Design & MAUP Experiment."""

import json
import geopandas as gpd
import pandas as pd

from src.config import PROCESSED_DIR


def test_maup_outputs_exist():
    for fname in [
        "spatial_maup_metrics.csv",
        "spatial_maup_results.json",
        "complex_spatial_features_exact.csv",
        "h3_res8_pilot.geojson",
    ]:
        p = PROCESSED_DIR / fname
        assert p.exists() and p.stat().st_size > 0, f"Missing PHASE 4 output: {fname}"


def test_maup_experiment_structure_and_spatial_validity():
    res = json.loads((PROCESSED_DIR / "spatial_maup_results.json").read_text(encoding="utf-8"))
    assert res["n_exact_complexes"] > 500
    assert res["train_n"] > 10_000 and res["test_n"] > 3_000

    metrics = pd.read_csv(PROCESSED_DIR / "spatial_maup_metrics.csv")
    assert len(metrics) == 7
    # Spatial features must meaningfully reduce residual Moran's I vs Physical-Only M0
    m0 = metrics.loc[metrics["model_spec"] == "M0_Physical_Only"].iloc[0]
    m5 = metrics.loc[metrics["model_spec"] == "M5_Hybrid_Buf_H3R8_Adm"].iloc[0]
    assert m0["resid_morans_i"] > 0.2, "Expected significant spatial autocorrelation in M0 residuals (H3)"
    assert m5["test_mdape_pct"] < m0["test_mdape_pct"], "Hybrid spatial features should improve MdAPE over M0"
    assert m5["resid_morans_i"] < m0["resid_morans_i"], "Hybrid spatial features should absorb spatial autocorrelation"


def test_h3_res8_geojson_valid():
    gdf = gpd.read_file(PROCESSED_DIR / "h3_res8_pilot.geojson")
    assert len(gdf) > 50
    assert gdf.crs.to_epsg() == 4326
    assert gdf.geometry.is_valid.all()
