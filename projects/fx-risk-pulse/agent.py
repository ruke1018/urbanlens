from __future__ import annotations

import argparse
import io
import json
import math
import os
from pathlib import Path
from dateutil.easter import easter
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FRED = {
    "VIX": "VIXCLS",
    "US_10Y": "DGS10",
    "BROAD_USD": "DTWEXBGS",
}
MODEL_NAMES = ("random_walk", "drift_60", "mean_reversion_60", "fourier_ridge", "autoregressive_ridge")
MODEL_LABELS = {
    "random_walk": "Random walk (benchmark)",
    "drift_60": "60-day drift",
    "mean_reversion_60": "60-day mean reversion",
    "fourier_ridge": "Fourier Ridge",
    "autoregressive_ridge": "Autoregressive Ridge",
}
HORIZON = 5
MIN_TRAIN = 500
BACKTEST_LOOKBACK = 1260
ORIGIN_STEP = 5


def fetch_ecb_usd_krw(start_date: str = "2010-01-01") -> pd.Series:
    end_date = pd.Timestamp.now(tz="Europe/Brussels").date().isoformat()
    url = f"https://api.frankfurter.dev/v1/{start_date}..{end_date}?from=USD&to=KRW"
    response = requests.get(url, timeout=(10, 45), headers={"User-Agent": "FX-Risk-Pulse/1.0"})
    response.raise_for_status()
    payload = response.json()
    rates = payload.get("rates", {})
    values = {
        pd.Timestamp(date): float(value["KRW"])
        for date, value in rates.items()
        if isinstance(value, dict) and value.get("KRW") is not None
    }
    if not values:
        raise ValueError("ECB/Frankfurter returned no USD/KRW observations")
    return pd.Series(values, name="USD_KRW", dtype=float).sort_index()


def fetch_fred_series(series_id: str, timeout: tuple[int, int] = (10, 20)) -> pd.Series:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    response = requests.get(url, timeout=timeout, headers={"User-Agent": "FX-Risk-Pulse/1.0"})
    response.raise_for_status()
    frame = pd.read_csv(io.StringIO(response.text))
    if frame.shape[1] < 2:
        raise ValueError(f"Unexpected FRED response for {series_id}: {frame.columns.tolist()}")
    date_col = frame.columns[0]
    value_col = series_id if series_id in frame.columns else frame.columns[1]
    frame[date_col] = pd.to_datetime(frame[date_col], errors="coerce")
    frame[value_col] = pd.to_numeric(frame[value_col], errors="coerce")
    series = frame.dropna(subset=[date_col]).set_index(date_col)[value_col]
    series.name = series_id
    return series.sort_index()


def fetch_market_data() -> pd.DataFrame:
    parts = [fetch_ecb_usd_krw()]
    source_warnings = []
    if os.getenv("FXRP_FETCH_FRED_CONTEXT", "0") == "1":
        for name, series_id in FRED.items():
            try:
                series = fetch_fred_series(series_id, timeout=(5, 8))
                series.name = name
                parts.append(series)
            except Exception as exc:
                source_warnings.append(f"Optional FRED context {series_id} unavailable: {type(exc).__name__}: {exc}")
                print(f"[WARN] Optional FRED context {series_id} unavailable: {exc}")
                parts.append(pd.Series(dtype=float, name=name))
    else:
        source_warnings.append("Optional FRED macro context was skipped in this run; core USD/KRW analysis uses ECB reference rates.")
        for name in FRED:
            parts.append(pd.Series(dtype=float, name=name))
    frame = pd.concat(parts, axis=1).sort_index()
    frame = frame[~frame.index.duplicated(keep="last")]
    frame["USD_KRW"] = pd.to_numeric(frame["USD_KRW"], errors="coerce")
    frame = frame.dropna(subset=["USD_KRW"])
    frame = frame[frame["USD_KRW"] > 0]
    for col in ("VIX", "US_10Y", "BROAD_USD"):
        frame[col] = pd.to_numeric(frame[col], errors="coerce").ffill()
    if len(frame) < MIN_TRAIN + HORIZON + 100:
        raise ValueError(f"Insufficient usable ECB FX observations: {len(frame)}")
    if not frame.index.is_monotonic_increasing or frame.index.has_duplicates:
        raise ValueError("FX date index is not strictly ordered and unique")
    frame.attrs["source_warnings"] = source_warnings
    return frame


