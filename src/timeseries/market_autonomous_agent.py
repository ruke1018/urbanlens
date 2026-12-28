"""Nested rolling-origin model-selection and monitoring agent for UrbanLens."""
from __future__ import annotations
import argparse, hashlib, json
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

ROOT=Path(__file__).resolve().parents[2]
PANEL=ROOT/'artifacts/market_intelligence/monthly_panel.csv'
SOURCE=ROOT/'data/processed/sales_clean_pilot.csv'
OUT=ROOT/'artifacts/market_intelligence'
H=3; MIN_TRAIN=24; INNER=18; OUTER=12; BOOT=2000
CANDIDATES=('LAST_VALUE','SEASONAL_NAIVE','MOVING_AVG_3','FOURIER_A0_1','FOURIER_A2','FOURIER_A10')

def scale(v,m):
    x=np.asarray(v,dtype=float)
    if m=='transaction_count': return np.log1p(np.clip(x,0,None))
    y=np.full(x.shape,np.nan); ok=np.isfinite(x)&(x>0); y[ok]=np.log(x[ok]); return y
def unscale(v,m): return np.maximum(0,np.expm1(v)) if m=='transaction_count' else np.exp(v)
def fill(v): return pd.Series(np.asarray(v,dtype=float)).ffill().bfill().to_numpy(float)
def features(y,t):
    lag1=y[t-1]; lag12=y[t-12] if t>=12 else lag1
    if not np.isfinite(lag12): lag12=lag1
    x=[t/12]
    for k in (1,2):
        a=2*np.pi*k*t/12; x.extend((np.sin(a),np.cos(a)))
    return np.asarray(x+[lag1,lag12],float)

def predict(history,metric,model,h=H):
    y=scale(history,metric); valid=y[np.isfinite(y)]
    if not len(valid): return None
    last=float(valid[-1])
    if model=='LAST_VALUE': return unscale(np.repeat(last,h),metric)
    if model=='SEASONAL_NAIVE':
        w=list(y); p=[]
        for _ in range(h):
            t=len(w); v=w[t-12] if t>=12 else np.nan
            if not np.isfinite(v): v=next((z for z in reversed(w) if np.isfinite(z)),last)
            p.append(float(v)); w.append(float(v))
        return unscale(np.asarray(p),metric)
    if model=='MOVING_AVG_3': return unscale(np.repeat(np.mean(valid[-3:]),h),metric)
    if model.startswith('FOURIER_'):
        alpha=0.1 if model=='FOURIER_A0_1' else float(model.split('A')[-1]); f=fill(y); X=[]; z=[]
        for t in range(12,len(y)):
            if np.isfinite(y[t]): X.append(features(f,t)); z.append(y[t])
        if len(z)<8: return None
        reg=Ridge(alpha=alpha).fit(np.vstack(X),np.asarray(z)); w=list(f); p=[]
        for _ in range(h):
            t=len(w); v=float(reg.predict(features(np.asarray(w),t).reshape(1,-1))[0]); p.append(v); w.append(v)
        return unscale(np.asarray(p),metric)
    raise ValueError(model)

def fold_errors(values,metric,origin):
    out={m:[] for m in CANDIDATES}
    for model in CANDIDATES:
        p=predict(values[:origin],metric,model)
        if p is not None:
            out[model]=[abs(float(values[origin+i])-float(p[i])) for i in range(H) if np.isfinite(values[origin+i])]
    return out
def build_cache(values,metric): return {t:fold_errors(values,metric,t) for t in range(INNER,len(values)-H+1)}
def select(cache,available_until):
    scores={m:[] for m in CANDIDATES}
    for t,fold in cache.items():
        if t+H<=available_until:
            for m,e in fold.items(): scores[m].extend(e)
    valid={m:float(np.mean(e)) for m,e in scores.items() if len(e)>=6}
    if not valid: return 'SEASONAL_NAIVE',{'candidate_mae':{},'inner_error_n':0}
    winner=min(valid,key=valid.get)
    return winner,{'candidate_mae':{k:round(v,4) for k,v in sorted(valid.items(),key=lambda z:z[1])},'inner_error_n':len(scores[winner])}

def wilson(k,n):
    if not n: return None
    z=1.96; p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; r=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [round(max(0,c-r),3),round(min(1,c+r),3)]
