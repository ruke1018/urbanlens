"""Deterministic market-watch agent grounded only in UrbanLens forecast outputs."""
from __future__ import annotations
import argparse, json
from pathlib import Path
from typing import Any

PROJECT_ROOT=Path(__file__).resolve().parents[2]
DEFAULT_REPORT=PROJECT_ROOT/"artifacts"/"market_intelligence"/"forecast.json"
DEFAULT_OUTPUT=PROJECT_ROOT/"artifacts"/"market_intelligence"

def _edge_pct(item:dict[str,Any])->float:
    fourier=item["backtest"]["fourier_ridge"]["mae"]
    naive=item["backtest"]["seasonal_naive"]["mae"]
    if fourier is None or naive is None or naive<=0: return 0.0
    return max(0.0,(float(naive)-min(float(fourier),float(naive)))/float(naive)*100.0)

def _latest_values(item:dict[str,Any],n:int)->list[float]:
    values=[float(x["value"]) for x in item["history"] if x.get("value") is not None]
    return values[-n:]

def build_market_watch(report:dict[str,Any])->dict[str,Any]:
    by_key={(s["gu_code"],s["housing_type"],s["metric"]):s for s in report.get("series",[])}
    keys=sorted({(s["gu_code"],s["housing_type"]) for s in report.get("series",[])})
    signals=[]
    for gu_code,housing_type in keys:
        activity=by_key.get((gu_code,housing_type,"transaction_count"))
        price=by_key.get((gu_code,housing_type,"median_unit_price"))
        if not activity or not price or not activity.get("forecast") or not price.get("forecast"): continue
        recent_activity=_latest_values(activity,3); recent_price=_latest_values(price,1)
        if not recent_activity or not recent_price: continue
        recent_avg=sum(recent_activity)/len(recent_activity)
        forecast_avg=sum(float(x["forecast"]) for x in activity["forecast"])/len(activity["forecast"])
        activity_change=(forecast_avg/recent_avg-1)*100 if recent_avg>0 else 0.0
        latest_price=recent_price[-1]; forecast_price=float(price["forecast"][-1]["forecast"])
        price_change=(forecast_price/latest_price-1)*100 if latest_price>0 else 0.0
        a_state="UP" if activity_change>=10 else "DOWN" if activity_change<=-10 else "FLAT"
        p_state="UP" if price_change>=3 else "DOWN" if price_change<=-3 else "FLAT"
        signal=f"ACTIVITY_{a_state}_PRICE_{p_state}"
        checks={
          ("UP","UP"):["거래량 증가가 실제 거래 표본 확대인지 확인","매물 재고와 신규 공급을 함께 확인","가격 상승이 특정 단지·면적에 편중됐는지 확인"],
          ("UP","DOWN"):["거래량 증가와 가격 약세가 동시에 나타나는 원인 확인","급매 비중과 매물 체류기간 확인","주택 유형·면적별 거래 구성 변화 확인"],
          ("DOWN","UP"):["소수 고가 거래가 중위값을 끌어올렸는지 확인","거래 표본 수와 가격 분포 확인","매물 재고 및 거래 성사율 확인"],
          ("DOWN","DOWN"):["거래 둔화와 가격 약세의 동반 여부를 추가 관찰","금융·정책·공급 요인과 거래 취소 여부 확인","추가 한 달 데이터로 신호 지속성 확인"]
        }
        next_checks=checks.get((a_state,p_state),["거래량과 가격 방향을 다음 월 데이터로 재확인","거래 표본 구성과 매물 재고를 함께 점검"])
        folds=min(int(activity["backtest"]["fourier_ridge"]["n"]),int(price["backtest"]["fourier_ridge"]["n"]))
        edge=min(_edge_pct(activity),_edge_pct(price))
        strength="HIGH" if folds>=8 and edge>=15 else "MEDIUM" if folds>=8 else "LOW"
        signals.append({
          "gu_code":gu_code,"gu_name":activity["gu_name"],"housing_type":housing_type,"signal":signal,
          "activity_change_vs_recent3m_pct":round(activity_change,1),
          "price_change_vs_latest_observed_pct":round(price_change,1),
          "activity_selected_model":activity["selected_model"],"price_selected_model":price["selected_model"],
          "validation_folds":folds,"minimum_model_edge_pct":round(edge,1),"backtest_strength":strength,
          "next_checks":next_checks
        })
    signals.sort(key=lambda x:(x["backtest_strength"]!="HIGH",-abs(x["activity_change_vs_recent3m_pct"])))
    return {
      "agent":"UrbanLens Deterministic Market Watch",
      "as_of_month":report.get("metadata",{}).get("last_complete_month"),
      "source_latest_transaction_date":report.get("metadata",{}).get("latest_source_transaction_date"),
      "signals":signals,
      "guardrails":[
        "Transaction counts measure observed transaction activity, not latent buyer demand.",
        "Signals are prompts for further investigation, not property buy/sell recommendations.",
        "Forecasts are exploratory three-month outputs from four Seoul pilot districts only.",
        "Backtest strength is not a calibrated probability."
      ]
    }

def render_markdown(watch:dict[str,Any])->str:
    lines=["# UrbanLens Market Watch","",f"- 기준월: {watch.get('as_of_month')}",
      f"- 원천 최신 거래일: {watch.get('source_latest_transaction_date')}","",
      "| 자치구 | 주택유형 | 신호 | 거래활동 변화 | 가격 전망 변화 | 검증 강도 |",
      "|---|---|---|---:|---:|---|"]
    for s in watch["signals"]:
        lines.append(f"| {s['gu_name']} | {s['housing_type']} | {s['signal']} | {s['activity_change_vs_recent3m_pct']:+.1f}% | {s['price_change_vs_latest_observed_pct']:+.1f}% | {s['backtest_strength']} ({s['validation_folds']} folds) |")
    lines.extend(["","## 다음 확인 항목"])
    for s in watch["signals"]:
        lines.append(f"### {s['gu_name']} · {s['housing_type']} · {s['signal']}")
        lines.extend([f"- {x}" for x in s["next_checks"]])
    lines.extend(["","## 해석 한계"])
    lines.extend([f"- {x}" for x in watch["guardrails"]])
    return "\n".join(lines)+"\n"

def run_agent(report_path:str|Path=DEFAULT_REPORT,output_dir:str|Path=DEFAULT_OUTPUT)->dict[str,Any]:
    report=json.loads(Path(report_path).read_text(encoding="utf-8"))
    watch=build_market_watch(report)
    out=Path(output_dir); out.mkdir(parents=True,exist_ok=True)
    (out/"market_watch.json").write_text(json.dumps(watch,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    (out/"market_watch.md").write_text(render_markdown(watch),encoding="utf-8")
    return watch

def main()->None:
    parser=argparse.ArgumentParser(description="Run the grounded UrbanLens market-watch agent.")
    parser.add_argument("--report",default=str(DEFAULT_REPORT)); parser.add_argument("--output-dir",default=str(DEFAULT_OUTPUT))
    args=parser.parse_args(); watch=run_agent(args.report,args.output_dir)
    print(json.dumps({"as_of_month":watch["as_of_month"],"signal_count":len(watch["signals"]),
      "signals":[{"district":s["gu_name"],"housing_type":s["housing_type"],"signal":s["signal"],
        "activity_change_pct":s["activity_change_vs_recent3m_pct"],"price_change_pct":s["price_change_vs_latest_observed_pct"],
        "strength":s["backtest_strength"]} for s in watch["signals"]]},ensure_ascii=False,indent=2))
if __name__=="__main__": main()
