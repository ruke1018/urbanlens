import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import (
    MODEL_NAMES,
    _paired_block_bootstrap,
    forecast_model,
    risk_snapshot,
    select_model,
    next_weekday_dates,
    expected_latest_fixing,
    forecast_freshness,
    calibrated_price_interval,
    create_outputs,
    walk_forward_backtest,
)


def synthetic_prices(n=1400, seed=11):
    rng = np.random.default_rng(seed)
    returns = rng.normal(0.00005, 0.004, n)
    values = 1320 * np.exp(np.cumsum(returns))
    return pd.Series(values, index=pd.bdate_range("2020-01-01", periods=n))


def test_all_candidate_models_return_finite_positive_forecasts():
    prices = synthetic_prices()
    for name in MODEL_NAMES:
        forecast = forecast_model(name, prices.iloc[:1000], horizon=5)
        assert forecast.shape == (5,)
        assert np.all(np.isfinite(forecast))
        assert np.all(forecast > 0)


def test_random_walk_is_flat():
    prices = synthetic_prices()
    forecast = forecast_model("random_walk", prices, horizon=5)
    assert np.allclose(forecast, prices.iloc[-1])


def test_block_bootstrap_detects_clear_improvement():
    baseline = np.full(80, 1.0)
    challenger = np.full(80, 0.7)
    result = _paired_block_bootstrap(baseline, challenger, iterations=500)
    assert result["probability_challenger_better"] == 1.0
    assert result["improvement_ci_low_pct"] > 0


def test_backtest_has_chronological_validation_and_holdout():
    prices = synthetic_prices()
    backtest = walk_forward_backtest(prices)
    selection = select_model(backtest)
    assert selection["validation_origins"] >= 30
    assert selection["holdout_origins"] >= 20
    assert selection["selected_model"] in MODEL_NAMES
    assert set(selection["holdout_metrics"]) == set(MODEL_NAMES)


def test_risk_snapshot_produces_valid_regime_and_var():
    prices = synthetic_prices()
    data = pd.DataFrame({
        "USD_KRW": prices,
        "VIX": 18.0,
        "US_10Y": 4.1,
        "BROAD_USD": 120.0,
    })
    result = risk_snapshot(data)
    assert result["regime"] in {"LOW", "NORMAL", "ELEVATED", "HIGH"}
    for side in ("importer_usd_payable", "exporter_usd_receivable"):
        assert result["directional_var"][side]["historical_1d_var95_pct"] > 0
        assert result["directional_var"][side]["historical_5d_var95_pct"] > 0


def test_forecast_dates_are_anchored_to_observation_not_monday_run():
    origin = pd.Timestamp("2026-12-24")
    expected = ["2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-04"]
    for run_time in ("2026-12-28T02:30:00Z", "2026-12-29T03:00:00Z"):
        dates = next_weekday_dates(origin, as_of=pd.Timestamp(run_time))
        assert [str(d.date()) for d in dates] == expected


def test_target_calendar_skips_easter_and_boxing_day():
    dates = next_weekday_dates(pd.Timestamp("2027-03-25"), horizon=2)
    assert [str(d.date()) for d in dates] == ["2027-03-30", "2027-03-31"]
    dates = next_weekday_dates(pd.Timestamp("2028-12-22"), horizon=2)
    assert [str(d.date()) for d in dates] == ["2028-12-27", "2028-12-28"]
    dates = next_weekday_dates(pd.Timestamp("2028-04-28"), horizon=1)
    assert str(dates[0].date()) == "2028-05-02"


def test_fixing_freshness_before_and_after_ecb_release():
    old = pd.Timestamp("2026-12-24")
    before = pd.Timestamp("2026-12-28T14:49:00Z")
    after = pd.Timestamp("2026-12-28T17:30:00Z")
    assert expected_latest_fixing(before) == old
    assert forecast_freshness(old, before)["freshness"] == "PASS"
    assert expected_latest_fixing(after) == pd.Timestamp("2026-12-28")
    assert forecast_freshness(old, after)["freshness"] == "STALE_WARNING"
    assert forecast_freshness(pd.Timestamp("2026-12-28"), after)["freshness"] == "PASS"
    # DST guard: local 16:00 corresponds to 14:00 UTC in summer.
    assert expected_latest_fixing(pd.Timestamp("2026-07-20T14:01:00Z")) == pd.Timestamp("2026-07-20")


def test_directional_var_uses_correct_adverse_tail_and_simple_return():
    prices = pd.Series(1300.0 * 1.001 ** np.arange(600), index=pd.bdate_range("2020-01-01", periods=600))
    up = pd.DataFrame({"USD_KRW": prices, "VIX": np.nan, "US_10Y": np.nan, "BROAD_USD": np.nan})
    risk = risk_snapshot(up)["directional_var"]
    assert np.isclose(risk["importer_usd_payable"]["historical_1d_var95_pct"], 0.1)
    assert np.isclose(risk["importer_usd_payable"]["historical_5d_var95_pct"], (1.001**5-1)*100)
    assert risk["exporter_usd_receivable"]["historical_1d_var95_pct"] == 0
    down = up.assign(USD_KRW=1300.0 * 0.999 ** np.arange(600))
    result = risk_snapshot(down)["directional_var"]
    assert np.isclose(result["exporter_usd_receivable"]["historical_1d_var95_pct"], 0.1)
    assert result["importer_usd_payable"]["historical_1d_var95_pct"] == 0


def test_interval_inverts_the_actual_denominator_error():
    point, q_pct = 1340.0, 2.0
    lo, hi = calibrated_price_interval(point, q_pct)
    assert np.isclose(abs(point-lo)/lo*100, q_pct)
    assert np.isclose(abs(point-hi)/hi*100, q_pct)
    assert lo < point < hi


def test_output_withholds_stale_forecasts_but_keeps_origin_and_risk(tmp_path):
    prices = synthetic_prices(900)
    prices.index = pd.bdate_range(end="2026-12-24", periods=len(prices))
    frame = pd.DataFrame({"USD_KRW": prices, "VIX": np.nan, "US_10Y": np.nan, "BROAD_USD": np.nan})
    stale = create_outputs(frame, tmp_path / "stale", as_of=pd.Timestamp("2026-12-29T06:00:00Z"))
    assert stale["forecast_status"] == "WITHHELD_STALE_SOURCE"
    assert stale["forecast_origin"] == "2026-12-24"
    assert stale["expected_latest_fixing"] == "2026-12-28"
    assert not stale["forecast"]
    assert pd.read_csv(tmp_path / "stale" / "forecast_5_observations.csv").empty
    assert "WITHHELD" in (tmp_path / "stale" / "latest_report.md").read_text(encoding="utf-8")
    fresh = create_outputs(frame, tmp_path / "fresh", as_of=pd.Timestamp("2026-12-28T14:49:00Z"))
    assert fresh["forecast_status"] == "PUBLISHED"
    assert fresh["forecast"][0]["date_weekday_estimate"] == "2026-12-28"
    assert fresh["forecast"][0]["horizon_observation"] == 1
    assert len(fresh["forecast"]) == 5
    assert "Importer: USD/KRW rises" in (tmp_path / "fresh" / "latest_report.md").read_text(encoding="utf-8")
