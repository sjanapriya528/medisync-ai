"""Common shared Pydantic schemas."""

from typing import Literal
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok"]
    app_name: str
    app_version: str
    persistence_mode: Literal["ephemeral_seeded_demo", "production"]
    gemini_configured: bool
    facilities_count: int
    batches_count: int


class WhoAmIResponse(BaseModel):
    actor: str
    persistence_mode: Literal["ephemeral_seeded_demo", "production"]


class DemoCredentialsResponse(BaseModel):
    operator_api_key: str
    actor: str
    persistence_mode: Literal["ephemeral_seeded_demo"]


class FacilitySummary(BaseModel):
    id: str
    name: str
    facility_type: Literal["hospital", "clinic", "depot"]
    region: str
    latitude: float
    longitude: float
    has_cold_chain: bool
    lead_time_days: int
    total_skus: int = 0
    usable_units: int = 0
    critical_stockouts: int = 0
    expiring_30d_units: int = 0
    quarantined_units: int = 0
