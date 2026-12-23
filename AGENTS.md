# AGENTS.md — UrbanLens Project Operating Contract

이 저장소는 단순 코딩이 아닌 **End-to-End 공간 데이터 사이언스 & 데이터 프로덕트 포트폴리오**를 구축하기 위한 작업 규약(Operating Contract)을 정의한다.

## 1. Core Principles (10대 원칙)
1. **Problem First**: MODEL FIRST 금지. 모든 설계는 `docs/problem_definition.md`의 Business Question에 추적 가능해야 한다.
2. **Verify Data Reality**: 데이터가 존재한다고 가정하지 않는다. 실제 API/파일/MCP Schema와 결측률을 확인한다.
3. **Real Data Only**: 실제 접근 가능한 데이터만 사용한다. Synthetic Data는 단위 테스트 목적 외 사용 금지(사용 시 명시).
4. **Data Metadata Discipline**: 모든 데이터는 Source, Row Grain, Primary/Stable Key, Spatial Unit, Temporal Unit, Reference Date, Update Frequency, Missingness, Coverage, Limitation을 `docs/data_catalog.md`에 기록한다.
5. **Spatial Rigor**: CRS, 주소 정규화, 행정구역 경계, Spatial Join, Boundary Effect, MAUP, Distance/Buffer, H3, 법정동/행정동 차이, 공간 단위 민감도를 반드시 검토한다.
6. **Progressive Modeling**: 항상 `Simple Baseline → Statistical Method → ML` 순으로 필요성을 검증한다.
7. **Justify Complexity**: 트리 기반 ML 또는 복잡한 기법은 "왜 더 단순한 방법으로 해결할 수 없는가?"에 수치로 답해야 한다.
8. **Multi-Dimensional Evaluation**: Predictive Performance뿐 아니라 Interpretability, Stability, Data Requirement, Operational Complexity, Business Utility를 함께 평가한다.
9. **Grounded LLM**: LLM은 계산 결과를 생성하지 않는다. 검증된 DB, API, Analysis Function, Model 결과만 조회해 설명한다.
10. **Reproducible Done**: 실행 가능, 검증 가능, 재현 가능, 타인이 이해 가능해야 완료다.

## 2. Human-in-the-Loop Gates (승인 없이 진행 금지)
- **GATE 1** (`APPROVED`): 프로젝트 주제 선정 (`docs/decisions/000_project_selection.md`)
- **GATE 2** (`PENDING`): 데이터 소스 및 파일럿 자치구 선정 (`docs/data_catalog.md`)
- **GATE 3** (`PENDING`): 공간 분석 단위 선정 (`docs/decisions/001_spatial_unit.md`)
- **GATE 4** (`PENDING`): Feature Set 확정
- **GATE 5** (`PENDING`): Model Selection
- **GATE 6** (`PENDING`): Product Architecture
- **GATE 7** (`PENDING`): 최종 Portfolio Release (QA Reviewer CRITICAL/HIGH = 0)

## 3. Phase Execution Discipline
- 한 번에 여러 Phase를 구현하지 않는다.
- 각 Phase 완료 시 **Task Completion Report**와 **Interview Preparation (Question / Bad Answer / Good Answer / Evidence)**를 기록한다.
- 모든 주요 기술 의사결정은 `docs/decisions/`에 표준 템플릿으로 기록한다.
- 실전에서 해결한 기술 문제와 학습 증거는 `learning/` 아래 주제별로 기록한다.
- 구현자는 최종 평가를 스스로 수행하지 않으며, PHASE 13에서 별도의 **QA / Adversarial Reviewer** 역할로 검증한다.
