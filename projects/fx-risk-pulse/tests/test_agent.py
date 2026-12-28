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
    assert result["historical_1d_var95_pct"] > 0
    assert result["historical_5d_var95_pct"] > 0


def test_forecast_dates_are_future_weekdays_relative_to_report_date():
    as_of = pd.Timestamp("2026-12-28")
    dates = next_weekday_dates(pd.Timestamp("2026-12-24"), as_of=as_of, horizon=5)
    assert len(dates) == 5
    assert all(date > as_of for date in dates)
    assert all(date.weekday() < 5 for date in dates)
    assert not any((date.month, date.day) == (1, 1) for date in dates)
