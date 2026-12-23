# Experiment 03 — Modeling, Conformal Uncertainty & Validation (`PHASE 8 & 9`)

- **Reproducible Code**: `src/models/train_and_validate.py`, `src/models/similarity.py`
- **Verification**: `pytest -v tests/test_models_validation.py` (**4/4 PASSED**)
- **Data Outputs**: `data/processed/model_benchmark.csv`, `data/processed/model_validation_report.json`, `data/processed/complex_valuation_risk.csv`, `sql/04_mart_valuation_risk_seed.sql`

---

## 1. Progressive Model Ladder (Strict Temporal Holdout: Train 2024–2025 → Test 2026)

| 단계 / 모델 | Test $R^2$ (log) | 전체 MdAPE (%) | 아파트 MdAPE (%) | 연립·다세대 MdAPE (%) | RMSE (만원/㎡) | 잔차 Moran's I ($p$) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `L0_Naive_Baseline` (동×유형 LSCO) | 0.5698 | 26.10% | 24.58% | 28.90% | 557.7 | 0.2530 (0.005) |
| `L1_Hedonic_Ridge` (통계 선형) | 0.7523 | 16.80% | 15.02% | 20.93% | 449.2 | 0.2226 (0.005) |
| `L2a_LightGBM` | **0.8111** | 12.90% | 11.01% | 17.68% | 401.9 | 0.1318 (0.005) |
| `L2b_XGBoost` | **0.8111** | **12.63%** | 10.69% | **17.63%** | **395.9** | **0.1312** (0.005) |
| **`L3_LGBM_Median_CQR` (채택)** | 0.8092 | **12.63%** | **10.68%** | 17.66% | 406.0 | 0.1481 (0.005) |

> **왜 ML이 필요한가? (Principle 7 답변)**: 해석 가능한 선형 통계 모형(`L1_Hedonic_Ridge`)은 Naive 대비 MdAPE를 -9.3%p 줄였으나, `L3_LGBM_Median_CQR`은 선형 모형 대비 전체 MdAPE를 추가로 **-4.17%p**(아파트 -4.34%p, 연립·다세대 -3.27%p) 개선하고, 잔차 공간 자기상관(`Moran's I`)도 `0.2226 → 0.1318–0.1481`로 대폭 흡수하며, **보정된 80% 예측구간**까지 직접 산출한다.

---

## 2. Spatial Block CV vs Random K-Fold 누수 감사

| 검증 분할 방식 | 평균 MdAPE (%) | 표준편차 (%p) | 평균 $R^2$ (log) | 진단 |
| :--- | :---: | :---: | :---: | :--- |
| 5-Fold **Random K-Fold** (잘못된 관행) | **4.48%** | 0.04 | 0.9647 | ⚠️ 동일 단지/이웃 거래가 Train·Val에 동시 등장해 성능 극심 과대평가 |
| 5-Fold **Spatial Block CV (법정동 그룹)** | **11.29%** | 1.99 | 0.8320 | **+6.81%p 공간 낙관 편향(Spatial Optimism Gap)** 실측! |
| 5-Fold **Spatial Block CV (H3 Res 8 그룹)** | **7.61%** | 0.44 | 0.8153 | 미지 H3 격자 일반화 성능 진단 |
| **Strict Temporal Holdout (2026 미래)** | **12.63%** | — | 0.8092 | 실제 배포 시 직면하는 시공간 이동(Regime Shift) 포함 정직한 성능 |

---

## 3. Conformalized Quantile Regression (CQR) 불확실성 보정 및 Risk Tier 검증

### 80% 예측구간 보정 결과 (Calibration: 2025 H2 → Unseen Test: 2026)
- 미보정 LightGBM Quantile (`p10–p90`) 실제 커버리지: **42.76%** (심각한 과신/과소커버리지!)
- **CQR 보정 후 2026 Test 커버리지**: 전체 **72.41%** — 특히 **연립·다세대 `80.59%`**(명목 80% 정밀 달성!), 아파트 **`66.82%`**(2026년 서울 아파트 시세 상승 추세에 따른 Distribution Shift 정직 보고).

### Valuation Confidence & Risk Tier 단조성 검증 (Strict Zero-Lookahead Point-in-Time, Unseen 2026 Test)

| Risk Tier | 전체 파일럿 단지 수 | 2026 Test 거래 수 | 2026 실제 MdAPE (%) | 중위 80% 구간폭 비율 | 의사결정 활용 |
| :---: | :---: | :---: | :---: | :---: | :--- |
| **LOW** (`<30점`) | 492 | 7,906 | **10.93%** | 31.1% | 자동 시세 참조 신뢰도 높음 |
| **MEDIUM** (`30–54점`) | 2,382 | 3,693 | **14.74%** | 67.7% | 유사 단지 및 전세가율 병행 확인 권장 |
| **HIGH** (`≥55점`) | 6,833 | 4,267 | **17.74%** | 89.5% | 거래 공백·불확실성·전세/침수 리스크 집중 정밀 심사 대상 |

![Model Validation & Risk Tier Monotonicity](figures/model_validation_summary.png)
