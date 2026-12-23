# Learning Evidence (`learning/`)

이 폴더는 단순 튜토리얼 복사가 아니라, **UrbanLens 프로젝트 수행 중 실제로 부딪힌 데이터·공간·통계·엔지니어링 문제를 해결하며 얻은 학습 증거**를 기록합니다.

## 디렉터리 구조 (실제 문제 발생 시 해당 폴더에 누적)
- `sql/` — PostgreSQL 쿼리 설계, Grain/PK 정합, Point-in-Time 윈도우 함수
- `python/` — 데이터 수집, 주소 정규화, 파이프라인 테스트
- `gis/` — CRS 변환, 법정동↔행정동 불일치, Buffer, H3, MAUP 실험
- `postgis/` — 공간 인덱스(`GIST`), `ST_Intersects`/`ST_DWithin` 성능 튜닝
- `statistics/` — Hedonic 모형, `Moran's I`, 공간 회귀, 불확실성 보정
- `machine_learning/` — Baseline 대비 개선 근거, Quantile/Conformal Prediction, Temporal/Spatial CV
- `api/` — FastAPI 계약 설계, 응답 검증
- `agent/` — Grounded Tool-calling, MCP 패턴, 환각 방지 검증

## 문서 작성 표준 템플릿

```markdown
# [주제 제목]

## Question
프로젝트에서 부딪힌 구체적 질문은 무엇이었는가?

## Concept
핵심 개념과 원리는 무엇인가?

## Why it matters
이 개념이 UrbanLens의 데이터/분석/의사결정에 왜 중요한가?

## Experiment
실제 데이터·코드·SQL로 어떤 실험을 수행했는가?

## Result
실험 결과(수치, 쿼리 실행 계획, 비교표 등)는 무엇이었는가?

## What I learned
이 과정을 통해 무엇을 명확히 이해했는가?

## How it affected the project
이 학습이 실제 설계·코드·Decision Log에 어떻게 반영되었는가?
```
