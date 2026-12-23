"""7 Verified Tools for UrbanLens Grounded Agent & MCP Server (Section 13).

Every tool queries ONLY verified DuckDB Mart tables and validated JSON artifacts.
No calculation is ever invented by an LLM.
"""

from __future__ import annotations

from typing import Any

from api.service import service

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "search_tool",
        "description": "Search Seoul pilot residential complexes (Mapo, Seongdong, Gangseo, Gwanak) by name, dong, district, housing type, or risk tier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Complex name, legal dong, or district keyword"},
                "gu_code": {"type": "string", "description": "Optional 5-digit district code (11440, 11200, 11500, 11620)"},
                "housing_type": {"type": "string", "enum": ["아파트", "연립다세대"]},
                "risk_tier": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH"]},
                "limit": {"type": "integer", "default": 10},
            },
        },
    },
    {
        "name": "region_tool",
        "description": "Get verified district & legal-dong market statistics (median unit price, sparsity, jeonse-to-sale ratio, high-risk complex counts).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "gu_code": {"type": "string", "description": "Optional 5-digit district code (11440 Mapo, 11200 Seongdong, 11500 Gangseo, 11620 Gwanak)"}
            },
        },
    },
    {
        "name": "complex_tool",
        "description": "Get full valuation profile, calibrated 80% prediction interval, Risk Tier + reasons, spatial proximity, and comparable complexes for a complex_key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "complex_key": {"type": "string", "description": "Canonical UrbanLens complex_key (e.g., PNU19_APT)"}
            },
            "required": ["complex_key"],
        },
    },
    {
        "name": "transaction_tool",
        "description": "Get cleaned sales transaction history and annual jeonse summary for a complex_key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "complex_key": {"type": "string"},
                "limit": {"type": "integer", "default": 20},
            },
            "required": ["complex_key"],
        },
    },
    {
        "name": "spatial_comparison_tool",
        "description": "Retrieve verified PHASE 4 MAUP experiment metrics comparing Legal Dong, Admin Dong, Walking Buffer, and H3 Res 8/9 (including Moran's I & flood-risk Jaccard).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "analysis_tool",
        "description": "Retrieve verified PHASE 6 statistical analysis results (H1 Apt vs Villa Mann-Whitney U tests & HC3 Hedonic OLS price determinant coefficients).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "model_tool",
        "description": "Retrieve verified PHASE 8-9 model benchmark (Baseline vs Ridge vs LightGBM vs XGBoost), CQR 80% calibration, Spatial vs Random CV gap, and Risk Tier validation.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def call_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if name == "search_tool":
        rows = service.search_complexes(
            q=str(args.get("query", "")),
            gu_code=args.get("gu_code"),
            housing_type=args.get("housing_type"),
            risk_tier=args.get("risk_tier"),
            limit=int(args.get("limit", 10)),
        )
        return {"tool": name, "count": len(rows), "results": rows}

    if name == "region_tool":
        return {"tool": name, **service.get_regions(gu_code=args.get("gu_code"))}

    if name == "complex_tool":
        ck = str(args.get("complex_key", ""))
        prof = service.get_complex_profile(ck)
        if prof is None:
            return {"tool": name, "found": False, "complex_key": ck}
        sims = service.get_similar_complexes(ck, top_k=5)
        return {"tool": name, "found": True, "profile": prof, "similar_complexes": sims}

    if name == "transaction_tool":
        ck = str(args.get("complex_key", ""))
        return {"tool": name, **service.get_complex_transactions(ck, limit=int(args.get("limit", 20)))}

    if name == "spatial_comparison_tool":
        return {"tool": name, **service.get_spatial_maup()}

    if name == "analysis_tool":
        return {"tool": name, **service.get_statistical_analysis()}

    if name == "model_tool":
        return {"tool": name, **service.get_model_summary()}

    raise ValueError(f"Unknown UrbanLens tool: {name}")
