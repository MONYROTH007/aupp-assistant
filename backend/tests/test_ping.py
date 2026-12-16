"""/api/ping keeps Render's free server awake without touching the database."""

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


def test_ping_get(client):
    response = client.get("/api/ping")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ping_head(client):
    # Uptime monitors often send HEAD by default.
    assert client.head("/api/ping").status_code == 200
