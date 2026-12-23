"""Automated end-to-end tests for PHASE 10 FastAPI Backend & PHASE 11 Web Frontend."""

from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_health_and_frontend_served():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["complexes_loaded"] > 9000
    assert body["tools_registered"] == 7

    home = client.get("/")
    assert home.status_code == 200
    assert "UrbanLens" in home.text


def test_search_detail_transactions_similar_and_compare_flow():
    sr = client.get("/api/v1/search?gu_code=11440&housing_type=아파트&limit=5")
    assert sr.status_code == 200
    items = sr.json()["items"]
    assert len(items) == 5
    ck1, ck2 = items[0]["complex_key"], items[1]["complex_key"]

    det = client.get(f"/api/v1/complexes/{ck1}")
    assert det.status_code == 200
    p = det.json()
    assert p["complex_key"] == ck1
    assert p["risk_tier"] in ("LOW", "MEDIUM", "HIGH")
    assert len(p["risk_reasons"]) >= 1
    assert p["pred_unit_price_p10"] <= p["pred_unit_price_p50"] <= p["pred_unit_price_p90"]

    txs = client.get(f"/api/v1/complexes/{ck1}/transactions?limit=10")
    assert txs.status_code == 200 and txs.json()["sales_count"] > 0

    sims = client.get(f"/api/v1/complexes/{ck1}/similar?top_k=5")
    assert sims.status_code == 200 and sims.json()["count"] == 5

    cmp_r = client.get(f"/api/v1/compare?keys={ck1},{ck2}")
    assert cmp_r.status_code == 200 and cmp_r.json()["count"] == 2

    # 404 on unknown complex
    assert client.get("/api/v1/complexes/UNKNOWN_KEY").status_code == 404

    # QA HIGH-04: Verify PARCEL_DONG villa with intentional NaN coords serializes cleanly without 500
    vr = client.get("/api/v1/search?housing_type=연립다세대&geo_precision_tier=PARCEL_DONG&limit=3")
    assert vr.status_code == 200 and len(vr.json()["items"]) == 3
    vck = vr.json()["items"][0]["complex_key"]
    vdet = client.get(f"/api/v1/complexes/{vck}")
    assert vdet.status_code == 200
    vp = vdet.json()
    assert vp["geo_precision_tier"] == "PARCEL_DONG"
    assert vp["lon"] is None and vp["lat"] is None


def test_regions_geojson_and_evidence_endpoints():
    reg = client.get("/api/v1/regions")
    assert reg.status_code == 200 and len(reg.json()["district_summary"]) == 8

    for layer in ("complexes", "h3_res8", "legal_dong", "admin_dong", "flood"):
        g = client.get(f"/api/v1/spatial/geojson/{layer}")
        assert g.status_code == 200
        assert g.json()["type"] == "FeatureCollection"
        assert len(g.json()["features"]) > 0

    assert client.get("/api/v1/spatial/maup").status_code == 200
    assert client.get("/api/v1/analysis/statistics").status_code == 200
    assert client.get("/api/v1/model/summary").status_code == 200
    assert client.get("/api/v1/dq/summary").status_code == 200
