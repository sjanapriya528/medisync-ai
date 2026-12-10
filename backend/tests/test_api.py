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


def test_security_headers_and_pydantic_boundaries(api_client: TestClient) -> None:
    res = api_client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"
    assert res.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert res.headers["permissions-policy"] == "geolocation=(), microphone=(), camera=()"

    # Oversized reason (>500 chars) and oversized batch_id (>64 chars) rejected with 422
    too_long_reason = api_client.post(
        "/api/v1/inventory/adjust",
        headers={"X-API-Key": "test-ops-key"},
        json={"batch_id": "BAT-1001", "movement_type": "receipt", "quantity_delta": 1, "reason": "x" * 501},
    )
    assert too_long_reason.status_code == 422

    too_long_id = api_client.post(
        "/api/v1/inventory/adjust",
        headers={"X-API-Key": "test-ops-key"},
        json={"batch_id": "B" * 65, "movement_type": "receipt", "quantity_delta": 1, "reason": "Valid reason"},
    )
    assert too_long_id.status_code == 422

    # Valid boundary (exact 500-char reason) succeeds
    valid_edge = api_client.post(
        "/api/v1/inventory/adjust",
        headers={"X-API-Key": "test-ops-key"},
        json={"batch_id": "BAT-1001", "movement_type": "receipt", "quantity_delta": 1, "reason": "x" * 500},
    )
    assert valid_edge.status_code == 200


def test_rate_limiting_enforces_429_when_configured_low() -> None:
    from pathlib import Path
    import tempfile
    from app.database import get_connection
    from app.security.auth import ai_rate_limiter, auth_rate_limiter
    from app.services.seed_data import seed_database

    auth_rate_limiter.reset()
    ai_rate_limiter.reset()
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "ratelimit_test.db")
        conn = get_connection(db_path)
        try:
            seed_database(conn, force_reset=True)
        finally:
            conn.close()

        app = create_app()
        low_limit_settings = Settings(
            db_path=db_path,
            persistence_mode="ephemeral_seeded_demo",
            medisync_api_key="test-ops-key",
            auth_rate_limit_per_minute=2,
            ai_rate_limit_per_minute=2,
        )
        app.dependency_overrides[get_settings] = lambda: low_limit_settings
        try:
            with TestClient(app) as client:
                assert client.get("/api/v1/auth/demo-credentials").status_code == 200
                assert client.get("/api/v1/auth/demo-credentials").status_code == 200
                assert client.get("/api/v1/auth/demo-credentials").status_code == 429

                assert client.post("/api/v1/ai/executive-brief", json={}).status_code == 200
                assert client.post("/api/v1/ai/executive-brief", json={}).status_code == 200
                assert client.post("/api/v1/ai/executive-brief", json={}).status_code == 429
        finally:
            app.dependency_overrides.clear()
            auth_rate_limiter.reset()
            ai_rate_limiter.reset()