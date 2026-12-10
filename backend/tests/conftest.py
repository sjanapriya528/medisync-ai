"""Shared pytest fixtures for MediSync AI backend tests."""

from datetime import date, timedelta
import sqlite3
import tempfile
from pathlib import Path
from typing import Iterator

from fastapi.testclient import TestClient
import pytest

from app.config import Settings, get_settings
from app.database import get_connection
from app.main import create_app
from app.services.seed_data import seed_database


@pytest.fixture()
def db_conn() -> Iterator[sqlite3.Connection]:
    """Provide a fresh, seeded file-backed SQLite connection per test."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "test_medisync.db")
        conn = get_connection(db_path)
        seed_database(conn, force_reset=True)
        try:
            yield conn
        finally:
            conn.close()


@pytest.fixture()
def api_client() -> Iterator[TestClient]:
    """Provide a FastAPI TestClient backed by an isolated seeded SQLite DB."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "api_test.db")
        test_settings = Settings(
            db_path=db_path,
            persistence_mode="ephemeral_seeded_demo",
            medisync_api_key="test-ops-key",
            medisync_secondary_api_key="test-auditor-key",
            gemini_api_key=None,
        )
        conn = get_connection(db_path)
        try:
            seed_database(conn, force_reset=True)
        finally:
            conn.close()

        app = create_app()
        app.dependency_overrides[get_settings] = lambda: test_settings
        with TestClient(app) as client:
            yield client
        app.dependency_overrides.clear()
