# TASKS.md — UrbanLens Phase & Gate Tracker (Completed)

| Phase | Name | Gate | Status | Key Deliverable(s) |
| :---: | :--- | :---: | :---: | :--- |
| **0** | Project Discovery | **GATE 1** | **DONE** | `docs/00_project_discovery.md`, `docs/decisions/000_project_selection.md` |
| **1** | Problem Definition | — | **DONE** | `docs/problem_definition.md`, `AGENTS.md`, `TASKS.md`, GitHub Repo (`ruke1018/urbanlens`) |
| **2** | Data Discovery | **GATE 2** | **DONE** | `docs/data_catalog.md`, `docs/decisions/001_data_sources.md` (10종 Zero-Key 실측) |
| **3** | Data Quality | — | **DONE** | `src/ingestion/download_zero_key.py`, `src/quality/dq_checks.py`, `docs/data_quality.md`, `tests/test_data_quality.py` (6/6 PASS) |
| **4** | Spatial Analysis Design | **GATE 3** | **DONE** | `src/spatial/maup_experiment.py`, `experiments/01_spatial_maup_report.md`, `docs/decisions/002_spatial_unit.md`, `tests/test_spatial_maup.py` (3/3 PASS) |
| **5** | Data Engineering / Data Mart | — | **DONE** | `sql/01~03`, `src/ingestion/build_mart.py`, `docs/decisions/003_database.md`, `tests/test_data_mart.py` (2/2 PASS) |
| **6** | EDA / Statistical Analysis | — | **DONE** | `src/models/eda_stats.py`, `experiments/02_eda_statistical_analysis.md`, `learning/statistics/` |
| **7** | Feature Engineering | **GATE 4** | **DONE** | `src/features/build_features.py`, `docs/decisions/004_feature_strategy.md`, `tests/test_features.py` (2/2 PASS) |
| **8** | Model Selection / Modeling | **GATE 5** | **DONE** | `src/models/train_and_validate.py`, `src/models/similarity.py`, `docs/decisions/005_model_selection.md`, `sql/04_mart_valuation_risk_seed.sql` |
| **9** | Validation | — | **DONE** | `experiments/03_modeling_and_validation.md`, `tests/test_models_validation.py` (4/4 PASS) |
| **10** | API | **GATE 6** | **DONE** | `api/main.py`, `api/service.py`, `docs/architecture.md`, `docs/decisions/006_architecture.md`, `tests/test_api.py` (3/3 PASS) |
| **11** | Web Data Product | — | **DONE** | `app/index.html`, `app/styles.css`, `app/app.js` (Leaflet 5종 레이어 + Chart.js + 1:N 비교 + 검증근거 + Agent) |
| **12** | AI Agent / MCP | — | **DONE** | `agent/tools.py` (7종 Tool), `agent/grounded_agent.py`, `agent/mcp_server.py`, `tests/test_agent.py` (3/3 PASS) |
| **13** | QA / Adversarial Review | — | **DONE** | `reviews/01_adversarial_qa_review.md` (CRITICAL 0 / HIGH 0, 콜드스타트 23/23 PASS) |
| **14** | Portfolio Documentation | — | **DONE** | 최종 `README.md` (Section 18 전 항목 실측 근거 완비), `learning/` 8개 전 분야 완결 |
| **15** | Deployment & Release | **GATE 7** | **DONE** | `docker/Dockerfile`, `docker/docker-compose.yml`, `sql/05_postgis_extensions.sql`, `.github/workflows/ci.yml`, `docs/decisions/007_release_readiness.md` |
