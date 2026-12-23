# Decision 000 — Project Selection (GATE 1)

- **Date**: 2026-12-23
- **Status**: Approved by Product Owner (GATE 1)
- **Related Document**: `docs/00_project_discovery.md`, `docs/problem_definition.md`

## Problem
BigValue 데이터 직무(DS/DE) 지원 포트폴리오로서, 기존 경력(10년 산업 현장 리스크 관리 + 통계학 석사 + ML 모델링)에서 아직 증명되지 않은 역량(GIS/Spatial Analysis, SQL/PostGIS Data Mart, Data Quality, 다중 이질 데이터 통합, API/Web Data Product, Grounded AI Agent, 재현 가능한 운영)을 하나의 End-to-End 문제로 증명할 프로젝트 주제를 선정해야 한다.

## Options
1. **Option 1 — Candidate A: `UrbanLens (Modified)`**: 아파트 + 연립·다세대(빌라) 대상 주거 가치 요인 설명 및 시세 불확실성·리스크 진단 공간 데이터 프로덕트 (서울 4~5개 이질적 자치구 파일럿).
2. **Option 2 — Candidate B: `BizPulse`**: 서울시 상권 추정매출·생활인구·점포 데이터 통합 기반 상권 매출 요인 분해 및 폐업/매출 하락 리스크 진단 플랫폼.
3. **Option 3 — Candidate C: `UrbanSafe-Val`**: 서울시 노후건축물·침수흔적도·취약인구 기반 도시 안전 우선순위화 및 물리 리스크의 주거 가격 반영 분석.

## Evidence
- BigValue 사업·기술·채용 조사 결과, 핵심 축은 **① 비아파트 포함 AVM('깜깜이 시장' 가치 투명화), ② 상권/입지, ③ PostgreSQL/PostGIS + dbt 메달리온 기반 공간 데이터 플랫폼 및 MCP/API**이다.
- BigValue 공개 원격 MCP(`datamarket-mcp.bigvalue.ai/mcp`)는 주거용 엔티티(`legaldong_code`, `PNU`, `complex_key`, `realdeal_history`) 중심으로 제공되며, 무료 요금제는 월 ~1,000단위 한도로 인해 학습/마트 원천이 아닌 스키마 레퍼런스 및 소량 검증 용도로 적합하다.
- 무료 공공데이터 사전 검증 결과:
  - Candidate B는 핵심 수익성 변수인 **상가 임대료 원천 데이터 부재** 및 분기 상권 집계 단위의 해상도 제약이 존재.
  - Candidate C는 **실제 건축물 안전결함/피해 Ground Truth 레이블 부재**로 인해 ML 정당성과 Temporal Validation이 취약.
  - Candidate A는 매매·전월세·건축물대장·공시가격·생활인구·상권·지하철·침수흔적도 모두 무료 확보 가능하며, 주소/키 불일치·법정동/행정동 불일치 문제는 DE/GIS 역량으로 해결·증명 가능.

## Decision
- **Candidate A — `UrbanLens (Modified)` 채택** (초기 가설 `UrbanLens`는 원안 `KEEP`이 아닌 **`MODIFY`** 판정).
- **주택 유형**: 아파트 + 연립·다세대(빌라) 비교 구조.
- **초기 스코프**: 서울시 이질적 4~5개 자치구 파일럿 (구체 자치구는 PHASE 2 실측 후 GATE 2 확정).
- **데이터 전략**: 100% 무료 공공데이터로 자체 Data Mart 독립 구축 + 검증 단계에서 BigValue 무료 MCP 샘플 교차검증 병행 옵션 유지.
- **GitHub 연동**: `https://github.com/ruke1018/urbanlens` (Public).

## Why
1. 외부에서 해결 불가능한 구조적 데이터 결측(임대료/안전결함 레이블)이 없는 유일한 후보이다.
2. BigValue의 본업(AVM·깜깜이 시장·MCP 패턴)과 지원자의 10년 강점(고위험군 도출·리스크 계층화)을 **Valuation Confidence & Risk Tier**로 결합해 흔한 아파트 가격 예측 앱과 차별화할 수 있다.
3. Candidate C의 강점(노후건축물·침수흔적도)을 공간 리스크 피처로 자연스럽게 흡수할 수 있다.

## Trade-off
- Candidate C 대비 "산업 안전 직접 연계"의 직관적 독창성은 다소 낮아지지만, BigValue 핵심 사업 정합성·행 단위 검증 엄밀성·상시 사용 가능한 Data Product 완성도에서 큰 이점을 얻는다.
- 서울 전체(25개 구) 대신 4~5개 자치구로 초기 범위를 축소하는 대신, 데이터 품질·MAUP 실험·시공간 검증·제품/Agent 완성도를 4~8주 내에 끌어올린다.

## Risk
- **실거래가 ↔ 건축물대장 ↔ 공시가격 키 불일치 및 지오코딩 매칭 실패**: 특히 연립·다세대에서 주소 표기 불일치율이 높을 수 있다.
- **스코프 팽창**: 매매·전월세·다중 공간 레이어를 무리하게 확장하면 후반부(API/Web/Agent/QA) 품질이 저하될 수 있다.
- **차별성 희석**: 구현 과정에서 단순 시세 조회 UI로 흐르면 기존 앱의 열화판이 될 위험이 있다.

## Revisit Condition
PHASE 2(Data Discovery)에서 아래 조건 중 하나라도 발생하면 GATE 2에서 스코프 또는 주제를 재검토한다.
1. 파일럿 자치구 기준 연립·다세대 실거래가의 지오코딩 유효율 또는 건축물대장 핵심 속성 매칭률이 60% 미만으로 떨어져 분석 신뢰도를 담보할 수 없는 경우.
2. 공공 Open API 정책 변경·장애로 필수 원천 데이터(매매/전월세 실거래가 또는 건축물대장)의 재현 가능한 확보가 불가능한 경우.
