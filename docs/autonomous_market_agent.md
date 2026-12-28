# UrbanLens Autonomous Market Agent

## What it does
The agent is a closed-loop, deterministic model-selection and monitoring process. It is not an LLM that invents a confidence score.

1. Force-refresh the official D1 sales feed, download any missing auxiliary D2-D10 source inputs, and rebuild the clean sales dataset (scheduled/manual workflow only; cached auxiliary inputs are reused).
2. Run source-quality checks: freshness, invalid dates/prices, duplicate deal IDs, and SHA-256 snapshot fingerprint.
3. Aggregate district × housing type × month.
4. At every outer forecast origin, select among last-value, seasonal-naive, 3-month moving average, and three Fourier Ridge candidates using only earlier inner rolling-origin folds.
5. Evaluate the resulting policy on later, untouched 3-month outer origins. Compare against seasonal naive.
6. Use an origin-block bootstrap to estimate the empirical probability that nested-agent MAE beats the baseline, plus a 95% interval for relative MAE improvement.
7. Calibrate 80% relative-error intervals on earlier origins and audit their empirical coverage on later origins; report Wilson 95% intervals.
8. Select a challenger for this report only with clean data, at least 8 outer origins, bootstrap P ≥95%, and a positive 95% improvement interval. Otherwise use seasonal naive. This is a report-level model choice, not production deployment.
9. Compare the source fingerprint and metrics with the prior run. Publish the report to a persistent GitHub Issue on scheduled/manual runs.

## What the probabilities mean
bootstrap_probability_agent_beats_baseline_pct is a block-bootstrap resampling statistic for relative MAE superiority on the nested historical backtest. It is not the probability that a future prediction is correct. Prediction-interval coverage is separately measured on chronologically held-out origins and reported with Wilson confidence bounds. A probability of being within a user-defined business tolerance is not reported until that tolerance is explicitly defined and enough future observations have accumulated.

## Run locally
    python -m src.timeseries.market_intelligence
    python -m src.timeseries.market_autonomous_agent --state artifacts/market_intelligence/agent_state.json
    pytest -q tests/test_market_autonomous_agent.py

## Automation and reporting
.github/workflows/market-intelligence.yml runs weekly and on demand. Scheduled/manual runs refresh the Seoul source pipeline, persist prior state through GitHub Actions cache, and create/update the [UrbanLens] Autonomous Market Agent Report issue. The report and nested backtest rows are also uploaded as workflow artifacts.

## Boundaries
Four pilot districts only. Monthly transaction counts are observed activity, not latent demand. This is a research/decision-support monitor, not a property buy/sell recommendation. GitHub scheduled runs activate only after this workflow is merged into the repository's default branch.
