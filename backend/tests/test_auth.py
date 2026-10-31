"""Тести входу та автентифікації через API."""
from datetime import timedelta

from sqlalchemy import select

from app.models import AuditLog
from app.models.enums import UserRole
from app.security import create_access_token, decode_access_token

ME_URL = "/api/v1/auth/me"


def test_login_success_returns_bearer_token(make_user, login):
    user = make_user("admin@example.com", UserRole.ADMIN)
    response = login("admin@example.com")
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert decode_access_token(body["access_token"]) == user.id


def test_login_is_case_insensitive_for_email(make_user, login):
    make_user("analyst@example.com", UserRole.ANALYST)
    assert login("Analyst@Example.COM").status_code == 200


def test_wrong_password_gives_401_in_common_error_format(make_user, login):
    make_user("analyst@example.com", UserRole.ANALYST)
    response = login("analyst@example.com", "wrong-password")
    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"
    assert response.headers["www-authenticate"] == "Bearer"


def test_unknown_user_gets_same_message_as_wrong_password(make_user, login):
    make_user("analyst@example.com", UserRole.ANALYST)
    wrong_password = login("analyst@example.com", "wrong-password").json()
    unknown_user = login("nobody@example.com", "wrong-password").json()
    assert wrong_password == unknown_user


def test_inactive_user_cannot_login(make_user, login):
    make_user("blocked@example.com", is_active=False)
    assert login("blocked@example.com").status_code == 401


def test_me_requires_token(client):
    response = client.get(ME_URL)
    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_me_returns_user_without_secrets(client, make_user, auth_header):
    user = make_user("analyst@example.com", UserRole.ANALYST)
    response = client.get(ME_URL, headers=auth_header(user))
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "analyst@example.com"
    assert body["role"] == "analyst"
    assert "password" not in body and "password_hash" not in body


def test_garbage_token_is_rejected(client):
    response = client.get(ME_URL, headers={"Authorization": "Bearer not-a-token"})
    assert response.status_code == 401


def test_expired_token_is_rejected(client, make_user):
    user = make_user()
    token = create_access_token(user.id, expires_delta=timedelta(seconds=-10))
    response = client.get(ME_URL, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_token_of_deactivated_user_stops_working(client, make_user, auth_header, db_session):
    user = make_user()
    headers = auth_header(user)
    assert client.get(ME_URL, headers=headers).status_code == 200

    user.is_active = False
    db_session.commit()
    assert client.get(ME_URL, headers=headers).status_code == 401


def test_login_events_are_written_to_audit_log(make_user, login, db_session):
    user = make_user("analyst@example.com", UserRole.ANALYST)
    login("analyst@example.com")
    login("analyst@example.com", "wrong-password")

    events = {row.action: row for row in db_session.scalars(select(AuditLog))}
    assert events["auth.login"].actor_id == user.id
    assert events["auth.login_failed"].details == {"email": "analyst@example.com"}
