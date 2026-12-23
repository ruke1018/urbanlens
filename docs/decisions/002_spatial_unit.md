# Decision 002 — Spatial Analysis Unit Architecture (GATE 3)

- **Date**: 2026-12-23
- **Status**: Proposed (Awaiting Product Owner Approval at GATE 3)
- **Related Document**: `experiments/01_spatial_maup_report.md`, `data/processed/spatial_maup_results.json`

## Problem
UrbanLens는 법정동(실거래·공시지가), 행정동(생활인구·상권), 포인트(지하철·OSM·아파트), 폴리곤(침수흔적도)이라는 이질적 공간 단위를 통합한다. 단일 공간 단위를 관성적으로 고를 경우 Boundary Effect(경계 단절), MAUP(집계 단위에 따른 리스크 등급 왜곡), 혹은 과세분화에 따른 자기단지 암기(Memorization) 문제가 발생한다. 동일 표본 실험을 근거로 역할별 최적 공간 분석 단위 아키텍처를 확정해야 한다.

## Options
1. **Option 1 — 법정동/행정동 단독 사용**: 원천 코드 그대로 집계(구현 단순).
2. **Option 2 — H3 Res 9 단독 사용**: 초미세 육각 격자(~0.072 km²)로 모든 공간 집계 통일.
3. **Option 3 (추천) — Role-Specific Hybrid Spatial Architecture**:
   - **개별 단지 입지·침수 피처 (`BUILDING_EXACT`)**: `EPSG:5179` **Continuous Distance & Walking Buffers** (지하철 최단거리, 500m/1km 역·POI, 300m 침수비율, Leave-Self-Out 500m 근린 컨텍스트).
   - **공간 격자·지도 히트맵·Spatial Block CV**: **Uber H3 Res 8** (~0.507 km², 면적 CV `0.002`, 중위 3단지/셀).
   - **생활인구·상권·`PARCEL_DONG` (Tier 2 연립·다세대)**: **행정동 (`ver20261001`) + 법정동↔행정동 면적가중 교차표** (법정동은 원천 `PNU` 키로 유지).

## Evidence
- `src/spatial/maup_experiment.py` (Train 2024–2025 17,455건 → Test 2026 6,164건, 635개 `BUILDING_EXACT` 단지, `pytest` 3/3 PASS):
  - **Boundary Effect**: 전체 단지의 **58.1%(369/635)**가 법정동 경계 200m 이내 위치(중위 166.5m) → Option 1(법정동 단독)의 경계 단절 실증.
  - **면적 불균형**: 법정동 CV `1.514`, 행정동 CV `1.265` vs H3 Res 8 CV **`0.002`**.
  - **H3 Res 9 기각 근거**: Test MdAPE가 12.07%로 가장 낮았으나 셀당 중위 단지 수 **1.0개**, 단일단지 셀 비율 **61.1%**, Test 미관측 셀 비율이 Res 8 대비 18배(`0.37%` vs `0.02%`)로 **Self-Complex Memorization** 함정 확인.
  - **Hybrid 성능 & 공간 자기상관**: `M0_Physical_Only` 잔차 `Moran's I = 0.4359 (p=0.005)` → `M5_Hybrid_Buf_H3R8_Adm`에서 **비암기 모델 최저 `0.2751`**로 하락, Test MdAPE `20.47% → 14.13%`, 미관측 셀 `0.00%`.
  - **MAUP 침수 리스크 왜곡**: 행정동 vs 300m Buffer 상위 20% 고위험 단지 Jaccard 일치도가 **`0.5455`(45.5% 불일치)**에 불과함.

## Decision
**Option 3 (Role-Specific Hybrid Spatial Architecture) 채택을 추천**하며, **H3 Res 9는 주 공간 단위에서 명시적으로 기각**한다. 또한 PHASE 7–8의 모든 근린 가격 집계 피처는 자기단지 암기를 막기 위해 **Leave-Self-Complex-Out**으로 산출한다.

## Why
- 어느 하나의 공간 단위도 "해석력(거리/반경)", "균일 격자/Spatial CV(H3 Res 8)", "정책/인구·비아파트 커버리지(행정동/법정동)" 3가지 역할을 혼자 완수할 수 없다.
- 각 공간 단위를 실험으로 검증된 강점 영역에만 배치함으로써 Boundary Effect·MAUP 왜곡·H3 Res 9 과적합을 동시에 통제할 수 있다.

## Trade-off
- 단일 단위(예: 법정동만) 대비 PostGIS/DuckDB Data Mart 테이블 구조(`mart_complex_exact_buffer`, `mart_h3_res8_grid`, `mart_dong_context`)가 다소 늘어나지만, 각 레이어의 Grain과 목적이 명확히 분리되어 유지보수와 사용자 설명력이 오히려 향상된다.

## Risk
- Hybrid 모델에서도 잔차 `Moran's I = 0.2751 (p=0.005)`이 여전히 유의하게 남아 있다(선형 Ridge 모델의 한계 + 미관측 학군/브랜드/한강조망 등 미세 공간 효과) → PHASE 6–9에서 **Spatial Block CV(H3 Res 8 클러스터 기반)**와 **Tree-based ML / 공간 잔차 진단**으로 반드시 검증한다.

## Revisit Condition
- PHASE 8(Modeling)에서 Spatial Block CV 적용 시 `H3 Res 8` 집계 피처가 신규 지역 일반화 오차를 오히려 키우는 것으로 확인되면, 모델 입력 피처에서 `H3 Res 8` 가격 집계를 제거하고 `H3 Res 8`은 **지도 시각화 및 Spatial CV 분할 단위**로만 사용한다.

---

## Interview Preparation (PHASE 4 — 공간 단위 및 H3 선택 방어 논리)

- **Question**: *"왜 H3를 사용했고, 왜 더 세밀한 Res 9가 아니라 Res 8과 Buffer·행정동을 조합했습니까?"*
  - **Bad Answer**: *"H3가 요즘 공간 분석에서 트렌드이고, Res 9보다 Res 8이 적당해 보여서 썼습니다."*
  - **Good Answer**: *"실제 4개 자치구 635개 정밀좌표 단지에서 법정동·행정동·Buffer·H3 Res 8/9를 동일 표본 Temporal Holdout으로 직접 실험했습니다. 첫째, 전체 단지의 58.1%가 법정동 경계 200m 이내에 있어 법정동 단독 집계는 경계 효과가 심했고 면적 변동계수도 1.51에 달했습니다. 둘째, H3 Res 9는 겉보기 MdAPE(12.07%)가 가장 좋았지만 셀당 중위 단지 수가 1.0개, 61.1%가 단일단지 셀이어서 이웃 맥락이 아닌 '자기 단지 과거 가격 암기'라는 함정을 발견해 기각했습니다. 셋째, 침수 고위험 상위 20% 판정이 행정동과 300m Buffer 간 45.5%(Jaccard 0.546)나 뒤집히는 MAUP 현상을 확인했습니다. 그래서 개별 단지 입지·침수 설명은 경계 효과가 없는 `EPSG:5179` 도보 Buffer로, 균일 공간 밀도 집계·지도 히트맵·Spatial CV는 면적 CV 0.002의 `H3 Res 8`로, 생활인구·상권 및 좌표 미확보 연립·다세대는 행정동·교차표로 역할을 분리했습니다."*
  - **Evidence**: `src/spatial/maup_experiment.py`, `experiments/01_spatial_maup_report.md`, `data/processed/spatial_maup_results.json`
