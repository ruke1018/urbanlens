# PHASE 1 — Problem Definition (`UrbanLens`)

> **Role**: Product Manager · Senior Data Scientist · Spatial Data Scientist · QA Reviewer  
> **Objective**: GATE 1에서 승인된 `UrbanLens (Modified)`의 비즈니스 문제, 타깃 사용자·의사결정, 핵심 분석 질문, 검증 가능한 가설, 스코프 경계, 다면적 성공 기준을 명확히 정의한다.  
> **Inputs**: `docs/00_project_discovery.md`, `docs/decisions/000_project_selection.md`, Master Agent Prompt (Principles 1–10)  
> **Constraints**: 코드 미작성, 데이터 존재·품질 사전 가정 금지(실제 스키마·결측률은 PHASE 2에서 실측), 모델 알고리즘 선확정 금지  
> **Stop Condition**: `docs/problem_definition.md` 및 Phase 1 거버넌스 문서 작성 완료 후 STOP (PHASE 2 진입 전 검토 가능)

---

## 1. Business Problem Statement

대한민국 주거 부동산 시장—특히 대단지 아파트와 혼재된 **연립·다세대(빌라) 및 소규모 주거단지**—은 거래가 드물고 건물·입지 정보가 여러 기관에 파편화되어 있어, 시장 참여자가 적정 가격과 리스크를 판단하기 어려운 **‘정보 비대칭(깜깜이) 시장’**이다.

기존 주거 시세 조회 서비스는 대부분 **단일 점추정 가격(Point Estimate)** 또는 **최근 거래 1건의 가격**만을 제시한다. 그러나 실제 의사결정 현장에서는 다음 3가지 치명적 한계가 발생한다.

1. **설명력 부재 (Black-box Price)**: 같은 생활권(동·역세권) 안에서도 단지 간 가격 차이가 왜 발생하는지(건물 물리 속성 vs 교통·상권·생활인구 vs 노후·침수 등 공간 리스크)를 구조적으로 분해해 주지 못한다.
2. **불확실성 은폐 (Hidden Valuation Uncertainty)**: 연 50건 거래되는 대단지 아파트의 추정가와 2년간 1건 거래된 소규모 빌라의 추정가를 동일한 신뢰도로 표시한다. 거래 희소성, 공시가격·인근 유사단지 대비 가격 괴리, 높은 전세가율 등 **시세 신뢰도 저하 및 거래 리스크**가 계층화되어 있지 않다.
3. **공간 단위 의존성 무시 (Unexamined Spatial Unit / MAUP)**: 실거래가는 **법정동**, 생활인구는 **행정동**, 상권/지하철/침수 이력은 **폴리곤·포인트** 단위로 서로 다르게 집계된다. 어떤 공간 단위(법정동 vs 행정동 vs 도보 Buffer vs H3 Grid)를 쓰느냐에 따라 "입지가 좋다/위험하다"는 결론이 달라질 수 있으나, 이를 검증·공개하지 않는다.

**UrbanLens의 핵심 목표**는 단순히 RMSE가 낮은 가격 예측 모델을 만드는 것이 아니다.  
서로 다른 주거·건축물·공간 데이터를 정합적으로 통합하여:
- **(1) 지역 및 주거단지의 가격 차이를 물리·입지·공간 리스크 요인으로 투명하게 설명**하고,
- **(2) 거래 희소성·가격 괴리·전세가율·공간 취약성을 결합해 '시세 신뢰도 및 리스크 등급(Valuation Confidence & Risk Tier)'을 계층화**하며,
- **(3) 사용자가 지도 위에서 반복적으로 탐색(Search)·비교(Compare)·검증(Explain)할 수 있는 공간 데이터 프로덕트**를 구축하는 것이다.

---

## 2. Why This Problem Matters (BigValue × 지원자 맥락)

