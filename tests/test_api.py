"""HTTP-level tests. They need FastAPI + httpx, so they run in CI and in your venv
(pip install -r requirements-dev.txt) and are skipped where those are missing."""
import importlib
import sys

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="module")
def client(env):
    import os
    os.environ["DATABASE_URL"] = env["db_url"]
    os.environ["MODEL_PATH"] = str(env["model_path"])
    from backend.core.config import get_settings
    from backend.database.connection import reset_database_handle
    get_settings.cache_clear()
    reset_database_handle()
    for name in [m for m in sys.modules if m.startswith("backend.main")]:
        del sys.modules[name]
    app = importlib.import_module("backend.main").app
    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


def _login(client, user="analyst", password="analyst123!"):
    r = client.post("/api/v1/auth/login", data={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_health_is_public(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200 and r.json()["status"] == "healthy"


def test_auth_required(client):
    assert client.get("/api/v1/analytics/overview").status_code == 401
    assert client.post("/api/v1/auth/login", data={"username": "analyst", "password": "bad"}).status_code == 401


def test_overview_and_lists(client):
    h = _login(client)
    assert client.get("/api/v1/analytics/overview", headers=h).json()["total_transactions"] == 12_000
    r = client.get("/api/v1/transactions", params={"limit": 5, "risk_band": "HIGH"}, headers=h)
    assert r.status_code == 200 and len(r.json()["items"]) <= 5
    assert client.get("/api/v1/fraud-alerts", params={"limit": 3}, headers=h).status_code == 200
    assert client.get("/api/v1/transactions/999999999", headers=h).status_code == 404


def test_predict_and_validation(client):
    h = _login(client)
    ok = client.post("/api/v1/predict", headers=h, json={"type": "TRANSFER", "amount": 150000, "old_balance_org": 160000,
                                                          "is_new_device": True, "is_foreign_ip": True})
    assert ok.status_code == 200 and 0 <= ok.json()["risk_score"] <= 100
    assert client.post("/api/v1/predict", headers=h, json={"type": "NOPE", "amount": 5, "old_balance_org": 1}).status_code == 422
    assert client.post("/api/v1/predict", headers=h, json={"type": "PAYMENT", "amount": -5, "old_balance_org": 1}).status_code == 422


def test_role_based_access(client):
    viewer = _login(client, "viewer", "viewer123!")
    assert client.get("/api/v1/analytics/overview", headers=viewer).status_code == 200
    assert client.post("/api/v1/predict", headers=viewer, json={"type": "PAYMENT", "amount": 5, "old_balance_org": 50}).status_code == 403
    assert client.post("/api/v1/investigations", headers=viewer, json={"alert_id": 1}).status_code == 403


def test_investigation_lifecycle_over_http(client):
    h = _login(client)
    alert = client.get("/api/v1/fraud-alerts", params={"status": "OPEN", "risk_band": "MEDIUM", "limit": 1}, headers=h).json()["items"][0]
    created = client.post("/api/v1/investigations", headers=h, json={"alert_id": alert["alert_id"], "notes": "n"})
    assert created.status_code == 201
    iid = created.json()["investigation_id"]
    assert client.post("/api/v1/investigations", headers=h, json={"alert_id": alert["alert_id"]}).status_code == 409
    assert client.patch(f"/api/v1/investigations/{iid}", headers=h, json={}).status_code == 422
    closed = client.patch(f"/api/v1/investigations/{iid}", headers=h, json={"decision": "FALSE_POSITIVE"})
    assert closed.status_code == 200 and closed.json()["status"] == "CLOSED"


def test_root_serves_web_ui(client):
    r = client.get("/")
    assert r.status_code == 200 and "FinSight AI" in r.text
    assert client.get("/css/app.css").status_code == 200
    assert client.get("/api/v1/health").json()["database"] is True
