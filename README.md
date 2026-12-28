# UrbanLens

> **다중 공간·주거 데이터 통합 기반 주거 가치 설명 및 시세 불확실성·리스크 진단 End-to-End Data Product**  
> **Zero-Key Reproducible · 23/23 Automated Tests Passing · Cold-Start Ready**

---

## 1. Problem
대한민국 주거 부동산 시장—특히 대단지 아파트와 혼재된 **연립·다세대(빌라) 및 소규모 주거단지**—은 거래가 드물고 실거래·임대차·지가·인구·상권·재난(침수) 데이터가 서로 다른 기관과 공간 단위로 파편화되어 있다. 기존 시세 서비스는 단일 점추정 가격(또는 최근 거래 1건)만 제시할 뿐,
1. 같은 생활권 내 가격 차이가 **물리 특성 vs 교통·상권·생활인구 vs 침수/노후 취약성** 중 무엇으로 설명되는지,
2. 거래가 드문 단지의 추정 시세를 **얼마나 신뢰할 수 있는지(시세 불확실성 구간 및 전세·거래 리스크 등급)**,
3. 집계 공간 단위(법정동·행정동·Buffer·H3)를 바꿀 때 **결론과 리스크 판정이 얼마나 달라지는지(MAUP)**
를 보여주지 못한다.

## 2. Why This Problem Matters
- **실측된 시장 정보 비대칭**: 서울시 4개 이질적 파일럿 자치구(`마포·성동·강서·관악`) 9,707개 단지를 전수 실측한 결과, 최근 12개월 매매가 3건 미만인 **거래 희소 단지 비율이 아파트 52.2% vs 연립·다세대 95.6%**($p = 6.28 \times 10^{-231}$)이며, **고위험 전세가율($\ge 80\%$) 비율도 연립·다세대 26.7%로 아파트(9.6%)의 2.8배**에 달한다.
- **의사결정 관점**: "추정가 1,200만원/㎡"라는 점추정 숫자 하나보다, **"이 가격의 근거는 무엇이며, 불확실성 구간과 정밀 확인이 필요한 리스크 등급(LOW/MEDIUM/HIGH)은 어떠한가?"**가 실수요자·중개 실무자·담보 심사자의 핵심 의사결정 기준이다.

## 3. User / Decision
- **주택 실수요자 · 임차인**: 예산 내 후보 단지(아파트 vs 연립·다세대) 검색·지도 탐색·1:N 비교, 전세가율·침수 이력·시세 신뢰도 확인 후 계약 판단.
- **부동산 중개 · 자문 실무자**: 유사 단지 Top 5 매칭 및 요인별 가격 차이 브리핑.
- **금융 · 담보 리스크 심사자**: 보정 80% 예측구간 폭과 투명 Risk Tier(0–100점) 기반 정밀 심사 우선순위 선별.  
*(상세 정의·가설 H1–H5·성공 기준: [docs/problem_definition.md](docs/problem_definition.md))*

## 4. Data
100% **API 키 불필요(Zero-Key)** 공식 공공·오픈 데이터 10종(D1–D10)을 `src/ingestion/download_zero_key.py`로 수집·캐싱하고, 정제된 CSV·JSON/GeoJSON·SQL 산출물을 본 저장소에 동기화했다. ([docs/data_catalog.md](docs/data_catalog.md))

- **파일럿 권역**: 서울시 4개 이질적 자치구 — **성동구**(고가 신축 아파트), **마포구**(아파트+빌라·상권 균형), **강서구**(대규모 빌라·전세 리스크), **관악구**(노후 빌라·침수 이력·청년 임차)
- **매매 실거래 (`OA-21275`)**: 원천 64,544건 → 대상(아파트·연립다세대) 54,791건 → 취소계약 3,151건(5.8%)·중복 451건 제거 후 **51,189건** (`2024 ~ 2026-12-21`)
- **전월세 (`OA-21276`) & 개별공시지가 (`OA-1180`)**: 전월세 원천 332,741건(전세 PNU 요약 12,834행, 단지 매칭률 **84.7%**), 개별공시지가 2024–2026 464,977건(엄격한 Point-in-Time `ref_year <= deal_year` 매칭률 **98.4%**)
- **공간·도시 레이어**: 공동주택 마스터(`OA-15818`, 2,900단지), 지하철 655개 고유역(`OA-21232`), 상권 영역/매출/행정동 점포(`OA-15560/15572/22172`), 행정동 생활인구 55,056행(`OA-14991`, 2026-07), 침수흔적도 3,803개 폴리곤(`OA-15636`, 2022–2025), 법정동 59개 & 행정동 74개 경계(`vuski/admdongkor ver20261001`), OSM 주거/생활 POI 12,745건