def bootstrap(rows,seed):
    origins=sorted({r['origin'] for r in rows})
    if len(origins)<4: return {'origin_count':len(origins),'bootstrap_probability_agent_beats_baseline_pct':None,'improvement_ci_95_pct':None}
    groups={o:[r for r in rows if r['origin']==o] for o in origins}; rng=np.random.default_rng(seed); vals=[]
    for _ in range(BOOT):
        chosen=rng.choice(origins,len(origins),replace=True)
        a=[abs(r['actual']-r['agent_prediction']) for o in chosen for r in groups[o]]
        b=[abs(r['actual']-r['baseline_prediction']) for o in chosen for r in groups[o]]
        if b and np.mean(b)>0: vals.append((1-np.mean(a)/np.mean(b))*100)
    return {'origin_count':len(origins),'bootstrap_probability_agent_beats_baseline_pct':round(float(np.mean(np.array(vals)>0)*100),1),
      'improvement_ci_95_pct':[round(float(x),1) for x in np.quantile(vals,[.025,.975])],'bootstrap_replicates':BOOT,
      'interpretation':'Block-bootstrap probability that nested agent MAE is below seasonal-naive MAE; not the probability a future forecast is correct.'}

def audit_source(path):
    if not path.exists(): return {'status':'UNKNOWN','issues':['source_csv_missing']}
    use=lambda c:c in {'deal_id','deal_date','unit_price_manwon_m2','is_price_outlier'}
    d=pd.read_csv(path,encoding='utf-8-sig',usecols=use,low_memory=False); dt=pd.to_datetime(d.deal_date,format='mixed',errors='coerce'); price=pd.to_numeric(d.unit_price_manwon_m2,errors='coerce')
    n=len(d); bad_dt=int(dt.isna().sum()); bad_p=int((~(price>0)).sum()); dup=int(d.deal_id.duplicated().sum()) if 'deal_id' in d else 0
    latest=dt.max().date().isoformat() if dt.notna().any() else None; age=(datetime.now(timezone.utc).date()-dt.max().date()).days if latest else None
    issues=[]
    if bad_dt/max(n,1)>.01: issues.append('invalid_dates_gt_1pct')
    if bad_p/max(n,1)>.01: issues.append('invalid_prices_gt_1pct')
    if dup/max(n,1)>.01: issues.append('duplicate_ids_gt_1pct')
    if age is None or age>45: issues.append('source_older_than_45_days')
    return {'status':'PASS' if not issues else 'WARN','rows':n,'invalid_dates':bad_dt,'invalid_date_rate_pct':round(bad_dt/max(n,1)*100,3),
      'invalid_prices':bad_p,'invalid_price_rate_pct':round(bad_p/max(n,1)*100,3),'duplicate_ids':dup,'duplicate_rate_pct':round(dup/max(n,1)*100,3),
      'latest_transaction_date':latest,'age_days':age,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'issues':issues}

def load_panel(path):
    d=pd.read_csv(path,encoding='utf-8-sig',dtype={'gu_code':'string'}); req={'gu_code','gu_name','housing_type','month','transaction_count','median_unit_price'}
    if req-set(d): raise ValueError(f'Missing panel columns: {sorted(req-set(d))}')
    d['month']=pd.to_datetime(d.month,errors='coerce')
    for c in ('transaction_count','median_unit_price'): d[c]=pd.to_numeric(d[c],errors='coerce')
    if d.month.isna().any(): raise ValueError('Invalid month in panel')
    if d.duplicated(['gu_code','housing_type','month']).any(): raise ValueError('Duplicate series-month grain in panel')
    return d,pd.date_range(d.month.min(),d.month.max(),freq='MS')
def values_for(g,calendar,metric):
    x=g.set_index('month').reindex(calendar)
    if metric=='transaction_count': return x.transaction_count.fillna(0).to_numpy(float)
    p=x.median_unit_price.where(x.transaction_count.fillna(0)>=3).to_numpy(float); ix=np.flatnonzero(np.isfinite(p))
    return p[ix[0]:] if len(ix) else np.array([])
def months_for(g,calendar,metric):
    if metric=='transaction_count': return [x.strftime('%Y-%m') for x in calendar]
    x=g.set_index('month').reindex(calendar); p=x.median_unit_price.where(x.transaction_count.fillna(0)>=3).to_numpy(float); ix=np.flatnonzero(np.isfinite(p))
    return [x.strftime('%Y-%m') for x in calendar[ix[0]:]] if len(ix) else []

