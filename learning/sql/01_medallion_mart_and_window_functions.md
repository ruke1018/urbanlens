# 01. Medallion Data Mart 설계와 Point-in-Time SQL Window Function

> **Category**: `learning/sql/`  
> **Phase**: PHASE 5 (Data Engineering / Spatial Data Mart)

## Question
실거래가(일 단위), 전월세(연도별), 공시지가(연 1회), 생활인구(행정동), 공간 피처(단지 포인트·H3)가 서로 다른 Grain과 주기로 존재할 때, 데이터 중복 팽창(Fan-out Join)과 미래 시점 누수(Temporal Leakage) 없이 SQL Data Mart를 어떻게 설계해야 하는가?

## Concept
1. **Medallion Architecture (`raw` → `stg` → `mart`)**: 원천 보존(`raw`), 정제·타입/CRS 표준화(`stg`), 비즈니스 분석·서빙용 비정규화/집계(`mart`)를 계층 분리한다.
2. **Grain Integrity**: 조인 전 모든 테이블의 PK(Grain)를 명시하고, N:1 또는 1:1이 아닌 조인은 반드시 사전 집계(`CTE`) 후 결합해 Fan-out을 방지한다.
3. **Point-in-Time Window Function**: `RANGE BETWEEN INTERVAL 365 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING`을 사용하면 현재 거래일과 미래 거래를 엄격히 배제한 채 각 거래 시점의 직전 12개월 거래 빈도(`pit_complex_tx_12m`)와 지역 시세(`pit_dong_avg_unit_price_12m`)를 SQL 단일 패스로 계산할 수 있다.

## Why it matters
만약 전체 기간 평균 거래량이나 전체 기간 동 중위가를 거래 테이블에 조인하면, 2024년 거래 예측에 2026년 거래 정보가 흘러들어가는 심각한 **Temporal Leakage**가 발생한다. 또한 법정동↔행정동 N:M 교차표를 그대로 조인하면 51,189건 거래가 10만 건 이상으로 부풀려진다.

## Experiment
`sql/03_mart_models.sql`에서 ① `mart.dim_dong_context`로 행정동 지표(생활인구·상권)를 법정동 1행 Grain으로 면적가중 사전 집계하고, ② `mart.fact_sales_enriched`에서 `RANGE BETWEEN INTERVAL 365 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING` 윈도우 함수로 시점-정합 거래 밀도와 지역 시세를 산출한 뒤, `tests/test_data_mart.py`로 행 수·PK 유일성·시점 불변식을 자동 검증했다.

## Result
- `mart.fact_sales_enriched`: `COUNT(*) == COUNT(DISTINCT deal_id) == 51,189` (Fan-out 0건)
- `mart.dim_complex_profile`: `COUNT(*) == COUNT(DISTINCT complex_key) == 9,707`
- `mart.dim_dong_context`: 59개 법정동 1:1 Grain, `mart.mart_h3_res8_grid`: 143개 H3 셀 1:1 Grain
- 시점-정합 불변식 위반(미래 전세 참조 등) **0건** (`pytest` 전 항목 통과).

## What I learned
- SQL Window Function의 `RANGE BETWEEN ... PRECEDING AND INTERVAL 1 DAY PRECEDING`은 Python 루프보다 수십 배 빠르면서도 **동일 날짜·미래 날짜 누수를 문법 수준에서 원천 차단**한다.
- 매 조인 직후 `COUNT(*) == COUNT(DISTINCT pk)` 테스트를 강제하면 N:M 공간 교차로 인한 Silent Fan-out을 즉시 잡아낼 수 있다.

## How it affected the project
- PHASE 6(EDA/통계), PHASE 7–8(피처/모델링), PHASE 10–12(API/Web/Agent)가 모두 단일 진실 원천(`urbanlens.duckdb`의 `mart.*`)을 조회하도록 아키텍처를 일원화했다.
