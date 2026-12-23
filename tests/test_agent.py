"""Automated tests for PHASE 12 Grounded AI Agent (7 Tools, Principle 9) & MCP Server."""

import json

from agent.grounded_agent import ask_grounded_agent
from agent.mcp_server import handle_mcp_request
from agent.tools import TOOL_DEFINITIONS, call_tool


def test_all_seven_tools_registered_and_callable():
    names = {t["name"] for t in TOOL_DEFINITIONS}
    expected = {
        "search_tool",
        "region_tool",
        "complex_tool",
        "transaction_tool",
        "spatial_comparison_tool",
        "analysis_tool",
        "model_tool",
    }
    assert names == expected

    sr = call_tool("search_tool", {"gu_code": "11440", "limit": 2})
    assert sr["count"] == 2
    ck = sr["results"][0]["complex_key"]

    assert call_tool("region_tool", {"gu_code": "11440"})["district_summary"]
    assert call_tool("complex_tool", {"complex_key": ck})["found"] is True
    assert call_tool("transaction_tool", {"complex_key": ck, "limit": 5})["sales_count"] > 0
    assert "regression_comparison" in call_tool("spatial_comparison_tool")
    assert "h1_apt_vs_villa_tests" in call_tool("analysis_tool")
    assert "temporal_holdout_2026_benchmark" in call_tool("model_tool")


def test_agent_grounding_and_out_of_scope_refusal():
    # Out-of-scope district MUST be refused without fabricating numbers (Principle 9!)
    oos = ask_grounded_agent("강남구 은마아파트 시세 알려줘")
    assert oos["grounded"] is False
    assert "포함되어 있지 않아" in oos["answer"]

    # Grounded MAUP question must invoke spatial_comparison_tool and cite real 61.1% H3 Res 9 stat
    maup_ans = ask_grounded_agent("왜 H3 Res 9 대신 Res 8을 썼어?")
    assert maup_ans["grounded"] is True
    assert maup_ans["tools_called"][0]["tool"] == "spatial_comparison_tool"
    assert "61.1%" in maup_ans["answer"]

    # Grounded model validation question must invoke model_tool and cite real 12.63% & 10.8%
    mod_ans = ask_grounded_agent("모델 성능과 Spatial CV 검증 결과 알려줘")
    assert mod_ans["grounded"] is True
    assert mod_ans["tools_called"][0]["tool"] == "model_tool"
    assert "12.63%" in mod_ans["answer"]

    # Grounded complex search
    s_ans = ask_grounded_agent("마포구 고위험 연립다세대 알려줘")
    assert s_ans["grounded"] is True
    assert s_ans["tools_called"][0]["tool"] == "search_tool"

    # Multi-district comparison
    m_ans = ask_grounded_agent("마포구와 강서구 아파트 비교해줘")
    assert m_ans["grounded"] is True
    assert m_ans["tools_called"][0]["tool"] == "region_tool"
    assert "마포구" in m_ans["answer"] and "강서구" in m_ans["answer"]


def test_mcp_jsonrpc_protocol():
    init = handle_mcp_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"]["name"] == "urbanlens-mcp"

    tl = handle_mcp_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert len(tl["result"]["tools"]) == 7

    tc = handle_mcp_request(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "region_tool", "arguments": {"gu_code": "11500"}}}
    )
    assert tc["result"]["isError"] is False
    parsed = json.loads(tc["result"]["content"][0]["text"])
    assert len(parsed["district_summary"]) == 2  # 강서구 아파트 + 연립다세대
