from fastapi.testclient import TestClient
from api.main import app
client=TestClient(app)

def test_market_intelligence_page_is_served():
    r=client.get("/market-intelligence")
    assert r.status_code==200 and "Market Time-Series Intelligence" in r.text
    assert "/api/v1/market/intelligence" in r.text

def test_market_intelligence_api_returns_grounded_series():
    r=client.get("/api/v1/market/intelligence?gu_code=11440&metric=transaction_count")
    assert r.status_code==200
    data=r.json()
    assert data["metadata"]["project"]=="UrbanLens Market Time-Series Intelligence"
    assert data["metadata"]["excluded_partial_month"] and data["series"]
    assert all(x["gu_code"]=="11440" and x["metric"]=="transaction_count" for x in data["series"])
    assert all(len(x["forecast"])==3 for x in data["series"])
