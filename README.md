# UrbanLens

> **다중 공간·주거 데이터 통합 기반 주거 가치 설명 및 시세 불확실성·리스크 진단 Data Product**  
> *Status: **PHASE 3 (Data Quality) 완료** (`pytest` 6/6 PASS, `critical_unresolved = 0`) — 현재 PHASE 4(Spatial Analysis Design & MAUP 실험) 진행 예정. 아래 본문은 실제 실행·검증 완료된 수치만 기록합니다.*

---

## 1. Problem
대한민국 주거 시장—특히 아파트와 혼재된 **연립·다세대(빌라) 및 소규모 단지**—은 거래가 희소하고 건축물·실거래·인구·공간 리스크 데이터가 서로 다른 기관과 공간 단위로 파편화되어 있다. 기존 시세 서비스는 단일 점추정 가격(또는 최근 거래 1건)만 제시할 뿐, **① 가격 차이의 물리·공간적 원인 분해**, **② 거래 희소성·가격 괴리·공간 취약성 기반의 시세 불확실성/리스크 등급**, **③ 공간 집계 단위 변경(MAUP)에 따른 결과 민감도**를 설명하지 못한다.

## 2. Why This Problem Matters
- **시장 현실**: 실제 4개 파일럿 자치구(`마포·성동·강서·관악`) 9,707개 주거 단지 실측 결과, 최근 12개월 거래가 3건 미만인 **희소 단지 비율이 아파트 52.2% vs 연립·다세대 95.6%**로 극명한 정보 비대칭이 확인되었다.
- **의사결정 관점**: 실수요자·임차인·담보 심사 실무자에게 필요한 것은 블랙박스 숫자 하나가 아니라, **"이 가격이 주변·유사 단지 대비 왜 이 수준이며, 이 추정치를 얼마나 신뢰할 수 있는가(정밀 확인이 필요한 고위험군인가)?"**에 대한 검증된 근거다.

## 3. User / Decision
- **주택 실수요자 · 임차인**: 예산 내 후보 단지(아파트 vs 연립·다세대) 비교, 적정가·전세/침수/노후 리스크 확인 후 계약 의사결정.
- **부동산 중개 · 자문 실무자**: 유사 단지 비교 및 가격 형성 요인 분해 기반의 객관적 브리핑.
- **금융 · 담보 리스크 심사자**: 예측 불확실성 구간과 리스크 등급(Risk Tier)을 활용한 정밀 심사 우선순위 선별.

상세 문제 정의·가설·성공 기준: [docs/problem_definition.md](docs/problem_definition.md)

## 4. Data
100% **API 키 불필요(Zero-Key)** 공식 공공·오픈 데이터 10종(D1–D10)을 `src/ingestion/download_zero_key.py`로 수집·정제해 PC 및 본 저장소에 CSV·JSON/GeoJSON·SQL 포맷으로 동기화했다. ([docs/data_catalog.md](docs/data_catalog.md))

- **파일럿 범위**: 서울시 이질적 4개 자치구 (`마포구·성동구·강서구·관악구`), 아파트 + 연립·다세대
- **정제 매매 실거래 (`data/processed/sales_clean_pilot.csv`)**: **51,189건** (2024 ~ 2026-12-21; 취소계약 3,151건·중복 451건 제거)
- **전월세 (`OA-21276`) & 개별공시지가 (`OA-1180`)**: 전월세 원천 332,741건(전세 요약 12,834행, 단지 매칭률 **84.7%**), 공시지가 2024–2026 464,977건(엄격한 Point-in-Time `ref_year <= deal_year` 매칭률 **98.4%**)
- **공간 레이어**: 공동주택 마스터(`OA-15818`), 지하철 655개 고유역(`OA-21232`), 상권 영역/매출/행정동 점포(`OA-15560/15572/22172`), 행정동 생활인구 55,056행(`OA-14991`, 2026-07), 침수흔적도 3,803개 폴리곤(`OA-15636`, 2022–2025), 법정동 59개 & 행정동 74개 경계(`ver20261001`), OSM 주거/생활 POI 12,745건

## 5. Data Challenges
13대 Data Quality 자동 검사(`src/quality/dq_checks.py`, `tests/test_data_quality.py` 6/6 PASS)에서 다음 실전 문제를 탐지·해결했다. ([docs/data_quality.md](docs/data_quality.md), [learning/python/01_zero_key_ingestion_and_dq.md](learning/python/01_zero_key_ingestion_and_dq.md))