def run_series(g,calendar,metric,seed,dq_ok):
    key=g.iloc[0]; y=values_for(g,calendar,metric); months=months_for(g,calendar,metric)
    if len(y)<MIN_TRAIN+H: return None,[]
    cache=build_cache(y,metric); rows=[]; start=max(MIN_TRAIN,len(y)-OUTER-H+1)
    for t in range(start,len(y)-H+1):
        chosen,_=select(cache,t); p=predict(y[:t],metric,chosen); base=predict(y[:t],metric,'SEASONAL_NAIVE')
        if p is None or base is None: continue
        for h in range(H):
            if np.isfinite(y[t+h]): rows.append({'origin':months[t],'target_month':months[t+h],'horizon':h+1,'actual':float(y[t+h]),'agent_prediction':float(p[h]),'baseline_prediction':float(base[h]),'selected_model':chosen})
    if not rows: return None,[]
    a=np.mean([abs(r['actual']-r['agent_prediction']) for r in rows]); b=np.mean([abs(r['actual']-r['baseline_prediction']) for r in rows]); boot=bootstrap(rows,seed); ci=boot.get('improvement_ci_95_pct'); prob=boot.get('bootstrap_probability_agent_beats_baseline_pct'); n=boot['origin_count']
    decision='SELECT_CHALLENGER' if dq_ok and n>=8 and prob is not None and prob>=95 and ci and ci[0]>0 else 'KEEP_SEASONAL_NAIVE'
    final,score=select(cache,len(y)); selected=final if decision=='SELECT_CHALLENGER' else 'SEASONAL_NAIVE'; fc=predict(y,metric,selected)
    forecast=[{'month':(pd.Timestamp(months[-1])+pd.offsets.MonthBegin(i+1)).strftime('%Y-%m'),'horizon':i+1,'model':selected,'forecast':round(float(v),2)} for i,v in enumerate(fc)]
    result={'gu_code':str(key.gu_code),'gu_name':str(key.gu_name),'housing_type':str(key.housing_type),'metric':metric,
      'nested_backtest':{'n_predictions':len(rows),'agent_mae':round(float(a),4),'seasonal_naive_mae':round(float(b),4),'mae_improvement_pct':round(float((1-a/b)*100 if b else 0),2),**boot},
      'forecast_decision':decision,'final_candidate_from_inner_cv':final,'candidate_scores':score,'forecast_model':selected,'forecast':forecast}
    for r in rows: r.update({'gu_code':result['gu_code'],'gu_name':result['gu_name'],'housing_type':result['housing_type'],'metric':metric})
    return result,rows

def calibrate(rows):
    out={}
    for metric in ('transaction_count','median_unit_price'):
      for h in (1,2,3):
        rs=[r for r in rows if r['metric']==metric and r['horizon']==h]; origins=sorted({r['origin'] for r in rs}); key=f'{metric}_h{h}'
        if len(origins)<5: out[key]={'status':'INSUFFICIENT_SAMPLE','n':len(rs)}; continue
        cut=max(1,int(len(origins)*.6)); cal=[r for r in rs if r['origin'] in set(origins[:cut])]; test=[r for r in rs if r['origin'] in set(origins[cut:])]
        rel=[abs(r['actual']-r['agent_prediction'])/max(abs(r['agent_prediction']),1e-9) for r in cal]
        if len(rel)<12 or not test: out[key]={'status':'INSUFFICIENT_SAMPLE','calibration_n':len(cal),'audit_n':len(test)}; continue
        q=float(np.quantile(rel,.8,method='higher')); hit=sum(abs(r['actual']-r['agent_prediction'])/max(abs(r['agent_prediction']),1e-9)<=q for r in test)
        out[key]={'status':'EVALUATED','relative_error_quantile':round(q,4),'calibration_n':len(cal),'audit_n':len(test),'audit_coverage_pct':round(hit/len(test)*100,1),'audit_coverage_wilson_95':wilson(hit,len(test))}
    return out

