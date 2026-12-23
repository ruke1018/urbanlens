# PHASE 3 — Data Quality Audit & Cleaning Report (`UrbanLens`)

> **Role**: Data Engineer · Spatial Data Scientist · QA Reviewer  
> **Objective**: GATE 2에서 승인된 4개 파일럿 자치구(`마포·성동·강서·관악`)의 D1–D10 실제 Zero-Key 원천 데이터를 수집·정제하고, 13대 Data Quality 항목을 코드로 검사·처리하며, 재현 가능한 CSV·JSON/GeoJSON·SQL 산출물과 자동화 `pytest` 검증을 완료한다.  
> **Inputs**: `src/ingestion/download_zero_key.py`, `src/quality/dq_checks.py`, `data/processed/dq_report.json`, `tests/test_data_quality.py`  
> **Verification Date**: 2026-12-23  
> **Test Result**: `pytest -v tests/test_data_quality.py` — **6/6 PASSED (`critical_unresolved = 0`)**

---

## 1. Executive Summary (실측 규모 및 핵심 품질 지표)

| 지표 | 실측 수치 | 비고 / 검증 근거 |
| :--- | :---: | :--- |
| 원천 매매 실거래 (4개 구, 전 용도) | **64,544건** | `OA-21275` (2024 ~ 2026-12-21) |
| 분석 대상 매매 원천 (아파트 + 연립·다세대) | **54,791건** | 오피스텔·단독다가구 제외 |
| 제거된 취소계약 (Target Leakage) | **3,151건 (5.8%)** | `취소일` 존재 건 전량 제거 |
| 제거된 정확 중복 (Duplicate) | **451건 (0.8%)** | 동일 필지·계약일·가격·면적·층·건물명 |
| **최종 정제 매매 실거래 (`sales_clean_pilot.csv`)** | **51,189건** | `pnu_19` 19자리 유효율 **100%** |
| 원천 전월세 실거래 (4개 구, 2024–2025) | **332,741건** | 전세 PNU×연도 요약 **12,834행** (`rent_summary_pnu_pilot.csv`) |
| 원천 개별공시지가 (4개 구, 2024–2026) | **464,977건** | 엄격한 Point-in-Time 조인(`ref_year <= deal_year`) 매칭률 **98.4%** |
| 고유 주거 단지/필지 마스터 (`complex_master_pilot.csv`) | **9,707개** | `BUILDING_EXACT` **635개** / `PARCEL_DONG` **9,072개** |
| **아파트 정밀 좌표(`BUILDING_EXACT`) 거래 커버리지** | **69.5%** | `OA-15818`(51.4%) → OSM 법정동 `ST_Within` 검증 보강으로 +18.1%p 향상 (GATE 2 60% 기준 통과) |
| **연립·다세대 정밀 좌표 거래 커버리지** | **2.1%** | 가짜 좌표/Nominatim 동 중심점 폴백 **0건** (`PARCEL_DONG` 명시 분리) |
| **전세 실거래 복합키(`complex_key`) 매칭률** | **84.7%** | 2024–2025 전세 이력과 매매 단지 결합 |
| **최근 12개월 거래 희소 단지 비율 (`tx_count_12m < 3`)** | **아파트 52.2% vs 연립·다세대 95.6%** | **가설 H1 강력 지지** — 비아파트 '깜깜이 시장' 불확실성 실증 |
| 법정동 ↔ 행정동 다대다 분할 비율 | **39 / 59개 법정동 (66.1%)** | 면적가중 교차표(`legal_to_admin_dong_map.csv`) 구축, 합계=1.0 검증 |
| 서울시 침수흔적도 (2022–2025 파일럿 클립) | **3,803개 폴리곤** | `EPSG:4326` 표준화 (`flood_zones_pilot.geojson`) |
| 서울시 생활인구 (2026-07, 4개 구 74행정동) | **55,056행** | 후행 콤마 컬럼 밀림 버그 탐지·수정(45행 → 55,056행 복원) |

---

## 2. 자치구 × 주택유형별 정제 실거래 분포