- **Zero-Key 좌표 정밀도 분리 (`2-Tier Spatial Precision`)**: `Nominatim`의 한국 지번 동 중심점 폴백을 사전 적발·배제하고, `OA-15818` 공식 좌표 + OSM 법정동 `ST_Within` 검증 좌표로 아파트 **69.5%**(`BUILDING_EXACT`) 정밀 좌표를 확보했으며, 미확보 비아파트는 가짜 좌표 없이 `PARCEL_DONG`으로 명시 분리.
- **Silent Data Corruption 차단**: 생활인구 CSV 후행 콤마 컬럼 밀림(45행 → **55,056행** 복원), `cp949`/`utf-8-sig` 혼재, 자치구 경계 이탈 좌표 2건 기각, 2024년 매매의 미래 공시지가 참조 누수 14,659건 → **0건** 해소.
- **법정동↔행정동 불일치**: 파일럿 59개 법정동 중 **39개(66.1%)**가 복수 행정동에 분할되어 `EPSG:5179` 면적가중 교차표(`legal_to_admin_dong_map.csv`) 구축.

## 6. Spatial Problem
동일 표본(`BUILDING_EXACT` 635개 단지; Train 2024–2025 17,455건 → Test 2026 6,164건)에서 법정동·행정동·도보 Buffer(`EPSG:5179`)·H3 Res 8/9를 비교 실험했다. ([experiments/01_spatial_maup_report.md](experiments/01_spatial_maup_report.md), [docs/decisions/002_spatial_unit.md](docs/decisions/002_spatial_unit.md))

- **Boundary Effect**: 정밀좌표 단지의 **58.1%(369/635)**가 법정동 경계 200m 이내에 위치(중위 166.5m).
- **Spatial Autocorrelation (H3 입증)**: 물리 변수 단독(`M0`) 잔차 `Global Moran's I = 0.4359 (p=0.005)` → Hybrid 공간 피처(`M5`)에서 `0.2751`로 감소(Test MdAPE `20.47% → 14.13%`).
- **MAUP 침수 리스크 왜곡**: 상위 20% 침수 고위험 단지 판정이 행정동 vs 300m Buffer 간 **45.5% 불일치(Jaccard `0.5455`)**.
- **H3 Res 9 기각**: 겉보기 MdAPE(12.07%)는 최저였으나 **61.1% 셀이 단일 단지(중위 1.0개)**로 자기단지 과거 가격 암기(Self-Memorization) 함정을 확인해 기각하고, **역할 분리형 Hybrid(Buffer + H3 Res 8 + 행정동/교차표)**를 설계.

## 7. Analysis
*Pending — PHASE 6 (EDA / Statistical Analysis) 완료 후 기록 예정.*

## 8. Model Selection
*Pending — PHASE 8 (Model Selection / Modeling)에서 Naive Baseline → Statistical Model → Tree-based ML 비교 및 불확실성/Risk Tier 설계 완료 후 기록 예정.*

## 9. Validation
*Pending — PHASE 9 (Validation)에서 Temporal Validation + Spatial Block CV + Calibration 검증 완료 후 기록 예정.*

## 10. Architecture
*Pending — PHASE 5 & 10 완료 후 `docs/architecture.md`와 함께 기록 예정.*

## 11. Product
*Pending — PHASE 11 (Web Data Product) 완료 후 실행 방법 및 검증 화면 기록 예정.*

## 12. Agent
*Pending — PHASE 12 (AI Agent / MCP) 완료 후 검증된 Tool 기반 질의응답 구조 기록 예정.*

## 13. Results
*Pending — 실제 실행·검증 완료 후 재현 가능한 수치만 기입 예정.*

## 14. Limitations
*Pending — 각 Phase에서 확인된 데이터·공간·모델 한계를 누적 기록 예정.*

## 15. Lessons Learned
*Pending — `learning/` 폴더의 실전 문제 해결 기록과 연결하여 작성 예정.*

---

## Project Governance & Progress
- 프로젝트 운영 원칙 및 Gate 규칙: [AGENTS.md](AGENTS.md)
- Phase별 진행 현황: [TASKS.md](TASKS.md)
- Phase 0 탐색 및 후보 비교: [docs/00_project_discovery.md](docs/00_project_discovery.md)
- GATE 1 의사결정 기록: [docs/decisions/000_project_selection.md](docs/decisions/000_project_selection.md)
- 학습 증거 기록 가이드: [learning/README.md](learning/README.md)
