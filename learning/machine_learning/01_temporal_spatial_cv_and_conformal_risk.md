# 01. Random K-Fold의 공간 누수(+6.8%p)와 CQR 기반 불확실성·리스크 계층화

> **Category**: `learning/machine_learning/`  
> **Phase**: PHASE 8 & 9 (Modeling & Validation)

## Question
공간·시계열 부동산 데이터에서 일반적인 Random K-Fold와 미보정 Quantile Regression을 그대로 쓰면 어떤 착시가 발생하며, 이를 어떻게 검증·보정해야 하는가?

## Concept
1. **Spatial Leakage**: 무작위 분할(Random K-Fold)에서는 같은 아파트 단지의 2025년 3월 거래가 Train에, 2025년 4월 거래가 Validation에 들어가 모델이 "공간 일반화"가 아니라 "동일 단지 암기"로 가짜 4%대 오차를 만든다.
2. **Conformalized Quantile Regression (CQR, Romano et al. 2019)**: 트리 기반 Quantile Regression의 예측구간 `[q10, q90]`은 학습 데이터 과적합과 시계열 변동으로 실제 커버리지가 40~50%로 좁아지기 쉽다. 별도 시간 보정 폴드에서 비순응도 점수 $E_i = \max(\hat{q}_{10}(x_i)-y_i,\; y_i-\hat{q}_{90}(x_i))$의 분위수 $Q_{1-\alpha}$를 양끝에 더해 분포 무가정(Distribution-free) 유한표본 보정을 수행한다.
3. **Risk Tier Monotonicity**: 리스크 등급(`LOW`/`MEDIUM`/`HIGH`)은 사후 미관측 데이터에서 실제 예측 오차와 단조 증가해야 의사결정 도구로서 신뢰할 수 있다.

## Why it matters
UrbanLens의 목표는 "낮은 오차 자랑"이 아니라, 금융 심사자·임차인에게 **"어느 단지가 추정 신뢰도가 낮아 정밀 확인이 필요한가"**를 정직하게 알려주는 것이다.

## Experiment
`src/models/train_and_validate.py`에서 ① Random 5-Fold vs Legal-Dong/H3 Spatial Block CV vs 2026 Temporal Holdout 비교, ② Raw Quantile vs 2025 H2 보정 CQR의 2026 Test 커버리지 비교, ③ 4대 리스크 요소 기반 `LOW`/`MEDIUM`/`HIGH` 등급의 2026 Test 실제 MdAPE 단조성 검증을 수행했다.

## Result
- **Random K-Fold 착시 실측**: Random 5-Fold MdAPE **4.48%**($R^2=0.965$) vs Legal-Dong Spatial Block CV **11.29%**(**+6.81%p 낙관 편향**) vs 2026 Temporal Holdout **12.63%**.
- **CQR 보정 효과**: Raw Quantile 80% 구간 커버리지 **42.76%** → CQR 보정 후 **72.41%**(연립·다세대 **80.59%** 정밀 달성; 아파트는 2026년 상승장 시프트로 66.82%).
- **Risk Tier 단조 검증 통과 (Zero-Lookahead PIT)**: 미관측 2026 Test MdAPE `LOW 10.93% < MEDIUM 14.74% < HIGH 17.74%`.

## What I learned
- 부동산 포트폴리오에서 "Random K-Fold $R^2=0.96$, MAPE 4%"라고 주장하는 것은 거의 대부분 Spatial/Temporal Leakage의 산물이다.
- CQR 보정은 특히 거래가 희소한 연립·다세대에서 `42.8% → 80.6%`로 극적인 신뢰구간 복원 효과를 보였으며, 상승장 아파트의 커버리지 저하(66.8%)는 분기별 Rolling 재보정의 필요성을 정량적으로 증명한다.

## How it affected the project
- `docs/decisions/005_model_selection.md`에서 `L3_LGBM_Median_CQR` + 투명 Risk Tier를 프로덕션 모델로 확정하고, `tests/test_models_validation.py`에 단조성·보정 커버리지·Spatial CV 갭 자동 검증을 포함시켰다.
