# FX Risk Pulse — 환율 시계열 분석 에이전트

## 목적
ECB의 USD/KRW 및 선택적 FRED 글로벌 금융시장 지표를 자동 수집하고, 단기 환율 예측·변동성 국면·역사적 VaR를 계산해 기업의 환노출 검토 우선순위를 지원하는 재현 가능한 분석 시스템입니다.

## 데이터
- USD/KRW: ECB reference exchange rates via Frankfurter API (API key 불필요)
- `VIXCLS`: CBOE VIX (FRED, optional context)
- `DGS10`: 미국 10년 국채 수익률 (FRED, optional context)
- `DTWEXBGS`: 미국 광의 달러지수 (FRED, optional context)
- FX 핵심 데이터는 ECB reference rates를 사용합니다. FRED macro context는 기본적으로 생략하며, `FXRP_FETCH_FRED_CONTEXT=1`일 때만 선택적으로 수집합니다. FRED 장애가 핵심 FX 분석을 중단시키지 않습니다.

## 분석 흐름
1. 실행 시 데이터 수집 및 날짜·결측·중복·양수 가격 검사
2. Random Walk, Drift, Mean Reversion, Fourier Ridge, Autoregressive Ridge 5개 후보 비교
3. 5개 관측치 앞 예측을 5거래일 간격으로 walk-forward backtest
4. 앞선 60% 기간에서 모델 선택, 뒤의 40%는 미사용 holdout으로 최종 평가
5. 2,000회 moving-block bootstrap으로 benchmark 대비 개선 근거 평가
6. 과거 검증 잔차로 80% 예측구간을 보정하고 holdout coverage 확인
7. 변동성 국면, 수입기업(USD 지급·환율 상승)/수출기업(USD 수취·환율 하락)별 historical VaR, 이상 변동 경보 계산
8. Markdown/CSV/JSON/PNG 결과 발행

## 실행
```bash
pip install pandas numpy requests scikit-learn matplotlib
python agent.py --output-dir output
pytest -q
```

## 산출물
- `output/latest_report.md`: 최종 업무 보고서
- `output/latest_metrics.json`: 구조화된 지표
- `output/forecast_5_observations.csv`: 5개 관측치 예측과 80% 구간
- `output/fx_risk_pulse.png`: 환율·변동성 대시보드
- `output/fred_market_data.csv`: 수집 데이터

## 비즈니스 활용
수입기업의 USD 지급 예정액, 수출기업의 USD 수취 예정액에 대해 변동성 급등 또는 예측구간 확대 시 환노출 재점검과 시나리오 검토를 촉발하는 early-warning 도구입니다. 헤지 비율 산정, 거래 실행, 투자 권유는 수행하지 않습니다.

## 해석상 한계
- FX는 random walk benchmark가 강한 시계열입니다. 챌린저 모델이 검증 기준을 넘지 못하면 에이전트는 benchmark를 유지합니다.
- VaR는 최근 252개 관측수익률의 방향별 불리한 단순 수익률 분위수(0 하한)이며 실제 기업의 손실률이나 최대 손실 보장이 아닙니다.
- 예측 origin은 마지막 실제 관측일입니다. ECB/TARGET 정규 휴일(1/1, 성금요일, 부활절 월요일, 5/1, 12/25·26)과 주말을 제외합니다. 예외 휴장은 별도 확인이 필요합니다.
- 매주 월요일 17:30 UTC(화요일 02:30 KST) 이후 자동 실행하도록 구성합니다. ECB 발표(현지 통상 16시) 이후 자료가 들어올 시간을 확보하고, 실행 시 예상 관측일이 없으면 예측 발행을 보류하고 stale 보고서를 생성합니다. 수동 실행도 동일한 기준입니다.
- 예측구간은 실제값을 분모로 하는 보정 오차 q를 정확히 역산한 point/(1+q)~point/(1-q)입니다.
- 모델 우위는 미래 성능을 보장하지 않습니다.
