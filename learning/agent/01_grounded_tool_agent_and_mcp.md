# 01. Principle 9 준수 Grounded Tool-Calling Agent 및 JSON-RPC MCP 서버 설계

> **Category**: `learning/agent/`  
> **Phase**: PHASE 12 (AI Agent / MCP)

## Question
부동산·공간 AI Agent가 흔히 일으키는 "수치 환각(Hallucination)"과 "데이터 범위 외 추측 답변"을 구조적으로 어떻게 원천 차단할 수 있는가?

## Concept
1. **Grounded Tool Interface (Principle 9)**: Agent는 가격 계산·통계 추정을 스스로 수행하지 않고, 사전에 검증된 7개 Tool(`search_tool`, `region_tool`, `complex_tool`, `transaction_tool`, `spatial_comparison_tool`, `analysis_tool`, `model_tool`)의 반환값만 인용해 설명한다.
2. **Explicit Refusal on Missing Evidence**: 파일럿 데이터마트 범위(마포·성동·강서·관악) 밖의 질문(예: 강남구 은마아파트)이나 0건 검색 결과에 대해서는 `grounded=False`와 함께 명확한 거절 메시지를 반환한다.
3. **MCP (Model Context Protocol) 표준화**: `initialize`, `tools/list`, `tools/call` JSON-RPC 2.0 인터페이스를 구현하면 Claude·Cursor·Antigravity 등 외부 AI 클라이언트가 BigValue MCP와 동일한 방식으로 UrbanLens 데이터마트를 호출할 수 있다.

## Why it matters
금융·부동산 도메인에서 Agent가 "은마아파트 추정가 28억"처럼 없는 데이터를 그럴듯하게 지어내면 서비스 신뢰도가 즉각 붕괴한다.

## Experiment
`agent/tools.py`, `agent/grounded_agent.py`, `agent/mcp_server.py`를 구현하고 `tests/test_agent.py`에서 ① 7개 Tool 전부 실호출 검증, ② 범위 외 질문("강남구 은마아파트 시세") 거절 검증, ③ MAUP/모델 질의 시 실제 실측 수치(`61.1%`, `12.63%`, `10.8%`) 일치 검증, ④ JSON-RPC MCP 프로토콜(`initialize`, `tools/list`, `tools/call`) 검증을 자동화했다.

## Result
- `tests/test_agent.py` 전 항목 통과, Web UI에서도 호출된 Tool 이름과 원본 JSON 근거를 사용자에게 투명하게 노출.

## What I learned
- AI Agent의 가치는 화려한 프롬프트가 아니라 **뒤에 연결된 Data Mart·통계·검증 모델의 품질과, 근거가 없을 때 거절할 줄 아는 Guardrail**에서 결정된다.

## How it affected the project
- Web Data Product의 Agent 탭에 `GROUNDED` / `REFUSED` 배지와 호출 Tool 배지, 원본 근거 JSON 접이식 뷰어를 기본 탑재했다.
