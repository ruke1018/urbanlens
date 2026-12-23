# UrbanLens System & Data Product Architecture (`PHASE 10–12`)

## 1. End-to-End Architecture

```mermaid
flowchart LR
    A["Zero-Key Public Sources (D1-D10)<br/>Seoul Open Data + GitHub GeoJSON + OSM"] --> B["Ingestion & 13-Check DQ<br/>src/ingestion + src/quality"]
    B --> C["Spatial Feature & MAUP Engine<br/>EPSG:5179 Buffer + H3 Res 8"]
    C --> D["SQL Medallion Data Mart<br/>DuckDB (Local/CI) / PostGIS (Docker)"]
    D --> E["Statistical & ML Engine<br/>HC3 OLS + LightGBM CQR + Risk Tier"]
    E --> D
    D --> F["FastAPI REST API<br/>api/main.py + api/service.py"]
    F --> G["Web Data Product<br/>Leaflet Map + Chart.js + 1:N Compare"]
    F --> H["Grounded AI Agent & MCP Server<br/>7 Verified Tools (Zero Hallucination)"]
```

## 2. Layer Responsibilities & Single Source of Truth
1. **Ingestion (`src/ingestion/download_zero_key.py`)**: API 키 없이 D1–D10 원천 데이터를 PC(`data/raw/`)에 캐싱하고, 자동 인코딩 감지(`cp949` vs `utf-8-sig`)·`index_col=False`·Exponential Backoff Retry로 재현성 보장.
2. **Quality & Cleaning (`src/quality/dq_checks.py`)**: 13대 DQ 검사(취소계약 3,151건 제거, 시점 누수 0건, 자치구 경계 이탈 좌표 2건 기각, `2-Tier Spatial Precision` 분리) 후 정제 CSV·JSON/GeoJSON·SQL 산출.
3. **Spatial Engine (`src/spatial/maup_experiment.py`)**: `EPSG:5179` 미터 투영좌표계 기반 거리/Buffer, `H3 Res 8` 균일 육각 격자, `Global Moran's I`, MAUP 침수 민감도 산출.
4. **Data Mart (`sql/03_mart_models.sql`, `src/ingestion/build_mart.py`)**: `stg` → `mart` 레이어드 SQL 변환, Point-in-Time 윈도우 함수(`RANGE BETWEEN INTERVAL 365 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING`), `urbanlens.duckdb` 구축(+ PostGIS 16-3.4 호환 DDL/Docker Compose).
5. **Statistical & ML Engine (`src/models/eda_stats.py`, `train_and_validate.py`, `similarity.py`)**: HC3 Hedonic OLS 해석 계수, LSCO 피처, LightGBM Quantile + Split Conformal Calibration(CQR 80% 예측구간), 투명 0–100 Risk Tier, 다차원 유사 단지 매칭.
6. **Serving Layer (`api/main.py`, `app/`, `agent/`)**:
   - **REST API**: 모든 조회는 `UrbanLensService`를 통해 `urbanlens.duckdb`와 검증된 아티팩트 JSON만 읽는다(RFC 8259 NaN-safe 직렬화).
   - **Web Product (`app/`)**: FastAPI가 `/`에서 직접 서빙하는 무빌드 단일 앱(Leaflet 지도 + 레이어 5종 토글 + Chart.js 실거래 추이 + 1:N 비교함 + 검증 근거 탭 + Agent 패널).
   - **Grounded Agent & MCP (`agent/`)**: 7개 검증 Tool(`search_tool`, `region_tool`, `complex_tool`, `transaction_tool`, `spatial_comparison_tool`, `analysis_tool`, `model_tool`)만 호출해 답변하며, 파일럿 외 지역은 명시적으로 거절한다.

## 3. REST API Endpoints Contract
| Method | Endpoint | Purpose |
| :---: | :--- | :--- |
| `GET` | `/health` | 서비스 상태, 로드된 단지 수(9,707), 등록 Tool 수(7) 확인 |
| `GET` | `/api/v1/search` | 키워드·자치구·주택유형·Risk Tier·좌표정밀도 필터 검색 |
| `GET` | `/api/v1/regions` | 파일럿 4개 구 및 59개 법정동 집계 현황 |
| `GET` | `/api/v1/complexes/{complex_key}` | 단지 상세 프로필, 모델 적정가, 80% 예측구간, Risk Tier & 근거 |
| `GET` | `/api/v1/complexes/{complex_key}/transactions` | 정제 매매 실거래 히스토리 및 연도별 전세 요약 |
| `GET` | `/api/v1/complexes/{complex_key}/similar` | 동일 유형 다차원 유사 단지 Top K 및 가격/연식 차이 |
| `GET` | `/api/v1/compare?keys=...` | 최대 6개 단지 1:N 나란히 비교 |
| `GET` | `/api/v1/spatial/geojson/{layer}` | `complexes`, `h3_res8`, `legal_dong`, `admin_dong`, `flood` GeoJSON |
| `GET` | `/api/v1/spatial/maup` | PHASE 4 MAUP 실험 및 Moran's I 결과 |
| `GET` | `/api/v1/analysis/statistics` | PHASE 6 H1 검정 및 HC3 Hedonic OLS 계수 |
| `GET` | `/api/v1/model/summary` | PHASE 8–9 벤치마크, CQR 보정, Spatial CV, Risk Tier 검증 |
| `POST` | `/api/v1/agent/ask` | 7개 Tool 기반 Grounded AI Agent 질의응답 |
