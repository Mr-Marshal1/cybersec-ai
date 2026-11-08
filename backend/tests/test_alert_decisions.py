"""Рішення аналітика щодо сповіщень (Human-in-the-loop), закриття та журнал аудиту."""
import pytest
from sqlalchemy import select

from app.models import AlertDecision, AuditLog
from app.models.enums import UserRole
from tests.factories import make_alert, make_batch


@pytest.fixture()
def analyst(make_user):
    return make_user("analyst@example.com", UserRole.ANALYST)


@pytest.fixture()
def headers(analyst, auth_header):
    return auth_header(analyst)


@pytest.fixture()
def batch(db_session, analyst):
    return make_batch(db_session, analyst)


def decision_url(alert):
    return f"/api/v1/alerts/{alert.id}/decision"


def resolve_url(alert):
    return f"/api/v1/alerts/{alert.id}/resolve"


def audit_rows(db_session, action):
    return list(db_session.scalars(select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id)))


# ------------------------------------------------------------ доступ


def test_decision_requires_authentication(client, db_session, batch):
    alert = make_alert(db_session, batch)
    assert client.post(decision_url(alert), json={"decision": "confirmed"}).status_code == 401


def test_regular_user_cannot_decide(client, db_session, batch, make_user, auth_header):
    alert = make_alert(db_session, batch)
    headers = auth_header(make_user("user@example.com", UserRole.USER))
    assert client.post(decision_url(alert), json={"decision": "confirmed"}, headers=headers).status_code == 403


def test_admin_can_decide_too(client, db_session, batch, make_user, auth_header):
    alert = make_alert(db_session, batch)
    headers = auth_header(make_user("admin@example.com", UserRole.ADMIN))
    response = client.post(decision_url(alert), json={"decision": "confirmed"}, headers=headers)
    assert response.status_code == 200


# ------------------------------------------------------------ рішення


