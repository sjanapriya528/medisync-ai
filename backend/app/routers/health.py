"""Health check and demo reset endpoints."""

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.database import get_connection
from app.models.common import HealthResponse
from app.security.auth import require_operator
from app.services.seed_data import seed_database

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service health, persistence mode, Gemini config status, and row counts."""
    conn = get_connection(settings.db_path)
    try:
        fac_cnt = conn.execute("SELECT COUNT(*) AS c FROM facilities").fetchone()["c"]
        bat_cnt = conn.execute("SELECT COUNT(*) AS c FROM inventory_batches").fetchone()["c"]
    finally:
        conn.close()

    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        app_version=settings.app_version,
        persistence_mode=settings.persistence_mode,
        gemini_configured=bool(settings.gemini_api_key and settings.gemini_api_key.strip()),
        facilities_count=fac_cnt,
        batches_count=bat_cnt,
    )


@router.post("/demo/reset")
def reset_demo_database(
    _actor: str = Depends(require_operator),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    """Reset SQLite database back to deterministic seed state (ephemeral_seeded_demo only)."""
    if settings.persistence_mode != "ephemeral_seeded_demo":
        return {"status": "skipped", "reason": "Demo reset disabled in production mode"}

    conn = get_connection(settings.db_path)
    try:
        seed_database(conn, force_reset=True)
    finally:
        conn.close()
    return {"status": "ok", "message": "Database reset to deterministic seeded baseline."}
