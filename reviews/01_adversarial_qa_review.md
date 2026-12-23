# PHASE 13 — Independent Adversarial QA Review (`UrbanLens`)

> **Reviewer Role**: Independent QA / Adversarial Technical Reviewer (Section 14)  
> **Audit Date**: 2026-12-23  
> **Final Verdict**: **APPROVED FOR RELEASE (CRITICAL = 0, HIGH = 0 remaining after remediation)**

---

## 1. 13-Point Repository Audit Checklist (Section 14)

| # | Audit Question | Verdict | Verified Evidence |
| :-: | :--- | :---: | :--- |
| 1 | 문제 정의가 명확한가? | **PASS** | `docs/problem_definition.md` (BQ1–BQ5, 기각 가능 가설 H1–H5, 3 페르소나, 6대 다면적 성공기준) |
| 2 | 분석이 Business Question과 연결되는가? | **PASS** | Traceability Map으로 BQ1→HC3 OLS/ML, BQ2→CQR+Risk Tier, BQ3→MAUP, BQ5→유사단지/비교함 1:1 연결 |
| 3 | 데이터 선택 근거가 있는가? | **PASS** | `docs/data_catalog.md`, `docs/decisions/001_data_sources.md` (10종 Zero-Key 실호출 검증 + Nominatim/V-World 기각 실증) |
| 4 | Data Quality 검증이 있는가? | **PASS** | `src/quality/dq_checks.py` 13대 DQ 검사, `tests/test_data_quality.py` 6/6 PASS, `critical_unresolved = 0` |
| 5 | Spatial Unit 선택 근거가 있는가? | **PASS** | `experiments/01_spatial_maup_report.md`, `docs/decisions/002_spatial_unit.md` (H3 Res 9 단일단지 61.1% 자기암기 적발·기각) |
| 6 | Temporal Leakage가 없는가? | **PASS** | 2024–2026 동년/과거 공시지가 Point-in-Time 조인(누수 0건), SQL `RANGE ... 1 DAY PRECEDING`, 2024–2025 → 2026 엄격 분할 + HIGH-03 해소 |
| 7 | Spatial Leakage가 없는가? | **PASS** | `tests/test_features.py` 50배 교란 테스트(LSCO 드리프트 0.000000), Spatial Block CV(+6.81%p 낙관편향 진단) |
| 8 | Feature Engineering 근거가 있는가? | **PASS** | `docs/decisions/004_feature_strategy.md` (28 수치 + 3 범주, PIT + LSCO + 2-Tier 정밀도 명시) |
| 9 | Model Selection 근거가 있는가? | **PASS** | `docs/decisions/005_model_selection.md` (`L0 26.10% → L1 16.80% → L3 CQR 12.63%`, Moran's I `0.253 → 0.132–0.148`) |
| 10 | Validation이 충분한가? | **PASS** | Rolling Temporal + 2026 Holdout + Random vs Spatial Block CV + CQR Calibration + Zero-Lookahead Risk Tier 단조성(`10.93% < 14.74% < 17.74%`) |
| 11 | 서비스가 실제 실행되는가? | **PASS** | Uvicorn 라이브 HTTP 프로브(`/health` 200, `/` 200, `/api/v1/agent/ask` 200) + `tests/test_api.py` & `tests/test_agent.py` PASS |
| 12 | README의 주장이 코드로 증명되는가? | **PASS** | README의 모든 수치가 `dq_report.json`, `spatial_maup_results.json`, `eda_statistical_results.json`, `model_validation_report.json`과 100% 일치 |
| 13 | 재현 가능한가? | **PASS** | `urbanlens.duckdb` 삭제 후 콜드스타트 `pytest -v tests/` **23/23 PASSED** + `docker/` + `.github/workflows/ci.yml` 구비 |

---

## 2. Adversarial Findings & Remediation Log

| Issue ID | Severity | Finding (적발 내용) | Remediation (조치 내역) | Verification |
| :---: | :---: | :--- | :--- | :---: |
| **QA-01** | **HIGH** | `requirements.txt`에 PHASE 10에서 설치한 `fastapi`, `uvicorn`, `httpx`가 누락되어 신규 환경 설치 시 API 실행 실패 위험 | `requirements.txt`에 `fastapi>=0.115.0`, `uvicorn>=0.30.0`, `httpx>=0.27.0` 및 `numpy<2.0` ABI 핀 추가 | **RESOLVED** |
| **QA-02** | **HIGH** | `urbanlens.duckdb` 바이너리 DB가 Git에서 제외될 경우, 저장소 클론 직후 `pytest` 또는 `uvicorn` 실행 시 DB 부재 오류 위험 | `src/ingestion/build_mart.py`에 `complex_valuation_risk.csv` 자동 복원 추가 + `api/service.py`에 콜드스타트 자동 부트스트랩 구현 | **RESOLVED** (`urbanlens.duckdb` 삭제 후 23/23 PASS) |
| **QA-03** | **HIGH** | 초기 `risk_tier_validation_2026`이 2026년 말 기준 `val_cm`의 `risk_tier`를 2026년 테스트 거래에 조인해 `tx_count_12m`에 미세한 사후 참조(look-ahead) 포함 | `src/models/train_and_validate.py`를 수정해 2026년 각 거래 시점의 **2024–2025 학습 모델 구간폭 + 엄격한 사전 `pit_complex_tx_12m` + 거래 전 미지(`actual_vs_pred_gap = NaN`)**만으로 무누수 Risk Tier를 재산출 (`LOW 10.93% < MEDIUM 14.74% < HIGH 17.74%` 확인) | **RESOLVED** (23/23 PASS) |
| **QA-04** | **MEDIUM** | `tests/test_api.py`가 정밀좌표 아파트만 테스트하여 의도된 `NaN` 좌표가 있는 `PARCEL_DONG` 연립·다세대 직렬화 안전성 미검증 | `tests/test_api.py`에 `PARCEL_DONG` 연립·다세대 조회 및 `lon/lat is None` 검증 테스트 추가 | **RESOLVED** |
| **QA-05** | **MEDIUM** | `app/app.js`에서 건물명/질의 문자열 삽입 시 HTML 이스케이프 미적용, `grounded_agent.py`에서 2개 자치구 동시 비교 미지원 | `app/app.js`에 `esc()` XSS 방어 추가 + `agent/grounded_agent.py`에 다중 자치구 비교 분기 및 `tests/test_agent.py` 테스트 추가 | **RESOLVED** |
| **QA-06** | **LOW** | `app/index.html`의 Leaflet/Chart.js는 외부 CDN 로드 방식이라 완전 오프라인 환경에서는 지도/차트 스크립트 로드 제한(API/HTML은 정상) | 문서(`docs/decisions/006_architecture.md`, `README.md`)에 한계로 명시 | **ACCEPTED (LOW)** |

---

## 3. Final Gate Verdict
- **CRITICAL**: 0 open
- **HIGH**: 0 open (3/3 resolved and re-verified)
- **MEDIUM**: 0 open (2/2 resolved and re-verified)
- **LOW**: 1 documented limitation
- **Automated Test Suite (Cold-Start)**: `pytest -v tests/` — **23 passed in 19.53s**