def test_confirm_changes_status_and_stores_decision(client, db_session, batch, headers, analyst):
    alert = make_alert(db_session, batch, severity="high", score=0.6)
    response = client.post(
        decision_url(alert), json={"decision": "confirmed", "comment": "  Скан портів із зовнішньої мережі  "}, headers=headers
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "confirmed"
    assert body["decision"]["decision"] == "confirmed"
    assert body["decision"]["comment"] == "Скан портів із зовнішньої мережі"  # пробіли по краях прибрано
    assert body["decision"]["analyst_id"] == analyst.id

    stored = db_session.scalars(select(AlertDecision)).all()
    assert len(stored) == 1 and stored[0].alert_id == alert.id


def test_false_positive_is_recorded(client, db_session, batch, headers):
    alert = make_alert(db_session, batch)
    response = client.post(decision_url(alert), json={"decision": "false_positive"}, headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "false_positive"
    assert response.json()["decision"]["comment"] is None


def test_decision_is_visible_in_alert_detail_and_status_filter(client, db_session, batch, headers):
    alert = make_alert(db_session, batch)
    other = make_alert(db_session, batch)
    client.post(decision_url(alert), json={"decision": "confirmed"}, headers=headers)

    detail = client.get(f"/api/v1/alerts/{alert.id}", headers=headers).json()
    assert detail["status"] == "confirmed" and detail["decision"]["decision"] == "confirmed"
    assert client.get(f"/api/v1/alerts/{other.id}", headers=headers).json()["decision"] is None

    pending = client.get("/api/v1/alerts", params={"status": "needs_review"}, headers=headers).json()
    assert [item["id"] for item in pending["items"]] == [other.id]


def test_decision_is_written_to_audit_log(client, db_session, batch, headers, analyst):
    alert = make_alert(db_session, batch, severity="high", score=0.6)
    client.post(decision_url(alert), json={"decision": "false_positive", "comment": "Тестовий сканер"}, headers=headers)
    (entry,) = audit_rows(db_session, "alert.decision")
    assert entry.actor_id == analyst.id
    assert (entry.entity_type, entry.entity_id) == ("alert", alert.id)
    assert entry.details == {
        "decision": "false_positive",
        "previous_status": "needs_review",
        "severity": "high",
        "score": 0.6,
        "requires_approval": False,
        "has_comment": True,
    }


# ------------------------------------------------------------ правила


def test_second_decision_is_rejected_and_first_one_stays(client, db_session, batch, headers):
    alert = make_alert(db_session, batch)
    assert client.post(decision_url(alert), json={"decision": "confirmed"}, headers=headers).status_code == 200
    second = client.post(decision_url(alert), json={"decision": "false_positive"}, headers=headers)
    assert second.status_code == 409
    assert second.json()["code"] == "conflict"
    assert "confirmed" in second.json()["message"]

    db_session.refresh(alert)
    assert alert.status == "confirmed"
    assert len(db_session.scalars(select(AlertDecision)).all()) == 1
    assert len(audit_rows(db_session, "alert.decision")) == 1


@pytest.mark.parametrize("status", ["auto_logged", "scored", "resolved"])
def test_alert_not_waiting_for_review_cannot_be_decided(client, db_session, batch, headers, status):
    alert = make_alert(db_session, batch, status=status)
    response = client.post(decision_url(alert), json={"decision": "confirmed"}, headers=headers)
    assert response.status_code == 409
    assert db_session.scalars(select(AlertDecision)).all() == []


def test_critical_alert_requires_a_comment(client, db_session, batch, headers):
    alert = make_alert(db_session, batch, severity="critical", score=0.9, requires_approval=True)
    for payload in ({"decision": "confirmed"}, {"decision": "confirmed", "comment": "   "}):
        response = client.post(decision_url(alert), json=payload, headers=headers)
        assert response.status_code == 422
        assert response.json()["code"] == "validation_error"
        assert "коментар" in response.json()["message"]

    db_session.refresh(alert)
    assert alert.status == "needs_review"  # нічого не змінилося
    assert db_session.scalars(select(AlertDecision)).all() == []
    assert audit_rows(db_session, "alert.decision") == []

    ok = client.post(decision_url(alert), json={"decision": "confirmed", "comment": "Блокуємо джерело"}, headers=headers)
    assert ok.status_code == 200 and ok.json()["status"] == "confirmed"
    (entry,) = audit_rows(db_session, "alert.decision")
    assert entry.details["requires_approval"] is True


def test_non_critical_alert_does_not_require_a_comment(client, db_session, batch, headers):
    alert = make_alert(db_session, batch, severity="medium", requires_approval=False)
    assert client.post(decision_url(alert), json={"decision": "confirmed"}, headers=headers).status_code == 200


def test_invalid_payloads_are_rejected(client, db_session, batch, headers):
    alert = make_alert(db_session, batch)
    for payload in ({}, {"decision": "maybe"}, {"decision": "confirmed", "comment": "x" * 1001}):
        response = client.post(decision_url(alert), json=payload, headers=headers)
        assert response.status_code == 422
        assert response.json()["code"] == "validation_error"
    assert db_session.scalars(select(AlertDecision)).all() == []


def test_unknown_alert_returns_404(client, headers):
    response = client.post("/api/v1/alerts/999999/decision", json={"decision": "confirmed"}, headers=headers)
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


# ------------------------------------------------------------ закриття


def test_resolve_after_decision(client, db_session, batch, headers, analyst):
    alert = make_alert(db_session, batch)
    client.post(decision_url(alert), json={"decision": "confirmed"}, headers=headers)
    response = client.post(resolve_url(alert), json={"comment": "Джерело заблоковано"}, headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "resolved"
    assert response.json()["decision"]["decision"] == "confirmed"  # рішення зберігається

    (entry,) = audit_rows(db_session, "alert.resolve")
    assert entry.actor_id == analyst.id
    assert entry.details == {"previous_status": "confirmed", "comment": "Джерело заблоковано"}


def test_resolve_works_without_request_body(client, db_session, batch, headers):
    alert = make_alert(db_session, batch)
    client.post(decision_url(alert), json={"decision": "false_positive"}, headers=headers)
    response = client.post(resolve_url(alert), headers=headers)
    assert response.status_code == 200 and response.json()["status"] == "resolved"


def test_cannot_resolve_before_decision_or_twice(client, db_session, batch, headers):
    alert = make_alert(db_session, batch)
    early = client.post(resolve_url(alert), headers=headers)
    assert early.status_code == 409 and "needs_review" in early.json()["message"]

    client.post(decision_url(alert), json={"decision": "confirmed"}, headers=headers)
    assert client.post(resolve_url(alert), headers=headers).status_code == 200
    assert client.post(resolve_url(alert), headers=headers).status_code == 409
    assert len(audit_rows(db_session, "alert.resolve")) == 1


def test_resolve_unknown_alert_and_access_control(client, db_session, batch, headers, make_user, auth_header):
    assert client.post("/api/v1/alerts/999999/resolve", headers=headers).status_code == 404
    alert = make_alert(db_session, batch)
    assert client.post(resolve_url(alert)).status_code == 401
    user_headers = auth_header(make_user("user@example.com", UserRole.USER))
    assert client.post(resolve_url(alert), headers=user_headers).status_code == 403


# ------------------------------------------------------------ документація API


def test_openapi_documents_error_format_for_decision(client):
    spec = client.get("/openapi.json").json()
    responses = spec["paths"]["/api/v1/alerts/{alert_id}/decision"]["post"]["responses"]
    for code in ("401", "403", "404", "409", "422"):
        schema = responses[code]["content"]["application/json"]["schema"]
        assert "ErrorResponse" in schema["$ref"], code
    assert any(name.startswith("ErrorResponse") for name in spec["components"]["schemas"])
