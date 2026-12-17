"""Admin routes need a valid token of an admin account; chat routes need none."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_db
from app.main import app
from app.models import User, UserRole
from app.security import create_access_token, hash_password

ADMIN_ROUTES = [
    ("GET", "/api/documents"),
    ("GET", "/api/documents/logs"),
    ("POST", "/api/documents/refresh"),
    ("POST", "/api/documents/upload-faq"),
    ("DELETE", f"/api/documents/{uuid.uuid4()}"),
    ("GET", f"/api/documents/{uuid.uuid4()}/chunks"),
    ("GET", "/api/admin/analytics"),
    ("GET", "/api/admin/feedback"),
]


@pytest.fixture
def client(db):
    # Requests use the test's rolled-back session. Without `with`, TestClient
    # skips the startup code (which could start restoring the vector index).
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_user(db, role: UserRole, password: str = "test-password-1") -> User:
    user = User(
        email=f"pytest-{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password(password),
        full_name="Pytest",
        role=role,
    )
    db.add(user)
    db.flush()
    return user


def bearer(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user)}"}


@pytest.mark.parametrize(("method", "path"), ADMIN_ROUTES)
def test_admin_routes_reject_missing_and_bad_tokens(client, method: str, path: str) -> None:
    assert client.request(method, path).status_code == 401
    assert client.request(method, path, headers={"Authorization": "Bearer not-a-token"}).status_code == 401


@pytest.mark.parametrize(("method", "path"), ADMIN_ROUTES)
def test_admin_routes_reject_non_admins(client, db, method: str, path: str) -> None:
    response = client.request(method, path, headers=bearer(make_user(db, UserRole.user)))
    assert response.status_code == 403
    assert response.json()["detail"] == "Only administrators can do this."


def test_admin_token_is_accepted(client, db) -> None:
    response = client.get("/api/admin/analytics", headers=bearer(make_user(db, UserRole.admin)))
    assert response.status_code == 200
    assert len(response.json()["questions_per_day"]) == 30


def test_only_admins_can_log_in(client, db) -> None:
    admin = make_user(db, UserRole.admin)
    user = make_user(db, UserRole.user)
    login = lambda email, password: client.post("/api/auth/login", json={"email": email, "password": password})

    assert login(admin.email, "test-password-1").status_code == 200
    assert login(admin.email, "wrong-password").status_code == 401
    assert login(user.email, "test-password-1").status_code == 403


def test_registration_is_not_offered(client) -> None:
    assert client.post("/api/auth/register", json={}).status_code in (404, 405)