def _fourier_features(t: np.ndarray) -> np.ndarray:
    t = np.asarray(t, dtype=float)
    columns = [t / 252.0]
    for period in (5.0, 20.0, 60.0, 252.0):
        columns.extend([np.sin(2 * np.pi * t / period), np.cos(2 * np.pi * t / period)])
    return np.column_stack(columns)


def _ar_features(history: list[float] | np.ndarray) -> np.ndarray:
    values = np.asarray(history, dtype=float)
    return np.asarray(
        [values[-lag] for lag in (1, 2, 3, 5, 10, 20)]
        + [float(np.std(values[-5:], ddof=1)), float(np.std(values[-20:], ddof=1))]
    ).reshape(1, -1)


def forecast_model(name: str, train: pd.Series | np.ndarray, horizon: int = HORIZON) -> np.ndarray:
    prices = np.asarray(train, dtype=float)
    if len(prices) < 30 or np.any(~np.isfinite(prices)) or np.any(prices <= 0):
        raise ValueError("Training prices must contain at least 30 finite positive values")
    log_prices = np.log(prices)
    returns = np.diff(log_prices)
    last = float(prices[-1])

    if name == "random_walk":
        return np.repeat(last, horizon)
    if name == "drift_60":
        drift = float(np.mean(returns[-60:]))
        return last * np.exp(drift * np.arange(1, horizon + 1))
    if name == "mean_reversion_60":
        target = float(np.mean(log_prices[-60:]))
        speed = 0.12
        steps = np.arange(1, horizon + 1)
        projected = log_prices[-1] + (target - log_prices[-1]) * (1 - (1 - speed) ** steps)
        return np.exp(projected)
    if name == "fourier_ridge":
        t = np.arange(len(log_prices), dtype=float)
        model = make_pipeline(StandardScaler(), Ridge(alpha=8.0))
        model.fit(_fourier_features(t), log_prices)
        future_t = np.arange(len(log_prices), len(log_prices) + horizon, dtype=float)
        return np.exp(model.predict(_fourier_features(future_t)))
    if name == "autoregressive_ridge":
        if len(returns) < 40:
            return np.repeat(last, horizon)
        target_idx = np.arange(20, len(returns))
        rolling = pd.Series(returns)
        std5 = rolling.rolling(5).std().to_numpy()
        std20 = rolling.rolling(20).std().to_numpy()
        x = np.column_stack(
            [returns[target_idx - lag] for lag in (1, 2, 3, 5, 10, 20)]
            + [std5[target_idx - 1], std20[target_idx - 1]]
        )
        y = returns[target_idx]
        model = make_pipeline(StandardScaler(), Ridge(alpha=12.0))
        model.fit(x, y)
        history = list(returns.astype(float))
        predicted_returns = []
        for _ in range(horizon):
            predicted = float(model.predict(_ar_features(history))[0])
            predicted_returns.append(predicted)
            history.append(predicted)
        return last * np.exp(np.cumsum(predicted_returns))
    raise ValueError(f"Unknown model: {name}")


def _origin_errors(actual: np.ndarray, predicted: np.ndarray) -> np.ndarray:
    return np.abs((np.asarray(predicted) - np.asarray(actual)) / np.asarray(actual)) * 100.0


def walk_forward_backtest(prices: pd.Series, horizon: int = HORIZON) -> dict[str, Any]:
    values = prices.to_numpy(dtype=float)
    start = max(MIN_TRAIN, len(values) - BACKTEST_LOOKBACK)
    origins = list(range(start, len(values) - horizon + 1, ORIGIN_STEP))
    if len(origins) < 60:
        raise ValueError(f"Need at least 60 rolling origins; found {len(origins)}")
    records: list[dict[str, Any]] = []
    for origin in origins:
        train = values[:origin]
        actual = values[origin:origin + horizon]
        for model_name in MODEL_NAMES:
            prediction = forecast_model(model_name, train, horizon)
            errors = _origin_errors(actual, prediction)
            records.append({
                "origin": str(prices.index[origin - 1].date()),
                "model": model_name,
                "path_mae_pct": float(np.mean(errors)),
                "horizon_errors": errors.tolist(),
                "actual": actual.tolist(),
                "forecast": prediction.tolist(),
            })
    return {"origins": origins, "records": records, "horizon": horizon}


