# 01. 데이터 프로덕트 API 계약 설계와 RFC 8259 NaN 직렬화 안전성

> **Category**: `learning/api/`  
> **Phase**: PHASE 10 (FastAPI Backend)

## Question
Pandas/DuckDB 기반 분석 결과를 REST API와 웹 지도 프론트엔드에 서빙할 때 어떤 실무 장애가 발생하기 쉬우며, 어떻게 계약(Contract)을 테스트해야 하는가?

## Concept
1. **NaN / Inf JSON 직렬화 함정**: Python의 기본 `json` 모듈은 `float('nan')`을 비표준 `NaN` 토큰으로 출력하지만, 브라우저의 `JSON.parse()`와 엄격한 FastAPI JSON 인코더는 이를 에러로 거부한다. 서비스 계층에서 재귀적으로 `NaN/Inf → null(None)` 변환(`_clean_json`)을 강제해야 한다.
2. **Single Source of Truth**: Web UI, REST API, Grounded Agent, MCP Server가 각자 CSV를 읽거나 계산식을 중복 구현하면 숫자가 어긋난다. 모든 인터페이스는 단일 `UrbanLensService`(DuckDB Mart 기반)만 호출해야 한다.
3. **Contract Testing (`FastAPI TestClient`)**: 엔드포인트별 200/404 상태코드뿐 아니라 `pred_p10 <= pred_p50 <= pred_p90` 불변식, GeoJSON `FeatureCollection` 구조, `risk_reasons` 비공백을 자동 테스트로 고정한다.

## Why it matters
특히 UrbanLens는 `PARCEL_DONG` 계층(연립·다세대)에 `lon`, `lat`, `dist_subway_m`, `apt_households` 등 의도된 결측(`NaN`)이 다수 존재하므로, NaN-safe 직렬화가 없으면 비아파트 상세 조회 API가 런타임에서 즉시 500 에러를 낸다.

## Experiment
`api/service.py`에 `_clean_json()`과 Read-Only DuckDB 연결 계층을 구현하고, `tests/test_api.py` 및 실제 Uvicorn 라이브 서버 프로브로 아파트·연립다세대·5종 GeoJSON·비교·Agent 엔드포인트를 전수 검증했다.

## Result
- `tests/test_api.py` 전 항목 통과 및 라이브 HTTP 프로브(`/health`, `/`, `/api/v1/agent/ask`) 200 OK 확인.

## What I learned
- 데이터 사이언스 모델을 API로 넘길 때 가장 흔한 버그는 모델 로직이 아니라 **결측치(`NaN`)·타입(`numpy.int64`) 직렬화와 스키마 불일치**다.

## How it affected the project
- `api/service.py`를 API·Web·Agent·MCP의 유일한 데이터 접근 계층으로 일원화했다.
