"""Market time-series intelligence for UrbanLens.

Monthly transaction activity (liquidity proxy) and median unit prices by district/type.
Latest source month is excluded as incomplete. Expanding-window one-step-ahead rolling
backtests compare Fourier + lag Ridge with seasonal naive. Features at month t use only
observations available through t-1. No sensor/equipment data is used.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

PROJECT_ROOT=Path(__file__).resolve().parents[2]
DEFAULT_INPUT=PROJECT_ROOT/"data"/"processed"/"sales_clean_pilot.csv"
DEFAULT_OUTPUT=PROJECT_ROOT/"artifacts"/"market_intelligence"
MIN_MONTHLY_PRICE_TX=3
MIN_TRAIN_MONTHS=20
BACKTEST_MONTHS=11
FORECAST_HORIZON=3

def _truthy(s: pd.Series)->pd.Series:
    return s.astype(str).str.strip().str.lower().isin({"true","1","yes","y"})

def load_transactions(path: str|Path=DEFAULT_INPUT)->tuple[pd.DataFrame,str,str]:
    df=pd.read_csv(path,encoding="utf-8-sig",dtype={"gu_code":"string"},low_memory=False)
    required={"deal_date","gu_code","gu_name","housing_type","unit_price_manwon_m2"}
    missing=sorted(required.difference(df.columns))
    if missing: raise ValueError(f"Missing required transaction columns: {missing}")
    df["deal_dt"]=pd.to_datetime(df["deal_date"],errors="coerce")
    df["unit_price_manwon_m2"]=pd.to_numeric(df["unit_price_manwon_m2"],errors="coerce")
    valid=df["deal_dt"].notna() & df["unit_price_manwon_m2"].gt(0)
    if "is_price_outlier" in df.columns: valid &= ~_truthy(df["is_price_outlier"])
    df=df.loc[valid].copy()
    if df.empty: raise ValueError("No valid transaction rows remain after date/price/outlier checks.")
    latest_date=df["deal_dt"].max().date().isoformat()
    df["month"]=df["deal_dt"].dt.to_period("M").dt.to_timestamp()
    latest_month=df["month"].max()
    excluded=latest_month.strftime("%Y-%m")
    df=df.loc[df["month"]<latest_month].copy()
    if df.empty: raise ValueError("At least two calendar months are required after excluding the partial month.")
    return df,excluded,latest_date

def aggregate_monthly(transactions: pd.DataFrame)->pd.DataFrame:
    required={"month","gu_code","gu_name","housing_type","unit_price_manwon_m2"}
    missing=sorted(required.difference(transactions.columns))
    if missing: raise ValueError(f"Missing columns for monthly aggregation: {missing}")
    panel=(transactions.groupby(["gu_code","gu_name","housing_type","month"],dropna=False)
           .agg(transaction_count=("unit_price_manwon_m2","size"),
                median_unit_price=("unit_price_manwon_m2","median"))
           .reset_index().sort_values(["gu_code","housing_type","month"]))
    panel["gu_code"]=panel["gu_code"].astype(str)
    return panel

def _to_model_scale(values: np.ndarray,metric: str)->np.ndarray:
    values=np.asarray(values,dtype=float)
    if metric=="transaction_count": return np.log1p(np.clip(values,0.0,None))
    if metric=="median_unit_price":
        out=np.full(values.shape,np.nan,dtype=float); mask=np.isfinite(values)&(values>0)
        out[mask]=np.log(values[mask]); return out
    raise ValueError(f"Unsupported metric: {metric}")

def _from_model_scale(values: np.ndarray,metric: str)->np.ndarray:
    return np.maximum(0.0,np.expm1(values)) if metric=="transaction_count" else np.exp(values)

def _design_row(history: np.ndarray,t: int)->np.ndarray|None:
    filled=pd.Series(np.asarray(history,dtype=float)).ffill().to_numpy(dtype=float)
    if t<1 or t>len(filled) or not np.isfinite(filled[t-1]): return None
    lag12=filled[t-12] if t>=12 else filled[t-1]
    if not np.isfinite(lag12): lag12=filled[t-1]
    row=[t/12.0]
    for k in (1,2):
        angle=2.0*np.pi*k*t/12.0; row.extend([np.sin(angle),np.cos(angle)])
    row.extend([filled[t-1],lag12])
    return np.asarray(row,dtype=float)

def _fit_fourier_ridge(history: np.ndarray)->Ridge|None:
    hist=np.asarray(history,dtype=float); rows=[]; targets=[]
    for t in range(12,len(hist)):
        if not np.isfinite(hist[t]): continue
        row=_design_row(hist,t)
        if row is not None: rows.append(row); targets.append(float(hist[t]))
    if len(rows)<8: return None
    model=Ridge(alpha=2.0); model.fit(np.vstack(rows),np.asarray(targets,dtype=float)); return model

def _fourier_forecast_scaled(history: np.ndarray,horizon: int)->np.ndarray|None:
    hist=np.asarray(history,dtype=float).copy(); model=_fit_fourier_ridge(hist)
    if model is None: return None
    predictions=[]
    for _ in range(horizon):
        row=_design_row(hist,len(hist))
        if row is None: return None
        pred=float(model.predict(row.reshape(1,-1))[0]); predictions.append(pred); hist=np.append(hist,pred)
    return np.asarray(predictions,dtype=float)

def _seasonal_naive_scaled(history: np.ndarray,horizon: int)->np.ndarray:
    hist=np.asarray(history,dtype=float).copy(); predictions=[]
    for _ in range(horizon):
        t=len(hist); candidate=hist[t-12] if t>=12 else np.nan
        if not np.isfinite(candidate):
            prior=hist[np.isfinite(hist)]; candidate=prior[-1] if len(prior) else 0.0
        predictions.append(float(candidate)); hist=np.append(hist,float(candidate))
    return np.asarray(predictions,dtype=float)

def _metrics(actual:list[float],predicted:list[float])->dict[str,float|int|None]:
    a=np.asarray(actual,dtype=float); p=np.asarray(predicted,dtype=float)
    if len(a)==0: return {"n":0,"mae":None,"smape_pct":None}
    mae=float(np.mean(np.abs(a-p))); denom=np.abs(a)+np.abs(p)
    smape=float(np.mean(np.where(denom>0,200.0*np.abs(a-p)/denom,0.0)))
    return {"n":int(len(a)),"mae":round(mae,4),"smape_pct":round(smape,2)}

def _backtest(raw_values:np.ndarray,metric:str,months:list[pd.Timestamp])->tuple[dict[str,Any],list[dict[str,Any]]]:
    scaled=_to_model_scale(raw_values,metric); start=max(MIN_TRAIN_MONTHS,len(raw_values)-BACKTEST_MONTHS)
    actuals=[]; model_preds=[]; naive_preds=[]; rows=[]
    for t in range(start,len(raw_values)):
        actual=raw_values[t]
        if not np.isfinite(actual): continue
        history=scaled[:t]; model_scaled=_fourier_forecast_scaled(history,1)
        naive_scaled=_seasonal_naive_scaled(history,1)
        naive_value=float(_from_model_scale(naive_scaled,metric)[0])
        model_value=float(_from_model_scale(model_scaled,metric)[0]) if model_scaled is not None else None
        if model_value is not None:
            actuals.append(float(actual)); model_preds.append(model_value); naive_preds.append(naive_value)
        rows.append({"month":months[t].strftime("%Y-%m"),"actual":round(float(actual),4),
                     "fourier_ridge":round(model_value,4) if model_value is not None else None,
                     "seasonal_naive":round(naive_value,4),"fourier_available":model_value is not None})
    mm=_metrics(actuals,model_preds); nm=_metrics(actuals,naive_preds)
    selected="FOURIER_RIDGE" if mm["n"]>0 and nm["mae"] is not None and mm["mae"]<=nm["mae"] else "SEASONAL_NAIVE"
    return {"selected_model":selected,"fourier_ridge":mm,"seasonal_naive":nm},rows

def _forecast(raw_values:np.ndarray,metric:str,horizon:int,selected_model:str)->tuple[list[float],list[float]]:
    scaled=_to_model_scale(raw_values,metric); model_scaled=_fourier_forecast_scaled(scaled,horizon)
    naive_scaled=_seasonal_naive_scaled(scaled,horizon)
    model_values=_from_model_scale(model_scaled,metric).tolist() if model_scaled is not None else _from_model_scale(naive_scaled,metric).tolist()
    naive_values=_from_model_scale(naive_scaled,metric).tolist()
    chosen=model_values if selected_model=="FOURIER_RIDGE" and model_scaled is not None else naive_values
    return [round(float(x),2) for x in chosen],[round(float(x),2) for x in naive_values]

def _series_result(group:pd.DataFrame,calendar:pd.DatetimeIndex,metric:str,horizon:int)->tuple[dict[str,Any],list[dict[str,Any]]]:
    key=group.iloc[0]; indexed=group.set_index("month").reindex(calendar)
    counts=indexed["transaction_count"].fillna(0).to_numpy(dtype=float)
    if metric=="transaction_count": raw=counts; months=list(calendar)
    else:
        prices=indexed["median_unit_price"].where(indexed["transaction_count"].fillna(0)>=MIN_MONTHLY_PRICE_TX)
        vals=prices.to_numpy(dtype=float); observed=np.flatnonzero(np.isfinite(vals))
        if len(observed)==0: return {},[]
        first=int(observed[0]); raw=vals[first:]; months=list(calendar[first:])
    backtest,folds=_backtest(raw,metric,months); chosen,naive=_forecast(raw,metric,horizon,backtest["selected_model"])
    last_month=months[-1]; future=pd.date_range(last_month+pd.offsets.MonthBegin(1),periods=horizon,freq="MS")
    history=[{"month":m.strftime("%Y-%m"),"value":round(float(v),2) if np.isfinite(v) else None}
             for m,v in zip(months[-24:],raw[-24:])]
    result={"series_id":f"{key['gu_code']}_{key['housing_type']}_{metric}","gu_code":str(key["gu_code"]),
            "gu_name":str(key["gu_name"]),"housing_type":str(key["housing_type"]),"metric":metric,
            "unit":"건" if metric=="transaction_count" else "만원/㎡","selected_model":backtest["selected_model"],
            "backtest":backtest,"history":history,
            "forecast":[{"month":m.strftime("%Y-%m"),"forecast":chosen[i],"seasonal_naive":naive[i]} for i,m in enumerate(future)],
            "latest_observed_month":last_month.strftime("%Y-%m")}
    for row in folds:
        row.update({"gu_code":str(key["gu_code"]),"gu_name":str(key["gu_name"]),
                    "housing_type":str(key["housing_type"]),"metric":metric})
    return result,folds

def _aggregate_backtest(series:list[dict[str,Any]],metric:str)->dict[str,Any]:
    subset=[s for s in series if s["metric"]==metric]; actual=[]; model=[]; naive=[]
    for s in subset:
        for row in s.get("_fold_rows",[]):
            if row.get("fourier_ridge") is None:
                continue
            actual.append(float(row["actual"])); model.append(float(row["fourier_ridge"])); naive.append(float(row["seasonal_naive"]))
    return {"series_count":len(subset),"fourier_ridge":_metrics(actual,model),"seasonal_naive":_metrics(actual,naive)}

def generate_report(input_path:str|Path=DEFAULT_INPUT,output_dir:str|Path=DEFAULT_OUTPUT,horizon:int=FORECAST_HORIZON)->dict[str,Any]:
    if horizon<1 or horizon>6: raise ValueError("horizon must be between 1 and 6 months")
    tx,excluded,latest_date=load_transactions(input_path); panel=aggregate_monthly(tx)
    calendar=pd.date_range(panel["month"].min(),panel["month"].max(),freq="MS")
    results=[]; all_folds=[]
    for _,group in panel.groupby(["gu_code","gu_name","housing_type"],sort=True):
        for metric in ("transaction_count","median_unit_price"):
            item,folds=_series_result(group,calendar,metric,horizon)
            if item:
                item["_fold_rows"]=folds; results.append(item); all_folds.extend(folds)
    public=[{k:v for k,v in item.items() if k!="_fold_rows"} for item in results]
    report={"metadata":{"project":"UrbanLens Market Time-Series Intelligence","source_file":Path(input_path).name,
        "latest_source_transaction_date":latest_date,"excluded_partial_month":excluded,
        "last_complete_month":panel["month"].max().strftime("%Y-%m"),"forecast_horizon_months":horizon,
        "monthly_price_min_transactions":MIN_MONTHLY_PRICE_TX,"backtest":"expanding-window one-step-ahead rolling origin",
        "features":["linear_trend","annual_fourier_k1_k2","lag_1","lag_12"],
        "models":["FOURIER_RIDGE","SEASONAL_NAIVE"],"scope":"Seoul pilot districts only: Mapo, Seongdong, Gangseo, Gwanak",
        "interpretation":"Transaction count is observed market activity, not latent demand. Forecasts are exploratory and not investment recommendations."},
        "backtest_summary":{m:_aggregate_backtest(results,m) for m in ("transaction_count","median_unit_price")},"series":public}
    out=Path(output_dir); out.mkdir(parents=True,exist_ok=True)
    panel.to_csv(out/"monthly_panel.csv",index=False,encoding="utf-8-sig")
    pd.DataFrame(all_folds).to_csv(out/"rolling_backtest.csv",index=False,encoding="utf-8-sig")
    (out/"forecast.json").write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return report

def main()->None:
    parser=argparse.ArgumentParser(description="Run UrbanLens market time-series intelligence.")
    parser.add_argument("--input",default=str(DEFAULT_INPUT)); parser.add_argument("--output-dir",default=str(DEFAULT_OUTPUT))
    parser.add_argument("--horizon",type=int,default=FORECAST_HORIZON); args=parser.parse_args()
    report=generate_report(args.input,args.output_dir,args.horizon)
    print(json.dumps({"metadata":report["metadata"],"backtest_summary":report["backtest_summary"],
        "series_count":len(report["series"]),"forecast_rows":sum(len(s["forecast"]) for s in report["series"])},ensure_ascii=False,indent=2))
if __name__=="__main__": main()
