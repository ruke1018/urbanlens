"""PHASE 10 — FastAPI Backend Application for UrbanLens Data Product & Grounded Agent."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent.grounded_agent import ask_grounded_agent
from agent.tools import TOOL_DEFINITIONS
from api.service import service

APP_DIR = Path(__file__).resolve().parents[1] / "app"

app = FastAPI(
    title="UrbanLens Spatial Valuation & Risk API",
    version="1.0.0",
    description=(
        "End-to-End Seoul Spatial & Residential Data Product API (Mapo, Seongdong, Gangseo, Gwanak). "
        "Backed strictly by DuckDB Medallion Data Mart, HC3 Hedonic OLS, Conformalized LightGBM, and 7 Grounded Agent Tools."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def disable_browser_cache_for_ui(request: Request, call_next):
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/") or request.url.path == "/market-intelligence":
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


class AgentAskRequest(BaseModel):
    question: str
    context_complex_key: str | None = None


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "urbanlens-api",
        "complexes_loaded": len(service.val_df),
        "tools_registered": len(TOOL_DEFINITIONS),
    }


@app.get("/api/v1/search")
def api_search(
    q: str = Query(default="", description="Complex name, dong, or district keyword"),
    gu_code: str | None = Query(default=None),
    housing_type: str | None = Query(default=None),
    risk_tier: str | None = Query(default=None),
    geo_precision_tier: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
) -> dict[str, Any]:
    rows = service.search_complexes(
        q=q,
        gu_code=gu_code,
        housing_type=housing_type,
        risk_tier=risk_tier,
        geo_precision_tier=geo_precision_tier,
        limit=limit,
    )
    return {"count": len(rows), "items": rows}


@app.get("/api/v1/regions")
def api_regions(gu_code: str | None = None) -> dict[str, Any]:
    return service.get_regions(gu_code=gu_code)


@app.get("/api/v1/complexes/{complex_key}")
def api_complex_detail(complex_key: str) -> dict[str, Any]:
    prof = service.get_complex_profile(complex_key)
    if prof is None:
        raise HTTPException(status_code=404, detail=f"Complex not found: {complex_key}")
    return prof


@app.get("/api/v1/complexes/{complex_key}/transactions")
def api_complex_transactions(complex_key: str, limit: int = Query(default=100, ge=1, le=300)) -> dict[str, Any]:
    return service.get_complex_transactions(complex_key, limit=limit)


@app.get("/api/v1/complexes/{complex_key}/similar")
def api_complex_similar(
    complex_key: str,
    top_k: int = Query(default=5, ge=1, le=20),
    same_district: bool = False,
) -> dict[str, Any]:
    sims = service.get_similar_complexes(complex_key, top_k=top_k, same_district=same_district)
    return {"complex_key": complex_key, "count": len(sims), "items": sims}


@app.get("/api/v1/compare")
def api_compare(keys: str = Query(..., description="Comma-separated complex_keys (max 6)")) -> dict[str, Any]:
    key_list = [k.strip() for k in keys.split(",") if k.strip()]
    items = service.compare_complexes(key_list)
    return {"count": len(items), "items": items}


@app.get("/api/v1/spatial/maup")
def api_spatial_maup() -> dict[str, Any]:
    return service.get_spatial_maup()


@app.get("/api/v1/spatial/geojson/{layer}")
def api_geojson(layer: str) -> dict[str, Any]:
    try:
        return service.get_geojson_layer(layer)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/v1/analysis/statistics")
def api_statistics() -> dict[str, Any]:
    return service.get_statistical_analysis()


@app.get("/api/v1/model/summary")
def api_model_summary() -> dict[str, Any]:
    return service.get_model_summary()


@app.get("/api/v1/model/monitoring")
def api_model_monitoring() -> dict[str, Any]:
    """Expose explicitly historical validation metrics and monitoring warnings."""
    import json
    from src.monitoring.audit_model import audit

    report_path = Path(__file__).resolve().parents[1] / "data" / "processed" / "model_validation_report.json"
    if not report_path.is_file():
        raise HTTPException(status_code=503, detail="Stored validation report unavailable")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    return {
        "audit": audit(report),
        "benchmark": report["temporal_holdout_2026_benchmark"],
        "calibration": report["conformal_calibration_2026"],
        "disclaimer": "Historical stored report only; no new training or live prediction.",
    }


@lru_cache(maxsize=1)
def _load_market_intelligence_report() -> dict[str, Any]:
    """Load the reproducible report, building it once on first request if absent."""
    import json

    report_path = Path(__file__).resolve().parents[1] / "artifacts" / "market_intelligence" / "forecast.json"
    if report_path.is_file():
        return json.loads(report_path.read_text(encoding="utf-8"))
    from src.timeseries.market_intelligence import generate_report

    return generate_report()


@app.get("/api/v1/market/intelligence")
def api_market_intelligence(
    gu_code: str | None = Query(default=None),
    housing_type: str | None = Query(default=None),
    metric: str | None = Query(default=None, pattern="^(transaction_count|median_unit_price)$"),
) -> dict[str, Any]:
    report = _load_market_intelligence_report()
    series = report["series"]
    if gu_code:
        series = [item for item in series if item["gu_code"] == gu_code]
    if housing_type:
        series = [item for item in series if item["housing_type"] == housing_type]
    if metric:
        series = [item for item in series if item["metric"] == metric]
    return {
        "metadata": report["metadata"],
        "backtest_summary": report["backtest_summary"],
        "series": series,
    }


@app.get("/market-intelligence")
def serve_market_intelligence() -> FileResponse:
    return FileResponse(str(APP_DIR / "market_intelligence.html"))


@lru_cache(maxsize=1)
def _load_autonomous_market_report() -> dict[str, Any]:
    import json

    path = Path(__file__).resolve().parents[1] / "artifacts" / "market_intelligence" / "autonomous_agent_report.json"
    if not path.is_file():
        raise HTTPException(status_code=503, detail="Autonomous market-agent report is not available yet")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/v1/market/insights")
@app.get("/api/v1/market/autonomous-report")
def api_market_insights() -> dict[str, Any]:
    """Expose nested backtest, model-promotion decisions and calibrated interval audits."""
    return _load_autonomous_market_report()


@app.get("/prediction-map")
def serve_prediction_map() -> FileResponse:
    return FileResponse(str(APP_DIR / "prediction_map.html"))


@app.get("/monitoring")
def serve_monitoring_dashboard() -> FileResponse:
    return FileResponse(str(APP_DIR / "monitoring.html"))


@app.get("/api/v1/dq/summary")
def api_dq_summary() -> dict[str, Any]:
    return service.get_dq_summary()


@app.get("/api/v1/agent/tools")
def api_agent_tools() -> dict[str, Any]:
    return {"tools": TOOL_DEFINITIONS}


@app.post("/api/v1/agent/ask")
def api_agent_ask(body: AgentAskRequest) -> dict[str, Any]:
    return ask_grounded_agent(body.question, context_complex_key=body.context_complex_key)


if APP_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(APP_DIR)), name="static")

    @app.get("/")
    def serve_frontend() -> FileResponse:
        return FileResponse(str(APP_DIR / "index.html"))