| 자치구 | 주택유형 | 유효 거래수 | 중위 단가(만원/㎡) | 정밀좌표(`BUILDING_EXACT`) 비율 |
| :--- | :--- | :---: | :---: | :---: |
| **성동구 (`11200`)** | 아파트 | 8,313 | 1,930.4 | 74.3% |
| **성동구 (`11200`)** | 연립다세대 | 1,604 | 1,509.6 | 0.9% |
| **마포구 (`11440`)** | 아파트 | 8,144 | 1,812.7 | 69.8% |
| **마포구 (`11440`)** | 연립다세대 | 4,103 | 1,080.0 | 5.6% |
| **강서구 (`11500`)** | 아파트 | 11,118 | 1,250.5 | 62.9% |
| **강서구 (`11500`)** | 연립다세대 | 7,500 | 571.5 | 1.3% |
| **관악구 (`11620`)** | 아파트 | 5,882 | 1,087.7 | 74.5% |
| **관악구 (`11620`)** | 연립다세대 | 4,525 | 643.0 | 0.8% |

> **해석 포인트**: 성동구 아파트(1,930만/㎡)부터 강서구 연립·다세대(571만/㎡)까지 **3.4배 이상의 가격 스펙트럼**과 뚜렷한 주택유형 구성 차이가 확인되어, 4개 파일럿 자치구의 이질성 설계가 데이터로 입증되었다.

---

## 3. 13대 Data Quality 검사 레지스터 (`dq_issues_summary.csv`)

| ID | Issue | Detection Rule | Severity | Raw Count | Post Count | Treatment | Validation |
| :-: | :--- | :--- | :---: | :---: | :---: | :--- | :--- |
| **DQ01** | Missing Values | 핵심 컬럼(`deal_date`, `price`, `area`, `pnu_19`, `build_year`) 결측 검사 | MEDIUM | 0 | 0 | 핵심 필드 결측/비양수 행 제거 규칙 적용(대상 0건) | **PASS** (핵심 컬럼 결측 0) |
| **DQ02** | Duplicate Records | `(pnu_19, housing_type, deal_date, price, area, floor, building_name)` 완전 중복 + 환승역 다중행 | HIGH | 451 | 0 | 매매 완전 중복 451건 제거; 지하철 784행 → 고유 655역(`line_count` 보존) | **PASS** (`deal_id` 유일, 중복 0) |
| **DQ03** | Invalid Coordinates | 서울 BBOX 이탈/결측 좌표(`OA-15818`, `OA-21232`, `OA-15560`) | CRITICAL | 4 | 0 | `OA-15818` 무효좌표 4건 제외; `OA-15560` `EPSG:5181→4326` 변환; Nominatim 폴백 전면 배제 | **PASS** (무효좌표 0건) |
| **DQ04** | Address Mismatch | `본번` 누락, `'456 번지'` 비정규 문자열, `float64` `.0` 오염 | HIGH | 0 (정규화 후) | 0 | `dtype=str` 강제, `.0` 제거 정규식, 19자리 `PNU_19` 및 건물명 정규화 | **PASS** (100% 19자리 `PNU_19`) |
| **DQ05** | Key Mismatch | D1↔D3+OSM 좌표, D1↔D4 공시지가, D1↔D2 전세 결합률 | HIGH | 27,570 (`PARCEL_DONG` 거래) | 27,570 (명시 라벨) | 2-Tier 정밀도 분리: Apt Exact **69.5%**, Villa Exact **2.1%**, 공시지가 **98.4%**, 전세 **84.7%** | **PASS** (가짜 좌표 0건) |
| **DQ06** | Temporal Mismatch | 데이터셋 간 기준시점 차이 & `deal_year < build_year - 3` 이상치 | MEDIUM | 0 | 0 | 전 원천 기준일 메타데이터 고정, `temporal_age_anomaly` 플래그 부여 | **PASS** (이상치 0건) |
| **DQ07** | Spatial Mismatch | 부여된 `BUILDING_EXACT` 좌표가 선언된 자치구 폴리곤 내부(`ST_Within`)에 존재하는지 검증 | CRITICAL | 2 | 0 | 자치구 경계 이탈 좌표 **2건 탐지 및 기각**; OSM 매칭 전 법정동 `ST_Within` 선필터 적용 | **PASS** (경계 이탈 0건) |
| **DQ08** | Outliers & Direct Deals | 주택유형 내 `log(단가)` Robust `|MAD Z| > 4.0` + `직거래` 비율 | MEDIUM | 15 (이상치) / 4,337 (직거래) | 15 / 4,337 (플래그 보존) | 임의 삭제 대신 `is_price_outlier`·`is_direct_deal` 플래그 부여(모델 민감도 분석에 활용) | **PASS** (플래그 검증 완료) |
| **DQ09** | Unit & Encoding Inconsistency | `cp949` vs `utf-8-sig` 혼재, 후행 콤마 컬럼 밀림(`OA-14991`), CRS(`4326/5181/5186`), 가격 단위(`만원` vs `원/㎡`) | HIGH | 4 (유형) | 0 | 바이트 기반 인코딩 자동감지 + `index_col=False`, 모든 산출물 UTF-8-SIG·`EPSG:4326`·단위 접미사 통일 | **PASS** (`55,056행` 생활인구 정확 복원) |
| **DQ10** | Administrative Boundary Changes / Legal-Admin Mismatch | 법정동 폴리곤이 2개 이상 행정동(`ver20261001`)에 걸치는 다대다(N:M) 분할 | HIGH | 39 / 59 법정동 | 0 | `EPSG:5179` 면적교차 가중표(`legal_to_admin_dong_map.csv`) 생성 + `BUILDING_EXACT`는 직접 Point-in-Polygon 매핑 | **PASS** (법정동별 가중치 합=1.0) |
| **DQ11** | Data Leakage (Temporal) | `land_price_ref_year <= deal_year` 불변식 검사 | CRITICAL | 14,659 (초기 2025–2026만 적재 시) | **0** | 2024년 `OA-1180` 공시지가 추가 적재 + 엄격한 동년/과거 Point-in-Time 조인 적용 | **PASS** (미래 피처 누수 **0건**) |
| **DQ12** | Target Leakage | 계약 취소 건(`취소일` 존재) 및 계약 후 사후 컬럼 혼입 | CRITICAL | 3,151 | **0** | 취소계약 3,151건(5.8%) 제거 및 `취소일`·`접수연도` 정제 스키마에서 제외 | **PASS** (취소계약 **0건**) |
| **DQ13** | Sparse Transactions | 최근 12개월 거래 3건 미만(`tx_count_12m < 3`) 희소 단지 | HIGH | 8,716 / 9,707 단지 | 8,716 (플래그 보존) | `is_sparse_12m` 플래그 생성(아파트 **52.2%** vs 연립·다세대 **95.6%**) → 향후 Valuation Confidence / Risk Tier 핵심 입력 | **PASS** (H1 가설 실측 확인) |

