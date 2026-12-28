from src.timeseries.market_agent import build_market_watch,render_markdown

def _series(metric,history,forecast,mae,naive):
    return {"gu_code":"11440","gu_name":"마포구","housing_type":"아파트","metric":metric,
      "selected_model":"FOURIER_RIDGE","history":[{"month":f"2026-{m:02d}","value":v} for m,v in enumerate(history,1)],
      "forecast":[{"month":f"2026-{m:02d}","forecast":v} for m,v in zip((12,1,2),forecast)],
      "backtest":{"fourier_ridge":{"n":11,"mae":mae},"seasonal_naive":{"n":11,"mae":naive}}}

def test_market_watch_agent_generates_grounded_review_signals():
    report={"metadata":{"last_complete_month":"2026-11","latest_source_transaction_date":"2026-12-21"},
      "series":[_series("transaction_count",[100,110,120],[140,150,160],8,12),
                _series("median_unit_price",[1000,1010,1020],[1040,1050,1060],20,30)]}
    watch=build_market_watch(report)
    assert len(watch["signals"])==1
    signal=watch["signals"][0]
    assert signal["signal"]=="ACTIVITY_UP_PRICE_UP"
    assert signal["backtest_strength"]=="HIGH"
    assert "latent buyer demand" in watch["guardrails"][0]
    assert "매물 재고" in " ".join(signal["next_checks"])
    assert "매수" not in render_markdown(watch)