| 관점 | 중요성 및 연결 근거 |
| :--- | :--- |
| **BigValue 사업 관점** | BigValue는 비아파트('깜깜이 시장') AVM에서 출발해 공간·인구·상업 데이터를 통합하는 데이터 플랫폼(`Free Flow`, Data Marketplace, MCP)으로 확장해 왔다. "단일 가격"을 넘어 **파편화된 공간 데이터를 결합해 판단의 기준(신뢰도·비교 근거)을 만드는 것**이 BigValue의 본질이다. |
| **지원자 도메인 강점** | 지원자는 10년간 산업 현장에서 고위험군 도출, Risk Segmentation, 검사 우선순위 설계, 데이터 기반 의사결정 기준 수립을 수행해 왔다. 이 역량을 주거·공간 시장의 **시세 불확실성·전세/가격 괴리 고위험군 식별 및 등급화(Risk Tier)**로 확장함으로써, 일반 캐글형 부동산 가격 예측 프로젝트와 명확히 차별화한다. |
| **기술·학습 관점** | 실거래가(법정동·지번) ↔ 건축물대장(PNU·건물PK) ↔ 공시가격 ↔ 생활인구(행정동) ↔ 상권/지하철/침수(좌표·폴리곤)의 통합은 **SQL/PostGIS 모델링, 주소 정규화, MAUP 실험, 시공간 검증(Temporal/Spatial Validation)**을 가장 현실적으로 증명할 수 있는 문제다. |

---

## 3. Target Users & Concrete Decisions

UrbanLens는 추상적인 "모든 사람"을 대상으로 하지 않는다. 아래 3개 핵심 페르소나의 **구체적인 비교·검증 의사결정**을 지원한다.

| 페르소나 | 핵심 의사결정 상황 | 현재의 Pain Point | UrbanLens가 제공하는 결정 근거 |
| :--- | :--- | :--- | :--- |
| **1. 주택 실수요자 · 임차인** (Primary) | 예산 내에서 아파트 vs 신축/구축 연립·다세대 후보 2~3곳을 비교해 매수 또는 전세 계약 여부를 결정 | 최근 실거래 1건만 보고 적정가인지 판단 불가. 빌라 전세 계약 시 깡통전세·시세 공백·침수 이력 리스크를 한눈에 확인하기 어려움 | 후보 단지 나란히 비교(면적당 단가, 건물 물리 특성, 교통·생활권·침수/노후 지표), 유사 단지 시세 분포, **시세 신뢰도 & 리스크 등급(Tier) + 근거 항목** |
| **2. 부동산 중개 · 자문 실무자** (Secondary) | 고객에게 특정 매물의 호가가 인근 유사 단지 대비 합리적인지 객관적 데이터로 브리핑 | 동 단위 평균 시세와 개별 단지 특성 간 괴리가 커서 설득력 있는 비교 리포트를 만들기 어려움 | 유사 단지 자동 매칭, 입지/건물 요인별 가격 분해 설명, 공간 단위(동/반경/H3)별 주변 시세 맥락, 근거 기반 AI Agent 요약 |
| **3. 금융 · 담보 리스크 심사자** (Secondary / BigValue B2B) | 비아파트·소규모 주택의 담보 가치 산정 시 자동 추정가를 그대로 쓸지, 현장 실사(정밀 심사) 우선 대상으로 올릴지 결정 | 거래 희소 단지에서 AVM 오차가 크게 발생하지만, 어떤 물건이 '고불확실성/고위험'인지 사전 필터링 기준이 부족 | 예측 신뢰구간(Prediction Interval 폭), 거래 희소성·가격 괴리·전세가율 기반 **정밀 심사 우선순위(Risk Tier)** |

---

## 4. Core Business Questions (BQ1–BQ5)

모든 데이터 수집, SQL 모델링, 공간 실험, 통계/ML 분석, UI 화면, AI Agent 툴은 아래 5개 질문에 답하기 위해 존재한다.