---

## 4. 산출물 목록 (PC + GitHub 동기화: CSV · JSON/GeoJSON · SQL)

| 포맷 | 파일 경로 | 행 수 / 내용 |
| :---: | :--- | :--- |
| **CSV** | `data/processed/sales_clean_pilot.csv` | 51,189건 정제 매매 실거래 (29컬럼, 13.2MB) |
| **CSV** | `data/processed/complex_master_pilot.csv` | 9,707개 고유 단지/필지 마스터 (좌표 정밀도·희소성·침수·공시지가 포함) |
| **CSV** | `data/processed/rent_summary_pnu_pilot.csv` | 12,834행 전세 PNU×연도 요약 (전세가율 계산 기반) |
| **CSV** | `data/processed/land_price_pilot.csv` | 파일럿 PNU 2024–2026 개별공시지가 |
| **CSV** | `data/processed/subway_stations_seoul.csv` | 655개 고유 지하철역 (환승노선수 포함) |
| **CSV** | `data/processed/commercial_dong_pilot.csv` | 파일럿 행정동 상권 점포·폐업률·2025 추정매출 |
| **CSV** | `data/processed/living_pop_dong_pilot.csv` | 74개 파일럿 행정동 주간/야간/총 생활인구 (2026-07) |
| **CSV** | `data/processed/legal_to_admin_dong_map.csv` | 법정동↔행정동 면적가중 공간 교차표 |
| **CSV** | `data/processed/dq_issues_summary.csv` | 13대 DQ 감사 요약표 |
| **JSON** | `data/processed/dq_report.json`, `pilot_summary.json` | 구조화 DQ 감사 로그 및 자치구·유형별 집계 KPI |
| **GeoJSON** | `complex_master_pilot.geojson`, `flood_zones_pilot.geojson`, `legal_dong_pilot.geojson`, `admin_dong_pilot.geojson` | 지도 시각화 및 GIS 분석용 `EPSG:4326` 공간 레이어 |
| **SQL** | `sql/01_staging_schema.sql`, `sql/02_staging_seed_data.sql` | PostgreSQL/PostGIS & DuckDB 호환 스테이징 DDL 및 참조/DQ/대표단지 Seed SQL (DuckDB 실행 테스트 통과) |

---

