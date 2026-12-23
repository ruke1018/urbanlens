# 01. PostGIS GIST 공간 인덱스·`ST_DWithin`과 DuckDB 이원화 설계

> **Category**: `learning/postgis/`  
> **Phase**: PHASE 5 & 15 (Data Mart & Deployment)

## Question
공간 조인(반경 500m 지하철역 탐색, 자치구 경계 `ST_Within` 검증)을 대용량 RDBMS(PostGIS)에서 실행할 때 성능 병목은 어디서 발생하며, 로컬 재현성(DuckDB)과 프로덕션 PostGIS 호환성을 어떻게 동시에 만족시킬 수 있는가?

## Concept
1. **GIST (Generalized Search Tree) R-Tree 인덱스**: `ST_DWithin(a.geom_5179, b.geom_5179, 500.0)`는 바운딩 박스(MBR) 기반 GIST 인덱스를 타기 때문에 $O(N \log M)$으로 동작한다. 반면 `ST_Distance(a.geom, b.geom) <= 500`은 인덱스를 타지 못해 Full Cross Join($O(N \times M)$)이 발생한다.
2. **투영좌표계(`EPSG:5179`) Geometry 컬럼 저장**: 쿼리 시점마다 `ST_Transform`을 호출하면 인덱스가 무력화되므로, `geom_5179` 컬럼을 미리 저장하고 그 위에 `USING GIST (geom_5179)` 인덱스를 생성해야 한다.
3. **Dual-Compatible SQL Architecture**: 로컬/CI에서는 DuckDB로 `sql/03_mart_models.sql`을 1.5초 만에 콜드스타트 빌드해 검증하고, Docker 배포(`docker-compose --profile postgis up`) 시 `sql/05_postgis_extensions.sql`로 네이티브 PostGIS `GIST` 뷰까지 자동 초기화한다.

## Why it matters
BigValue DE/DS 실무 환경은 `PostgreSQL + PostGIS` 기반 대용량 공간 처리를 사용한다. 단순 `geopandas` 스크립트에 머무르지 않고 PostGIS의 `ST_DWithin` + `GIST` 인덱스 설계 원리까지 코드로 구현·검증해야 실무 전환 역량이 증명된다.

## Experiment
`sql/01_staging_schema.sql`, `sql/03_mart_models.sql`, `sql/05_postgis_extensions.sql`을 분리 설계하고, `docker/docker-compose.yml`의 `postgis` 프로필에 초기화 스크립트로 연결했으며, 로컬·CI에서는 `urbanlens.duckdb`를 삭제한 상태에서도 `build_mart.py` + `pytest`가 100% 통과하는 콜드스타트 테스트를 검증했다.

## Result
- `ST_DWithin` + `geom_5179` GIST 인덱스 설계 완비 (`sql/05_postgis_extensions.sql`).
- 로컬·CI 환경에서 외부 DB 서버 없이도 `build_mart.py`가 < 2초 내 전체 SQL Medallion Mart를 재구축하고 전 테스트 통과.

## What I learned
- PostGIS 성능의 80%는 `ST_Distance <= r` 대신 **`ST_DWithin(geom, geom, r)` + 사전 투영된 `geom_5179` GIST 인덱스**를 쓰는 기본 규칙에서 결정된다.

## How it affected the project
- `docker/docker-compose.yml`과 `.github/workflows/ci.yml`에 반영하여, 로컬 즉시 실행(DuckDB)과 프로덕션 PostGIS 확장을 모두 하나의 저장소에서 지원한다.
