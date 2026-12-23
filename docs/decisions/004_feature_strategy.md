# Decision 004 — Feature Engineering Strategy (GATE 4)

- **Date**: 2026-12-23
- **Status**: Approved (Blanket PO Authorization, 2026-12-23)
- **Related Code**: `src/features/build_features.py`, `tests/test_features.py`

## Problem
PHASE 4(MAUP)에서 `H3 Res 9` 단일단지 셀의 자기암기(Self-Memorization) 함정을 확인했고, PHASE 3에서 2024년 공시지가 시점 누수를 적발했다. 아파트(`BUILDING_EXACT` 69.5%)와 연립·다세대(`PARCEL_DONG` 97.9%)를 하나의 통합 파이프라인에서 누수 없이 다루기 위한 피처 전략을 확정해야 한다.

## Options
1. **Option 1 — 전체 기간 동/H3 평균 가격 조인**: 구현 간단하나 미래 시점 누수 + 자기단지 암기 발생(부적합).
2. **Option 2 — 아파트 정밀좌표군과 연립다세대 완전 분리 피처셋**: 두 개의 별도 파이프라인 유지보수 비용 증가.
3. **Option 3 (채택) — 통합 2-Tier Zero-Leakage Feature Set (28 수치 + 3 범주)**:
   - 모든 근린 가격 집계(`log_pit_dong_lsco_price_12m`, `log_h3r8_lsco_price`, `log_buf500_lsco_price`)를 **Train Split 전용 + Leave-Self-Complex-Out(LSCO) + Bayesian Shrinkage($m=5$)**로 산출.
   - `is_building_exact` 명시 지시변수로 2-Tier 좌표 정밀도를 모델에 투명하게 전달(비아파트의 미시 거리 피처는 결측으로 유지하고 Tree 모델의 네이티브 결측 분기 + 선형 모델의 중앙값 대치 활용).
   - `flood_exposure_best`: 정밀좌표군은 `300m Buffer 침수비율`, `PARCEL_DONG`은 `법정동 침수비율`로 최적 가용 물리 취약성 통합.

## Evidence
- `tests/test_features.py::test_lsco_no_self_complex_leakage`: 특정 단지의 학습 가격을 50배로 교란(Perturbation)해도 해당 단지의 `log_pit_dong_lsco_price_12m`, `log_h3r8_lsco_price`, `log_buf500_lsco_price`가 **소수점 끝까지 0.000000 불변**임을 단위 테스트로 증명.
- PHASE 6 HC3 OLS에서 `log_land_price`(+28.5%), `building_age_10y`(-12.0%), `is_direct`(-25.2%), `subway_lines_500m`(+2.1%), `in_flood_zone`(-16.6%), `flood_buf300_pct`(-1.03%/1%p) 모두 $p < 0.01$ 통계적 유의성 확인.

## Decision
**Option 3 (28 수치 + 3 범주, 엄격한 PIT + LSCO Feature Set)**을 확정한다.

## Why
- 자기단지 암기와 시점 누수를 코드 및 자동화 테스트로 원천 차단하면서, 아파트와 연립·다세대 전체(51,189건)에 일관된 설명·예측·불확실성 추정이 가능하기 때문이다.

## Trade-off
- LSCO를 적용하면 학습/검증 점수가 자기암기 모델보다 보수적으로(더 현실적으로) 나타나지만, 신규·희소 단지에 대한 실제 일반화 성능이 훨씬 정직해진다.

## Risk
- 전세 기준가(`log_jeonse_ref_per_m2`)는 15.3% 거래에서 미매칭(결측) → `has_jeonse_ref` 지시변수와 함께 제공해 결측 자체가 시장 희소성 신호로 작동하게 처리.

## Revisit Condition
- PHASE 8–9 모델링에서 `PARCEL_DONG` 연립·다세대의 오차가 과도하게 크면 주택유형별 분리 모델을 추가 비교한다.