## 5. Interview Preparation (PHASE 3 — Data Quality 방어 논리)

- **Question**: *"실제 공공데이터를 통합할 때 어떤 데이터 품질 문제를 가장 크게 겪었고, 어떻게 검증했습니까?"*
  - **Bad Answer**: *"결측치와 이상치를 제거하고 pandas로 merge해서 깔끔하게 만들었습니다."*
  - **Good Answer**: *"실제 4개 자치구 10종 데이터를 파이프라인에 태우며 예외(Exception)를 내지 않는 Silent Corruption 4건을 직접 잡았습니다. 첫째, 서울시 생활인구 CSV(`OA-14991`)는 데이터 행 끝의 후행 콤마 때문에 pandas가 첫 열을 인덱스로 흡수해 55,056행이 45행으로 사라지는 컬럼 밀림이 발생해 `index_col=False`와 바이트 기반 인코딩 감지로 복원했습니다. 둘째, 매매 원천에 취소계약 3,151건(5.8%)과 자치구 경계를 벗어나는 좌표 2건이 섞여 있어 `ST_Within` 공간 검사와 취소일 필터로 제거했습니다. 셋째, 초기 적재 시 2024년 매매 14,659건이 2025년 공시지가를 참조하는 시점 누수(DQ11)가 자동 감사에서 잡혀 2024년 공시지가를 추가 적재해 누수를 0건으로 만들었습니다. 이 모든 불변식은 `pytest` 6개 자동 테스트와 DuckDB SQL 실행 검증으로 매 실행마다 보증합니다."*
  - **Evidence**: `src/quality/dq_checks.py`, `data/processed/dq_report.json`, `tests/test_data_quality.py`, `learning/python/01_zero_key_ingestion_and_dq.md`

---

## 6. Task Completion Report (PHASE 3)

- **Completed**: D1–D10 Zero-Key 자동 수집 파이프라인 구축·실행, 13대 Data Quality 자동 검사·정제 실행, 2-Tier Spatial Precision 매칭, CSV/JSON/GeoJSON/SQL 산출물 PC 저장 및 `pytest` 6/6 통과, Learning Evidence 기록, GitHub 푸시.
- **Evidence**: `src/ingestion/download_zero_key.py`, `src/quality/dq_checks.py`, `tests/test_data_quality.py` (6 passed), `data/processed/dq_report.json`, `sql/01_staging_schema.sql`, `sql/02_staging_seed_data.sql`, `learning/python/01_zero_key_ingestion_and_dq.md`.
- **Decisions**: ① 2024년 공시지가 추가 적재로 DQ11 미래 시점 누수 0건 달성, ② 직거래(4,337건)·가격 이상치(15건)·희소단지(8,716개)는 삭제 대신 명시적 플래그로 보존, ③ 자치구 경계 이탈 좌표 2건 기각.
- **Why**: 임의 삭제는 시장의 실제 리스크 신호(직거래 할인·희소 거래)를 지워버리므로, Target/Data Leakage와 무효 좌표만 제거하고 리스크 신호는 피처/플래그로 보존하기 위함.
- **Assumptions**: `OA-21276`(전월세)은 2024–2025 연간 ZIP 기준이므로 2026년 매매와 결합 시 2025년(Lag) 전세 시세를 참조한다(미래 누수 없음).
- **Problems**: `OA-14991` 후행 콤마 컬럼 밀림, `OA-21276` UTF-8 BOM/CP949 혼재, `OA-21276` HTML `<tr>` 행 어긋남, `data.seoul.go.kr` 일시 타임아웃 → 모두 코드 수정 및 Retry/Assertion으로 영구 해결.
- **Unresolved**: 공간 분석 단위(법정동 vs 행정동 vs 도보 Buffer vs H3 Grid) 변경에 따른 설명력·리스크 등급 민감도(MAUP) 실험 → PHASE 4에서 수행.
- **Learning Evidence**: [01_zero_key_ingestion_and_dq.md](file:///c:/Users/taege/OneDrive/Desktop/실습자료/urbanlens/learning/python/01_zero_key_ingestion_and_dq.md)
- **Next Recommended Task**: **PHASE 4 — Spatial Analysis Design** (동일 표본 권역에서 법정동 vs 행정동 vs 도보 Buffer(300m/500m/1km) vs H3(Res 8/9) MAUP 공간 실험 수행 → `docs/decisions/002_spatial_unit.md` 작성 → **GATE 3 승인 요청**).
