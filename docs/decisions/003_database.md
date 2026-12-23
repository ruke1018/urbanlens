# Decision 003 — Analytical Database & Spatial Data Mart Architecture (`PHASE 5`)

- **Date**: 2026-12-23
- **Status**: Approved (Blanket PO Authorization, 2026-12-23)
- **Related Document**: `sql/01_staging_schema.sql`, `sql/03_mart_models.sql`, `src/ingestion/build_mart.py`

## Problem
로컬 PC(Docker/PostgreSQL 미설치 Windows 환경)와 CI/CD, 그리고 실제 프로덕션/포트폴리오 시연 환경 모두에서 **100% 재현 가능하게 실행되는 SQL 기반 Medallion Data Mart (`stg` → `mart`)**를 구축해야 한다. 동시에 BigValue 실무 스택(`PostgreSQL + PostGIS` + `dbt`형 레이어드 SQL)과의 호환성도 증명해야 한다.

## Options
1. **Option 1 — PostgreSQL + PostGIS 단독**: 실무 표준이나 로컬 Windows 환경에 Postgres/Docker가 없을 때 즉시 실행·테스트 불가.
2. **Option 2 — Pandas CSV 메모리 처리 단독**: 구현은 빠르나 SQL Data Modeling, Window Function, Grain/PK 무결성 증명이 불가능.
3. **Option 3 (채택) — Dual-Compatible SQL Architecture (DuckDB 실행 엔진 + PostgreSQL/PostGIS 표준 SQL DDL & Docker Compose)**:
   - 모든 변환 로직(`stg` → `mart`)을 표준 ANSI SQL(`sql/03_mart_models.sql`)로 작성해 **DuckDB (`data/processed/urbanlens.duckdb`)에서 로컬·CI·API가 100% 실제 실행·검증**되도록 한다.
   - 동시에 `docker/docker-compose.yml`에 **PostgreSQL 16 + PostGIS 3.4** 서비스와 호환 DDL(`sql/01_staging_schema.sql`, `sql/03_mart_models.sql`)을 제공해 서버 배포 시 즉시 전환 가능하게 설계한다.

## Evidence
- PHASE 3에서 `sql/01_staging_schema.sql`과 `sql/02_staging_seed_data.sql`이 DuckDB 2.0.1에서 무수정(FK 구문만 제외) 실행·검증(`pytest` 통과)됨을 확인.
- 파일럿 정제 매매 51,189건 + 마스터 9,707개 + 전세 요약 12,834행 규모에서 DuckDB 인프로세스 실행 시간 < 1초, 파일 크기 수 MB 수준으로 초고속 재현 가능.

## Decision
**Option 3 (DuckDB 로컬/CI 실행 + PostgreSQL/PostGIS 호환 SQL Medallion Mart)**를 채택한다.

## Why
- Principle 10("다른 환경에서 즉시 실행 가능·검증 가능·재현 가능해야 완료")을 지키면서도, BigValue DE/DS 직무에서 요구하는 **레이어드 SQL 모델링(`stg` → `mart`), Window Function 기반 시점-정합(Point-in-Time) 피처, Grain/PK 검증**을 100% 실제 SQL로 증명할 수 있기 때문이다.

## Trade-off
- DuckDB 내 PostGIS 전용 `GIST` 인덱스 구문은 별도 PostGIS 배포 스크립트(`sql/05_postgis_extensions.sql`)로 분리해야 한다.

## Risk
- DuckDB와 PostgreSQL 간 날짜 간격(`INTERVAL`) 또는 백분위수 함수(`QUANTILE_CONT` vs `PERCENTILE_CONT`) 문법 차이 → 표준 SQL 문법 위주로 작성하고 차이를 SQL 주석으로 명시한다.

## Revisit Condition
- 데이터가 전국 단위(수천만 건) 또는 다중 동시 쓰기(OLTP)로 확장될 경우 DuckDB 대신 PostgreSQL + PostGIS 또는 Snowflake/BigQuery로 실행 백엔드를 교체한다.
