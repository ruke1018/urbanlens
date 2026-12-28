# Market Time-Series Intelligence

## Business question
For a real-estate / proptech operator, identify how observed residential transaction activity and median unit prices are changing by district and housing type, then provide a short-horizon planning signal. Transaction count is an activity/liquidity proxy, not latent buyer demand.

## Data and grain
- Source: cleaned sales_clean_pilot.csv in the repository.
- Population: four Seoul pilot districts (Mapo, Seongdong, Gangseo, Gwanak), apartments and multi-family / villa transactions.
- Input grain: one observed transaction.
- Model grain: district × housing type × calendar month.
- Targets: monthly transaction count and median transaction unit price (만원/㎡).
- Price months with fewer than three transactions are excluded from price-model fitting and evaluation.
- The latest source month is excluded as incomplete; the exclusion is recorded in report metadata.

## Modeling
1. SEASONAL_NAIVE: use the observation from 12 months earlier; if unavailable, fall back to the latest available observation.
2. FOURIER_RIDGE: Ridge regression over a linear trend, annual Fourier harmonics k=1 and k=2, lag-1, and lag-12.

At forecast origin t, every feature uses observations only through t-1. The model is refit at each expanding-window one-step-ahead origin over the latest 11 complete months for which the target is observable. The selected model is the one with lower rolling-origin MAE for that series. It is then refit on the full complete-month history and recursively forecast for the next three months.

## Metrics and decision use
- MAE is reported in the original target units; sMAPE is a scale-normalized companion metric.
- The Fourier model is not assumed to win; each series selects between it and the baseline based on rolling-origin MAE.
- Transaction count is observed market activity, not latent demand or guaranteed sales.
- Price forecasts are exploratory market indicators, not valuations, investment advice, or causal estimates.

## Run
    python -m src.timeseries.market_intelligence
    python -m pytest -q tests/test_market_intelligence.py
    uvicorn api.main:app --host 127.0.0.1 --port 8000

Open /market-intelligence or call GET /api/v1/market/intelligence. The CLI writes forecast.json, monthly_panel.csv, and rolling_backtest.csv under artifacts/market_intelligence/. GitHub Actions uploads these outputs as a run artifact.

## Known limitations
- Four pilot districts are not representative of all Seoul or Korea.
- Transaction count is affected by seasonality, policy, financing, listing supply, and reporting delay; it is not a direct measurement of demand.
- Monthly median prices can be composition-sensitive; minimum monthly count and explicit sample counts reduce but do not eliminate this issue.
- Only 2024–2026 observations are available, so long-horizon structural breaks cannot be estimated reliably.
- A rolling one-step backtest does not guarantee three-month forecast accuracy. The dashboard displays the baseline comparison and model selection per series.


## Deterministic market-watch agent

After the forecast run, src/timeseries/market_agent.py consumes forecast.json and emits market_watch.json plus market_watch.md. It compares the next-three-month activity forecast with the latest three observed months and the price forecast with the latest observed median. It labels a review signal (activity up/down/flat × price up/down/flat), records the selected models and rolling-origin fold counts, and lists concrete next checks for an analyst. This is a deterministic, grounded rules engine—not an LLM and not a property buy/sell recommender.


## Autonomous model-selection agent

See [autonomous_market_agent.md](autonomous_market_agent.md). The new agent runs nested expanding-window 3-step model selection, block-bootstrap baseline superiority tests, chronological prediction-interval calibration/audit, source DQ checks, state comparison, and challenger promotion gates. Scheduled/manual workflows refresh source data and publish a persistent GitHub Issue report. It does not claim bootstrap P is future forecast accuracy.
