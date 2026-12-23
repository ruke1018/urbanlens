# Decision 005 — Model Selection, Conformal Uncertainty & Risk Segmentation (GATE 5)

- **Date**: 2026-12-23
- **Status**: Approved (Blanket PO Authorization, 2026-12-23)
- **Related Document**: `experiments/03_modeling_and_validation.md`, `data/processed/model_validation_report.json`

## Problem
"왜 더 단순한 방법으로 해결할 수 없는가?"(Principle 7)에 수치로 답하면서, 단순 점추정이 아닌 **예측 정확도 + 해석력 + 불확실성 보정(Calibration) + 운영 단순성**을 동시에 만족하는 최종 프로덕션 모델과 Risk Tier 체계를 선정해야 한다.

## Options
1. **Option 1 — `L0_Naive_Baseline` (동×주택유형 LSCO 중위가)**: 가장 단순하나 Test 2026 MdAPE **26.10%** ($R^2 = 0.570$), 개별 단지 물리·입지 차이를 전혀 설명 불가.
2. **Option 2 — `L1_Hedonic_Ridge` (해석 가능한 선형 통계 모형)**: MdAPE **16.80%** ($R^2 = 0.752$)로 Naive 대비 -9.3%p 개선, 그러나 잔차 `Moran's I = 0.2226`으로 비선형 공간 상호작용이 잔존하고 이분산 불확실성 구간 산출 불가.
3. **Option 3 — `L2b_XGBoost` 단독**: MdAPE **12.63%** ($R^2 = 0.811$)로 최고 점추정 성능이나, 별도 Quantile/불확실성 모델 구축 필요.
4. **Option 4 (채택) — `L3_LightGBM Quantile (p10/p50/p90) + Split Conformal Calibration (CQR)` + `HC3 Hedonic OLS` 해석 병행**:
   - 중앙값 예측(`p50`) MdAPE **12.63%** (아파트 **10.68%**, 연립·다세대 **17.66%**)로 `L2b_XGBoost`(12.63%)와 동등하면서, `L1_Hedonic_Ridge`(16.80%) 대비 **-4.17%p** 대폭 개선 및 잔차 공간 자기상관을 **0.2226 → 0.1318–0.1481**로 대폭 축소.
   - 2025 H2 보정 폴드 기반 **CQR 80% 예측구간**으로 미보정 Quantile(`42.8%`)의 심각한 과소커버리지를 **`72.4%`**(연립·다세대 **`80.6%`**)까지 복원.
   - 동시에 `HC3 Hedonic OLS` 계수를 요인 분해 해석 엔진으로 병행 제공해 설명력과 예측력을 모두 확보.

## Evidence
- `src/models/train_and_validate.py`, `data/processed/model_benchmark.csv`, `tests/test_models_validation.py` (4/4 PASS):
  - **2026 Temporal Holdout**: `L0 (26.10%) → L1 (16.80%) → L2a/L3 (12.63–12.90%)`.
  - **Spatial Leakage 감사**: Random 5-Fold (`4.48%`) vs Legal-Dong Spatial Block CV (`11.29%`, **+6.81%p 낙관 편향**) vs H3 Res 8 Spatial Block CV (`7.61%`).
  - **Risk Tier 단조 검증 (Strict Zero-Lookahead 2026 Test)**: `LOW (10.93%) < MEDIUM (14.74%) < HIGH (17.74%)` — 고위험군 실제 오차가 저위험군의 약 1.62배!

## Decision
**Option 4 (`L3_LightGBM Quantile + CQR 80% 예측구간` + `HC3 OLS` 해석 엔진 + 투명 규칙 기반 0–100 Risk Tier)**를 최종 모델로 채택한다. 딥러닝(MLP/GNN)은 정형 표본(5.1만건) 대비 운영 복잡도·해석력 저하가 크므로 명시적으로 배제한다.

## Why
- Principle 6–8의 6대 기준(예측성능, 해석력, 안정성, 데이터 요구량, 운영 복잡도, 비즈니스 효용)을 가장 균형 있게 충족하며, 연립·다세대 '깜깜이 시장'에서 80.6% 보정 커버리지와 단조 증가하는 Risk Tier를 실증했기 때문이다.

## Trade-off
- `L1` 선형 모형 대비 트리 모델은 학습·추론 파이프라인이 약간 복잡해지지만, 350 trees LightGBM은 전체 5.1만 건 학습이 수 초 내 완료되어 운영 부담이 매우 낮다.

## Risk
- **2026 아파트 상승장 Distribution Shift**: 2025 H2 보정치로 추정한 2026 아파트 80% 구간 커버리지가 `66.8%`로 명목 80%보다 다소 낮음(연립·다세대는 `80.6%`) → 월별/분기별 Rolling CQR 재보정 주기를 운영 가이드에 명시.

## Revisit Condition
- 분기별 모니터링에서 CQR 80% 구간 커버리지가 65% 미만으로 하락하거나, 연립·다세대 정밀좌표(무료 키 추가 등)가 80% 이상 확보되면 모델 및 CQR 보정치를 재학습한다.