def render(r):
    lines=['# UrbanLens Autonomous Agent Report',f"- Run UTC: {r['metadata']['run_at_utc']}",f"- Data latest transaction: {r['data_quality'].get('latest_transaction_date')} ({r['data_quality'].get('age_days')} days old)",'','## Overall nested backtest','','| Metric | Agent MAE | Seasonal naive MAE | Improvement | Bootstrap P(agent wins) | Status |','|---|---:|---:|---:|---:|---|']
    for m,x in r['aggregate'].items(): lines.append(f"| {m} | {x['agent_mae']:.2f} | {x['baseline_mae']:.2f} | {x['improvement_pct']:+.1f}% | {x.get('bootstrap_probability_agent_beats_baseline_pct','N/A')}% | {x['status']} |")
    lines += ['','## Model decisions','','| District | Type | Metric | MAE improvement | Bootstrap P | Forecast model selected | Report decision |','|---|---|---|---:|---:|---|---|']
    for s in r['series']:
        b=s['nested_backtest']; lines.append(f"| {s['gu_name']} | {s['housing_type']} | {s['metric']} | {b['mae_improvement_pct']:+.1f}% | {b.get('bootstrap_probability_agent_beats_baseline_pct','N/A')}% | {s['forecast_model']} | {s['forecast_decision']} |")
    forecast_months = [x['month'] for x in r['series'][0]['forecast']] if r['series'] else []
    lines += ['', '## Three-month forecast', '', '| District | Type | Metric | Selected model | ' + ' | '.join(forecast_months) + ' |',
              '|---|---|---|---|' + '---:|' * len(forecast_months)]
    for s in r['series']:
        values = ' | '.join(f"{x['forecast']:.2f}" for x in s['forecast'])
        lines.append(f"| {s['gu_name']} | {s['housing_type']} | {s['metric']} | {s['forecast_model']} | {values} |")
    lines.append(f"Forecast origin: last complete month {r['metadata']['last_complete_month']}. The first forecast month is a full-month estimate, not a remaining-days nowcast.")
    lines += ['','## 80% prediction interval audit','','| Metric / horizon | Calibration n | Audit n | Audit coverage | Wilson 95% CI |','|---|---:|---:|---:|---|']
    for k,v in r['interval_calibration'].items(): lines.append(f"| {k} | {v.get('calibration_n','—')} | {v.get('audit_n','—')} | {v.get('audit_coverage_pct','—')}% | {v.get('audit_coverage_wilson_95','—')} |")
    lines += ['','## Data quality',f"- Status: **{r['data_quality']['status']}**",f"- Rows: {r['data_quality'].get('rows')}",f"- Invalid date rate: {r['data_quality'].get('invalid_date_rate_pct')}%",f"- Invalid price rate: {r['data_quality'].get('invalid_price_rate_pct')}%",f"- Duplicate ID rate: {r['data_quality'].get('duplicate_rate_pct')}%",f"- Issues: {r['data_quality'].get('issues')}",'','## Interpretation', '- Bootstrap P is the resampling probability that nested backtest MAE beats seasonal naive; it is not the probability a future forecast is correct.', '- The 80% interval is calibrated on earlier origins and audited on later origins; Wilson intervals show sampling uncertainty.', '- Selecting a challenger for this report requires at least 8 outer origins, bootstrap P ≥95%, a positive 95% improvement interval, and clean source data. Otherwise the report uses seasonal naive. This is not a production deployment.', '- Transaction count is observed activity, not latent demand. Four-district pilot only; not investment advice.']
    if r.get('previous_run'):
        p=r['previous_run']; lines += ['','## Change since previous run',f"- New source snapshot: {p.get('new_source_snapshot')}",f"- Previous run: {p.get('previous_run_at')}",f"- Metric deltas: {p.get('metric_deltas_vs_previous_run')}"]
    return '\n'.join(lines)+'\n'