## 5. Data Challenges
13대 Data Quality 자동 검사(`src/quality/dq_checks.py`, `tests/test_data_quality.py` 6/6 PASS, **`critical_unresolved = 0`**)로 실제 현업 수준의 Silent Corruption을 탐지·해결했다. ([docs/data_quality.md](docs/data_quality.md), [learning/python/01_zero_key_ingestion_and_dq.md](learning/python/01_zero_key_ingestion_and_dq.md))

- **Zero-Key 좌표 정밀도 분리 (`2-Tier Spatial Precision`)**: 무료 지오코더(`Nominatim`)가 한국 지번에서 법정동 중심점으로 조용히 폴백하는 결함을 실증·배제하고, `OA-15818` 공식 좌표 + OSM 법정동 `ST_Within` 검증 좌표로 아파트 **69.5%**(`BUILDING_EXACT`, 635개 단지) 정밀 좌표를 확보, 미확보 비아파트는 가짜 좌표 없이 `PARCEL_DONG`(9,072개)으로 명시 분리.
- **Silent Data Corruption 적발·복원**: ① `OA-14991` 생활인구 CSV 후행 콤마 컬럼 밀림(45행 → **55,056행** 완전 복원), ② `cp949`/`utf-8-sig` 혼재 자동 감지, ③ 자치구 경계 이탈 좌표 2건 기각, ④ 2024년 매매 14,659건의 미래 공시지가 참조 누수를 2024년 공시지가 추가 적재로 **0건** 해소.
- **법정동↔행정동 불일치**: 파일럿 59개 법정동 중 **39개(66.1%)**가 복수 행정동에 분할되어 `EPSG:5179` 면적가중 교차표(`legal_to_admin_dong_map.csv`) 구축.

## 6. Spatial Problem
동일 표본(`BUILDING_EXACT` 635개 단지; Train 2024–2025 17,455건 → Test 2026 6,164건)에서 법정동·행정동·도보 Buffer(`EPSG:5179`)·H3 Res 8/9를 통제 실험했다. ([experiments/01_spatial_maup_report.md](experiments/01_spatial_maup_report.md), [docs/decisions/002_spatial_unit.md](docs/decisions/002_spatial_unit.md))

- **Boundary Effect**: 정밀좌표 단지의 **58.1%(369/635)**가 법정동 경계 200m 이내 위치(중위 166.5m).
- **Spatial Autocorrelation (H3 입증)**: 물리변수 단독(`M0`) 잔차 `Global Moran's I = 0.4359 (p=0.005)` → Hybrid 공간 피처(`M5`)에서 `0.2751`로 대폭 흡수(Test MdAPE `20.47% → 14.13%`).
- **H3 Res 9 자기암기 함정 적발·기각**: `H3 Res 9`가 겉보기 MdAPE(12.07%)는 최저였으나 **61.1% 셀이 단일 단지(중위 1.0개)**로 자기단지 과거 가격 암기임을 진단하고 기각.
- **MAUP 침수 리스크 왜곡**: 상위 20% 침수 고위험 단지 판정이 행정동 vs 300m Buffer 간 **45.5% 불일치(Jaccard `0.5455`)**.
- **채택 아키텍처**: 개별 단지 입지·침수는 `EPSG:5179` **도보 Buffer**, 균일 격자·지도·Spatial CV는 면적 CV `0.002`의 **H3 Res 8**, 생활인구·상권·`PARCEL_DONG`은 **행정동/면적가중 교차표**로 역할 분리.

## 7. Analysis
`statsmodels` HC3 이분산 강건 Hedonic Log-Linear OLS(`N = 23,093` 정밀좌표군 / `N = 50,364` 전체 시장)로 물리·공간 요인의 방향성과 통계적 유의성을 검정했다. ([experiments/02_eda_statistical_analysis.md](experiments/02_eda_statistical_analysis.md))

