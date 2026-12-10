"""Authentication verification and gated demo credentials endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.config import Settings, get_settings
from app.models.common import DemoCredentialsResponse, WhoAmIResponse
from app.security.auth import enforce_auth_rate_limit, require_operator

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(enforce_auth_rate_limit)])


@router.get("/whoami", response_model=WhoAmIResponse)
def whoami(
    actor: str = Depends(require_operator),
    settings: Settings = Depends(get_settings),
) -> WhoAmIResponse:
    """Verify X-API-Key and return the authenticated operator identity."""
    return WhoAmIResponse(actor=actor, persistence_mode=settings.persistence_mode)


@router.get("/demo-credentials", response_model=DemoCredentialsResponse)
def get_demo_credentials(settings: Settings = Depends(get_settings)) -> DemoCredentialsResponse:
    """Return demo operator key ONLY when explicitly configured in ephemeral_seeded_demo mode."""
    if settings.persistence_mode != "ephemeral_seeded_demo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo credentials are disabled outside ephemeral_seeded_demo mode.",
        )
    return DemoCredentialsResponse(
        operator_api_key=settings.medisync_api_key,
        actor="ops-coordinator",
        persistence_mode="ephemeral_seeded_demo",
    )
