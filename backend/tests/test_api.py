"""End-to-end FastAPI integration tests."""

from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import create_app


def test_health_and_auth_endpoints(api_client: TestClient) -> None:
    h = api_client.get("/api/v1/health")
    assert h.status_code == 200
    body = h.json()
    assert body["persistence_mode"] == "ephemeral_seeded_demo"
    assert body["facilities_count"] == 4

    # Demo credentials available in ephemeral_seeded_demo mode
    demo = api_client.get("/api/v1/auth/demo-credentials")
    assert demo.status_code == 200
    key = demo.json()["operator_api_key"]

    # whoami requires X-API-Key
    assert api_client.get("/api/v1/auth/whoami").status_code == 401
    who = api_client.get("/api/v1/auth/whoami", headers={"X-API-Key": key})
    assert who.status_code == 200
    assert who.json()["actor"] == "ops-coordinator"


def test_demo_credentials_blocked_in_production_mode() -> None:
    app = create_app()
    prod_settings = Settings(persistence_mode="production", medisync_api_key="prod-secret")
    app.dependency_overrides[get_settings] = lambda: prod_settings
    with TestClient(app) as client:
        res = client.get("/api/v1/auth/demo-credentials")
        assert res.status_code == 403
    app.dependency_overrides.clear()


def test_intelligence_and_mutation_endpoints(api_client: TestClient) -> None:
    assert api_client.get("/api/v1/facilities").status_code == 200
    assert api_client.get("/api/v1/inventory").status_code == 200
    assert api_client.get("/api/v1/inventory/movements").status_code == 200
    assert api_client.get("/api/v1/inventory/quarantine").status_code == 200
    assert api_client.get("/api/v1/intelligence/stockouts").status_code == 200
    assert api_client.get("/api/v1/intelligence/expiry").status_code == 200
    assert api_client.get("/api/v1/intelligence/redistribution").status_code == 200
    assert api_client.get("/api/v1/intelligence/procurement").status_code == 200

    # Unauthenticated POST rejected
    unauth = api_client.post(
        "/api/v1/inventory/adjust",
        json={"batch_id": "BAT-1001", "movement_type": "receipt", "quantity_delta": 10, "reason": "Test"},
    )
    assert unauth.status_code == 401

    # Authenticated POST succeeds
    auth = api_client.post(
        "/api/v1/inventory/adjust",
        headers={"X-API-Key": "test-ops-key"},
        json={"batch_id": "BAT-1001", "movement_type": "receipt", "quantity_delta": 10, "reason": "Emergency restock"},
    )
    assert auth.status_code == 200
    assert auth.json()["balance_after"] == 82

    # AI executive brief works with deterministic fallback
    ai_res = api_client.post("/api/v1/ai/executive-brief", json={})
    assert ai_res.status_code == 200
    assert ai_res.json()["source"] == "deterministic_fallback"
