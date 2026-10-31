"""Тести керування користувачами та розмежування доступу за ролями (RBAC)."""
from sqlalchemy import select

from app.models import AuditLog, User
from app.models.enums import UserRole

PASSWORD = "S3cure-pass-123"  # той самий, що й у фікстурах conftest.py
USERS_URL = "/api/v1/users"
NEW_USER = {"email": "new@example.com", "full_name": "New User", "password": PASSWORD, "role": "analyst"}


def test_users_endpoint_requires_authentication(client):
    assert client.get(USERS_URL).status_code == 401


def test_analyst_cannot_list_users(client, make_user, auth_header):
    analyst = make_user("analyst@example.com", UserRole.ANALYST)
    response = client.get(USERS_URL, headers=auth_header(analyst))
    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"


def test_regular_user_cannot_create_users(client, make_user, auth_header):
    user = make_user("user@example.com", UserRole.USER)
    assert client.post(USERS_URL, json=NEW_USER, headers=auth_header(user)).status_code == 403


def test_admin_can_list_users(client, make_user, auth_header):
    admin = make_user("admin@example.com", UserRole.ADMIN)
    make_user("analyst@example.com", UserRole.ANALYST)
    response = client.get(USERS_URL, headers=auth_header(admin))
    assert response.status_code == 200
    assert [u["email"] for u in response.json()] == ["admin@example.com", "analyst@example.com"]


def test_admin_creates_user_with_hashed_password(client, make_user, auth_header, db_session):
    admin = make_user("admin@example.com", UserRole.ADMIN)
    response = client.post(USERS_URL, json=NEW_USER, headers=auth_header(admin))
    assert response.status_code == 201
    body = response.json()
    assert body["role"] == "analyst"
    assert "password" not in body and "password_hash" not in body

    stored = db_session.scalar(select(User).where(User.email == "new@example.com"))
    assert stored.password_hash != PASSWORD
    assert stored.password_hash.startswith("$argon2")

    audit = db_session.scalar(select(AuditLog).where(AuditLog.action == "user.create"))
    assert audit.actor_id == admin.id and audit.entity_id == stored.id


def test_created_user_can_login(client, make_user, auth_header, login):
    admin = make_user("admin@example.com", UserRole.ADMIN)
    client.post(USERS_URL, json=NEW_USER, headers=auth_header(admin))
    assert login("new@example.com").status_code == 200


def test_duplicate_email_is_rejected_case_insensitively(client, make_user, auth_header):
    admin = make_user("admin@example.com", UserRole.ADMIN)
    headers = auth_header(admin)
    assert client.post(USERS_URL, json=NEW_USER, headers=headers).status_code == 201
    duplicate = {**NEW_USER, "email": "New@Example.com"}
    response = client.post(USERS_URL, json=duplicate, headers=headers)
    assert response.status_code == 409
    assert response.json()["code"] == "conflict"


def test_short_password_is_rejected_and_not_echoed(client, make_user, auth_header):
    admin = make_user("admin@example.com", UserRole.ADMIN)
    payload = {**NEW_USER, "password": "Zq9!xk"}  # 6 символів, мінімум 8
    response = client.post(USERS_URL, json=payload, headers=auth_header(admin))
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert "Zq9!xk" not in response.text  # введений пароль не повертається клієнту


def test_invalid_role_and_email_are_rejected(client, make_user, auth_header):
    admin = make_user("admin@example.com", UserRole.ADMIN)
    headers = auth_header(admin)
    assert client.post(USERS_URL, json={**NEW_USER, "role": "superuser"}, headers=headers).status_code == 422
    assert client.post(USERS_URL, json={**NEW_USER, "email": "not-an-email"}, headers=headers).status_code == 422


def test_admin_can_deactivate_user_and_user_loses_access(client, make_user, auth_header, login):
    admin = make_user("admin@example.com", UserRole.ADMIN)
    analyst = make_user("analyst@example.com", UserRole.ANALYST)
    assert login("analyst@example.com").status_code == 200

    response = client.patch(f"{USERS_URL}/{analyst.id}", json={"is_active": False}, headers=auth_header(admin))
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert login("analyst@example.com").status_code == 401


def test_admin_can_change_role(client, make_user, auth_header):
    admin = make_user("admin@example.com", UserRole.ADMIN)
    user = make_user("user@example.com", UserRole.USER)
    response = client.patch(f"{USERS_URL}/{user.id}", json={"role": "analyst"}, headers=auth_header(admin))
    assert response.status_code == 200
    assert response.json()["role"] == "analyst"


def test_admin_cannot_deactivate_or_demote_self(client, make_user, auth_header):
    admin = make_user("admin@example.com", UserRole.ADMIN)
    headers = auth_header(admin)
    assert client.patch(f"{USERS_URL}/{admin.id}", json={"is_active": False}, headers=headers).status_code == 400
    assert client.patch(f"{USERS_URL}/{admin.id}", json={"role": "user"}, headers=headers).status_code == 400


def test_update_unknown_user_returns_404(client, make_user, auth_header):
    admin = make_user("admin@example.com", UserRole.ADMIN)
    response = client.patch(f"{USERS_URL}/9999", json={"is_active": False}, headers=auth_header(admin))
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"
