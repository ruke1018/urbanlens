# 01. CRS 투영, Boundary Effect, MAUP 및 H3 Res 9 자기암기 함정 실증

> **Category**: `learning/gis/`  
> **Phase**: PHASE 4 (Spatial Analysis Design)

## Question
공간 데이터를 다룰 때 왜 `EPSG:4326`(위경도)에서 바로 거리·면적을 계산하면 안 되며, 법정동·행정동·Buffer·H3 중 어떤 공간 단위를 선택해야 하는지 어떻게 실험으로 증명할 수 있는가?

## Concept
1. **CRS(좌표계)**: `EPSG:4326`(WGS84)은 도(degree) 단위이므로 서울 위도(37.5°)에서 경도 1도(≈88km)와 위도 1도(≈111km)가 다르다. 거리·반경 Buffer·면적 교차 비율은 반드시 미터 투영좌표계(`EPSG:5179` Korea 2000 Unified CS)로 변환해 계산해야 한다.
2. **Boundary Effect**: 행정구역 경계 근처 단지는 길 건너 100m 거리의 역·상권·침수 이력을 구역이 다르다는 이유로 통계에서 배제당한다.
3. **MAUP (Modifiable Areal Unit Problem)**: 동일한 포인트/폴리곤 데이터도 집계 구역의 크기(Scale Effect)와 경계(Zoning Effect)를 바꾸면 상관계수와 고위험군 판정이 달라진다.
4. **Global Moran's I**: 회귀 잔차에 공간 자기상관이 남아 있으면 일반 무작위 분할(Random K-Fold)이 성능을 과대평가하고 표준오차가 과소추정된다.

## Why it matters
UrbanLens는 `OA-15560`(`EPSG:5181`), `OA-15636`(침수 SHP 투영좌표), `OA-15818`/GeoJSON(`EPSG:4326`)을 결합하고, 주거 가격 설명과 침수·희소 리스크 등급을 산출한다. 공간 단위 선택을 감(intuition)에 맡기면 침수 고위험 단지의 절반 가까이가 잘못 분류될 수 있다.

## Experiment
4개 파일럿 자치구 `BUILDING_EXACT` 635개 단지(Train 2024–2025 17,455건, Test 2026 6,164건)에서 `src/spatial/maup_experiment.py`를 실행해 ① 구역별 면적 CV·셀당 단지 수, ② 법정동 경계 200m 이내 노출 비율, ③ 동일 물리 통제변수 기반 7개 공간 모델(M0–M5)의 Test MdAPE·잔차 `Moran's I`, ④ 침수 상위 20% 고위험 집합의 단위 간 Jaccard 일치도를 측정했다.

## Result
- **경계 효과**: 635개 단지 중 **58.1%(369개)**가 법정동 경계 200m 이내 위치(중위 166.5m).
- **공간 자기상관(H3 입증)**: 물리 변수만 쓴 `M0`의 잔차 `Moran's I = 0.4359 (p=0.005)` → `M5_Hybrid`에서 `0.2751`로 유의하게 감소(Test MdAPE `20.47% → 14.13%`).
- **H3 Res 9 자기암기 함정 발견**: `M4b_H3_Res9`가 Test MdAPE `12.07%`로 수치상 가장 낮았으나, **61.1%의 셀에 단지가 1개뿐(중위 1.0개)**이어서 근린 효과가 아닌 자기단지 과거 가격 암기임을 진단하고 기각.
- **MAUP 리스크 뒤집힘**: 행정동 vs 300m Buffer 간 침수 상위 20% 고위험 Jaccard = **`0.5455`**(45.5% 불일치), 행정동 vs H3 Res 9 = **`0.4971`**(50.3% 불일치).

## What I learned
- 공간 단위 실험에서는 단순히 Test RMSE/MdAPE가 가장 낮은 해상도를 고르면 안 된다. **셀당 표본 수(단일단지 셀 비율)**와 **Leave-Self-Out 검증**을 함께 보지 않으면 초미세 격자(H3 Res 9)의 자기암기 착시에 속게 된다.
- MAUP는 교과서 이론이 아니라 실제 서울 침수 데이터에서 고위험 단지의 **45~50% 판정을 뒤집는 현실적 의사결정 리스크**다.

## How it affected the project
- `docs/decisions/002_spatial_unit.md`(GATE 3)에서 H3 Res 9를 기각하고 **역할 분리형 Hybrid 공간 아키텍처(Buffer=개별 입지·침수, H3 Res 8=균일 격자·지도·Spatial CV, 행정동/교차표=인구·상권·비아파트)**를 채택했다.
- PHASE 7–8의 모든 근린 가격 집계 피처에 **Leave-Self-Complex-Out** 규칙을 의무화했다.