- **BQ1 (가격 차이 설명)**: 동일한 생활권 내에서 주거 단지(아파트 vs 연립·다세대) 간 단위 면적당 가격($\text{만원}/\text{m}^2$) 차이는 **건물 물리 특성**(연식, 규모, 면적, 구조)과 **공간·입지 특성**(지하철 접근성, 상권·편의시설 밀도, 생활인구, 노후/침수 취약성) 중 무엇으로 얼마나 설명되는가?
- **BQ2 (시세 불확실성 및 리스크 계층화)**: 어떤 주거 단지·영역이 **시세 불확실성 또는 거래/전세 리스크가 높은 고위험군(High-Risk / Low-Confidence Tier)**인가? (예: 최근 거래 희소, 공시가격·유사단지 대비 비정상적 가격 괴리, 높은 전세가율, 노후·침수 공간 중첩)
- **BQ3 (공간 단위 민감도 / MAUP)**: 입지·공간 변수를 **법정동 vs 행정동 vs 도보 반경 Buffer(300m/500m/1km) vs H3 Grid(Res 8/9)**로 다르게 집계할 때, 가격 설명력과 리스크 등급 판정은 얼마나, 왜 달라지는가?
- **BQ4 (방법론 정당성)**: 단순 기준선(Naive Baseline) 및 해석 가능한 통계 모형(Hedonic Regression / Spatial Regression) 대비 Tree-based ML과 예측구간(Quantile/Conformal)은 **어느 구간(예: 거래 희소 비아파트, 비선형 입지 경계)에서 실제로 유의미한 개선**을 만드는가?
- **BQ5 (의사결정 비교·탐색)**: 사용자가 관심 지역·단지를 검색했을 때, **가장 공정한 비교 대상(유사 단지)**은 무엇이며, 가격·입지·리스크의 차이를 **검증된 데이터 근거로** 어떻게 즉시 비교·설명할 수 있는가?

---

## 5. Falsifiable Hypotheses (검증 가능한 가설)

프로젝트 진행 중 아래 가설을 실데이터로 검정한다. 가설이 기각되면 기각된 사실과 원인을 그대로 기록한다(억지 확인 편향 금지).

| ID | 가설 (Hypothesis) | 검증 방법 | 기각 시 대응 (Pivot/Record) |
| :--- | :--- | :--- | :--- |
| **H1** | 연립·다세대는 아파트 대비 최근 12개월 거래 빈도가 현저히 낮아 동일 모델에서도 예측 오차(MAPE/Interval 폭)가 유의하게 크며, 주택유형·거래밀도별 불확실성 계층화가 필요하다. | 아파트 vs 연립·다세대 잔차 분포·절대오차율 비교(Mann-Whitney U / Quantile 분석) | 차이가 작다면 주택유형 분리보다 면적·연식·거래빈도 중심 계층화로 조정 |
| **H2** | 법정동/행정동 평균보다 미시 공간 단위(도보 Buffer 또는 H3 Grid)를 적용하면 역세권·상권 경계 효과가 포착되어 설명력($R^2$/Out-of-sample 오차)이 개선된다. | 동일 표본 권역에서 법정동 / 행정동 / Buffer / H3 피처셋 1:1 비교(PHASE 4 MAUP 실험) | H3가 Buffer/법정동 대비 이점이 없다면 **H3를 채택하지 않고** 실험 결과를 Decision Log에 기록 (Principle 6 & 21) |
| **H3** | 주거 실거래 가격 잔차에는 유의한 공간 자기상관(Spatial Autocorrelation)이 존재하여, 무작위 분할(Random K-Fold)은 실제 미지 지역·미래 시점 성능을 과대평가한다. | Global Moran's I 검정 + Random Split vs Temporal Split vs Spatial Block CV 성능 격차 비교 | 자기상관이 미미하더라도 Temporal Validation은 필수 유지 |
| **H4** | 해석 가능한 통계 모형(Hedonic Log-Linear + 공간 특성)만으로도 전체 가격 변동의 상당 부분이 설명되며, ML은 비선형 상호작용과 불확실성 구간 추정에서 제한적·구체적 우위를 가진다. | Naive Baseline → Hedonic OLS/Ridge → LightGBM/Quantile 단계별 벤치마크(오차·해석력·안정성) | ML의 실질 개선 폭이 미미하거나 불안정하면 통계 모형을 주 해석 엔진으로 채택 |
| **H5** | 물리적 공간 취약성(침수흔적도 중첩, 주변 노후건축물 밀집)은 동일 조건 대비 가격 할인 또는 거래 위축과 유의한 상관관계를 보인다. | 공변량 통제 Hedonic 회귀 계수·신뢰구간 검정 | 유의하지 않다면 "시장이 물리 리스크를 가격에 충분히 반영하지 않음(정보 비대칭)" 인사이트로 보고하되 피처 과적합 배제 |

---

## 6. Project Scope (IN Scope vs OUT of Scope)

