"""Application configuration via Pydantic BaseSettings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "MediSync AI"
    app_version: str = "1.0.0"
    persistence_mode: Literal["ephemeral_seeded_demo", "production"] = "ephemeral_seeded_demo"

    db_path: str = str(Path(__file__).resolve().parent.parent / "medisync.db")

    # Primary operator key (demo default active only in ephemeral_seeded_demo mode)
    medisync_api_key: str = "medisync-demo-ops-key"
    medisync_secondary_api_key: str = "medisync-demo-auditor-key"

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"

    auth_rate_limit_per_minute: int = 120
    ai_rate_limit_per_minute: int = 60
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:8080", "http://127.0.0.1:5173"]

    # Deterministic logistics & forecasting constants
    max_transfer_km: float = 600.0
    max_cold_chain_km: float = 350.0
    receiving_inspection_days: float = 1.0
    min_usable_days_at_recipient: float = 7.0
    min_transfer_qty: int = 5
    procurement_review_period_days: int = 30

    def get_operator_map(self) -> dict[str, str]:
        """Return mapping of valid API keys to authenticated operator actor names."""
        mapping: dict[str, str] = {}
        if self.medisync_api_key:
            mapping[self.medisync_api_key] = "ops-coordinator"
        if self.medisync_secondary_api_key:
            mapping[self.medisync_secondary_api_key] = "ops-auditor"
        return mapping


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