def _paired_block_bootstrap(
    baseline: np.ndarray,
    challenger: np.ndarray,
    seed: int = 717,
    iterations: int = 2000,
    block_size: int = 4,
) -> dict[str, float]:
    baseline = np.asarray(baseline, dtype=float)
    challenger = np.asarray(challenger, dtype=float)
    if len(baseline) != len(challenger) or len(baseline) < 8:
        raise ValueError("Bootstrap requires paired arrays with at least 8 observations")
    improvements = (baseline - challenger) / np.maximum(baseline, 1e-12) * 100.0
    rng = np.random.default_rng(seed)
    n = len(improvements)
    n_blocks = math.ceil(n / block_size)
    samples = np.empty(iterations, dtype=float)
    starts = np.arange(n)
    for i in range(iterations):
        picked = []
        for start in rng.choice(starts, size=n_blocks, replace=True):
            picked.extend((start + np.arange(block_size)) % n)
        samples[i] = float(np.mean(improvements[np.asarray(picked[:n])]))
    return {
        "probability_challenger_better": float(np.mean(samples > 0)),
        "improvement_ci_low_pct": float(np.quantile(samples, 0.025)),
        "improvement_ci_high_pct": float(np.quantile(samples, 0.975)),
        "mean_improvement_pct": float(np.mean(improvements)),
    }


