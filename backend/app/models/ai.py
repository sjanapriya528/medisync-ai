"""Gemini AI explanation request and response schemas."""

from typing import Literal
from pydantic import BaseModel, Field


class AIExplainRequest(BaseModel):
    module: Literal["stockouts", "expiry", "redistribution", "procurement"]
    facility_id: str | None = Field(default=None, max_length=64)
    medicine_id: str | None = Field(default=None, max_length=64)
    user_question: str | None = Field(default=None, max_length=400)


class AIExecutiveBriefRequest(BaseModel):
    facility_id: str | None = Field(default=None, max_length=64)
    user_question: str | None = Field(default=None, max_length=400)


class AIResponse(BaseModel):
    source: Literal["gemini", "deterministic_fallback"]
    model: str
    summary: str
    key_findings: list[str]
    recommended_actions: list[str]
    grounded_metrics: dict[str, object]