### IN Scope (4~8주 내 End-to-End 완결 목표)
- **공간 범위**: 서울시 내 **이질적 특성(대단지 아파트 + 연립·다세대 혼재, 가격대·전세가율·역세권·노후/침수 편차)이 공존하는 4~5개 자치구 파일럿**  
  *(후보 예: 마포구, 성동구, 강서구, 관악구, 송파구/영등포구 중 PHASE 2 실데이터 수집·매칭률 확인 후 GATE 2에서 최종 확정)*  
  *(단, 파이프라인·SQL·API는 자치구 코드 파라미터화로 서울 전체 확장 가능하게 설계)*
- **주택 유형**: **아파트 + 연립·다세대(빌라)** (매매 + 전월세 실거래가)
- **시간 범위**: 최근 3~5년 실거래 이력 (구체적 기준일은 PHASE 2 수집 시점 확정; Rolling Temporal Validation이 가능한 최소 기간 확보)
- **데이터 소스 원칙**: 100% 무료 공공데이터로 자체 `PostgreSQL + PostGIS` Data Mart 독립 구축 (+ 검증 단계에서 선택적으로 BigValue 무료 MCP 샘플 20~50개 단지 교차 비교)
- **산출물 범위**:
  - Data Catalog + Data Quality 자동 검증 스위트
  - SQL/PostGIS 메달리온 Data Mart (`raw` → `stg` → `mart`)
  - Spatial Unit(MAUP) 실험 노트북 & Decision Log
  - Baseline → Statistical → ML 모델 비교 + Temporal/Spatial Validation
  - FastAPI REST API + 지도 기반 탐색/비교 Web Data Product
  - 검증된 Tool만 호출하는 Grounded AI Agent
  - QA/Adversarial Review 리포트 + Docker 재현 환경

### OUT of Scope (명시적 제외 — Scope Creep 방지)
- 전국 단위 또는 서울 25개 자치구 전체 초기 일괄 적재 (파일럿 완성 전 확장 금지)
- 실시간 크롤링 기반 호가/매물 스크래핑 (법적·재현성 리스크 및 약관 위반 소지)
- 단독·다가구주택, 상업용 빌딩, 토지/분양권 (별도 밸류에이션 체계 필요)
- 딥러닝/GNN 등 과도한 블랙박스 모델의 무근거 도입 (통계/트리 모델로 해결 불가한 정량적 근거가 없는 한 제외)
- BigValue 유료 API에 종속되어 타인이 재현할 수 없는 프로덕션 의존성
- LLM이 DB/모델 호출 없이 자체 지식으로 가격이나 리스크를 계산·추정하는 기능 (Principle 9 엄수)

---

## 7. Multi-Dimensional Success Criteria (Principle 8)

모델의 RMSE 하나만으로 성공을 판정하지 않는다. 다음 6개 축의 기준을 모두 충족해야 완료로 인정한다.

| 평가 축 | 구체적 측정 지표 / 기준 | 목표 수준 (초기 가이드, PHASE 2 실측 후 보정) |
| :--- | :--- | :--- |
| **1. Data Quality & Integration** | ① 실거래가↔지오코딩 좌표 유효율(자치구 경계 내)<br>② 실거래가↔건축물대장 핵심 속성 매칭률<br>③ CRITICAL DQ 이슈(타깃 누수·중복·좌표 이탈) 건수 | ① ≥ 95% (매칭 실패 건 명시적 분류·로그)<br>② 아파트 ≥ 90%, 연립·다세대 ≥ 80% (불일치 원인 리포트 포함)<br>③ **0건** |
| **2. Predictive Performance** | 미래 시점 홀드아웃(Temporal Split) 기준 단위면적당 가격 MdAPE / RMSE 및 **Baseline 대비 개선율** | 아파트·연립다세대 각각 Naive Baseline 대비 유의미한 오차 감소 (구체 수치는 실측 후 기록) |
| **3. Uncertainty & Risk Calibration** | ① 예측구간(80% 또는 90% Prediction Interval)의 실제 관측 커버리지<br>② 산출된 **Risk Tier(Low/Medium/High)**와 실제 오차 폭/전세가율 이상 간 단조 관계 검증 | ① 명목 커버리지 대비 ±5%p 이내 보정(Calibration)<br>② High-Risk Tier의 실제 오차·가격 괴리 지표가 Low-Risk 대비 통계적으로 유의하게 높음 |
| **4. Interpretability & Spatial Rigor** | ① 통계 모형 계수·신뢰구간 + ML 기여도(SHAP 등)의 도메인 정합성<br>② MAUP 실험 결과(법정동/행정동/Buffer/H3) 정량 비교표 | 모든 주요 공간/모델 선택이 `docs/decisions/`에 수치 근거와 함께 문서화 |
| **5. Stability & Validation** | ① Rolling Temporal Split(시간 이동) 간 성능 분산<br>② Spatial Block CV(미지 구역) 성능 저하폭 진단 | Temporal Leakage = 0, Spatial Leakage 진단 완료 |
| **6. Product, Agent & Reproducibility** | ① Web Product에서 검색→지도→단지비교→유사단지→근거/리스크 확인 End-to-End 동작<br>② Agent의 모든 수치 답변이 실제 Tool 응답과 100% 일치(환각 0건)<br>③ 신규 환경에서 Docker + 테스트 스위트 재현 | 자동화 테스트 통과, QA Reviewer CRITICAL/HIGH 이슈 **0건** |