def _record_map(backtest: dict[str, Any], split_origins: set[str]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    result: dict[str, dict[str, list[dict[str, Any]]]] = {"validation": {}, "holdout": {}}
    for record in backtest["records"]:
        split = "validation" if record["origin"] in split_origins else "holdout"
        result[split].setdefault(record["model"], []).append(record)
    return result


def select_model(backtest: dict[str, Any]) -> dict[str, Any]:
    origin_dates = sorted({r["origin"] for r in backtest["records"]})
    cut = int(len(origin_dates) * 0.60)
    validation_dates = set(origin_dates[:cut])
    grouped = _record_map(backtest, validation_dates)
    baseline_records = grouped["validation"]["random_walk"]
    baseline = np.asarray([r["path_mae_pct"] for r in baseline_records])
    candidates = []
    for name in MODEL_NAMES:
        if name == "random_walk":
            continue
        records = grouped["validation"].get(name, [])
        errors = np.asarray([r["path_mae_pct"] for r in records])
        if len(errors) != len(baseline) or not len(errors):
            continue
        stats = _paired_block_bootstrap(baseline, errors)
        candidates.append({"model": name, **stats})
    candidates.sort(key=lambda x: x["mean_improvement_pct"], reverse=True)
    best = candidates[0] if candidates else None
    selected = "random_walk"
    gate_reason = "No challenger passed the validation evidence gate."
    if best and len(baseline) >= 30 and best["probability_challenger_better"] >= 0.95 and best["improvement_ci_low_pct"] > 0:
        selected = best["model"]
        gate_reason = "Challenger passed the validation bootstrap gate."
    holdout = grouped["holdout"]
    holdout_summary = {}
    for name, records in holdout.items():
        holdout_summary[name] = {
            "origins": len(records),
            "mae_pct": float(np.mean([r["path_mae_pct"] for r in records])),
        }
    selected_records = holdout.get(selected, [])
    baseline_records = holdout.get("random_walk", [])
    if selected != "random_walk" and selected_records and baseline_records:
        selected_errors = np.asarray([r["path_mae_pct"] for r in selected_records])
        baseline_errors = np.asarray([r["path_mae_pct"] for r in baseline_records])
        holdout_comparison = _paired_block_bootstrap(baseline_errors, selected_errors)
    else:
        holdout_comparison = None
    return {
        "selected_model": selected,
        "selected_model_label": MODEL_LABELS[selected],
        "selection_reason": gate_reason,
        "validation_origins": len(validation_dates),
        "validation_baseline_mae_pct": float(np.mean([r["path_mae_pct"] for r in grouped["validation"]["random_walk"]])),
        "holdout_origins": len(holdout.get("random_walk", [])),
        "validation_candidates": candidates,
        "holdout_metrics": holdout_summary,
        "holdout_comparison": holdout_comparison,
        "validation_dates": sorted(validation_dates),
    }


def calibrate_intervals(backtest: dict[str, Any], selection: dict[str, Any]) -> dict[str, Any]:
    selected = selection["selected_model"]
    validation_dates = set(selection["validation_dates"])
    validation = [r for r in backtest["records"] if r["model"] == selected and r["origin"] in validation_dates]
    holdout = [r for r in backtest["records"] if r["model"] == selected and r["origin"] not in validation_dates]
    horizon = backtest["horizon"]
    quantiles = []
    coverage = []
    for h in range(horizon):
        errors = np.asarray([r["horizon_errors"][h] for r in validation], dtype=float)
        q = float(np.quantile(errors, 0.80))
        holdout_errors = np.asarray([r["horizon_errors"][h] for r in holdout], dtype=float)
        quantiles.append(q)
        coverage.append(float(np.mean(holdout_errors <= q)) if len(holdout_errors) else float("nan"))
    return {
        "target_coverage": 0.80,
        "relative_error_quantile_pct_by_horizon": quantiles,
        "holdout_coverage_by_horizon": coverage,
        "validation_origins": len(validation),
        "holdout_origins": len(holdout),
    }


def risk_snapshot(data: pd.DataFrame) -> dict[str, Any]:
    prices = data["USD_KRW"].astype(float)
    returns = np.log(prices).diff().dropna()
    rolling_vol = returns.rolling(20).std() * np.sqrt(252) * 100
    valid_vol = rolling_vol.dropna()
    current_vol = float(valid_vol.iloc[-1])
    q33, q67, q90 = [float(valid_vol.quantile(q)) for q in (0.33, 0.67, 0.90)]
    if current_vol >= q90:
        regime = "HIGH"
    elif current_vol >= q67:
        regime = "ELEVATED"
    elif current_vol <= q33:
        regime = "LOW"
    else:
        regime = "NORMAL"
    # Relative change in KRW per USD: positive is adverse to USD payables,
    # negative is adverse to USD receivables. Use simple returns for cash-flow units.
    recent_returns = prices.pct_change().dropna().tail(252)
    five_day_returns = prices.pct_change(5).dropna().tail(252)
    directional_var = {}
    for side, sign in (("importer_usd_payable", 1), ("exporter_usd_receivable", -1)):
        directional_var[side] = {
            "historical_1d_var95_pct": max(0.0, float((sign * recent_returns).quantile(0.95) * 100)),
            "historical_1d_var99_pct": max(0.0, float((sign * recent_returns).quantile(0.99) * 100)),
            "historical_5d_var95_pct": max(0.0, float((sign * five_day_returns).quantile(0.95) * 100)),
        }
    latest_five_day = float((prices.iloc[-1] / prices.iloc[-6] - 1) * 100)
    five_day_threshold = float(five_day_returns.abs().quantile(0.95) * 100)
    alerts = []
    if current_vol >= q90:
        alerts.append("20-day realized volatility is in its historical top decile.")
    if abs(latest_five_day) >= five_day_threshold:
        alerts.append("The latest 5-observation FX move exceeds its historical 95th-percentile absolute move.")
    return {
        "spot": float(prices.iloc[-1]),
        "last_observation": str(prices.index[-1].date()),
        "annualized_20d_vol_pct": current_vol,
        "volatility_q33_pct": q33,
        "volatility_q67_pct": q67,
        "volatility_q90_pct": q90,
        "regime": regime,
        "directional_var": directional_var,
        "var_return_basis": "simple USD/KRW percentage change; last 252 observed returns per horizon; zero floor",
        "latest_5d_change_pct": latest_five_day,
        "historical_5d_abs_move_q95_pct": five_day_threshold,
        "alerts": alerts,
        "vix": _last_finite(data["VIX"]),
        "us_10y_yield_pct": _last_finite(data["US_10Y"]),
        "broad_usd_index": _last_finite(data["BROAD_USD"]),
    }


def _last_finite(series: pd.Series) -> float | None:
    values = pd.to_numeric(series, errors="coerce").dropna()
    return float(values.iloc[-1]) if len(values) else None


def _wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = successes / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / denom
    return center - margin, center + margin


def is_target_fixing_day(day: pd.Timestamp) -> bool:
    """Regular ECB/TARGET calendar; exceptional closures remain possible."""
    day = pd.Timestamp(day)
    if day.weekday() >= 5 or (day.month, day.day) in {(1, 1), (5, 1), (12, 25), (12, 26)}:
        return False
    sunday = pd.Timestamp(easter(day.year))
    return day.date() not in {(sunday - pd.Timedelta(days=2)).date(),
                              (sunday + pd.Timedelta(days=1)).date()}


def utc_timestamp(as_of: pd.Timestamp | None = None) -> pd.Timestamp:
    now = pd.Timestamp.now(tz="UTC") if as_of is None else pd.Timestamp(as_of)
    return now.tz_localize("UTC") if now.tzinfo is None else now.tz_convert("UTC")


def expected_latest_fixing(as_of: pd.Timestamp | None = None) -> pd.Timestamp:
    """ECB usually publishes at 16:00 local time; withhold after that threshold if absent."""
    local = utc_timestamp(as_of).tz_convert("Europe/Brussels")
    candidate = local.tz_localize(None).normalize()
    if local.hour < 16:
        candidate -= pd.Timedelta(days=1)
    while not is_target_fixing_day(candidate):
        candidate -= pd.Timedelta(days=1)
    return candidate


def next_weekday_dates(last_observation: pd.Timestamp, as_of: pd.Timestamp | None = None, horizon: int = HORIZON) -> pd.DatetimeIndex:
    # Keep as_of for compatibility, but never shift observation horizons to the run date.
    day = pd.Timestamp(last_observation).normalize()
    dates = []
    while len(dates) < horizon:
        day += pd.Timedelta(days=1)
        if is_target_fixing_day(day):
            dates.append(day)
    return pd.DatetimeIndex(dates)


def forecast_freshness(last_observation: pd.Timestamp, as_of: pd.Timestamp | None = None) -> dict[str, Any]:
    observed = pd.Timestamp(last_observation).normalize()
    now = utc_timestamp(as_of)
    local_day = now.tz_convert("Europe/Brussels").tz_localize(None).normalize()
    expected = expected_latest_fixing(now)
    if observed > local_day:
        raise ValueError("FX source observation is dated after the report generation day")
    return {
        "expected_latest_fixing": str(expected.date()),
        "calendar_age_days": int((local_day - observed).days),
        "freshness": "PASS" if observed >= expected else "STALE_WARNING",
    }


def calibrated_price_interval(prediction: float, error_pct: float) -> tuple[float, float]:
    # The calibrated score is abs(prediction - actual) / actual, NOT / prediction.
    q = error_pct / 100
    if not 0 <= q < 1 or not math.isfinite(prediction) or prediction <= 0:
        raise ValueError("Invalid point forecast or relative-error calibration")
    return prediction / (1 + q), prediction / (1 - q)


def create_outputs(data: pd.DataFrame, output_dir: Path, as_of: pd.Timestamp | None = None) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    prices = data["USD_KRW"].dropna()
    backtest = walk_forward_backtest(prices)
    selection = select_model(backtest)
    intervals = calibrate_intervals(backtest, selection)
    risk = risk_snapshot(data)
    forecast_values = forecast_model(selection["selected_model"], prices, HORIZON)
    q_values = intervals["relative_error_quantile_pct_by_horizon"]
    generated_at = utc_timestamp(as_of)
    latest_date = prices.index[-1]
    freshness_data = forecast_freshness(latest_date, generated_at)
    future_dates = next_weekday_dates(latest_date, horizon=HORIZON)
    forecast_rows = []
    if freshness_data["freshness"] == "PASS":
        for i, (date, value, q) in enumerate(zip(future_dates, forecast_values, q_values), start=1):
            lower, upper = calibrated_price_interval(float(value), float(q))
            forecast_rows.append({
                "horizon_observation": i,
                "date_weekday_estimate": str(date.date()),
                "forecast_usd_krw": float(value),
                "lower_80_pct_interval": lower,
                "upper_80_pct_interval": upper,
                "calibrated_relative_error_pct": float(q),
            })
    forecast = pd.DataFrame(forecast_rows, columns=[
        "horizon_observation", "date_weekday_estimate", "forecast_usd_krw",
        "lower_80_pct_interval", "upper_80_pct_interval", "calibrated_relative_error_pct",
    ])
    forecast.to_csv(output_dir / "forecast_5_observations.csv", index=False)
    data.to_csv(output_dir / "fred_market_data.csv", index_label="date")

    comparison = selection["holdout_comparison"]
    holdout_selected = selection["holdout_metrics"].get(selection["selected_model"], {})
    holdout_baseline = selection["holdout_metrics"].get("random_walk", {})
    report_data = {
        "project": "FX Risk Pulse",
        "source": "ECB reference exchange rates via Frankfurter API; optional macro context from FRED",
        "series": FRED,
        "source_warnings": data.attrs.get("source_warnings", []),
        "last_observation": str(latest_date.date()),
        "generated_at_utc": generated_at.isoformat(),
        "forecast_origin": str(latest_date.date()),
        **freshness_data,
        "forecast_status": "PUBLISHED" if forecast_rows else "WITHHELD_STALE_SOURCE",
        "observations": int(len(prices)),
        "backtest": {
            "selected_model": selection["selected_model"],
            "selected_model_label": selection["selected_model_label"],
            "selection_reason": selection["selection_reason"],
            "validation_origins": selection["validation_origins"],
            "validation_baseline_mae_pct": selection["validation_baseline_mae_pct"],
            "holdout_origins": selection["holdout_origins"],
            "validation_candidates": selection["validation_candidates"],
            "holdout_metrics": selection["holdout_metrics"],
            "holdout_comparison": comparison,
        },
        "intervals": intervals,
        "risk": risk,
        "forecast": forecast_rows,
    }
    with open(output_dir / "latest_metrics.json", "w", encoding="utf-8") as f:
        json.dump(report_data, f, ensure_ascii=False, indent=2, allow_nan=False)

    _plot_dashboard(prices, risk, forecast, output_dir / "fx_risk_pulse.png")
    report = render_report(report_data)
    (output_dir / "latest_report.md").write_text(report, encoding="utf-8")
    return report_data


def _plot_dashboard(prices: pd.Series, risk: dict[str, Any], forecast: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(2, 1, figsize=(12, 8), constrained_layout=True)
    history = prices.tail(504)
    axes[0].plot(history.index, history.values, label="USD/KRW historical")
    if not forecast.empty:
        dates = pd.to_datetime(forecast["date_weekday_estimate"])
        axes[0].plot(dates, forecast["forecast_usd_krw"], marker="o", label="5-observation forecast")
        axes[0].fill_between(
            dates,
            forecast["lower_80_pct_interval"].to_numpy(dtype=float),
            forecast["upper_80_pct_interval"].to_numpy(dtype=float),
            alpha=0.18,
            label="Calibrated 80% interval",
        )
    else:
        axes[0].text(0.02, 0.95, "Forecast withheld: stale ECB fixing", transform=axes[0].transAxes,
                     va="top", color="darkred")
    axes[0].set_title("USD/KRW: historical observations and short-horizon forecast")
    axes[0].set_ylabel("KRW per USD")
    axes[0].legend()
    returns = np.log(prices).diff()
    vol = returns.rolling(20).std() * np.sqrt(252) * 100
    axes[1].plot(vol.tail(504).index, vol.tail(504).values, label="20-observation annualized volatility")
    axes[1].axhline(risk["volatility_q90_pct"], linestyle="--", label="Historical 90th percentile")
    axes[1].set_title(f"Volatility regime: {risk['regime']}")
    axes[1].set_ylabel("Annualized volatility (%)")
    axes[1].legend()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def render_report(r: dict[str, Any]) -> str:
    risk = r["risk"]
    bt = r["backtest"]
    comp = bt["holdout_comparison"]
    lines = [
        "# FX Risk Pulse — Automated Market Risk Report",
        "",
        f"- Generated (UTC): {r['generated_at_utc']}",
        f"- FX source: ECB reference rates via Frankfurter API (USD/KRW); optional FRED context: {', '.join(r['series'].values())}",
        f"- Latest FX observation: {r['last_observation']} ({r['calendar_age_days']} calendar days old; {r['freshness']})",
        f"- Expected latest ECB fixing (regular release calendar): {r['expected_latest_fixing']}",
        f"- Forecast origin: {r['forecast_origin']}; status: **{r['forecast_status']}**",
        f"- Usable FX observations: {r['observations']:,}",
        "",
        "## Executive decision summary",
        "",
        f"- USD/KRW reference level: **{risk['spot']:,.2f} KRW/USD**.",
        f"- Current volatility regime: **{risk['regime']}**; 20-observation annualized realized volatility **{risk['annualized_20d_vol_pct']:.2f}%**.",
        f"- Selected 5-observation forecasting method: **{bt['selected_model_label']}**.",
        f"- Selection rule: {bt['selection_reason']}",
        "- Use this report to prioritize FX exposure review and scenario planning; it is not a trading signal or a hedge instruction.",
        "",
        "## Five-observation forecast",
        "",
        "| Horizon | Weekday date estimate | USD/KRW point forecast | Calibrated 80% interval |",
        "|---:|---|---:|---:|",
    ]
    for row in r["forecast"]:
        lines.append(
            f"| {row['horizon_observation']} | {row['date_weekday_estimate']} | "
            f"{row['forecast_usd_krw']:,.2f} | {row['lower_80_pct_interval']:,.2f}–{row['upper_80_pct_interval']:,.2f} |"
        )
    if not r["forecast"]:
        lines.append("| — | — | WITHHELD: expected ECB fixing missing | — |")
    lines += [
        "",
        "Horizon 1 is the next regular ECB/TARGET fixing after the actual forecast origin, not after the report date. Dates omit weekends, New Year's Day, Good Friday, Easter Monday, May 1, December 25 and 26. Exceptional closures remain possible. If the expected fixing is missing, dated forecasts are withheld; all displayed risk values are historical as of the last observation.",
        "Intervals invert the calibrated absolute percentage error (denominator = actual): point/(1+q) to point/(1-q). Forecasts are conditional estimates, not guaranteed outcomes.",
        "",
        "## Out-of-sample model evaluation",
        "",
        f"- Chronological validation origins: {bt['validation_origins']}; untouched holdout origins: {bt['holdout_origins']}.",
        "- Models compete on mean absolute percentage error across the next five observed FX values.",
        "",
        f"- Validation random-walk benchmark path MAPE: **{bt['validation_baseline_mae_pct']:.4f}%**.",
        "",
        "| Challenger | Validation improvement vs random walk | Bootstrap P(challenger better) | 95% improvement interval |",
        "|---|---:|---:|---:|",
        *[
            f"| {MODEL_LABELS[item['model']]} | {item['mean_improvement_pct']:+.2f}% | {item['probability_challenger_better']:.1%} | {item['improvement_ci_low_pct']:+.2f}% to {item['improvement_ci_high_pct']:+.2f}% |"
            for item in bt["validation_candidates"]
        ],
        "",
        "Only a challenger with at least 30 validation origins, bootstrap P at least 95%, and a strictly positive 95% improvement interval can replace the random-walk benchmark.",
        "",
        "| Model | Holdout path MAPE (descriptive) |",
        "|---|---:|",
    ]
    for name, metrics in bt["holdout_metrics"].items():
        lines.append(f"| {MODEL_LABELS[name]} | {metrics['mae_pct']:.4f}% |")
    if comp:
        lines += [
            "",
            f"- Holdout improvement vs random walk: **{comp['mean_improvement_pct']:+.2f}%**.",
            f"- Block-bootstrap P(selected model beats random walk): **{comp['probability_challenger_better']:.1%}**.",
            f"- 95% block-bootstrap interval for relative improvement: **{comp['improvement_ci_low_pct']:+.2f}% to {comp['improvement_ci_high_pct']:+.2f}%**.",
        ]
    lines += [
        "",
        "The model is selected using the earlier validation segment only. The later holdout is not used for model selection. If no challenger clears the evidence gate, the agent deliberately retains the random-walk benchmark.",
        "",
        "## Forecast interval audit",
        "",
        "| Horizon | Target coverage | Later holdout coverage |",
        "|---:|---:|---:|",
    ]
    for h, coverage in enumerate(r["intervals"]["holdout_coverage_by_horizon"], start=1):
        lines.append(f"| {h} | 80% | {coverage:.1%} |")
    lines += [
        "",
        "Intervals are calibrated from earlier validation residuals and audited on later chronological origins. Small samples can make realized coverage noisy.",
        "",
        "## FX risk dashboard",
        "",
        "| Exposure direction | 1-observation 95% VaR | 1-observation 99% VaR | 5-observation 95% VaR |",
        "|---|---:|---:|---:|",
        *[
            f"| {label} | {risk['directional_var'][side]['historical_1d_var95_pct']:.3f}% | "
            f"{risk['directional_var'][side]['historical_1d_var99_pct']:.3f}% | "
            f"{risk['directional_var'][side]['historical_5d_var95_pct']:.3f}% |"
            for side, label in (("importer_usd_payable", "Importer: USD/KRW rises (USD payable)"),
                                ("exporter_usd_receivable", "Exporter: USD/KRW falls (USD receivable)"))
        ],
        "",
        "Historical quantiles of adverse simple USD/KRW returns over the latest 252 observations per horizon, floored at zero. These are FX-rate loss percentages, not company-specific P&L or maximum-loss guarantees.",
        f"- Latest 5-observation FX change: **{risk['latest_5d_change_pct']:+.3f}%**.",
        f"- Latest VIX: **{risk['vix'] if risk['vix'] is not None else 'N/A'}**; U.S. 10Y yield: **{risk['us_10y_yield_pct'] if risk['us_10y_yield_pct'] is not None else 'N/A'}%**.",
        "",
        "### Alerts",
        "",
    ]
    if risk["alerts"]:
        lines.extend([f"- WARNING: {alert}" for alert in risk["alerts"]])
    else:
        lines.append("- No volatility or five-observation move alert triggered under the configured historical thresholds.")
    lines += [
        "",
        "## Data quality and interpretation limits",
        "",
        "- FX source: ECB reference exchange rates (USD/KRW) delivered by Frankfurter; VIXCLS, DGS10 and DTWEXBGS are optional FRED context series.",
        "- ECB reference rates are published on business days and are not executable intraday quotes. Optional FRED context can be unavailable without blocking the core FX analysis.",
        "- Forecast dates use the regular ECB/TARGET calendar, not Korean or U.S. exchange trading sessions. Exceptional ECB closures or source outages can invalidate estimates; the freshness gate withholds stale forecasts.",
        "- VaR is historical and backward-looking; it is not a maximum-loss guarantee.",
        "- USD/KRW is a single market series. This is a pilot risk-monitoring tool, not a complete corporate treasury system.",
        "- A model that beats the benchmark historically is not guaranteed to beat it in the future.",
        "",
        "## Business use",
        "",
        "An importer with upcoming USD payables can use an elevated-volatility alert or a wider forecast interval to trigger an internal exposure review, compare cash-flow scenarios, and escalate the timing of a hedge-policy discussion. An exporter can use the same signals to review the KRW value of expected USD receipts. The agent does not choose a hedge ratio or execute a transaction.",
        "",
    ]
    if r.get("source_warnings"):
        insertion = ["### Optional source warnings", ""]
        insertion.extend([f"- {warning}" for warning in r["source_warnings"]])
        insertion.append("")
        position = lines.index("## Business use")
        lines[position:position] = insertion
    return "\n".join(lines)


def run(output_dir: str = "output") -> dict[str, Any]:
    data = fetch_market_data()
    return create_outputs(data, Path(output_dir))


def main() -> None:
    parser = argparse.ArgumentParser(description="Automated USD/KRW time-series and FX-risk monitor")
    parser.add_argument("--output-dir", default="output")
    args = parser.parse_args()
    result = run(args.output_dir)
    print(json.dumps({
        "latest_observation": result["last_observation"],
        "observations": result["observations"],
        "selected_model": result["backtest"]["selected_model"],
        "risk_regime": result["risk"]["regime"],
        "forecast": result["forecast"],
        "freshness": result["freshness"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
