# UrbanLens

> **다중 공간·주거 데이터 통합 기반 주거 가치 설명 및 시세 불확실성·리스크 진단 Data Product**  
> *Status: **PHASE 1 (Problem Definition) 완료** — 현재 PHASE 2(Data Discovery) 진행 예정. 아래 본문은 검증 완료된 사실만 기록하며, 미실행 단계의 수치나 성과는 추정하여 기입하지 않습니다.*

---

## 1. Problem
대한민국 주거 시장—특히 아파트와 혼재된 **연립·다세대(빌라) 및 소규모 단지**—은 거래가 희소하고 건축물·실거래·인구·공간 리스크 데이터가 서로 다른 기관과 공간 단위로 파편화되어 있다. 기존 시세 서비스는 단일 점추정 가격(또는 최근 거래 1건)만 제시할 뿐, **① 가격 차이의 물리·공간적 원인 분해**, **② 거래 희소성·가격 괴리·공간 취약성 기반의 시세 불확실성/리스크 등급**, **③ 공간 집계 단위 변경(MAUP)에 따른 결과 민감도**를 설명하지 못한다.

## 2. Why This Problem Matters
- **시장 현실**: 거래가 활발한 대단지 아파트와 연 1~2건 거래되는 연립·다세대의 추정 시세는 오차 구조와 신뢰도가 근본적으로 다르다.
- **의사결정 관점**: 실수요자·임차인·담보 심사 실무자에게 필요한 것은 블랙박스 숫자 하나가 아니라, **"이 가격이 주변·유사 단지 대비 왜 이 수준이며, 이 추정치를 얼마나 신뢰할 수 있는가(정밀 확인이 필요한 고위험군인가)?"**에 대한 검증된 근거다.

## 3. User / Decision
- **주택 실수요자 · 임차인**: 예산 내 후보 단지(아파트 vs 연립·다세대) 비교, 적정가·전세/침수/노후 리스크 확인 후 계약 의사결정.
- **부동산 중개 · 자문 실무자**: 유사 단지 비교 및 가격 형성 요인 분해 기반의 객관적 브리핑.
- **금융 · 담보 리스크 심사자**: 예측 불확실성 구간과 리스크 등급(Risk Tier)을 활용한 정밀 심사 우선순위 선별.

상세 문제 정의·가설·성공 기준: [docs/problem_definition.md](docs/problem_definition.md)

## 4. Data
*Pending — PHASE 2 (Data Discovery)에서 실제 공공 Open API 및 공간 데이터 스키마·결측률·커버리지를 실측한 뒤 `docs/data_catalog.md`와 함께 업데이트 예정.*

- 확정된 데이터 원칙: 100% 무료 공공데이터(국토교통부 실거래가·건축물대장·공시가격, 서울시 생활인구·상권·지하철·침수흔적도, 법정동·행정동 경계) 기반 독립 `PostgreSQL + PostGIS` Data Mart 구축 (+ 선택적 BigValue 무료 MCP 소량 교차검증).

## 5. Data Challenges
*Pending — PHASE 3 (Data Quality) 완료 후 실측 DQ 이슈 및 처리 결과 기록 예정.*

## 6. Spatial Problem
*Pending — PHASE 4 (Spatial Analysis Design)에서 법정동 vs 행정동 vs 도보 Buffer vs H3 Grid 간 MAUP 실험 완료 후 기록 예정.*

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