---

## 8. End-to-End Traceability Map

```text
[BQ1: 가격 차이 설명]
  → 데이터: 실거래가 + 건축물대장 + 지하철/상권/생활인구/침수
  → 공간분석: Buffer/H3 입지 집계 & MAUP 비교
  → 분석/모델: Hedonic OLS/Spatial + ML Feature Attribution
  → 제품/Agent: 단지 상세 가격 요인 분해 카드 + Complex/Analysis Tool

[BQ2: 시세 불확실성 & 리스크 계층화]
  → 데이터: 매매+전월세 거래 빈도, 공시가격 괴리, 침수/노후 레이어
  → 공간분석: 국지적 거래 밀도(Spatial Density) & 취약 구역 Overlay
  → 분석/모델: Quantile/Conformal Prediction Interval + Risk Tier 규칙/분류
  → 제품/Agent: 지도 리스크 레이어 + 단지 신뢰도/리스크 배지 + Model Tool

[BQ3: 공간 단위 민감도(MAUP)]
  → 데이터: 법정동·행정동 경계, 필지 좌표, H3 인덱스
  → 공간분석: 법정동 vs 행정동 vs Buffer vs H3 동일 표본 실험
  → 제품/Agent: 지도 공간단위 전환 비교 + Spatial Comparison Tool

[BQ5: 유사 단지 비교 & 근거 설명]
  → 데이터: PostGIS Mart (표준화된 물리·공간·가격 프로파일)
  → 분석/모델: 다차원 유사도 매칭(면적·연식·입지·주택유형 통제)
  → 제품/Agent: 단지 1:N 비교 화면 + Search/Region/Complex/Transaction Tool
```

---

## 9. Interview Preparation (PHASE 1 — 문제 정의 방어 논리)

- **Question 1**: *"왜 단순히 가격 예측 정확도(RMSE)를 높이는 대신 '시세 신뢰도와 리스크 등급'을 문제의 핵심으로 삼았습니까?"*
  - **Bad Answer**: *"정확도만 높이는 것보다 기능을 하나 더 넣으면 포트폴리오가 풍성해 보일 것 같아서 추가했습니다."*
  - **Good Answer**: *"실제 의사결정에서는 '추정가 5억'이라는 숫자 하나보다 '이 5억을 얼마나 믿을 수 있는가'가 더 중요합니다. 거래가 빈번한 대단지 아파트와 2년간 거래가 1건뿐인 연립주택의 추정가는 오차 구조가 완전히 다릅니다. 저는 10년간 현장에서 고위험군을 선별해 제한된 검사 자원을 배분하는 일을 해왔고, 주거 AVM에서도 동일하게 '자동 추정 신뢰 구간'과 '정밀 확인이 필요한 고위험군(Risk Tier)'을 분리해야 실사용자(임차인·심사자)의 의사결정에 실질적 가치가 생긴다고 판단했습니다."*
  - **Evidence**: `docs/problem_definition.md` (Section 1, 3, 7)

