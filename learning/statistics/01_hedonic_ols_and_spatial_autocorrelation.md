# 01. HC3 강건 Hedonic OLS와 비모수 검정으로 가설 H1·H4·H5 검증하기

> **Category**: `learning/statistics/`  
> **Phase**: PHASE 6 (EDA / Statistical Analysis)

## Question
ML 모델에 데이터를 바로 넣기 전에, 통계학적으로 "연립·다세대의 거래 희소성·전세 리스크가 정말 아파트보다 높은가(H1)", "침수 이력이 다른 입지 요인을 통제한 뒤에도 가격에 유의하게 반영되는가(H5)"를 어떻게 엄밀히 검정하는가?

## Concept
1. **비모수 검정 (Mann-Whitney U)**: 거래 건수(`tx_count_12m`)와 전세가율(`jeonse_to_sale_ratio`)은 강한 우편향·극단치를 가지므로 정규성 가정의 t-검정 대신 순위 기반 Mann-Whitney U 검정이 적합하다.
2. **Hedonic Log-Linear OLS + HC3 Robust SE**: 부동산 가격 잔차는 고가 단지일수록 분산이 커지는 이분산성(Heteroskedasticity)을 보인다. 로그 변환(`log(단가)`)으로 비율 효과 해석($\approx (e^\beta - 1)\times 100\%$)을 얻고, **HC3 이분산 강건 표준오차**를 사용해 과장된 t-통계량을 방지한다.
3. **VIF (Variance Inflation Factor)**: 다중공선성 진단. 다항항(`age`, `age^2`)의 높은 VIF는 구조적 공선성이므로 계수 해석 시 1차·2차항을 함께 해석해야 한다.

## Why it matters
ML 모델의 Feature Importance는 "중요하다"는 크기만 알려줄 뿐, 공변량을 통제했을 때 **방향성(+/-), 통계적 유의성($p$-value), 신뢰구간(95% CI)**을 제시하지 못한다. 정책·금융·임차인 의사결정에는 통계적 근거가 필수다.

## Experiment
`src/models/eda_stats.py`에서 9,707개 단지와 51,189건 매매(`mart.fact_sales_enriched`)를 대상으로 Mann-Whitney U 검정 3종과 `statsmodels` HC3 Hedonic OLS 2종(Full Market `N=50,364`, `BUILDING_EXACT` `N=23,093`)을 실행했다.

## Result
- **H1 입증**: 연립·다세대의 12개월 희소 단지 비율 **95.6%**(아파트 52.2%, $p = 6.3\times 10^{-231}$), 고위험 전세가율($\ge 80\%$) 비율 **26.7%**(아파트 9.6%, $p = 2.3\times 10^{-33}$).
- **직거래 할인 실증**: 공변량 통제 후에도 직거래는 중개거래 대비 **-25.22%**($t = -20.17$, $p = 1.7\times 10^{-90}$) 낮게 거래됨.
- **H5 침수 할인 실증**: 자치구·면적·층·연식·공시지가·역거리를 모두 통제한 뒤에도 2022–2025 침수흔적도 폴리곤 직접 중첩 단지는 **-16.59%**($t = -7.09$, $p = 1.3\times 10^{-12}$), 반경 300m 침수율 +1%p당 **-1.03%**($t = -7.58$)의 유의한 가격 할인이 존재.

## What I learned
- 단순 기술통계 비교("침수 구역이 싸다")는 관악구·강서구 효과가 섞인 교란(Confounding)일 수 있지만, 자치구·공시지가·역세권을 통제한 HC3 OLS에서도 `-16.59%`가 유지됨을 보임으로써 침수 취약성이 독립적인 가격·리스크 요인임을 입증했다.
- 직거래의 `-25.22%` 할인은 리스크 등급(가격 괴리/특수거래 신호)에 반드시 포함되어야 하는 핵심 도메인 인사이트였다.

## How it affected the project
- PHASE 8의 `Valuation Confidence & Risk Tier` 점수 설계에 **직거래 비중**, **전세가율 $\ge 80\%$**, **침수 폴리곤 중첩/300m 침수비율**, **거래 희소성**을 실측 통계 근거와 연결해 반영했다.
- 서비스 시세 추정(Scoring) 시 `is_direct_deal_int = 0`으로 설정해 직거래 특수할인이 배제된 "정상 중개 시장 적정가"를 산출하도록 설계했다.
