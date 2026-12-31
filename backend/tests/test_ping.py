"""Endpoints for uptime monitors, which may send GET or HEAD.

/api/ping keeps Render's free server awake without touching the database;
/api/health checks the database and the index.
"""

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db
from app.main import app


@pytest.fixture
def client():
    """A client whose database must never be used."""

    def no_db():
        raise AssertionError("/api/ping should not use the database")

    app.dependency_overrides[get_db] = no_db
    # Without `with`, TestClient skips the startup code (which could start a real restore).
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def db_client(db):
    """A client that uses the test's rolled-back database session."""
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_ping_get(client):
    response = client.get("/api/ping")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ping_head(client):
    # Uptime monitors often send HEAD by default.
    assert client.head("/api/ping").status_code == 200


def test_health_head(db_client):
    # Same status code as GET, with no body.
    get_response = db_client.get("/api/health")
    head_response = db_client.head("/api/health")
    assert head_response.status_code == get_response.status_code
    assert head_response.content == b""
