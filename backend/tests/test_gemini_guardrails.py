"""Tests for Gemini read-only isolation and grounding guardrails."""

import inspect

from app.config import Settings
from app.services import gemini_service


def test_gemini_service_has_no_db_or_ledger_imports() -> None:
    src = inspect.getsource(gemini_service)
    assert "sqlite3" not in src
    assert "app.services.ledger" not in src
    assert "begin_immediate" not in src


def test_gemini_deterministic_fallback_when_key_missing() -> None:
    cfg = Settings(gemini_api_key=None)
    resp = gemini_service.generate_grounded_explanation(
        module="stockouts",
        payload={"critical_count": 2, "high_count": 1, "low_confidence_count": 1, "top_items": []},
        user_question="Why is confidence low?",
        settings=cfg,
    )
    assert resp.source == "deterministic_fallback"
    assert "2 critical" in resp.summary.lower()


def test_gemini_rejects_ungrounded_numbers(monkeypatch) -> None:
    class FakeResp:
        text = '{"summary": "There are 99999 units available.", "key_findings": [], "recommended_actions": []}'

    class FakeModels:
        def generate_content(self, **_kwargs):
            return FakeResp()

    class FakeClient:
        def __init__(self, **_kwargs):
            self.models = FakeModels()

    monkeypatch.setattr(gemini_service.genai, "Client", FakeClient)
    cfg = Settings(gemini_api_key="fake-key")
    resp = gemini_service.generate_grounded_explanation(
        module="stockouts",
        payload={"critical_count": 2, "high_count": 1, "low_confidence_count": 0, "top_items": []},
        settings=cfg,
    )
    # 99999 is not in payload -> guardrail triggers deterministic fallback
    assert resp.source == "deterministic_fallback"