- **Question 2**: *"왜 서울 전체가 아니라 4~5개 자치구로 범위를 제한했습니까? 데이터가 부족해서인가요?"*
  - **Bad Answer**: *"컴퓨터 사양이 부족하고 시간이 없어서 몇 개 구만 뽑았습니다."*
  - **Good Answer**: *"단순 수집량보다 데이터 품질 검증, 실거래가-건축물대장 키 정합, MAUP 공간단위 실험, 시공간 검증, API·웹·Agent까지 End-to-End의 엄밀성을 증명하는 것이 목표였습니다. 대신 무작위로 고르지 않고 대단지 아파트와 연립·다세대가 혼재하며 가격대·전세가율·침수/노후 특성의 분산이 큰 이질적 자치구를 의도적으로 선정하고, 파이프라인은 자치구 코드 파라미터화로 서울 전체 확장 가능하게 설계했습니다."*
  - **Evidence**: `docs/problem_definition.md` (Section 6), `docs/decisions/000_project_selection.md`

---

## 10. Task Completion Report (PHASE 1)

- **Completed**: GATE 1 승인 결과 반영, `urbanlens/` 독립 프로젝트 구조 초기화, `docs/problem_definition.md` 작성, GATE 1 Decision Log(`docs/decisions/000_project_selection.md`) 작성, `AGENTS.md`/`TASKS.md`/`README.md`/`.gitignore`/`learning/README.md` 구축, GitHub 원격 저장소(`ruke1018/urbanlens`) 생성 및 연동.
- **Evidence**: `docs/problem_definition.md`, `docs/decisions/000_project_selection.md`, `AGENTS.md`, `TASKS.md`, `README.md`, `https://github.com/ruke1018/urbanlens`
- **Decisions**:
  1. 프로젝트 핵심 문제를 "가격 요인 설명 + 시세 불확실성/리스크 계층화 + 공간단위 민감도 검증"으로 확정.
  2. 성공 기준을 Prediction Metric 단독이 아닌 6대 다면적 축(DQ, 예측, 불확실성 보정, 해석/공간 엄밀성, 안정성, 제품/재현성)으로 정의.
  3. 4~5개 이질적 자치구 파일럿 + 아파트/연립·다세대 비교로 스코프 경계 동결(구체적 자치구 조합은 PHASE 2 실데이터 검증 후 GATE 2에서 확정).
- **Why**: MODEL FIRST 함정을 방지하고, 이후 PHASE 2(Data Discovery)에서 어떤 데이터가 "반드시 필요하고 어떤 데이터는 불필요한지" 판단할 명확한 기준선을 세우기 위함.
- **Assumptions**: PHASE 2에서 실제 공공 API 호출 시 실거래가·건축물대장·공시가격·서울시 공간 데이터의 무료 확보 및 지오코딩 매칭이 목표 품질 기준 내에서 가능하다고 가정(불가능할 경우 스코프·피처 재조정).
- **Problems**: 로컬 셸 환경에 `git` CLI가 기본 PATH에 설치되어 있지 않음 → GitHub 공식 CLI(`gh`) 및 GitHub Git Data API를 통해 원격 저장소(`ruke1018/urbanlens`)에 정식 커밋 이력을 유지하며 연동.
- **Unresolved**:
  1. 실제 공공데이터 API(`data.go.kr`, `data.seoul.go.kr`, `vworld.kr`) 실호출 스키마·Row Grain·결측률·지오코딩 매칭률 검증 (PHASE 2).
  2. 최종 파일럿 4~5개 자치구 확정 및 데이터 소스 최종 승인 (GATE 2).
- **Learning Evidence**: "모델 성능 지표(RMSE)"와 "비즈니스 의사결정 문제(누가 어떤 판단을 내리는가)"를 분리하고, 기각 가능한 가설(Falsifiable Hypotheses)과 IN/OUT Scope를 코드 작성 전에 문서로 고정하는 Product Manager × Senior DS 사고방식.
- **Next Recommended Task**: **PHASE 2 — Data Discovery** (실제 공공 API/데이터셋 스키마·Grain·Key·결측·커버리지·한계 실측 → `docs/data_catalog.md` 작성 → **GATE 2: 데이터 소스 및 파일럿 자치구 선정 승인 요청**).
