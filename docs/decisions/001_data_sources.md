# Decision 001 — Data Sources, Pilot Scope & Zero-Key Spatial Precision (GATE 2)

- **Date**: 2026-12-23
- **Status**: Approved by Product Owner (GATE 2)
- **Related Document**: `docs/data_catalog.md`, `docs/problem_definition.md`

## Problem
API 키 없음(Zero-Key) 제약 하에서 100% 재현 가능한 실제 공공·오픈 데이터만으로 `UrbanLens`의 주거 가치 설명·시세 불확실성/리스크 진단·MAUP 공간 실험을 수행할 원천 데이터셋, 파일럿 자치구, 좌표 처리 전략, 그리고 데이터 산출물 저장 정책(PC + GitHub)을 확정해야 한다.

## Options
1. **데이터 소스**: D1–D10 10종 Zero-Key 조합(서울열린데이터광장 8종 + GitHub 행정/법정동 경계 2종 + OSM Overpass).
2. **파일럿 자치구**:
   - **Option 1 (채택)**: 4개 이질적 자치구(`마포구·성동구·강서구·관악구`, 아파트+연립·다세대 매매 54,791건).
   - **Option 2**: 영등포구 포함 5개 구(마포·강서와 성격 중복).
3. **Zero-Key 좌표 전략**:
   - **Option A (채택)**: `2-Tier Spatial Precision` (`BUILDING_EXACT`: `OA-15818` 공식 좌표 + `OSM Overpass` 경계검증 좌표 / `PARCEL_DONG`: 미확보 소규모 아파트·연립다세대에 가짜 좌표 미부여, `PNU_19` 매매–전월세–공시지가 결합 + 동 단위 공간지표).
   - **Option B**: 정밀 좌표가 확보된 아파트 단지만으로 축소(연립·다세대 제외).

## Evidence
- 실호출 검증 결과 `OA-21275`(매매, 2026-12-21 최신), `OA-21276`(전월세 2024–2025 ZIP), `OA-15818`(아파트 2,900단지·좌표 98.6%), `OA-1180`(개별공시지가 2025–2026 ZIP), `OA-21232`(지하철 784역·결측 0), `OA-15560/15572/22172`(상권), `OA-14991`(생활인구 2026-07 ZIP), `OA-15636`(침수흔적도 2010–2025 SHP), `vuski/admdongkor`(2026-10-01 행정동), `hyeokkukim`(서울 법정동), `OSM Overpass`(마포구 주거명칭 2,008건) 모두 Zero-Key HTTP 200 확인.
- 마포구 실측 결과 `OA-15818`은 아파트 실거래의 51.4%(123/306단지)만 커버하고, `Nominatim`은 한국 지번에서 법정동 중심점(`quarter`)으로 조용히 폴백하며, `V-World` 파일 다운로드는 로그인 필수임을 확인.

## Decision
1. **D1–D10 Zero-Key 10종 원천 데이터 확정**.
2. **파일럿 4개 자치구 확정**: `마포구(11440)`, `성동구(11200)`, `강서구(11500)`, `관악구(11620)`.
3. **좌표 전략 Option A (`2-Tier Spatial Precision`) 확정** (+ 추후 무료 지오코딩 키 추가 시 자동 승격 가능한 Pluggable 인터페이스 분리).
4. **산출물 저장·버전관리 정책**: 원천 캐시(`data/raw/`)는 로컬 PC에 보관하고, 정제된 파일럿 데이터는 **CSV, JSON, SQL** 포맷으로 로컬 PC(`data/processed/`, `sql/`)와 GitHub(`ruke1018/urbanlens`)에 동시 관리한다(단, GitHub 단일 파일 크기 제한을 고려해 대용량 원본 ZIP은 제외하고 파일럿 정제/집계 산출물을 깔끔히 커밋).

## Why
- 무료 공공데이터로 해결 불가능한 공백 없이, 가짜 좌표나 데이터 왜곡을 원천 차단하면서 비아파트 '깜깜이 시장' 리스크 진단과 정밀 좌표 기반 MAUP 실험을 동시에 달성할 수 있기 때문이다.

## Trade-off
- `PARCEL_DONG` 계층(좌표 미확보 연립·다세대 등)은 미시 Buffer(300m/500m) 피처를 직접 계산하지 못하고 동/집계 단위 공간 지표를 사용하므로, 모델·UI에서 `geo_precision_tier`를 투명하게 구분 표시해야 한다.

## Risk
- `OSM Overpass` 명칭 기반 좌표 보강 시 동명 오매칭 가능성 → 반드시 해당 법정동 폴리곤 내부(`ST_Contains`) 검증 및 정규화 규칙 통과 건만 채택.
- `OA-21276`(전월세) 연간 ZIP 기준 시점(2024–2025)과 2026년 매매 간 시차 → Point-in-Time Lag 피처 규칙으로 Temporal Leakage 방지.

## Revisit Condition
- PHASE 3 전수 DQ 검사에서 4개 구 합산 `BUILDING_EXACT` 정밀 좌표 매칭 아파트 거래 비율이 60% 미만으로 떨어지거나, `PNU_19` 기반 매매–전월세–공시지가 결합률이 70% 미만일 경우 좌표/매칭 전략을 재검토한다.
