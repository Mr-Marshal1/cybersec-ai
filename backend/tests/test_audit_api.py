"""GET /audit-log: перегляд журналу аудиту (лише адміністратор)."""
import pytest

from app.models.enums import UserRole
from app.services.audit import log_event
from tests.factories import make_alert, make_batch

AUDIT = "/api/v1/audit-log"


@pytest.fixture()
def admin(make_user):
    return make_user("admin@example.com", UserRole.ADMIN)


@pytest.fixture()
def admin_headers(admin, auth_header):
    return auth_header(admin)


def add(db_session, actor_id, action, entity_type="alert", entity_id=None, details=None):
    log_event(db_session, actor_id, action, entity_type, entity_id, details)
    db_session.commit()


def test_audit_log_is_admin_only(client, make_user, auth_header):
    assert client.get(AUDIT).status_code == 401
    for role in (UserRole.ANALYST, UserRole.USER):
        headers = auth_header(make_user(f"{role.value}@example.com", role))
        response = client.get(AUDIT, headers=headers)
        assert response.status_code == 403
        assert response.json()["code"] == "forbidden"


def test_entries_are_newest_first_with_actor_email(client, db_session, admin, admin_headers):
    add(db_session, admin.id, "a.first")
    add(db_session, admin.id, "a.second")
    add(db_session, None, "a.system", details={"note": "дія системи"})

    body = client.get(AUDIT, headers=admin_headers).json()
    assert body["total"] == 3
    assert [item["action"] for item in body["items"]] == ["a.system", "a.second", "a.first"]
    system, second, _ = body["items"]
    assert system["actor_id"] is None and system["actor_email"] is None
    assert system["details"] == {"note": "дія системи"}
    assert second["actor_email"] == "admin@example.com"


def test_filters_by_action_entity_and_actor(client, db_session, admin, admin_headers, make_user):
    other = make_user("analyst@example.com", UserRole.ANALYST)
    add(db_session, admin.id, "alert.decision", "alert", 1)
    add(db_session, other.id, "alert.decision", "alert", 2)
    add(db_session, other.id, "user.create", "user", 3)

    def ids(**params):
        return sorted(item["entity_id"] for item in client.get(AUDIT, params=params, headers=admin_headers).json()["items"])

    assert ids(action="alert.decision") == [1, 2]
    assert ids(entity_type="user") == [3]
    assert ids(entity_id=2) == [2]
    assert ids(actor_id=other.id) == [2, 3]
    assert ids(action="alert.decision", actor_id=other.id) == [2]
    assert ids(action="no.such.action") == []


def test_pagination_reports_total(client, db_session, admin, admin_headers):
    for index in range(5):
        add(db_session, admin.id, f"event.{index}")
    page = client.get(AUDIT, params={"limit": 2, "offset": 2}, headers=admin_headers).json()
    assert page["total"] == 5
    assert [item["action"] for item in page["items"]] == ["event.2", "event.1"]
    assert client.get(AUDIT, params={"limit": 0}, headers=admin_headers).status_code == 422
    assert client.get(AUDIT, params={"limit": 201}, headers=admin_headers).status_code == 422


def test_analyst_decision_is_visible_to_admin(client, db_session, make_user, auth_header, admin_headers):
    analyst = make_user("analyst@example.com", UserRole.ANALYST)
    alert = make_alert(db_session, make_batch(db_session, analyst), severity="high", score=0.6)
    client.post(
        f"/api/v1/alerts/{alert.id}/decision",
        json={"decision": "confirmed", "comment": "Підтверджено"},
        headers=auth_header(analyst),
    )
    items = client.get(AUDIT, params={"entity_type": "alert", "entity_id": alert.id}, headers=admin_headers).json()["items"]
    assert len(items) == 1
    assert items[0]["action"] == "alert.decision"
    assert items[0]["actor_email"] == "analyst@example.com"
    assert items[0]["details"]["decision"] == "confirmed"
