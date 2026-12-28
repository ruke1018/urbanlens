from __future__ import annotations
import json
import numpy as np
import pandas as pd
from src.timeseries.market_intelligence import _fourier_forecast_scaled,_seasonal_naive_scaled,aggregate_monthly,generate_report,load_transactions

def _fixture(path):
    months=pd.date_range("2024-01-01",periods=37,freq="MS"); rows=[]
    for i,month in enumerate(months):
        count=8+int(2*np.sin(2*np.pi*i/12))+(i%3)
        for j in range(count):
            rows.append({"deal_id":f"{i}-{j}","deal_date":(month+pd.Timedelta(days=min(j+1,25))).date().isoformat(),
                "gu_code":"11440","gu_name":"마포구","housing_type":"아파트",
                "unit_price_manwon_m2":1000+i*5+20*np.sin(2*np.pi*i/12)+j,
                "price_manwon":80000+i*200+j*10,"is_price_outlier":False})
    pd.DataFrame(rows).to_csv(path,index=False,encoding="utf-8-sig"); return path

def test_latest_partial_month_is_excluded(tmp_path):
    tx,excluded,latest=load_transactions(_fixture(tmp_path/"sales.csv"))
    assert excluded=="2027-01" and latest.startswith("2027-01")
    assert tx["month"].max().strftime("%Y-%m")=="2026-12"

def test_monthly_aggregation_has_expected_grain_and_counts(tmp_path):
    tx,_,_=load_transactions(_fixture(tmp_path/"sales.csv")); panel=aggregate_monthly(tx)
    assert panel[["gu_code","housing_type","month"]].duplicated().sum()==0
    assert panel["transaction_count"].min()>=8 and len(panel)==36

def test_fourier_and_seasonal_naive_forecasts_are_finite():
    t=np.arange(36,dtype=float); history=7+.02*t+.3*np.sin(2*np.pi*t/12)
    model=_fourier_forecast_scaled(history,3); naive=_seasonal_naive_scaled(history,3)
    assert model is not None and len(model)==3 and np.isfinite(model).all() and len(naive)==3

def test_report_runs_backtest_and_writes_artifacts(tmp_path):
    source=_fixture(tmp_path/"sales.csv"); out=tmp_path/"out"; report=generate_report(source,out,horizon=3)
    assert report["metadata"]["excluded_partial_month"]=="2027-01"
    assert report["metadata"]["backtest"].startswith("expanding-window")
    assert len(report["series"])==2 and (out/"forecast.json").is_file() and (out/"rolling_backtest.csv").is_file()
    saved=json.loads((out/"forecast.json").read_text(encoding="utf-8"))
    assert saved["backtest_summary"]["transaction_count"]["fourier_ridge"]["n"]>0
    assert len(saved["series"][0]["forecast"])==3

def test_future_values_do_not_change_prior_origin_forecast():
    t=np.arange(30,dtype=float); history=6+.01*t+.2*np.sin(2*np.pi*t/12)
    pred_a=_fourier_forecast_scaled(history[:24],1); altered=history.copy(); altered[24:]+=1000
    pred_b=_fourier_forecast_scaled(altered[:24],1)
    assert pred_a is not None and pred_b is not None and np.allclose(pred_a,pred_b)
