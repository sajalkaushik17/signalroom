"""Shared test setup.

Tests run against an in-memory SQLite database by default. CI also runs them
against a real Postgres by setting TEST_DATABASE_URL, so both are covered.
"""

import os

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Base
from app.main import create_app

TOKEN = "test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def app():
    settings = Settings(
        database_url=os.getenv("TEST_DATABASE_URL") or "sqlite:///:memory:",
        ingest_token=TOKEN,
    )
    app = create_app(settings)
    yield app
    Base.metadata.drop_all(app.state.engine)  # clean slate for the next test
    app.state.engine.dispose()


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def send(client):
    """Send one generic alert; returns the JSON response."""

    def _send(**fields):
        body = {"service": "orders-api", "title": "Connection pool exhausted (97/100)", **fields}
        response = client.post("/v1/alerts/generic", json=body, headers=AUTH)
        assert response.status_code == 202, response.text
        return response.json()

    return _send