- **침수 물리 리스크 가격 할인 (H5 입증)**: 자치구·면적·층·연식·공시지가·세대수·역거리를 모두 통제한 뒤에도 2022–2025 침수흔적도 폴리곤 직접 중첩 단지는 **-16.59%**($t = -7.09, p = 1.3 \times 10^{-12}$), 반경 300m 침수면적 +1%p당 **-1.03%**($t = -7.58$)의 유의한 가격 할인 존재.
- **직거래 할인**: 공변량 통제 후 **-25.22%**($t = -20.17, p = 1.7 \times 10^{-90}$) — 특수거래/가격 괴리 리스크 신호로 반영.
- **역세권·연식·규모**: 500m 내 지하철 노선 +1개당 **+2.13%**($t = +7.15$), 준공 10년 경과당 **-11.95%**($t = -58.31$, 재건축 2차항과 U자형).

## 8. Model Selection
Principle 6–8에 따라 모든 근린 가격 피처에 **Leave-Self-Complex-Out(LSCO)**(50배 교란 테스트 드리프트 `0.000000`)를 적용하고 단계별 모델 사다리를 검증했다. ([experiments/03_modeling_and_validation.md](experiments/03_modeling_and_validation.md), [docs/decisions/005_model_selection.md](docs/decisions/005_model_selection.md))

| 단계 / 모델 (2026 미래 홀드아웃) | $R^2$ (log) | 전체 MdAPE | 아파트 MdAPE | 연립·다세대 MdAPE | RMSE (만/㎡) | 잔차 Moran's I |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `L0_Naive_Baseline` (동×유형 LSCO) | 0.5698 | 26.10% | 24.58% | 28.90% | 557.7 | 0.2530 |
| `L1_Hedonic_Ridge` (통계 선형) | 0.7523 | 16.80% | 15.02% | 20.93% | 449.2 | 0.2226 |
| `L2a_LightGBM` | 0.8111 | 12.90% | 11.01% | 17.68% | 401.9 | 0.1318 |
| `L2b_XGBoost` | 0.8111 | 12.63% | 10.69% | 17.63% | 395.9 | 0.1312 |
| **`L3_LGBM_Median_CQR` (채택)** | **0.8092** | **12.63%** | **10.68%** | **17.66%** | **406.0** | **0.1481** |

## 9. Validation
- **Spatial Leakage 감사**: 일반 **5-Fold Random K-Fold** MdAPE는 **4.48%**($R^2 = 0.965$)로 극심하게 과대평가되었으며, **법정동 Spatial Block CV**는 **11.29%**(공간 낙관 편향 **+6.81%p**), **H3 Res 8 Spatial Block CV**는 **7.61%**, **2026 미래 Temporal Holdout**은 **12.63%**로 시공간 검증의 필수성을 실증.
- **Conformalized Quantile Regression (CQR 80% 예측구간)**: 미보정 LightGBM Quantile 커버리지 **42.76%** → 2025 H2 보정 후 2026 Test **72.41%**(연립·다세대 **80.59%** 정밀 달성, 아파트 66.82%).
- **Strict Zero-Lookahead Risk Tier 단조 검증 (2026 Test)**: 거래 전 정보만 사용해 산출한 리스크 등급별 실제 2026 Test MdAPE가 **`LOW 10.93% < MEDIUM 14.74% < HIGH 17.74%`**(중위 구간폭 `31.1% → 67.7% → 89.5%`)로 단조 증가함을 입증.

## 10. Architecture
`Zero-Key Ingestion → 13-Check DQ → EPSG:5179 Buffer & H3 Res 8 → SQL Medallion Data Mart (DuckDB + PostGIS 16-3.4 호환) → HC3 OLS + LightGBM CQR → FastAPI REST API → Leaflet/Chart.js Web Product + 7-Tool Grounded Agent / MCP`.  
*(상세 다이어그램 및 API 명세: [docs/architecture.md](docs/architecture.md), [docs/decisions/003_database.md](docs/decisions/003_database.md), [docs/decisions/006_architecture.md](docs/decisions/006_architecture.md))*

