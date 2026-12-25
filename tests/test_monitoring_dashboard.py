"""End-to-end integration for the historical model-monitoring dashboard."""
from fastapi.testclient import TestClient
from api.main import app

client = TestClient(app)

def test_monitoring_api_is_grounded_and_flags_coverage():
    response = client.get("/api/v1/model/monitoring")
    assert response.status_code == 200
    data = response.json()
    assert data["audit"]["audit_type"] == "stored_report_only"
    assert data["audit"]["status"] == "warning"
    assert data["audit"]["overall_coverage"] < 0.75
    assert len(data["benchmark"]) >= 3
    assert "Historical" in data["disclaimer"]

def test_dashboard_is_served():
    response = client.get("/monitoring")
    assert response.status_code == 200
    assert "예측모델 검증 운영판" in response.text
    assert "/api/v1/model/monitoring" in response.text

def test_prediction_map_and_geojson():
    page = client.get("/prediction-map")
    assert page.status_code == 200
    assert "공간 예측 지도" in page.text
    assert "/api/v1/spatial/geojson/complexes" in page.text
    response = client.get("/api/v1/spatial/geojson/complexes")
    assert response.status_code == 200
    features = response.json()["features"]
    assert len(features) > 0
    p = features[0]["properties"]
    assert "pred_unit_price_p50" in p
    assert "risk_tier" in p
