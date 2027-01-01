# UrbanLens | Data Science Project Blueprint

> **주거 가치 설명 · 시세 불확실성 정량화 · 공간 리스크 진단을 위한 End-to-End Spatial Data Product**
>
> 기존 `README.md`를 보존한 채, 프로젝트의 문제 정의·데이터 아키텍처·DBMS·ERD·분석 설계·검증 결과를 데이터 사이언스 기획서 관점에서 재구성한 문서입니다.

[![Original README](https://img.shields.io/badge/README-original-blue)](README.md)
[![Architecture](https://img.shields.io/badge/Architecture-DuckDB%20%2B%20PostGIS-green)](docs/architecture.md)

---

## 0. Executive Summary

UrbanLens는 서울시 4개 파일럿 자치구(마포·성동·강서·관악)의 주거·거래·임대차·지가·교통·상권·생활인구·침수 데이터를 통합해, **주거 단지의 가격 수준뿐 아니라 추정 가격을 얼마나 신뢰할 수 있는지와 어떤 위험 요인을 추가 확인해야 하는지**를 설명하는 공간 데이터 제품이다.

| 구분 | 설계 및 구현 |
|---|---|
| 핵심 의사결정 | 매수·임대·중개·담보 심사 시 주거 단지의 가격 근거와 불확실성 확인 |
| 분석 단위 | 거래 1건, 주거 단지/필지, 법정동, 행정동, 도보 Buffer, H3 Res 8 |
| 파일럿 범위 | 서울 마포·성동·강서·관악 |
| 원천 데이터 | 공공·오픈 데이터 10종(D1–D10), Zero-Key 수집 파이프라인 |
| 데이터 처리 | Python ETL + 13개 Data Quality 검사 + 공간 피처 엔지니어링 |
| DBMS | 로컬·CI 실행은 DuckDB, 배포 호환 설계는 PostgreSQL 16 + PostGIS 3.4 |
| 분석 | HC3 Hedonic OLS, LightGBM/XGBoost, Quantile Regression, CQR |
| 검증 | Temporal Holdout, Spatial Block CV, MAUP, Moran's I, 누수 감사 |
| 제품 | FastAPI + Leaflet/Chart.js + Grounded Agent/MCP |

### 핵심 결과 스냅샷

아래 수치는 저장소의 README 및 검증 리포트에 기록된 프로젝트 결과이며, 별도의 신규 실행 결과를 의미하지 않는다.

| 지표 | 기록된 결과 |
|---|---:|
| 최종 정제 매매 거래 | 51,189건 |
| 주거 단지/필지 마스터 | 9,707개 |
| 전세 PNU 요약 | 12,834행 |
| 생활인구 정제 데이터 | 55,056행 |
| DQ 자동 검사 | 13개 항목 |
| 자동화 테스트 | 23/23 PASS (README 기록 기준) |
| 채택 모델 전체 MdAPE | 12.63% |
| 연립·다세대 MdAPE | 17.66% |
| 아파트 MdAPE | 10.68% |

---

## 1. Business Problem & Decision Design

### 1.1 해결하려는 문제

주거 부동산 데이터는 거래 신고, 건축물·단지 마스터, 임대차, 공시지가, 교통, 상권, 생활인구, 침수 이력 등 서로 다른 기관과 공간 단위에 분산되어 있다. 단일 추정가만 제공하면 다음 질문에 답하기 어렵다.

1. 같은 생활권에서 단지별 가격 차이는 건물 특성·교통·상권·생활인구·침수 중 무엇으로 설명되는가?
2. 거래가 희소한 단지의 추정가는 어느 정도 불확실하며, 정밀 확인이 필요한 단지는 무엇인가?
3. 법정동·행정동·Buffer·H3 등 공간 집계 단위가 달라지면 가격 설명과 위험 판정은 얼마나 달라지는가?

### 1.2 사용자와 의사결정

| 사용자 | 실제 의사결정 | 제공할 분석 근거 |
|---|---|---|
| 주택 실수요자·임차인 | 후보 주택의 매수·전세 계약 검토 | 가격 분포, 전세가율, 침수·노후 위험, 예측구간 |
| 중개·자문 실무자 | 호가의 합리성 및 유사 단지 비교 | 유사 단지 Top-K, 요인별 가격 차이, 지역 맥락 |
| 금융·담보 심사자 | 자동평가 활용 또는 현장 정밀심사 대상 선별 | 예측구간 폭, 거래 희소성, 위험 점수·근거 |

### 1.3 Business Questions → Analytical Work

| Business Question | 분석 질문 | 방법론 | 제품에서의 표현 |
|---|---|---|---|
| BQ1. 가격 차이 설명 | 가격은 어떤 물리·공간 요인과 연관되는가? | EDA, HC3 OLS, ML 기여도 | 가격 요인 설명 |
| BQ2. 신뢰도·위험 계층화 | 어느 단지가 오차·거래·전세 위험이 큰가? | Quantile/CQR, Risk Tier | 예측구간·위험 등급 |
| BQ3. 공간 단위 민감도 | 공간 집계 단위가 결론을 바꾸는가? | MAUP, Moran's I, Spatial CV | 공간 단위 비교 |
| BQ4. 모델 선택 | 복잡한 ML이 통계 기준선보다 나은가? | Baseline → OLS/Ridge → LightGBM/XGBoost | 모델 성능 비교 |
| BQ5. 비교·탐색 | 어떤 단지가 공정한 비교 대상인가? | 다차원 유사도 매칭 | 단지 비교함 |

---

## 2. End-to-End Data Architecture

### 2.1 전체 데이터 흐름

```mermaid
flowchart TB
    subgraph SOURCE["1. Source Layer · D1–D10"]
      S1["매매·전월세 실거래"]
      S2["공동주택·개별공시지가"]
      S3["지하철·상권·생활인구"]
      S4["침수흔적도·행정구역 경계·OSM"]
    end
    subgraph PIPE["2. Ingestion & Quality"]
      I["Zero-Key Downloader<br/>인코딩·스키마·재시도"]
      Q["13-Check Data Quality<br/>중복·취소·키·좌표·시점 누수"]
      P["Python Cleaning & Standardization<br/>PNU·행정코드·CRS 표준화"]
    end
    subgraph SPATIAL["3. Spatial Processing"]
      X["Spatial Join & Overlay<br/>EPSG:5179"]
      B["Buffer Features<br/>300m / 500m / 1km"]
      H["H3 Index<br/>Res 8 / MAUP"]
      C["Legal ↔ Admin Dong<br/>Area-weighted Crosswalk"]
    end
    subgraph DB["4. Database & Data Mart"]
      STG["stg schema<br/>Staging / Cleaned Entities"]
      MART["mart schema<br/>Analytical Data Marts"]
      DB1[("DuckDB<br/>Local & CI Runtime")]
      DB2[("PostgreSQL 16 + PostGIS 3.4<br/>Deployment-compatible DDL")]
    end
    subgraph ANALYTICS["5. Analytics"]
      EDA["EDA & HC3 Hedonic OLS"]
      ML["LightGBM / XGBoost<br/>Quantile + CQR"]
      RISK["Valuation Confidence<br/>Risk Score / Tier"]
      VALID["Temporal & Spatial Validation"]
    end
    subgraph PRODUCT["6. Serving & Decision"]
      API["FastAPI REST API"]
      WEB["Leaflet + Chart.js<br/>Search · Explore · Compare"]
      AGENT["Grounded Agent / MCP<br/>7 Verified Tools"]
    end
    S1 --> I
    S2 --> I
    S3 --> I
    S4 --> I
    I --> Q --> P --> X
    X --> B
    X --> H
    X --> C
    P --> STG
    B --> STG
    H --> STG
    C --> STG
    STG --> MART
    MART --> DB1
    STG -. "PostGIS 호환 스키마·공간 인덱스" .-> DB2
    DB1 --> EDA --> ML --> RISK
    MART --> EDA
    ML --> VALID
    RISK --> VALID
    RISK --> API
    MART --> API
    API --> WEB
    API --> AGENT
```

**구현상 구분:** 현재 로컬·CI에서 실제 실행되는 분석 DB는 DuckDB다. PostgreSQL 16 + PostGIS 3.4는 호환 DDL과 Docker/공간 확장 스크립트를 제공하는 배포 전환 경로다. 두 DB가 동시에 운영 중인 프로덕션 이중화 구성이라고 해석하면 안 된다.

### 2.2 Medallion 데이터 계층

| Layer | Schema / 위치 | 책임 | 대표 산출물 |
|---|---|---|---|
| Raw | `data/raw/` | 원천 파일 보존 및 재수집 | CSV, ZIP, SHP, GeoJSON |
| Staging | `stg` | 키·타입·단위·좌표계 표준화, 정제 엔티티 | `sales_clean`, `complex_master` |
| Mart | `mart` | 분석·제품 조회에 맞춘 Grain별 데이터 모델 | `fact_sales_enriched`, `dim_complex_profile` |
| Serving | API / JSON artifacts | 검색·지도·모델·에이전트 응답 | REST JSON, GeoJSON |

---

## 3. DBMS Strategy & Design Rationale

### 3.1 왜 DuckDB + PostgreSQL/PostGIS 호환 구조인가?

| 선택지 | 장점 | 제약 | 판단 |
|---|---|---|---|
| PostgreSQL + PostGIS 단독 | 운영 DB 표준, 공간 SQL·인덱스 | 로컬 Windows/CI에서 즉시 실행 환경 확보 부담 | 배포 호환 대상으로 유지 |
| Pandas 중심 | 빠른 프로토타이핑 | SQL Grain, Window Function, 관계·무결성 검증이 약함 | 단독 분석 저장소로는 미채택 |
| DuckDB 실행 + PostgreSQL/PostGIS 호환 SQL | 로컬·CI 재현성, SQL 기반 Mart, 공간 DB 확장 경로 | 일부 SQL/공간 함수의 이식성 테스트 필요 | **현재 채택 구조** |

### 3.2 데이터베이스 책임 분리

- **DuckDB:** `src/ingestion/build_mart.py`를 통해 로컬 및 CI에서 실제 데이터 마트를 구축하고 API가 읽는 실행 엔진.
- **PostgreSQL 16:** 향후 서버형 데이터베이스로 전환할 때의 관계형 DBMS 대상.
- **PostGIS 3.4:** `geometry(Point, 4326)`, `geometry(Point, 5179)`, `ST_DWithin`, GIST 인덱스를 이용한 공간 질의 경로.
- **SQL 모델:** `sql/01_staging_schema.sql`, `sql/03_mart_models.sql`, `sql/04_mart_valuation_risk_seed.sql`, `sql/05_postgis_extensions.sql`.

### 3.3 핵심 데이터 모델 원칙

1. **Grain first:** 테이블을 만들기 전에 한 행이 무엇을 의미하는지 정의한다.
2. **Stable key:** 거래는 `deal_id`, 단지/필지는 `complex_key`, 거래와 공간의 결합은 `PNU_19` 및 행정구역 코드 등 명시적 키를 사용한다.
3. **Point-in-Time:** 과거 거래를 설명하는 피처는 거래 시점 이후의 정보를 참조하지 않는다.
4. **Spatial precision tier:** 실제 건물 좌표와 동 단위 위치를 혼동하지 않도록 `BUILDING_EXACT`와 `PARCEL_DONG`을 구분한다.
5. **Analytical marts:** 원천 구조를 그대로 제품에 노출하지 않고 검색·비교·분석 목적에 맞는 Mart를 제공한다.

---

## 4. Database ERD & Relationship Model

아래 ERD는 저장소의 `sql/01_staging_schema.sql`, `sql/03_mart_models.sql`, `sql/04_mart_valuation_risk_seed.sql`에 정의된 테이블과 SQL JOIN 경로를 요약한다. **실제 DDL에 선언된 FK와 분석상 JOIN 관계를 구분**한다. Mart의 CTAS 결과 테이블은 원천 테이블의 FK 제약을 자동 승계하지 않는다.

### 4.1 Staging ERD

```mermaid
erDiagram
    PILOT_DISTRICTS {
      varchar gu_code PK
      varchar gu_name
    }
    COMPLEX_MASTER {
      varchar complex_key PK
      varchar pnu_19
      varchar gu_code
      varchar legal_dong_code_10
      varchar admin_dong_code_8
      varchar housing_type
      varchar geo_precision_tier
      double lon
      double lat
    }
    SALES_CLEAN {
      varchar deal_id PK
      varchar complex_key FK
      varchar pnu_19
      date deal_date
      double price_manwon
      double area_m2
      double unit_price_manwon_m2
    }
    LEGAL_ADMIN_DONG_MAP {
      varchar legal_dong_code_10 PK
      varchar admin_dong_code_8 PK
      double overlap_area_m2
      double area_weight_norm
    }
    LIVING_POP_DONG {
      varchar admin_dong_code_8 PK
      double avg_living_pop
      double day_living_pop
      double night_living_pop
    }
    COMMERCIAL_DONG {
      varchar admin_dong_code_8 PK
      int total_stores
      double closure_rate
      double commercial_sales_2025_eok
    }
    SUBWAY_STATIONS {
      varchar station_name PK
      varchar lines
      double lat
      double lon
    }
    DQ_AUDIT_LOG {
      varchar check_id PK
      varchar issue
      varchar severity
      int raw_count
      int post_count
    }
    COMPLEX_MASTER ||--o{ SALES_CLEAN : "complex_key (declared FK)"
    PILOT_DISTRICTS ||--o{ COMPLEX_MASTER : "gu_code (logical join)"
    LEGAL_ADMIN_DONG_MAP }o--o{ LIVING_POP_DONG : "admin_dong_code_8"
    LEGAL_ADMIN_DONG_MAP }o--o{ COMMERCIAL_DONG : "admin_dong_code_8"
    COMPLEX_MASTER }o--o{ LEGAL_ADMIN_DONG_MAP : "legal_dong_code_10"
```

**관계 해석**
- `complex_master → sales_clean`: 단지/필지 1개에 여러 매매 거래가 연결된다. 이 관계는 DDL에 FK로 선언되어 있다.
- `legal_to_admin_dong_map`: 법정동과 행정동의 경계가 일치하지 않는 문제를 해결하는 N:M 공간 교차 테이블이다. 복합 PK는 `(legal_dong_code_10, admin_dong_code_8)`.
- `living_pop_dong`, `commercial_dong`: 행정동 Grain의 맥락 데이터다. 교차표와 행정동 코드로 연결하고 면적 가중치를 적용한다.
- `subway_stations`: 좌표 기반 공간 피처 산출의 참조 엔티티다.
- `dq_audit_log`: 데이터 품질 검사 결과를 저장하는 감사 테이블이다.

> **스키마 범위 주의:** Staging DDL에 정의된 테이블과 Mart SQL에서 참조하는 추가 입력(`rent_summary_pnu`, `complex_spatial_exact` 등)은 별도 수집·생성 경로가 있다. 위 ERD는 핵심 엔티티와 확인 가능한 관계를 중심으로 요약한 것이며, 모든 원천·중간 테이블을 빠짐없이 나열한 완전한 물리 ERD는 아니다.

### 4.2 Mart Data Model

```mermaid
erDiagram
    DIM_COMPLEX_PROFILE {
      varchar complex_key PK
      varchar pnu_19
      varchar gu_code
      varchar legal_dong_code_10
      varchar housing_type
      double median_unit_price_manwon_m2
      double context_living_pop
      double dist_subway_m
      double flood_ratio_buf300m
      varchar h3_res8
    }
    FACT_SALES_ENRICHED {
      varchar deal_id
      varchar complex_key
      date deal_date
      double unit_price_manwon_m2
      int pit_complex_tx_12m
      int pit_dong_tx_12m
      double jeonse_to_sale_ratio
      double price_to_land_ratio
    }
    DIM_DONG_CONTEXT {
      varchar legal_dong_code_10
      varchar legal_dong_name
      double leg_avg_living_pop
      double leg_total_stores
      double dong_flood_ratio
    }
    MART_REGION_SUMMARY {
      varchar gu_code
      varchar legal_dong_code_10
      varchar housing_type
      int complex_cnt
      double median_unit_price_manwon_m2
      double sparse_complex_ratio
    }
    MART_H3_RES8_GRID {
      varchar h3_res8
      int complex_cnt
      double median_unit_price_manwon_m2
      double avg_dist_subway_m
      double avg_flood_buf300m
    }
    COMPLEX_RISK_SUMMARY {
      varchar complex_key PK
      double pred_unit_price_p10
      double pred_unit_price_p50
      double pred_unit_price_p90
      double pi80_rel_width
      double risk_score
      varchar risk_tier
    }
    MODEL_BENCHMARK {
      varchar model PK
      double r2_log
      double mdape_pct
      double rmse_manwon_m2
    }
    DIM_COMPLEX_PROFILE ||--o{ FACT_SALES_ENRICHED : "complex_key (analytical relation)"
    DIM_COMPLEX_PROFILE ||--o| COMPLEX_RISK_SUMMARY : "complex_key"
    DIM_DONG_CONTEXT ||--o{ DIM_COMPLEX_PROFILE : "legal_dong_code_10"
    DIM_COMPLEX_PROFILE ||--o{ MART_REGION_SUMMARY : "regional aggregation source"
    DIM_COMPLEX_PROFILE ||--o{ MART_H3_RES8_GRID : "H3 aggregation source"
```

**Mart의 목적**
- `fact_sales_enriched`: 거래 1건 단위의 타깃·시점 정합 피처.
- `dim_complex_profile`: 단지/필지 1개 단위의 검색·비교·리스크 설명 프로필.
- `dim_dong_context`: 법정동 Grain의 인구·상권 맥락 정보.
- `mart_region_summary`: 자치구×법정동×주택유형 요약.
- `mart_h3_res8_grid`: H3 Res 8 셀 단위 공간 요약.
- `complex_risk_summary`: 단지별 예측구간과 Risk Tier.
- `model_benchmark`: 모델별 검증 지표.

### 4.3 주요 테이블의 Grain & Key

| Schema.Table | Grain (1 row = ?) | Key / Join | 주요 소비처 |
|---|---|---|---|
| `stg.pilot_districts` | 파일럿 자치구 1개 | PK `gu_code` | 필터·지역 참조 |
| `stg.complex_master` | 단지/필지 1개 | PK `complex_key`; PNU 보조키 | 거래 결합·단지 프로필 |
| `stg.sales_clean` | 유효 매매 거래 1건 | PK `deal_id`; FK `complex_key` | 거래 분석·학습 타깃 |
| `stg.legal_to_admin_dong_map` | 법정동×행정동 교차 1쌍 | 복합 PK | 인구·상권 면적가중 |
| `stg.living_pop_dong` | 행정동 1개 스냅샷 | PK `admin_dong_code_8` | 생활권 맥락 |
| `stg.commercial_dong` | 행정동 1개 스냅샷 | PK `admin_dong_code_8` | 상권 맥락 |
| `stg.subway_stations` | 고유 역 1개 | PK `station_name` | 거리·역세권 피처 |
| `mart.fact_sales_enriched` | 거래 1건 | `deal_id` 기반 | 모델 학습·검증 |
| `mart.dim_complex_profile` | 단지/필지 1개 | `complex_key` | 검색·비교·API |
| `mart.dim_dong_context` | 법정동 1개 | `legal_dong_code_10` Grain | 지역 맥락 |
| `mart.mart_region_summary` | 자치구×법정동×주택유형 | 복합 Grain | 지역 집계 |
| `mart.mart_h3_res8_grid` | H3 Res 8 셀 1개 | `h3_res8` Grain | 지도 레이어 |
| `mart.complex_risk_summary` | 단지/필지 1개 | PK `complex_key` | 위험 등급·예측구간 |
| `mart.model_benchmark` | 모델 1개 | PK `model` | 모델 비교 |

---

## 5. Spatial Data Modeling

### 5.1 공간 단위가 하나가 아닌 이유

서로 다른 현상을 같은 공간 단위로 강제 집계하면 경계 효과와 MAUP가 발생한다. UrbanLens는 분석 목적에 따라 공간 단위를 분리한다.

| 분석 대상 | 채택 공간 단위 | 이유 |
|---|---|---|
| 단지 위치·침수 중첩·주변 시설 거리 | `EPSG:5179` 기반 Buffer | 미터 단위 거리·면적 계산 |
| 지도 격자·Spatial CV | H3 Res 8 | 균일한 육각 격자와 공간 블록 |
| 생활인구·상권 | 행정동 및 면적가중 교차표 | 원천 데이터 Grain 보존 |
| 거래·공시지가 | PNU·법정동 | 원천 식별자 및 행정 기준 유지 |

### 5.2 좌표 정밀도 정책

- `BUILDING_EXACT`: 공식 좌표 또는 경계 검증을 통과한 건물·단지 좌표. Buffer/H3/침수 폴리곤 Overlay 등 미시 공간 분석에 사용.
- `PARCEL_DONG`: 정밀 좌표가 확보되지 않은 단지/필지. 동 중심점을 실제 건물 좌표처럼 사용하지 않는다. PNU·법정동 수준의 분석으로 제한한다.

이 구분은 공간 피처의 신뢰 범위를 명시하고, 좌표가 없는 관측치에 허위 정밀도를 부여하지 않기 위한 설계다.

---

## 6. Analytics & Model Development

### 6.1 분석 파이프라인

```mermaid
flowchart LR
    A["Cleaned Data Mart"] --> B["EDA & DQ Diagnostics"]
    B --> C["Spatial Unit / MAUP Experiments"]
    C --> D["HC3 Hedonic OLS"]
    D --> E["Naive Baseline"]
    E --> F["Ridge / LightGBM / XGBoost"]
    F --> G["Quantile Regression"]
    G --> H["Split Conformal Calibration"]
    H --> I["Risk Tier & Error Monotonicity"]
    I --> J["Temporal + Spatial Validation"]
    J --> K["API / Dashboard / Agent"]
```

### 6.2 Model ladder (2026 temporal holdout)

| Model | Log R² | 전체 MdAPE | 아파트 MdAPE | 연립·다세대 MdAPE |
|---|---:|---:|---:|---:|
| Naive Baseline | 0.5698 | 26.10% | 24.58% | 28.90% |
| Hedonic Ridge | 0.7523 | 16.80% | 15.02% | 20.93% |
| LightGBM | 0.8111 | 12.90% | 11.01% | 17.68% |
| XGBoost | 0.8111 | 12.63% | 10.69% | 17.63% |
| **LGBM Median + CQR (채택)** | **0.8092** | **12.63%** | **10.68%** | **17.66%** |

모델 선택은 단일 점수 최적화가 아니라 예측 오차, 하위 그룹 성능, 잔차 공간자기상관, 예측구간 보정 및 재현성을 함께 고려한다.

### 6.3 Validation strategy

| 검증 | 무엇을 확인하는가 | README에 기록된 관찰 |
|---|---|---|
| Random K-Fold | 무작위 분할의 낙관 편향 | MdAPE 4.48% |
| Legal-Dong Spatial Block CV | 공간적으로 분리된 지역 일반화 | MdAPE 11.29% |
| H3 Res 8 Spatial Block CV | 격자 기반 공간 일반화 | MdAPE 7.61% |
| 2026 Temporal Holdout | 미래 시점 일반화 | MdAPE 12.63% |
| CQR 80% interval | 예측구간 커버리지 보정 | 전체 72.41%; 주택유형별 편차 존재 |
| Risk Tier monotonicity | 위험등급과 실제 오차의 관계 | LOW 10.93% < MEDIUM 14.74% < HIGH 17.74% |

**해석 시 주의:** CQR의 전체 커버리지가 명목 80%에 도달하지 않았고 아파트 하위집단의 커버리지도 낮다. 따라서 '80% 예측구간이 모든 주택유형에서 충분히 보정되었다'고 주장하지 않는다. 이 결과는 모델 모니터링과 하위집단별 재보정의 필요성을 보여준다.

---

## 7. Data Quality & Reproducibility

### 7.1 핵심 품질 이슈와 처리

| 문제 | 관측된 위험 | 처리 원칙 |
|---|---|---|
| 취소 거래 | 취소 계약이 정상 거래로 집계 | 취소일 존재 거래 제외 |
| 중복 | 동일 계약 중복 집계 | 거래 식별 기준 중복 제거 |
| PNU 코드 손상 | 숫자형 자동 변환으로 선행 0·자리수 훼손 | 문자열 기반 19자리 정규화 |
| 인코딩 혼재 | CP949와 UTF-8-SIG 혼재 | 파일별 인코딩 감지·명시 |
| CRS 혼재 | 4326·5181·침수 SHP 좌표계 혼재 | 공간 연산 EPSG:5179 표준화 |
| 법정동·행정동 불일치 | 인구·상권을 거래 단위에 잘못 결합 | 면적가중 교차표 |
| 미래 정보 누수 | 과거 거래가 미래 공시지가를 참조 | Point-in-Time Join |
| 좌표 정밀도 오류 | 동 중심점을 건물 좌표로 오인 | `BUILDING_EXACT` / `PARCEL_DONG` 분리 |

### 7.2 재현 실행

```bash
# Install
pip install -r requirements.txt

# Build local DuckDB Data Mart
python -m src.ingestion.build_mart

# Run automated tests
pytest -v tests/

# Start API and Web Product
uvicorn api.main:app --host 127.0.0.1 --port 8000

# Optional: Docker deployment path
docker compose -f docker/docker-compose.yml up --build
```

### 7.3 Evidence files

| Evidence | Repository path |
|---|---|
| 문제 정의 및 가설 | `docs/problem_definition.md` |
| 데이터 카탈로그 | `docs/data_catalog.md` |
| 데이터 품질 감사 | `docs/data_quality.md` |
| 시스템 아키텍처 | `docs/architecture.md` |
| DBMS 선택 근거 | `docs/decisions/003_database.md` |
| SQL Staging DDL | `sql/01_staging_schema.sql` |
| SQL Mart 모델 | `sql/03_mart_models.sql` |
| Risk/Model Mart | `sql/04_mart_valuation_risk_seed.sql` |
| PostGIS 공간 확장 | `sql/05_postgis_extensions.sql` |
| 자동화 테스트 | `tests/` |

---

## 8. Product & Serving Architecture

```mermaid
flowchart TB
    DB[("DuckDB Data Mart + Verified JSON Artifacts")]
    S["UrbanLensService<br/>Single Source of Truth"]
    API["FastAPI REST API"]
    UI["Web Product<br/>Leaflet · Chart.js"]
    AG["Grounded Agent"]
    MCP["JSON-RPC 2.0 MCP Server"]
    DB --> S --> API
    API --> UI
    S --> AG
    AG --> MCP
```

제품 사용 흐름은 **Search → Explore → Compare → Explain**이다.

- Search: 키워드·자치구·주택유형·Risk Tier·좌표 정밀도 조건으로 검색.
- Explore: 지도에서 단지, H3, 법정동, 행정동, 침수 레이어 탐색.
- Compare: 최대 6개 단지의 가격·불확실성·전세·입지·침수 요인을 비교.
- Explain: 모델 추정치, 예측구간, Risk Tier 근거와 검증 자료 확인.
- Agent: 사전 정의된 7개 검증 Tool의 실제 결과를 근거로 답변. 지원하지 않는 지역은 근거 부족으로 표시한다.

---

## 9. Limitations & Next Iterations

1. **좌표 정밀도:** 연립·다세대의 정밀 좌표 확보율이 낮아 미시 공간 분석을 모든 관측치에 일반화할 수 없다.
2. **예측구간 보정:** 전체 및 아파트 커버리지가 명목 80%보다 낮다. 주택유형·지역·시점별 Rolling Calibration이 필요하다.
3. **시장 변화:** 2026년 상승장 등 Distribution Shift에 대응하는 데이터 갱신 및 재학습 체계가 추가로 필요하다.
4. **DB 운영:** 현재 재현 가능한 실행 중심은 DuckDB다. 동시 사용자·권한·트랜잭션·운영 모니터링이 필요한 환경에서는 PostgreSQL/PostGIS 운영 배포 검증이 필요하다.
5. **자동화 범위:** 주기적 데이터 취득, 완전 자동 재학습·모델 승격, 상시 프로덕션 호스팅은 README 기준 미구현 영역으로 구분한다.

### 우선순위 로드맵

| 우선순위 | 과제 | 완료 증거 |
|---|---|---|
| P0 | ERD와 DDL의 테이블·키·관계 완전성 점검 | DDL 기반 자동 ERD 및 FK 검증 |
| P0 | 예측구간 하위집단 재보정 | 주택유형별 coverage / width 보고서 |
| P1 | PostgreSQL/PostGIS 실배포 검증 | 마이그레이션·공간 쿼리 통합 테스트 |
| P1 | 모델 모니터링 자동화 | 데이터 신선도·성능 저하 경보 |
| P2 | 신규 지역 확장 검증 | 지역 외부 홀드아웃 및 데이터 커버리지 리포트 |

---

## 10. Project Positioning

UrbanLens는 단순 주택가격 예측 모델이 아니다. **서로 다른 공간·시간 단위의 데이터를 정합하고, 관계형 데이터 마트와 공간 분석을 통해 가격의 설명 근거와 불확실성을 함께 제공하는 의사결정 지원 시스템**이다.

이 프로젝트에서 보여주는 데이터 사이언스 업무 흐름은 다음과 같다.

- **What:** 거래 희소성과 공간 데이터 파편화로 인해 발생하는 주거 가치 판단의 불확실성 문제를 정의했다.
- **How:** 원천 데이터 품질 감사, Grain·Key 기반 DB 모델링, 공간 단위 실험, 통계·머신러닝 모델 비교와 시공간 검증을 수행했다.
- **Why:** 점추정 가격만 제시하는 대신 예측 불확실성과 리스크 근거를 함께 제공해, 사용자가 추가 확인 또는 비교 대상을 합리적으로 결정하도록 돕는다.

> **Evidence policy:** 이 문서는 저장소의 README, SQL, 데이터 카탈로그, 품질 감사 및 아키텍처 문서를 바탕으로 재구성했다. 기록된 실험 결과는 독립적으로 재실행해 확인한 결과와 구분하며, 향후 설계·로드맵은 현재 구현 완료 사실처럼 표현하지 않는다.