## 11. Product
단일 명령(`uvicorn api.main:app`)으로 실행되는 인터랙티브 웹 데이터 프로덕트(`app/`):
- **지도 탐색·단지 진단**: 키워드·구·유형·Risk Tier·좌표계층 검색, Leaflet 지도 5종 레이어 토글(정밀좌표 635단지 / H3 Res 8 / 법정동 / 행정동 / 2022–2025 침수흔적도), 추정 적정가 + 80% 신뢰구간 + Risk Tier 근거, Chart.js 실거래 추이(직거래 구분), 다차원 유사 단지 Top 5.
- **단지 1:N 비교함**: 최대 6개 단지 가격·불확실성·전세가율·입지·침수 나란히 비교.
- **분석·검증 근거 탭**: MAUP, HC3 OLS, Model Ladder, Spatial CV 실측 수치 실시간 조회.

## 12. Agent
Principle 9(LLM 수치 생성 금지)를 엄수하는 Grounded Agent(`agent/grounded_agent.py`) 및 표준 JSON-RPC 2.0 MCP Stdio 서버(`agent/mcp_server.py`):
- **7개 검증 Tool**: `search_tool`, `region_tool`, `complex_tool`, `transaction_tool`, `spatial_comparison_tool`, `analysis_tool`, `model_tool`.
- 모든 답변에 호출 Tool과 원본 JSON 근거를 첨부하며, 파일럿 외 지역(예: 강남구 은마아파트) 질문 시 `grounded=False`로 명시적 거절.

## 13. Results & Verification
- **Automated Test Suite (Cold-Start)**: `urbanlens.duckdb` 삭제 상태에서 `pytest -v tests/` **23/23 PASSED** (DQ 6, Spatial MAUP 3, Data Mart 2, Feature LSCO Leakage 2, Modeling/Calibration/Risk 4, API/Web 3, Grounded Agent/MCP 3).
- **Adversarial QA Review**: [reviews/01_adversarial_qa_review.md](reviews/01_adversarial_qa_review.md) — CRITICAL 0건, HIGH 3건(의존성 누락·콜드스타트 DB 부트스트랩·Risk Tier look-ahead 제거) 전량 조치 및 재검증 완료.
- **PC + GitHub 동기화 산출물**: 정제 CSV 14종, JSON/GeoJSON 9종, SQL DDL/Mart/Seed/PostGIS 5종(`sql/01~05`).

## 14. Limitations
1. **Zero-Key 비아파트 정밀 좌표 한계**: API 키 없이 `OA-15818`+`OSM`만으로 확보 가능한 연립·다세대 정밀좌표 비율은 2.1%이며, 나머지 97.9%는 `PARCEL_DONG`으로 분리 처리(향후 V-World/카카오 무료 키 연동 시 Pluggable Geocoder로 승격 가능).
2. **2026 아파트 상승장 Distribution Shift**: 2025 H2 보정 CQR의 2026 아파트 커버리지가 `66.8%`(연립·다세대 `80.6%`)로 분기별 Rolling CQR 재보정이 필요.
3. **공시지가 Proxy 및 전세 시차**: 공동주택 공시가격 대신 필지 단위 개별공시지가(`OA-1180`)를 사용했고, 전월세 연간 ZIP(`OA-21276`)은 2024–2025년 기준(2026년 매매에는 2025년 Lag 참조).
4. **오프라인 프론트엔드 CDN**: 지도/차트 스크립트(Leaflet/Chart.js)는 외부 CDN을 사용(API 및 테스트는 오프라인 완전 동작).

## 15. Lessons Learned
실제 프로젝트 수행 중 부딪힌 문제를 해결한 기록을 `learning/` 8개 전 분야에 정리했다:
- [Python & DQ: 생활인구 후행 콤마 컬럼 밀림(45→55,056행) 및 시점 누수 해소](learning/python/01_zero_key_ingestion_and_dq.md)
- [GIS: CRS 투영, Boundary Effect 58.1%, H3 Res 9 자기암기 함정](learning/gis/01_maup_crs_and_spatial_units.md)
- [SQL: Medallion Data Mart & Point-in-Time Window Function](learning/sql/01_medallion_mart_and_window_functions.md)
- [PostGIS: `ST_DWithin` + `geom_5179` GIST 인덱스 설계](learning/postgis/01_postgis_vs_duckdb_spatial_indexing.md)
- [Statistics: HC3 Hedonic OLS & 침수(-16.6%)·직거래(-25.2%) 실증](learning/statistics/01_hedonic_ols_and_spatial_autocorrelation.md)
- [Machine Learning: Random vs Spatial CV(+6.8%p) & CQR 리스크 계층화](learning/machine_learning/01_temporal_spatial_cv_and_conformal_risk.md)
- [API: RFC 8259 NaN-Safe 직렬화와 Single Source of Truth](learning/api/01_data_product_api_contracts.md)
- [Agent/MCP: Principle 9 Grounded Tool-Calling & JSON-RPC MCP](learning/agent/01_grounded_tool_agent_and_mcp.md)

