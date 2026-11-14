"""GET /metrics/summary: автоматизація, override rate, час до рішення."""
from datetime import datetime, timedelta, timezone

import pytest

from app.models.enums import UserRole
from tests.factories import make_alert, make_batch, make_flow

METRICS = "/api/v1/metrics/summary"


@pytest.fixture()
def analyst(make_user):
    return make_user("analyst@example.com", UserRole.ANALYST)


@pytest.fixture()
def headers(analyst, auth_header):
    return auth_header(analyst)


def decide(client, headers, alert, decision, comment=None):
    payload = {"decision": decision}
    if comment:
        payload["comment"] = comment
    response = client.post(f"/api/v1/alerts/{alert.id}/decision", json=payload, headers=headers)
    assert response.status_code == 200, response.text


def test_metrics_require_analyst_or_admin(client, make_user, auth_header):
    assert client.get(METRICS).status_code == 401
    headers = auth_header(make_user("user@example.com", UserRole.USER))
    assert client.get(METRICS, headers=headers).status_code == 403


def test_admin_can_read_metrics(client, make_user, auth_header):
    headers = auth_header(make_user("admin@example.com", UserRole.ADMIN))
    assert client.get(METRICS, headers=headers).status_code == 200


def test_empty_system_returns_zeros_and_null_rates(client, headers):
    body = client.get(METRICS, headers=headers).json()
    assert body["flows"] == {
        "total": 0, "auto_completed": 0, "flagged": 0, "automation_rate": None, "manual_intervention_rate": None,
    }
    assert body["review"]["decided"] == 0 and body["review"]["override_rate"] is None
    assert body["alerts"]["total"] == 0
    assert [row["severity"] for row in body["override_by_severity"]] == ["critical", "high", "medium", "low"]


def test_summary_after_analyst_review(client, db_session, analyst, headers):
    batch = make_batch(db_session, analyst)
    for _ in range(7):
        make_flow(db_session, batch, score=0.05, anomaly=False)  # завершені автоматично
    make_flow(db_session, batch, score=None, anomaly=None)  # ще не оцінений, у частки не входить

    created = datetime.now(timezone.utc) - timedelta(hours=2)
    critical = make_alert(db_session, batch, severity="critical", score=0.9, requires_approval=True, created_at=created)
    high = make_alert(db_session, batch, severity="high", score=0.6, created_at=created)
    make_alert(db_session, batch, severity="medium", score=0.3, created_at=created)  # чекає рішення

    decide(client, headers, critical, "confirmed", comment="Блокуємо джерело")
    decide(client, headers, high, "false_positive")

    body = client.get(METRICS, headers=headers).json()

    assert body["flows"] == {
        "total": 10, "auto_completed": 7, "flagged": 3, "automation_rate": 0.7, "manual_intervention_rate": 0.3,
    }
    assert body["alerts"]["total"] == 3
    assert body["alerts"]["by_status"]["needs_review"] == 1
    assert body["alerts"]["by_status"]["confirmed"] == 1
    assert body["alerts"]["by_status"]["false_positive"] == 1
    assert body["alerts"]["by_severity"] == {"critical": 1, "high": 1, "medium": 1, "low": 0}

    review = body["review"]
    assert (review["pending"], review["decided"], review["confirmed"], review["false_positive"]) == (1, 2, 1, 1)
    assert review["override_rate"] == 0.5 and review["confirmation_rate"] == 0.5
    assert 7190 <= review["mean_time_to_decision_seconds"] <= 7400  # сповіщення створено 2 години тому

    by_severity = {row["severity"]: row for row in body["override_by_severity"]}
    assert (by_severity["critical"]["decided"], by_severity["critical"]["override_rate"]) == (1, 0.0)
    assert (by_severity["high"]["decided"], by_severity["high"]["override_rate"]) == (1, 1.0)
    assert (by_severity["medium"]["decided"], by_severity["medium"]["override_rate"]) == (0, None)


def test_resolving_does_not_change_override_rate(client, db_session, analyst, headers):
    batch = make_batch(db_session, analyst)
    alert = make_alert(db_session, batch)
    decide(client, headers, alert, "false_positive")
    before = client.get(METRICS, headers=headers).json()["review"]
    client.post(f"/api/v1/alerts/{alert.id}/resolve", headers=headers)
    body = client.get(METRICS, headers=headers).json()
    assert body["review"]["override_rate"] == before["override_rate"] == 1.0
    assert body["alerts"]["by_status"]["resolved"] == 1 and body["alerts"]["by_status"]["false_positive"] == 0


def test_batches_are_counted_by_status(client, db_session, analyst, headers):
    make_batch(db_session, analyst, status="done")
    make_batch(db_session, analyst, status="done")
    make_batch(db_session, analyst, status="failed")
    assert client.get(METRICS, headers=headers).json()["batches"] == {
        "queued": 0, "processing": 0, "done": 2, "failed": 1,
    }


def test_phishing_checks_are_counted_by_verdict(client, db_session, analyst, headers):
    from app.models import PhishingCheck

    empty = client.get(METRICS, headers=headers).json()["checks"]
    assert empty["total"] == 0 and empty["automation_rate"] is None

    for verdict, score in (("legitimate", 0.05), ("legitimate", 0.1), ("suspicious", 0.4), ("phishing", 0.9)):
        db_session.add(
            PhishingCheck(created_by=analyst.id, input_type="url", url="http://x.example", phishing_score=score,
                          verdict=verdict)
        )
    db_session.commit()

    checks = client.get(METRICS, headers=headers).json()["checks"]
    assert checks["total"] == 4 and checks["auto_completed"] == 2 and checks["flagged"] == 2
    assert checks["automation_rate"] == 0.5 and checks["manual_intervention_rate"] == 0.5
    assert checks["by_verdict"] == {"legitimate": 2, "suspicious": 1, "phishing": 1}
