# Decision 006 — Product, API & Grounded Agent Architecture (GATE 6)

- **Date**: 2026-12-23
- **Status**: Approved (Blanket PO Authorization, 2026-12-23)
- **Related Document**: `docs/architecture.md`, `api/main.py`, `app/index.html`, `agent/mcp_server.py`

## Problem
분석 결과를 노트북에 가두지 않고 실제 사용자가 `Search → Explore → Compare → Explain`할 수 있는 Web Data Product와 API, 그리고 Principle 9(근거 없는 수치 생성 금지)를 지키는 AI Agent/MCP를 가장 단순하고 재현 가능하게 통합해야 한다.

## Options
1. **Option 1 — 별도 React/Next.js 프론트엔드 + 별도 Node 서버 + 외부 LLM 필수 연동**: 빌드 단계가 늘어나고 외부 LLM API 키 없이는 Agent가 동작 불가.
2. **Option 2 (채택) — FastAPI 통합 서빙 + 무빌드 Leaflet/Chart.js SPA + Zero-Key Grounded Agent & 표준 JSON-RPC MCP 서버**:
   - `uvicorn api.main:app` 단일 명령으로 REST API(`/api/v1/*`), OpenAPI 문서(`/docs`), 인터랙티브 지도 웹앱(`/`)이 즉시 구동된다.
   - Agent는 7개 검증 Tool(`agent/tools.py`)을 호출해 DuckDB/JSON 수치만 인용하며, 외부 LLM 키 없이도 100% 재현 가능하게 작동하고 `agent/mcp_server.py`로 표준 MCP stdio 연동까지 제공한다.

## Evidence
- `tests/test_api.py`, `tests/test_agent.py` 및 Uvicorn 라이브 서버 HTTP 프로브 전 항목 통과.

## Decision
**Option 2 (FastAPI + 무빌드 Leaflet/Chart.js SPA + 7-Tool Grounded Agent & MCP Stdio Server)**를 채택한다.

## Why
- Principle 9(Grounded LLM)와 Principle 10(누구나 즉시 재현 가능)을 동시에 100% 충족하며, 프론트엔드 빌드 장애 없이 지도·차트·비교·검증근거·Agent를 단일 프로세스로 안정적으로 제공할 수 있다.

## Trade-off
- 복잡한 클라이언트 상태관리가 필요한 대규모 SaaS로 확장 시에는 React/TypeScript 분리가 유리하지만, 현재 포트폴리오 Data Product 범위에서는 단일 FastAPI 서빙의 재현성과 유지보수 이점이 압도적이다.

## Risk
- Leaflet/Chart.js CDN 접근이 차단된 완전 오프라인 환경에서는 지도/차트 스크립트 로드 실패 가능 → API와 정적 HTML은 독립 동작하며, 필요 시 로컬 벤더 파일로 즉시 번들 가능.

## Revisit Condition
- 다중 사용자 인증·개인화 저장(관심 단지 북마크 DB 쓰기)이 요구되면 프론트엔드 분리 및 PostgreSQL OLTP 계층을 도입한다.
