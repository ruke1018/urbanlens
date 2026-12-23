# TASKS.md — UrbanLens Phase & Gate Tracker

| Phase | Name | Gate | Status | Key Deliverable(s) |
| :---: | :--- | :---: | :---: | :--- |
| **0** | Project Discovery | **GATE 1** | **DONE (Approved 2026-12-23)** | `docs/00_project_discovery.md`, `docs/decisions/000_project_selection.md` |
| **1** | Problem Definition | — | **DONE (2026-12-23)** | `docs/problem_definition.md`, `AGENTS.md`, `TASKS.md`, `README.md`, GitHub Repo(`ruke1018/urbanlens`) |
| **2** | Data Discovery | **GATE 2** | **DONE (Approved 2026-12-23)** | `docs/data_catalog.md`, `docs/decisions/001_data_sources.md` |
| **3** | Data Quality | — | **DONE (2026-12-23)** | `src/ingestion/`, `src/quality/`, `tests/test_data_quality.py` (6/6 PASS), `docs/data_quality.md`, CSV/JSON/SQL exports |
| **4** | Spatial Analysis Design | **GATE 3** | **DONE (Awaiting GATE 3 Approval)** | `src/spatial/maup_experiment.py`, `experiments/01_spatial_maup_report.md`, `docs/decisions/002_spatial_unit.md`, `tests/test_spatial_maup.py` (3/3 PASS) |
| **5** | Data Engineering / Data Mart | — | **NEXT (After GATE 3)** | `sql/`, PostGIS/DuckDB Medallion Mart, `docs/decisions/003_database.md` |
| **6** | EDA / Statistical Analysis | — | PENDING | `experiments/eda_*`, 공간 자기상관(`Moran's I`), Hedonic 통계 분석 |
| **7** | Feature Engineering | **GATE 4** | PENDING | `src/features/`, `docs/decisions/003_feature_strategy.md` |
| **8** | Model Selection / Modeling | **GATE 5** | PENDING | `src/models/`, Baseline vs Statistical vs ML + Uncertainty/Risk Tier, `docs/decisions/004_model_selection.md` |
| **9** | Validation | — | PENDING | `src/validation/`, Temporal + Spatial CV + Calibration 검증 |
| **10** | API | **GATE 6** | PENDING | `api/`, `docs/architecture.md`, FastAPI OpenAPI 계약 및 테스트 |
| **11** | Web Data Product | — | PENDING | `app/`, 검색·지도·단지 비교·유사단지·근거/리스크 UI |
| **12** | AI Agent / MCP | — | PENDING | `agent/`, Grounded Tool-calling Agent (7종 Tool 연동) |
| **13** | QA / Adversarial Review | — | PENDING | `reviews/`, CRITICAL/HIGH 이슈 0건 해소 |
| **14** | Portfolio Documentation | — | PENDING | 최종 `README.md` (모든 수치 코드·결과로 증명), `learning/` 완결 |
| **15** | Deployment | **GATE 7** | PENDING | `docker/`, `.github/workflows/`, 재현 실행 검증 & Release |
