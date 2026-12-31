"""Rate limits: staff login 5/minute, chat 20/minute, per visitor (IP).

TestClient sends every request from the same address, and conftest.py
resets the counts before each test.
"""

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.dependencies import get_db
from app.main import TOO_MANY_QUESTIONS, app
from app.routers import auth
from app.services import ingestion

WRONG_LOGIN = {"email": "nobody@example.com", "password": "wrong-password"}


@pytest.fixture
def client(db):
    # Without `with`, TestClient skips the startup code (which could start a real restore).
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_sixth_login_attempt_in_a_minute_is_blocked(client):
    assert get_settings().login_rate_limit == "5/minute"
    # The first five attempts get the normal answer.
    for _ in range(5):
        response = client.post("/api/auth/login", json=WRONG_LOGIN)
        assert response.status_code == 401
        assert response.json()["detail"] == auth.WRONG_LOGIN

    response = client.post("/api/auth/login", json=WRONG_LOGIN)
    assert response.status_code == 429
    assert response.json()["detail"] == auth.TOO_MANY_LOGINS


def test_blocked_chat_keeps_the_chat_message(client):
    # While the index is "restoring", chat answers 503 at once without calling
    # Gemini; the limit still counts each request.
    ingestion._restoring.set()
    try:
        for _ in range(20):
            assert client.post("/api/chat", json={"message": "Hi"}).status_code == 503
        response = client.post("/api/chat", json={"message": "Hi"})
    finally:
        ingestion._restoring.clear()

    assert response.status_code == 429
    assert response.json()["detail"] == TOO_MANY_QUESTIONS