def run_agent(panel_path=PANEL,source_path=SOURCE,output_dir=OUT,state_path=None):
    panel,calendar=load_panel(Path(panel_path)); dq=audit_source(Path(source_path)); series=[]; rows=[]
    for _,g in panel.groupby(['gu_code','gu_name','housing_type'],sort=True):
      for metric in ('transaction_count','median_unit_price'):
        key=f"{g.iloc[0].gu_code}-{g.iloc[0].housing_type}-{metric}"; item,folds=run_series(g,calendar,metric,sum(map(ord,key)),dq['status']=='PASS')
        if item: series.append(item); rows.extend(folds)
    intervals=calibrate(rows)
    for s in series:
      for fc in s['forecast']:
        v=intervals.get(f"{s['metric']}_h{fc['horizon']}",{}); q=v.get('relative_error_quantile') if v.get('status')=='EVALUATED' else None
        fc['prediction_interval_80']={'status':'CALIBRATED','lower':round(max(0,fc['forecast']*(1-q)),2),'upper':round(fc['forecast']*(1+q),2),'relative_error_quantile':q} if q is not None else {'status':'NOT_CALIBRATED','lower':None,'upper':None}
    aggregate={}
    for metric in ('transaction_count','median_unit_price'):
      rs=[x for x in rows if x['metric']==metric]
      if not rs: continue
      a=np.mean([abs(x['actual']-x['agent_prediction']) for x in rs]); b=np.mean([abs(x['actual']-x['baseline_prediction']) for x in rs]); boot=bootstrap(rs,20261228+sum(map(ord,metric)))
      cov=[v['audit_coverage_pct'] for k,v in intervals.items() if k.startswith(metric+'_') and v.get('status')=='EVALUATED']; int_ok=len(cov)==3 and all(70<=x<=90 for x in cov)
      p=boot.get('bootstrap_probability_agent_beats_baseline_pct'); ci=boot.get('improvement_ci_95_pct')
      status='GREEN' if dq['status']=='PASS' and boot['origin_count']>=8 and p is not None and p>=95 and ci and ci[0]>0 and int_ok else 'AMBER' if dq['status']=='PASS' else 'RED'
      aggregate[metric]={'agent_mae':round(float(a),4),'baseline_mae':round(float(b),4),'improvement_pct':round(float((1-a/b)*100 if b else 0),2),**boot,'interval_audit_ok':int_ok,'status':status}
    meta={'project':'UrbanLens Autonomous Model-Selection Agent','run_at_utc':datetime.now(timezone.utc).isoformat(),'last_complete_month':calendar.max().strftime('%Y-%m'),'series_count':len(series),'candidate_models':list(CANDIDATES),'evaluation':'nested expanding-window rolling-origin; outer 3-step forecasts; inner selection uses past-only observations','outer_origins':sorted({x['origin'] for x in rows}),'forecast_horizon_months':H}
    report={'metadata':meta,'data_quality':dq,'aggregate':aggregate,'interval_calibration':intervals,'series':series,'backtest_rows':rows}
    if state_path and Path(state_path).exists():
      try:
        prev=json.loads(Path(state_path).read_text()); delta={m:{'agent_mae_change':round(x['agent_mae']-prev['aggregate'][m]['agent_mae'],4),'improvement_pct_change':round(x['improvement_pct']-prev['aggregate'][m]['improvement_pct'],2)} for m,x in aggregate.items() if m in prev.get('aggregate',{})}
        report['previous_run']={'source_unchanged':prev.get('source_sha256')==dq.get('sha256'),'new_source_snapshot':prev.get('source_sha256')!=dq.get('sha256'),'previous_run_at':prev.get('run_at_utc'),'metric_deltas_vs_previous_run':delta}
      except Exception: report['previous_run']={'status':'PREVIOUS_STATE_UNREADABLE'}
    out=Path(output_dir); out.mkdir(parents=True,exist_ok=True)
    (out/'autonomous_agent_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    (out/'autonomous_agent_report.md').write_text(render(report),encoding='utf-8'); pd.DataFrame(rows).to_csv(out/'agent_nested_backtest.csv',index=False,encoding='utf-8-sig')
    if state_path:
      Path(state_path).parent.mkdir(parents=True,exist_ok=True); Path(state_path).write_text(json.dumps({'run_at_utc':meta['run_at_utc'],'source_sha256':dq.get('sha256'),'latest_transaction_date':dq.get('latest_transaction_date'),'aggregate':aggregate},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report

def main():
    p=argparse.ArgumentParser(); p.add_argument('--panel',type=Path,default=PANEL); p.add_argument('--source',type=Path,default=SOURCE); p.add_argument('--output-dir',type=Path,default=OUT); p.add_argument('--state',type=Path); a=p.parse_args()
    r=run_agent(a.panel,a.source,a.output_dir,a.state)
    print(json.dumps({'metadata':r['metadata'],'data_quality':r['data_quality'],'aggregate':r['aggregate'],'interval_calibration':r['interval_calibration'],'decisions':[{'district':s['gu_name'],'type':s['housing_type'],'metric':s['metric'],'model':s['forecast_model'],'decision':s['forecast_decision']} for s in r['series']]},ensure_ascii=False,indent=2))
if __name__=='__main__': main()
