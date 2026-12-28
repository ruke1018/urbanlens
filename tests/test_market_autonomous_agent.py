import numpy as np
import pandas as pd
import pytest
from src.timeseries.market_autonomous_agent import CANDIDATES, build_cache, select, predict, bootstrap, run_agent

def fixture(tmp_path):
    months=pd.date_range('2024-01-01',periods=37,freq='MS'); rows=[]
    for i,m in enumerate(months):
        rows.append({'gu_code':'11440','gu_name':'마포구','housing_type':'아파트','month':m,
          'transaction_count':80+int(12*np.sin(2*np.pi*i/12))+i%4,
          'median_unit_price':1200+i*3+25*np.sin(2*np.pi*i/12)})
    panel=tmp_path/'panel.csv'; pd.DataFrame(rows).to_csv(panel,index=False,encoding='utf-8-sig')
    source=tmp_path/'sales.csv'; pd.DataFrame([{'deal_id':f'id-{i}','deal_date':'2026-12-21' if i==0 else '2026-11-20',
      'unit_price_manwon_m2':1000+i,'is_price_outlier':False} for i in range(50)]).to_csv(source,index=False,encoding='utf-8-sig')
    return panel,source

def test_candidate_tournament_forecasts_finite():
    t=np.arange(36,dtype=float); y=100+.5*t+8*np.sin(2*np.pi*t/12)
    for model in CANDIDATES:
        p=predict(y,'transaction_count',model)
        assert p is not None and len(p)==3 and np.isfinite(p).all()

def test_nested_selection_uses_only_past_actuals():
    t=np.arange(37,dtype=float); y=100+.4*t+7*np.sin(2*np.pi*t/12)
    a,_=select(build_cache(y,'transaction_count'),28); y[28:]+=5000
    b,_=select(build_cache(y,'transaction_count'),28)
    assert a==b

def test_block_bootstrap_probability_and_ci():
    rows=[{'origin':f'2026-{i+1:02d}','actual':100+i,'agent_prediction':102+i,'baseline_prediction':110+i}
          for i in range(10) for _ in range(3)]
    r=bootstrap(rows,42)
    assert r['bootstrap_probability_agent_beats_baseline_pct']==100.0 and r['improvement_ci_95_pct'][0]>0

def test_agent_writes_report_intervals_and_persists_state(tmp_path):
    panel,source=fixture(tmp_path); out=tmp_path/'out'; state=tmp_path/'state'/'agent.json'
    r=run_agent(panel,source,out,state)
    assert r['data_quality']['status']=='PASS' and r['series'] and r['aggregate']
    assert all(len(x['forecast'])==3 for x in r['series'])
    assert all('prediction_interval_80' in f for x in r['series'] for f in x['forecast'])
    assert (out/'autonomous_agent_report.md').is_file() and (out/'agent_nested_backtest.csv').is_file()
    r2=run_agent(panel,source,out,state)
    assert r2['previous_run']['source_unchanged'] is True

def test_data_quality_warning_blocks_challenger_promotion(tmp_path):
    panel,source=fixture(tmp_path); d=pd.read_csv(source); d.loc[0,'deal_date']='bad'; d.loc[1,'deal_id']=d.loc[2,'deal_id']; d.to_csv(source,index=False)
    r=run_agent(panel,source,tmp_path/'out')
    assert r['data_quality']['status']=='WARN'
    assert all(x['forecast_decision']=='KEEP_SEASONAL_NAIVE' and x['forecast_model']=='SEASONAL_NAIVE' for x in r['series'])

def test_duplicate_panel_grain_is_rejected(tmp_path):
    panel,source=fixture(tmp_path); d=pd.read_csv(panel); d=pd.concat([d,d.iloc[[0]]]); d.to_csv(panel,index=False)
    with pytest.raises(ValueError,match='Duplicate series-month'):
        run_agent(panel,source,tmp_path/'out')
