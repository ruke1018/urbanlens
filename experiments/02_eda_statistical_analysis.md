# Experiment 02 — EDA & Inferential Statistical Analysis (`PHASE 6`)

- **Reproducible Code**: `src/models/eda_stats.py`
- **Data Outputs**: `data/processed/eda_statistical_results.json`, `data/processed/hedonic_ols_coefficients.csv`
- **Charts**: `experiments/figures/eda_apt_vs_villa_risk.png`, `experiments/figures/hedonic_ols_forest.png`

---

## 1. 가설 H1 통계 검정 — 아파트 vs 연립·다세대 시장 구조 격차

| 지표 | 아파트 (1,297단지) | 연립·다세대 (8,410단지) | 통계 검정 (Mann-Whitney U) | 결론 |
| :--- | :---: | :---: | :---: | :--- |
| 최근 12개월 거래건수 중위수 | **2.0건** | **1.0건** | $p = 6.28 \times 10^{-231}$ | **H1 강력 지지** |
| 최근 12개월 거래 희소 단지 비율 (`<3건`) | **52.2%** | **95.6%** | — | 연립·다세대의 95.6%가 거래 공백 상태 |
| 전세가율 중위수 | **59.2%** | **69.0%** | $p = 2.28 \times 10^{-33}$ | 비아파트의 임차 리스크 유의하게 높음 |
| 고위험 전세가율(`≥80%`) 단지 비율 | **9.6%** | **26.7%** | — | 연립·다세대가 아파트 대비 **2.8배** 높음 |
| 직거래 vs 중개거래 중위 단가 | 직거래 942.9 vs 중개 1,261.1 만원/㎡ | (전체 51,189건, 직거래 8.5%) | $p = 1.89 \times 10^{-224}$ | 직거래의 구조적 할인·특수거래 혼입 확인 |

![Apt vs Villa Risk Distribution](figures/eda_apt_vs_villa_risk.png)

---

## 2. 해석 가능한 통계 모형 (HC3 Heteroskedasticity-Robust Hedonic Log-Linear OLS)

### 모형 적합도
- **Full Market OLS (`N = 50,364`)**: $R^2 = 0.6784$, Adj. $R^2 = 0.6783$, $F = 6289.99$
- **BUILDING_EXACT Micro-Spatial OLS (`N = 23,093`)**: $R^2 = 0.5578$, Adj. $R^2 = 0.5575$, $F = 1626.25$
- *VIF 진단*: `building_age_10y`와 2차항 `building_age_10y_sq` 간 구조적 다중공선성(`max_vif ≈ 200`) 외 비다항 피처는 안정적이며, 비선형 재건축 U자 곡선을 포착하기 위해 2차항을 유지하되 ML 단계에서 비선형 트리 모델로 확장 검토.

### 핵심 물리·공간 요인 계수 (`OLS_Building_Exact_Spatial`, HC3 Robust SE)

| 변수 | 회귀계수 ($\hat{\beta}$) | HC3 $t$-통계량 | $p$-value | 경제적 해석 (단위 변화당 단가 영향) | 가설 검증 |
| :--- | :---: | :---: | :---: | :--- | :--- |
| `log_land_price` (공시지가) | **+0.2505** | +15.52 | $2.6 \times 10^{-54}$ | 공시지가 탄력성 +0.25 (강한 기준가 앵커) | H4 지지 |
| `log_households` (세대수) | **+0.0382** | +27.67 | $1.5 \times 10^{-168}$ | 대단지 프리미엄 통계적 유의 | H4 지지 |
| `building_age_10y` (연식 10년) | **-0.1273** | -58.31 | $< 10^{-300}$ | 10년 경과당 **-11.95%** 감가 (노후 재건축 2차항과 U자형) | H4 지지 |
| `is_direct` (직거래 여부) | **-0.2906** | -20.17 | $1.7 \times 10^{-90}$ | 공변량 통제 후에도 **-25.22%** 할인 거래 | 리스크 신호 입증 |
| `subway_lines_500m` (500m 노선수) | **+0.0210** | +7.15 | $8.6 \times 10^{-13}$ | 도보 500m 내 지하철 노선 1개 추가당 **+2.13%** | H2/H4 지지 |
| `log_dist_subway` (역 거리) | **-0.0125** | -2.71 | $0.0068$ | 역에서 멀어질수록 유의한 가격 하락 | H2/H4 지지 |
| **`in_flood_zone` (침수 폴리곤 중첩)** | **-0.1814** | **-7.09** | **$1.3 \times 10^{-12}$** | 입지·공시지가 통제 후에도 **-16.59% 침수 할인** | **H5 강력 입증** |
| **`flood_buf300_pct` (300m 침수율 %p)** | **-0.0103** | **-7.58** | **$3.6 \times 10^{-14}$** | 반경 300m 침수면적 +1%p당 **-1.03% 추가 할인** | **H5 강력 입증** |

![Hedonic OLS Forest Plot](figures/hedonic_ols_forest.png)

---

## 3. 왜 여기서 멈추지 않고 ML을 검토하는가? (Principle 6 & 7 연결)
1. 해석 가능한 선형 Hedonic OLS만으로도 전체 시장 가격 분산의 **67.8%**를 설명하며, 주요 물리·공간 요인의 방향성과 유의성이 명확히 입증되었다.
2. 그러나 잔차에는 여전히 비선형 상호작용(예: 노후도 × 자치구별 재건축 기대감, 면적 × 주택유형, 역세권 × 생활인구)과 공간 자기상관이 남아 있으며, **단지별 불확실성 구간(80% Prediction Interval)**은 등분산 가정의 OLS 신뢰구간으로 포착하기 어렵다.
3. 따라서 PHASE 8에서 **Naive Baseline → Regularized Hedonic Ridge → LightGBM/XGBoost → Conformalized Quantile Regression** 순으로 ML의 실질적 개선 폭을 정량 검증한다.