---

## Model Monitoring Dashboard (PR #1 extension)

Run `python -m src.ingestion.build_mart` then `uvicorn api.main:app` and open [http://127.0.0.1:8000/monitoring](http://127.0.0.1:8000/monitoring).

- `GET /api/v1/model/monitoring`: auditable historical model ladder, CQR coverage, warning flags, and source report date.
- `/monitoring`: browser dashboard with model comparison, subgroup coverage and monitoring warnings.
- `.github/workflows/model-monitoring.yml`: weekly/on-demand/PR historical report audit; uploads JSON as a workflow artifact.
- Validation: `python -m pytest -v tests/`.
- **Not yet implemented:** scheduled data acquisition, new rolling backtests, autonomous retraining/model promotion, production hosting. CI success validates repository tests, not predictive generalization to unseen future data.

## Quickstart (Reproducible Execution — Zero API Keys)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. (Optional) Re-download all D1-D10 raw datasets from scratch (Zero-Key)
# python -m src.ingestion.download_zero_key
# python -m src.quality.dq_checks
# python -m src.spatial.maup_experiment

# 3. Cold-start build DuckDB Spatial Data Mart from tracked processed CSVs + SQL (<2s)
python -m src.ingestion.build_mart

# 4. Run full automated verification suite (23 tests)
pytest -v tests/

# 5. Launch Interactive Web Data Product & REST API (http://127.0.0.1:8000)
uvicorn api.main:app --host 127.0.0.1 --port 8000

# 6. Or launch via Docker (+ optional PostGIS 16-3.4 profile)
docker compose -f docker/docker-compose.yml up --build
# docker compose -f docker/docker-compose.yml --profile postgis up -d
```


## Market Time-Series Intelligence

A separate workflow analyzes monthly residential transaction activity and median unit prices by pilot district and housing type. It is unrelated to industrial equipment or sensor data.

- Run `python -m src.timeseries.market_intelligence` to aggregate cleaned transactions, exclude the incomplete latest month, run expanding-window one-step-ahead backtests, compare Fourier Ridge against seasonal naive, and forecast the next three months.
- API: `GET /api/v1/market/intelligence` (optional `gu_code`, `housing_type`, `metric` filters).
- Dashboard: `http://127.0.0.1:8000/market-intelligence`.
- The autonomous model-selection agent compares six candidates through nested expanding-window 3-step rolling-origin validation, selects per-series challengers using past-only inner folds, and evaluates the resulting policy on untouched outer folds.
- It reports origin-block bootstrap P(agent MAE beats seasonal naive), 95% improvement intervals, 80% prediction-interval calibration/audit with Wilson bounds, source-quality/freshness checks, and report-level model-selection decisions. Bootstrap P is not the probability a future forecast is correct.
- Scheduled/manual runs force-refresh the official D1 sales feed, download any missing auxiliary D2-D10 inputs, rebuild the cleaned sales dataset, persist prior state, and publish the latest report to a persistent GitHub Issue. Weekly schedule activates after merge to the default branch.
- Outputs: `forecast.json`, `monthly_panel.csv`, `rolling_backtest.csv`, `autonomous_agent_report.json`, `autonomous_agent_report.md`, and `agent_nested_backtest.csv` under `artifacts/market_intelligence/`; GitHub Actions publishes them as a workflow artifact.
- API: `GET /api/v1/market/autonomous-report` (also available as `/api/v1/market/insights`). Methodology: [docs/autonomous_market_agent.md](docs/autonomous_market_agent.md).
- Transaction counts proxy observed market activity, not latent demand. Forecasts are exploratory, not investment advice.
